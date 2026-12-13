import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ErrorApi } from '../http/errores'
import type { Marcacion } from '@/types/marcaciones'
import { datosDemo, fijarPerfilDemo, restablecerDatosDemo, armarFalloDemo } from './estadoDemo'
import { marcacionesDemo, TAMANO_PAGINA_DEMO } from './marcacionesDemo'
import { dispositivosDemo } from './dispositivosDemo'
import { turnosDemo } from './turnosDemo'

/** Los servicios demo simulan la latencia con temporizadores; aquí se adelantan para no esperar. */
async function ejecutar<T>(promesa: Promise<T>): Promise<T> {
  const resultado = promesa.then(
    (valor) => ({ valor }),
    (error: unknown) => ({ error }),
  )
  await vi.advanceTimersByTimeAsync(1000)
  const final = await resultado
  if ('error' in final) throw final.error
  return final.valor
}

beforeEach(() => {
  vi.useFakeTimers()
  restablecerDatosDemo()
  fijarPerfilDemo('rrhh')
})

afterEach(() => vi.useRealTimers())

describe('turnosDemo', () => {
  const nuevo = {
    nombre: 'Turno de prueba',
    horaEntrada: '09:00',
    horaSalida: '18:00',
    cruzaMedianoche: false,
    toleranciaMin: 5,
    refrigerioMin: 30,
    diasLaborables: [1, 2, 3] as (1 | 2 | 3)[],
  }

  it('lista solo los activos por defecto y los inactivos aparte', async () => {
    const activos = await ejecutar(turnosDemo.listar('A'))
    const inactivos = await ejecutar(turnosDemo.listar('I'))
    expect(activos.every((t) => t.estado === 'A')).toBe(true)
    expect(inactivos.length).toBeGreaterThan(0)
    expect(inactivos.every((t) => t.estado === 'I')).toBe(true)
  })

  it('CA-01 y CA-05: crea un turno activo con sus siete días', async () => {
    const turno = await ejecutar(turnosDemo.crear(nuevo))
    expect(turno.estado).toBe('A')
    expect(turno.dias).toHaveLength(7)
    expect(turno.dias?.filter((d) => d.laborable).map((d) => d.dia)).toEqual([1, 2, 3])
  })

  it('CA-02: un nombre repetido responde 400 asociado al campo nombre', async () => {
    const error = await ejecutar(turnosDemo.crear({ ...nuevo, nombre: 'administrativo DIURNO' })).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ErrorApi)
    expect((error as ErrorApi).estado).toBe(400)
    expect((error as ErrorApi).cuerpo).toHaveProperty('nombre')
  })

  it('CA-06: editar conserva el id y permite conservar el propio nombre', async () => {
    const creado = await ejecutar(turnosDemo.crear(nuevo))
    const editado = await ejecutar(turnosDemo.actualizar(creado.id, { ...nuevo, toleranciaMin: 20 }))
    expect(editado.id).toBe(creado.id)
    expect(editado.toleranciaMin).toBe(20)
    expect(editado.actualizadoEn).not.toBeNull()
  })

  it('CA-07: la baja es lógica; el turno deja de listarse como activo pero no se borra', async () => {
    const creado = await ejecutar(turnosDemo.crear(nuevo))
    await ejecutar(turnosDemo.darDeBaja(creado.id))
    expect((await ejecutar(turnosDemo.listar('A'))).some((t) => t.id === creado.id)).toBe(false)
    expect((await ejecutar(turnosDemo.obtener(creado.id))).estado).toBe('I')
  })

  it('un turno que no existe responde 404', async () => {
    await expect(ejecutar(turnosDemo.obtener(9999))).rejects.toMatchObject({ estado: 404 })
  })
})

describe('marcacionesDemo.registrar', () => {
  it('devuelve una marcación con la hora fijada por el servicio (UTC) y no manual', async () => {
    const marcacion = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT' }))
    expect(marcacion.fechaHoraUtc).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/)
    expect(marcacion.esManual).toBe(false)
  })

  it('CA-04: una segunda marcación del mismo tipo dentro de la ventana responde 400', async () => {
    await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT' }))
    const error = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT' })).catch((e: unknown) => e)
    expect((error as ErrorApi).estado).toBe(400)
    // Un tipo distinto sí se acepta.
    await expect(ejecutar(marcacionesDemo.registrar(1, { tipo: 'IRF' }))).resolves.toMatchObject({ tipo: 'IRF' })
  })

  it('CA-07: la observación con caracteres prohibidos responde 400', async () => {
    const error = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'SAL', observacion: 'a|b' })).catch((e: unknown) => e)
    expect((error as ErrorApi).estado).toBe(400)
    expect((error as ErrorApi).cuerpo).toHaveProperty('observacion')
  })

  it('un fallo armado desde el banner afecta solo a la siguiente petición', async () => {
    armarFalloDemo('servidor')
    await expect(ejecutar(turnosDemo.listar('A'))).rejects.toMatchObject({ estado: 500 })
    await expect(ejecutar(turnosDemo.listar('A'))).resolves.toBeInstanceOf(Array)
  })
})

describe('marcacionesDemo.consultar', () => {
  function sembrar(fechaHoraUtc: string, trabajadorId = 6): void {
    const marcacion: Marcacion = {
      id: 99999,
      tipo: 'SAL',
      fechaHoraUtc,
      trabajadorId,
      trabajadorNombre: 'Carla Mendoza Vera',
      dispositivo: 'WEB-01',
      esManual: false,
      observacion: null,
    }
    datosDemo().marcaciones.push(marcacion)
  }

  it('CA-02: el rango es inclusivo y se interpreta en hora de Lima', async () => {
    // 23:30 del 20 de noviembre en Lima = 04:30 UTC del 21.
    sembrar('2026-11-21T04:30:00.000Z')
    const dia20 = await ejecutar(marcacionesDemo.consultar({ trabajadorId: 6, desde: '2026-11-20', hasta: '2026-11-20', pagina: 1 }))
    const dia21 = await ejecutar(marcacionesDemo.consultar({ trabajadorId: 6, desde: '2026-11-21', hasta: '2026-11-21', pagina: 1 }))
    expect(dia20.resultados.some((m) => m.id === 99999)).toBe(true)
    expect(dia21.resultados.some((m) => m.id === 99999)).toBe(false)
  })

  it('CA-01 y CA-06: ordena de forma ascendente y pagina', async () => {
    const primera = await ejecutar(marcacionesDemo.consultar({ desde: '2000-01-01', hasta: '2100-01-01', pagina: 1 }))
    expect(primera.resultados).toHaveLength(TAMANO_PAGINA_DEMO)
    expect(primera.haySiguiente).toBe(true)
    expect(primera.hayAnterior).toBe(false)
    const fechas = primera.resultados.map((m) => m.fechaHoraUtc)
    expect(fechas).toEqual([...fechas].sort())

    const segunda = await ejecutar(marcacionesDemo.consultar({ desde: '2000-01-01', hasta: '2100-01-01', pagina: 2 }))
    expect(segunda.hayAnterior).toBe(true)
    expect(segunda.resultados[0]?.id).not.toBe(primera.resultados[0]?.id)
  })

  it('CA-03: fechas faltantes, inválidas o invertidas responden 400', async () => {
    for (const rango of [
      { desde: '', hasta: '2026-11-20' },
      { desde: '2026-02-30', hasta: '2026-11-20' },
      { desde: '2026-11-20', hasta: '2026-11-01' },
    ]) {
      await expect(ejecutar(marcacionesDemo.consultar({ ...rango, pagina: 1 }))).rejects.toMatchObject({ estado: 400 })
    }
  })

  it('CA-04: un rango sin marcaciones responde 200 con lista vacía', async () => {
    const vacio = await ejecutar(marcacionesDemo.consultar({ desde: '2000-01-01', hasta: '2000-01-02', pagina: 1 }))
    expect(vacio).toMatchObject({ total: 0, resultados: [], haySiguiente: false })
  })

  it('CA-05: un trabajador inexistente responde 404', async () => {
    await expect(
      ejecutar(marcacionesDemo.consultar({ trabajadorId: 777, desde: '2026-11-01', hasta: '2026-11-20', pagina: 1 })),
    ).rejects.toMatchObject({ estado: 404 })
  })

  it('CA-07: quien no es de RR. HH. recibe 403 al consultar a otro y solo ve las suyas', async () => {
    fijarPerfilDemo('trabajador') // Rosa Quispe Huamán, id 1
    await expect(
      ejecutar(marcacionesDemo.consultar({ trabajadorId: 2, desde: '2000-01-01', hasta: '2100-01-01', pagina: 1 })),
    ).rejects.toMatchObject({ estado: 403 })

    const propias = await ejecutar(marcacionesDemo.consultar({ desde: '2000-01-01', hasta: '2100-01-01', pagina: 1 }))
    expect(propias.resultados.length).toBeGreaterThan(0)
    expect(propias.resultados.every((m) => m.trabajadorId === 1)).toBe(true)
  })

  it('los datos de demostración incluyen marcaciones manuales para evaluar la columna «Manual»', async () => {
    expect(datosDemo().marcaciones.some((m) => m.esManual)).toBe(true)
  })
})

describe('dispositivosDemo (issue #65)', () => {
  const nuevo = { codigo: 'QRC-03', nombre: 'Lector QR nuevo', tipo: 'QRC' as const, establecimientoId: 2 }

  it('lista solo los activos por defecto y los inactivos aparte', async () => {
    const activos = await ejecutar(dispositivosDemo.listar('A'))
    const inactivos = await ejecutar(dispositivosDemo.listar('I'))
    expect(activos.length).toBeGreaterThan(0)
    expect(activos.every((d) => d.estado === 'A')).toBe(true)
    expect(inactivos.map((d) => d.codigo)).toEqual(['QRC-02'])
  })

  it('RR. HH. crea un dispositivo activo con el nombre de la sede', async () => {
    const creado = await ejecutar(dispositivosDemo.crear(nuevo))
    expect(creado).toMatchObject({ estado: 'A', tipo: 'QRC', establecimientoNombre: 'Sede Cayma', tieneMarcaciones: false })
  })

  it('quien no es de RR. HH. recibe 403 al crear, editar o dar de baja', async () => {
    fijarPerfilDemo('trabajador')
    await expect(ejecutar(dispositivosDemo.crear(nuevo))).rejects.toMatchObject({ estado: 403 })
    await expect(ejecutar(dispositivosDemo.actualizar(1, nuevo))).rejects.toMatchObject({ estado: 403 })
    await expect(ejecutar(dispositivosDemo.darDeBaja(1))).rejects.toMatchObject({ estado: 403 })
    // pero sí puede listar (la pantalla Marcar lo necesita)
    await expect(ejecutar(dispositivosDemo.listar('A'))).resolves.toBeInstanceOf(Array)
  })

  it('el código repetido (sin distinguir mayúsculas), mal formado o con sede inexistente responde 400 por campo', async () => {
    const repetido = await ejecutar(dispositivosDemo.crear({ ...nuevo, codigo: 'web-01' })).catch((e: unknown) => e)
    expect((repetido as ErrorApi).estado).toBe(400)
    expect((repetido as ErrorApi).cuerpo).toHaveProperty('codigo')

    const malo = await ejecutar(dispositivosDemo.crear({ ...nuevo, codigo: 'con espacio', establecimientoId: 99 })).catch((e: unknown) => e)
    expect((malo as ErrorApi).cuerpo).toHaveProperty('codigo')
    expect((malo as ErrorApi).cuerpo).toHaveProperty('establecimiento_id')
  })

  it('con marcaciones registradas no cambian el código ni el tipo, pero sí el nombre', async () => {
    const web = (await ejecutar(dispositivosDemo.listar('A'))).find((d) => d.codigo === 'WEB-01')
    expect(web?.tieneMarcaciones).toBe(true)
    const datos = { codigo: 'WEB-01', nombre: 'Portal web', tipo: 'WEB' as const, establecimientoId: 1 }

    const codigo = await ejecutar(dispositivosDemo.actualizar(web?.id ?? 0, { ...datos, codigo: 'WEB-99' })).catch((e: unknown) => e)
    expect((codigo as ErrorApi).cuerpo).toHaveProperty('codigo')
    const tipo = await ejecutar(dispositivosDemo.actualizar(web?.id ?? 0, { ...datos, tipo: 'MOV' })).catch((e: unknown) => e)
    expect((tipo as ErrorApi).cuerpo).toHaveProperty('tipo_dispositivo')
    await expect(ejecutar(dispositivosDemo.actualizar(web?.id ?? 0, datos))).resolves.toMatchObject({ nombre: 'Portal web' })
  })

  it('la baja es lógica: el dispositivo sigue existiendo como inactivo y ya no acepta marcaciones', async () => {
    const creado = await ejecutar(dispositivosDemo.crear(nuevo))
    await ejecutar(dispositivosDemo.darDeBaja(creado.id))
    expect((await ejecutar(dispositivosDemo.listar('A'))).some((d) => d.id === creado.id)).toBe(false)
    expect((await ejecutar(dispositivosDemo.listar('I'))).some((d) => d.id === creado.id)).toBe(true)

    const error = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT', dispositivo: 'QRC-03' })).catch((e: unknown) => e)
    expect((error as ErrorApi).cuerpo).toHaveProperty('dispositivo')
  })

  it('lista las sedes para el formulario', async () => {
    expect((await ejecutar(dispositivosDemo.listarSedes())).map((s) => s.nombre)).toContain('Sede Cayma')
  })
})

describe('marcacionesDemo.registrar · método móvil y QR (issue #66)', () => {
  const ubicacion = { latitud: -16.409047, longitud: -71.537451 }

  it('móvil: exige la ubicación y la acepta con el dispositivo móvil', async () => {
    const sin = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT', dispositivo: 'MOV-01' })).catch((e: unknown) => e)
    expect((sin as ErrorApi).cuerpo).toHaveProperty('latitud')

    const marcacion = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT', dispositivo: 'MOV-01', ubicacion }))
    expect(marcacion).toMatchObject({ dispositivo: 'MOV-01', metodo: 'MOV' })
  })

  it('QR: se registra con el dispositivo QR y no admite coordenadas', async () => {
    const marcacion = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'IRF', dispositivo: 'QRC-01' }))
    expect(marcacion).toMatchObject({ dispositivo: 'QRC-01', metodo: 'QRC' })

    const error = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'FRF', dispositivo: 'QRC-01', ubicacion })).catch((e: unknown) => e)
    expect((error as ErrorApi).cuerpo).toHaveProperty('latitud')
  })

  it('web (sin dispositivo elegido) sigue usando WEB-01', async () => {
    expect(await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT' }))).toMatchObject({ dispositivo: 'WEB-01', metodo: 'WEB' })
  })

  it('un dispositivo inexistente o dado de baja responde 400', async () => {
    for (const dispositivo of ['NO-EXISTE', 'QRC-02']) {
      const error = await ejecutar(marcacionesDemo.registrar(1, { tipo: 'ENT', dispositivo })).catch((e: unknown) => e)
      expect((error as ErrorApi).estado).toBe(400)
      expect((error as ErrorApi).cuerpo).toHaveProperty('dispositivo')
    }
  })
})

