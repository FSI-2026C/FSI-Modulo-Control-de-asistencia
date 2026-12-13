import type { Estado } from './comun'

export interface AsignacionTurno {
  id: number
  trabajadorId: number
  trabajadorNombre: string | null
  turnoId: number
  turnoNombre: string
  horaEntrada: string | null
  horaSalida: string | null
  fechaInicio: string
  fechaFin: string | null
  estado: Estado
}

export interface DatosAsignacionTurno {
  trabajadorId: number
  turnoId: number
  fechaInicio: string
  fechaFin?: string | null
}

export interface Feriado {
  id: number
  fecha: string
  descripcion: string
  establecimientoId: number | null
  establecimientoNombre: string | null
  estado: Estado
}

export interface DatosFeriado {
  fecha: string
  descripcion: string
  establecimientoId: number | null
}

export type FiltroEstadoHorario = Estado | 'todos'
