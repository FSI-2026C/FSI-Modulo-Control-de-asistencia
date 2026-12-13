export interface PeriodoAsistencia {
  id: number
  empresaId: number
  periodo: string
  fechaInicio: string
  fechaFin: string
  estado: 'ABI' | 'CER'
  cerradoEn: string | null
  cerradoPor: string | null
  reaperturas: number
  motivoReapertura: string | null
}

export interface ResumenPeriodo {
  periodo: string
  trabajadorId: number
  trabajadorNombre: string | null
  numeroDocumento: string | null
  centroCostoId: number | null
  centroCostoCodigo: string | null
  centroCostoDescripcion: string | null
  diasLaborables: number
  diasTrabajados: number
  numTardanzas: number
  minutosTardanza: number
  diasFalta: number
  diasFaltaJustificada: number
  diasPermiso: number
  diasVacaciones: number
  diasDescansoMedico: number
  horasTrabajadas: number
  horasExtra: number
}

export interface ResumenCentroCosto {
  periodo: string
  centroCostoId: number | null
  codigo: string | null
  descripcion: string | null
  trabajadores: number
  diasTrabajados: number
  horasTrabajadas: number
  horasExtra: number
  horasTotales: number
}

export interface ArchivoExcel {
  blob: Blob
  nombre: string
}
