import type {
  CampoFormularioDispositivo,
  DatosDispositivo,
  Dispositivo,
  ErroresFormularioDispositivo,
  FormularioDispositivo,
  TipoDispositivo,
} from '@/types/dispositivos'

/** Reglas del issue #65 (las mismas que valida la API). */
export const LIMITES_DISPOSITIVO = { codigoMax: 64, nombreMax: 100 } as const

const CARACTERES_PROHIBIDOS = /[|/\\]/
const PATRON_CODIGO = /^[A-Za-z0-9][A-Za-z0-9._-]*$/
const TIPOS_VALIDOS: readonly TipoDispositivo[] = ['WEB', 'MOV', 'QRC', 'MAN']

export const ORDEN_CAMPOS_DISPOSITIVO: readonly CampoFormularioDispositivo[] = [
  'codigo',
  'nombre',
  'tipo',
  'establecimientoId',
]

export const formularioDispositivoVacio: FormularioDispositivo = {
  codigo: '',
  nombre: '',
  tipo: '',
  establecimientoId: '',
}

export function formularioDesdeDispositivo(dispositivo: Dispositivo): FormularioDispositivo {
  return {
    codigo: dispositivo.codigo,
    nombre: dispositivo.nombre,
    tipo: dispositivo.tipo,
    establecimientoId: String(dispositivo.establecimientoId),
  }
}

export function esTipoDispositivo(valor: string): valor is TipoDispositivo {
  return (TIPOS_VALIDOS as readonly string[]).includes(valor)
}

export function validarFormularioDispositivo(valores: FormularioDispositivo): {
  errores: ErroresFormularioDispositivo
  datos: DatosDispositivo | null
} {
  const errores: ErroresFormularioDispositivo = {}
  const codigo = valores.codigo.trim()
  const nombre = valores.nombre.trim()

  if (!codigo) errores.codigo = 'Escribe el código del dispositivo.'
  else if (codigo.length > LIMITES_DISPOSITIVO.codigoMax)
    errores.codigo = `El código admite hasta ${LIMITES_DISPOSITIVO.codigoMax} caracteres.`
  else if (!PATRON_CODIGO.test(codigo))
    errores.codigo = 'Usa solo letras, números, punto, guion y guion bajo, sin espacios, y empieza con letra o número.'

  if (!nombre) errores.nombre = 'Escribe el nombre del dispositivo.'
  else if (nombre.length > LIMITES_DISPOSITIVO.nombreMax)
    errores.nombre = `El nombre admite hasta ${LIMITES_DISPOSITIVO.nombreMax} caracteres.`
  else if (CARACTERES_PROHIBIDOS.test(nombre)) errores.nombre = 'El nombre no puede contener los caracteres | / \\.'

  if (!valores.tipo || !esTipoDispositivo(valores.tipo)) errores.tipo = 'Elige el método de marcación.'

  const sede = /^\d+$/.test(valores.establecimientoId.trim()) ? Number(valores.establecimientoId.trim()) : 0
  if (sede < 1) errores.establecimientoId = 'Elige la sede donde está el dispositivo.'

  if (Object.keys(errores).length > 0 || !valores.tipo) return { errores, datos: null }
  return { errores, datos: { codigo, nombre, tipo: valores.tipo, establecimientoId: sede } }
}
