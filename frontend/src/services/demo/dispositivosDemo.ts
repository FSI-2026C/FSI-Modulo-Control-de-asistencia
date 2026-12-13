import type { DispositivosServicio } from '../contratos'
import { ErrorApi } from '../http/errores'
import type { DatosDispositivo, Dispositivo } from '@/types/dispositivos'
import { TIPOS_DISPOSITIVO } from '@/utils/textos'
import { validarFormularioDispositivo } from '@/utils/validacionDispositivo'
import { datosDemo, perfilDemoActual, siguienteId } from './estadoDemo'
import { simularRed } from './simularRed'

/**
 * Simula el servidor de dispositivos con las mismas reglas que la API real (issue #65):
 * solo RR. HH. modifica, el código es único sin distinguir mayúsculas, y con marcaciones
 * registradas el código y el tipo no cambian.
 */

function conMarcaciones(dispositivo: Dispositivo): Dispositivo {
  const tieneMarcaciones = datosDemo().marcaciones.some((m) => m.dispositivo === dispositivo.codigo)
  return { ...dispositivo, tieneMarcaciones }
}

function exigirRrhh(): void {
  if (!perfilDemoActual().esRrhh) {
    throw new ErrorApi(403, { detail: 'Solo el personal de RR.HH. puede crear, editar o dar de baja dispositivos.' })
  }
}

function noEncontrado(): ErrorApi {
  return new ErrorApi(404, { detail: 'No encontrado.' })
}

function validarEnServidor(datos: DatosDispositivo, idActual?: number): Record<string, string[]> {
  const errores: Record<string, string[]> = {}
  const agregar = (campo: string, mensaje: string) => (errores[campo] ??= []).push(mensaje)

  const { errores: deFormato } = validarFormularioDispositivo({
    codigo: datos.codigo,
    nombre: datos.nombre,
    tipo: datos.tipo,
    establecimientoId: String(datos.establecimientoId),
  })
  if (deFormato.codigo) agregar('codigo', deFormato.codigo)
  if (deFormato.nombre) agregar('nombre', deFormato.nombre)

  const repetido = datosDemo().dispositivos.find(
    (d) => d.id !== idActual && d.codigo.toLowerCase() === datos.codigo.trim().toLowerCase(),
  )
  if (repetido) {
    agregar(
      'codigo',
      `Ya existe un dispositivo con el código «${repetido.codigo}» en la empresa${repetido.estado === 'I' ? ' (está dado de baja)' : ''}.`,
    )
  }
  if (!datosDemo().sedes.some((sede) => sede.id === datos.establecimientoId)) {
    agregar('establecimiento_id', `La sede ${datos.establecimientoId} no existe.`)
  }
  if (idActual !== undefined) {
    const actual = datosDemo().dispositivos.find((d) => d.id === idActual)
    if (actual && conMarcaciones(actual).tieneMarcaciones) {
      if (actual.codigo !== datos.codigo.trim()) {
        agregar('codigo', 'No se puede cambiar el código de un dispositivo que ya registró marcaciones. Cree otro dispositivo y dé de baja este.')
      }
      if (actual.tipo !== datos.tipo) {
        agregar('tipo_dispositivo', 'No se puede cambiar el tipo de un dispositivo que ya registró marcaciones.')
      }
    }
  }
  return errores
}

function aplicar(destino: Dispositivo, datos: DatosDispositivo): void {
  const sede = datosDemo().sedes.find((s) => s.id === datos.establecimientoId)
  Object.assign(destino, {
    codigo: datos.codigo.trim(),
    nombre: datos.nombre.trim(),
    tipo: datos.tipo,
    tipoNombre: TIPOS_DISPOSITIVO[datos.tipo].nombre,
    requiereUbicacion: datos.tipo === 'MOV',
    establecimientoId: datos.establecimientoId,
    establecimientoNombre: sede?.nombre ?? null,
  })
}

export const dispositivosDemo: DispositivosServicio = {
  async listar(filtro, senal) {
    await simularRed(senal)
    return datosDemo()
      .dispositivos.filter((d) => filtro === 'todos' || d.estado === filtro)
      .sort((a, b) => a.codigo.localeCompare(b.codigo, 'es'))
      .map(conMarcaciones)
  },

  async crear(datos) {
    await simularRed()
    exigirRrhh()
    const errores = validarEnServidor(datos)
    if (Object.keys(errores).length > 0) throw new ErrorApi(400, errores)

    const dispositivo: Dispositivo = {
      id: siguienteId('dispositivos'),
      codigo: '',
      nombre: '',
      tipo: datos.tipo,
      tipoNombre: '',
      requiereUbicacion: false,
      establecimientoId: datos.establecimientoId,
      establecimientoNombre: null,
      estado: 'A',
      tieneMarcaciones: false,
      creadoEn: new Date().toISOString(),
      actualizadoEn: null,
    }
    aplicar(dispositivo, datos)
    datosDemo().dispositivos.push(dispositivo)
    return { ...dispositivo }
  },

  async actualizar(id, datos) {
    await simularRed()
    exigirRrhh()
    const dispositivo = datosDemo().dispositivos.find((d) => d.id === id)
    if (!dispositivo) throw noEncontrado()
    const errores = validarEnServidor(datos, id)
    if (Object.keys(errores).length > 0) throw new ErrorApi(400, errores)

    aplicar(dispositivo, datos)
    dispositivo.actualizadoEn = new Date().toISOString()
    return conMarcaciones(dispositivo)
  },

  async darDeBaja(id) {
    await simularRed()
    exigirRrhh()
    const dispositivo = datosDemo().dispositivos.find((d) => d.id === id)
    if (!dispositivo) throw noEncontrado()
    if (dispositivo.estado === 'A') {
      dispositivo.estado = 'I'
      dispositivo.actualizadoEn = new Date().toISOString()
    }
  },

  async listarSedes(senal) {
    await simularRed(senal)
    return datosDemo().sedes.map((sede) => ({ ...sede }))
  },
}
