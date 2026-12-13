import { entorno } from '@/config/entorno'
import type { CierrePeriodoServicio } from '../contratos'
import { construirUrl, encabezadosDeAutenticacion, solicitar } from '../http/clienteHttp'
import { ErrorApi, ErrorContratoPendiente, ErrorRed } from '../http/errores'
import type { PeriodoAsistencia, ResumenCentroCosto, ResumenPeriodo } from '@/types/cierrePeriodo'
import { extraerLista } from './mapeadores'

interface PeriodoDto {
  id: number
  empresa_id: number
  periodo: string
  fecha_inicio: string
  fecha_fin: string
  estado: 'ABI' | 'CER'
  cerrado_en: string | null
  cerrado_por: string | null
  reaperturas: number
  motivo_reapertura: string | null
}

interface ResumenDto {
  periodo: string
  trabajador_id: number
  trabajador_nombre: string | null
  numero_documento: string | null
  centro_costo_id: number | null
  centro_costo_codigo: string | null
  centro_costo_descripcion: string | null
  dias_laborables: number
  dias_trabajados: number
  num_tardanzas: number
  min_tardanza: number
  dias_falta: number
  dias_falta_just: number
  dias_permiso: number
  dias_vacaciones: number
  dias_desc_medico: number
  horas_trabajadas: number
  horas_extra: number
}

interface CentroCostoDto {
  periodo: string
  centro_costo_id: number | null
  centro_costo_codigo: string | null
  centro_costo_descripcion: string | null
  trabajadores: number
  dias_trabajados: number
  horas_trabajadas: number
  horas_extra: number
  horas_totales: number
}

function empresaId(): number {
  if (entorno.empresaPruebaId && entorno.empresaPruebaId > 0) return entorno.empresaPruebaId
  throw new ErrorContratoPendiente('Configura VITE_PRUEBA_EMPRESA_ID en frontend/.env.local para administrar periodos.')
}

function aPeriodo(dto: PeriodoDto): PeriodoAsistencia {
  return {
    id: dto.id,
    empresaId: dto.empresa_id,
    periodo: dto.periodo,
    fechaInicio: dto.fecha_inicio,
    fechaFin: dto.fecha_fin,
    estado: dto.estado,
    cerradoEn: dto.cerrado_en,
    cerradoPor: dto.cerrado_por,
    reaperturas: dto.reaperturas,
    motivoReapertura: dto.motivo_reapertura,
  }
}

function aResumen(dto: ResumenDto): ResumenPeriodo {
  return {
    periodo: dto.periodo,
    trabajadorId: dto.trabajador_id,
    trabajadorNombre: dto.trabajador_nombre,
    numeroDocumento: dto.numero_documento,
    centroCostoId: dto.centro_costo_id,
    centroCostoCodigo: dto.centro_costo_codigo,
    centroCostoDescripcion: dto.centro_costo_descripcion,
    diasLaborables: dto.dias_laborables,
    diasTrabajados: dto.dias_trabajados,
    numTardanzas: dto.num_tardanzas,
    minutosTardanza: dto.min_tardanza,
    diasFalta: dto.dias_falta,
    diasFaltaJustificada: dto.dias_falta_just,
    diasPermiso: dto.dias_permiso,
    diasVacaciones: dto.dias_vacaciones,
    diasDescansoMedico: dto.dias_desc_medico,
    horasTrabajadas: dto.horas_trabajadas,
    horasExtra: dto.horas_extra,
  }
}

function aCentroCosto(dto: CentroCostoDto): ResumenCentroCosto {
  return {
    periodo: dto.periodo,
    centroCostoId: dto.centro_costo_id,
    codigo: dto.centro_costo_codigo,
    descripcion: dto.centro_costo_descripcion,
    trabajadores: dto.trabajadores,
    diasTrabajados: dto.dias_trabajados,
    horasTrabajadas: dto.horas_trabajadas,
    horasExtra: dto.horas_extra,
    horasTotales: dto.horas_totales,
  }
}

async function descargar(path: string, parametros: Record<string, string | number | undefined>): Promise<{ blob: Blob; nombre: string }> {
  let respuesta: Response
  try {
    respuesta = await fetch(construirUrl(path, parametros), { headers: { Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', ...encabezadosDeAutenticacion() } })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ErrorRed()
  }
  if (!respuesta.ok) {
    const texto = await respuesta.text()
    let cuerpo: unknown = texto
    try {
      cuerpo = JSON.parse(texto)
    } catch {
      // El backend puede devolver un mensaje plano.
    }
    throw new ErrorApi(respuesta.status, cuerpo)
  }
  const disposition = respuesta.headers.get('Content-Disposition') ?? ''
  const nombreCodificado = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
  const nombreSimple = disposition.match(/filename="?([^";]+)"?/i)?.[1]
  const nombre = nombreCodificado ? decodeURIComponent(nombreCodificado) : nombreSimple ?? 'asistencia.xlsx'
  return { blob: await respuesta.blob(), nombre }
}

export const cierrePeriodoApi: CierrePeriodoServicio = {
  async listarPeriodos(senal) {
    const datos = await solicitar<unknown>('/periodos/', { parametros: { empresa_id: empresaId() }, senal })
    return extraerLista<PeriodoDto>(datos).map(aPeriodo)
  },

  async abrirPeriodo(periodo) {
    return aPeriodo(await solicitar<PeriodoDto>('/periodos/', { metodo: 'POST', cuerpo: { empresa_id: empresaId(), periodo } }))
  },

  async cerrarPeriodo(id, consolidar) {
    return aPeriodo(await solicitar<PeriodoDto>(`/periodos/${id}/cerrar/`, { metodo: 'POST', cuerpo: { consolidar } }))
  },

  async reabrirPeriodo(id, motivo) {
    return aPeriodo(await solicitar<PeriodoDto>(`/periodos/${id}/reabrir/`, { metodo: 'POST', cuerpo: { motivo } }))
  },

  async consultarResumen(periodo, senal) {
    const datos = await solicitar<unknown>('/resumen-periodo/', { parametros: { periodo }, senal })
    return extraerLista<ResumenDto>(datos).map(aResumen)
  },

  async horasPorCentroCosto(periodo, senal) {
    const datos = await solicitar<unknown>('/horas-centro-costo/', { parametros: { periodo }, senal })
    return extraerLista<CentroCostoDto>(datos).map(aCentroCosto)
  },

  async exportarExcel(filtros) {
    if (filtros.periodoId !== undefined) {
      return descargar(`/periodos/${filtros.periodoId}/exportar-excel/`, {})
    }
    return descargar('/resumen-periodo/exportar-excel/', filtros)
  },
}
