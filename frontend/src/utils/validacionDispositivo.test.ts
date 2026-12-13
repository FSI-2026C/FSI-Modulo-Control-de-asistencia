import { describe, expect, it } from 'vitest'
import {
  formularioDesdeDispositivo,
  formularioDispositivoVacio,
  LIMITES_DISPOSITIVO,
  validarFormularioDispositivo,
} from './validacionDispositivo'

const valido = { codigo: 'QR-02', nombre: 'Lector QR Cayma', tipo: 'QRC', establecimientoId: '2' } as const

describe('validarFormularioDispositivo', () => {
  it('acepta un formulario completo y devuelve los datos limpios', () => {
    const { errores, datos } = validarFormularioDispositivo({ ...valido, codigo: ' QR-02 ', nombre: ' Lector QR Cayma ' })
    expect(errores).toEqual({})
    expect(datos).toEqual({ codigo: 'QR-02', nombre: 'Lector QR Cayma', tipo: 'QRC', establecimientoId: 2 })
  })

  it('un formulario vacío marca los cuatro campos', () => {
    const { errores, datos } = validarFormularioDispositivo(formularioDispositivoVacio)
    expect(Object.keys(errores).sort()).toEqual(['codigo', 'establecimientoId', 'nombre', 'tipo'])
    expect(datos).toBeNull()
  })

  it.each(['con espacio', 'a/b', 'a|b', '-inicia', 'ñandú'])('rechaza el código «%s»', (codigo) => {
    expect(validarFormularioDispositivo({ ...valido, codigo }).errores.codigo).toBeDefined()
  })

  it('rechaza un código demasiado largo y acepta punto, guion y guion bajo', () => {
    expect(validarFormularioDispositivo({ ...valido, codigo: 'A'.repeat(LIMITES_DISPOSITIVO.codigoMax + 1) }).errores.codigo).toMatch(/hasta 64/)
    expect(validarFormularioDispositivo({ ...valido, codigo: 'QR.sede_2-A' }).errores.codigo).toBeUndefined()
  })

  it('rechaza | / \\ en el nombre y nombres demasiado largos', () => {
    for (const nombre of ['a|b', 'a/b', 'a\\b']) {
      expect(validarFormularioDispositivo({ ...valido, nombre }).errores.nombre).toMatch(/no puede contener/)
    }
    expect(validarFormularioDispositivo({ ...valido, nombre: 'x'.repeat(101) }).errores.nombre).toMatch(/hasta 100/)
  })

  it('exige un método válido (BIO no está habilitado) y una sede', () => {
    expect(validarFormularioDispositivo({ ...valido, tipo: '' }).errores.tipo).toBeDefined()
    expect(validarFormularioDispositivo({ ...valido, tipo: 'BIO' as never }).errores.tipo).toBeDefined()
    expect(validarFormularioDispositivo({ ...valido, establecimientoId: '0' }).errores.establecimientoId).toBeDefined()
    expect(validarFormularioDispositivo({ ...valido, establecimientoId: 'abc' }).errores.establecimientoId).toBeDefined()
  })

  it('formularioDesdeDispositivo convierte la sede a texto para el <select>', () => {
    const formulario = formularioDesdeDispositivo({
      id: 1, codigo: 'WEB-01', nombre: 'Portal', tipo: 'WEB', tipoNombre: 'Web', requiereUbicacion: false,
      establecimientoId: 3, establecimientoNombre: 'Sede', estado: 'A', tieneMarcaciones: false, creadoEn: null, actualizadoEn: null,
    })
    expect(formulario).toEqual({ codigo: 'WEB-01', nombre: 'Portal', tipo: 'WEB', establecimientoId: '3' })
  })
})
