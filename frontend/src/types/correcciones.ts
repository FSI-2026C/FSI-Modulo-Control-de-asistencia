export type EstadoFlujo = 'PEN' | 'APR' | 'REC' | 'ANU'
export type AccionFlujo = 'aprobar' | 'rechazar' | 'anular'

export interface TipoPermiso {
  codigo: string
  descripcion: string
  conGoce: boolean
  requiereSustento: boolean
  estadoResultante: string
}

export interface SolicitudPermiso {
  id: number
  trabajadorId: number
  trabajadorNombre: string | null
  tipoPermiso: string
  tipoPermisoDescripcion: string
  requiereSustento: boolean
  estadoResultante: string
  fechaInicio: string
  fechaFin: string
  motivo: string
  sustentoRef: string | null
  estado: EstadoFlujo
  observacionResolucion: string | null
}

export interface HoraExtra {
  id: number
  trabajadorId: number
  trabajadorNombre: string | null
  fecha: string
  minutos: number
  motivo: string
  estado: EstadoFlujo
  resueltoPor: string | null
  resueltoEn: string | null
}

export interface DatosSolicitudPermiso {
  trabajadorId: number
  tipoPermiso: string
  fechaInicio: string
  fechaFin: string
  motivo: string
  sustentoRef?: string
}

export interface DatosHoraExtra {
  trabajadorId: number
  fecha: string
  minutos: number
  motivo: string
}

export interface DatosMarcacionManual {
  trabajadorId: number
  tipoMarcacion: 'ENT' | 'SAL' | 'IRF' | 'FRF'
  fechaHora: string
  motivo: string
}
