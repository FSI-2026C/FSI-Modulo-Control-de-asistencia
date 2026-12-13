import type { Estado } from './comun'

/** Métodos de marcación del catálogo `tipo_dispositivo` que RR. HH. puede registrar (BIO no está habilitado en la v1). */
export type TipoDispositivo = 'WEB' | 'MOV' | 'QRC' | 'MAN'

export interface Sede {
  id: number
  nombre: string
  codigo: string
}

/** Punto de marcación de la empresa (issue #65). */
export interface Dispositivo {
  id: number
  /** Identificador único por empresa que el dispositivo envía en cada marcación. */
  codigo: string
  nombre: string
  tipo: TipoDispositivo
  tipoNombre: string
  /** El método móvil exige enviar la ubicación al marcar. */
  requiereUbicacion: boolean
  establecimientoId: number
  establecimientoNombre: string | null
  estado: Estado
  /** Con marcaciones registradas, su código y su tipo ya no se pueden cambiar. */
  tieneMarcaciones: boolean
  creadoEn: string | null
  actualizadoEn: string | null
}

/** Datos ya validados que se envían al crear o editar un dispositivo. */
export interface DatosDispositivo {
  codigo: string
  nombre: string
  tipo: TipoDispositivo
  establecimientoId: number
}

/** Estado del formulario: todos los campos son texto porque así los entrega un <input>. */
export interface FormularioDispositivo {
  codigo: string
  nombre: string
  tipo: TipoDispositivo | ''
  establecimientoId: string
}

export type CampoFormularioDispositivo = keyof FormularioDispositivo

export type ErroresFormularioDispositivo = Partial<Record<CampoFormularioDispositivo, string>>

/* ------------------------------------------------------------------ */
/* Contrato de la API de Dispositivos (issue #65).                      */
/* Si backend cambia un nombre, solo se corrige en services/api/mapeadores.ts */
/* ------------------------------------------------------------------ */

export interface DispositivoDto {
  id: number
  codigo: string
  nombre: string
  tipo_dispositivo: TipoDispositivo
  tipo_dispositivo_nombre?: string
  requiere_ubicacion?: 'S' | 'N'
  establecimiento_id: number
  establecimiento_nombre?: string | null
  estado: Estado
  tiene_marcaciones?: boolean
  creado_en?: string | null
  actualizado_en?: string | null
}

/** Cuerpo de POST /dispositivos/ y PUT /dispositivos/{id}/. La empresa sale de la sesión, no se envía. */
export interface DispositivoEscrituraDto {
  codigo: string
  nombre: string
  tipo_dispositivo: TipoDispositivo
  establecimiento_id: number
}

export interface SedeDto {
  id: number
  codigo_anexo: string
  nombre: string
}
