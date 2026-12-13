export interface AsistenciaDiaria {
  id: number
  trabajadorId: number
  trabajadorNombre: string | null
  fecha: string
  periodo: string
  turnoNombre: string | null
  primeraEntrada: string | null
  ultimaSalida: string | null
  minutosTrabajados: number
  horasTrabajadas: number
  minutosTardanza: number
  minutosExtra: number
  estado: string
  estadoDescripcion: string
}

export interface FiltrosAsistenciaDiaria {
  trabajadorId?: number
  desde: string
  hasta: string
  estado?: string
}

export interface SolicitudRecalculoAsistencia {
  trabajadorId?: number
  desde: string
  hasta: string
}
