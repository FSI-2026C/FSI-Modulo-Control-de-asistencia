import { entorno } from '@/config/entorno'
import type { AsistenciaDiariaServicio } from '../contratos'
import { solicitar } from '../http/clienteHttp'
import { ErrorContratoPendiente } from '../http/errores'
import type { AsistenciaDiaria } from '@/types/asistenciaDiaria'
import { extraerLista } from './mapeadores'

interface AsistenciaDiariaDto {
  id: number
  trabajador: number
  trabajador_nombre: string | null
  fecha: string
  periodo: string
  turno_nombre: string | null
  primera_entrada: string | null
  ultima_salida: string | null
  minutos_trabajados: number
  horas_trabajadas: number
  minutos_tardanza: number
  minutos_extra: number
  estado: string
  estado_descripcion: string
}

const RUTA = '/asistencia-diaria/'

function empresaId(): number {
  if (entorno.empresaPruebaId && entorno.empresaPruebaId > 0) return entorno.empresaPruebaId
  throw new ErrorContratoPendiente('Configura VITE_PRUEBA_EMPRESA_ID en frontend/.env.local para calcular asistencia.')
}

function aAsistencia(dto: AsistenciaDiariaDto): AsistenciaDiaria {
  return {
    id: dto.id,
    trabajadorId: dto.trabajador,
    trabajadorNombre: dto.trabajador_nombre,
    fecha: dto.fecha,
    periodo: dto.periodo,
    turnoNombre: dto.turno_nombre,
    primeraEntrada: dto.primera_entrada,
    ultimaSalida: dto.ultima_salida,
    minutosTrabajados: dto.minutos_trabajados,
    horasTrabajadas: dto.horas_trabajadas,
    minutosTardanza: dto.minutos_tardanza,
    minutosExtra: dto.minutos_extra,
    estado: dto.estado,
    estadoDescripcion: dto.estado_descripcion,
  }
}

export const asistenciaDiariaApi: AsistenciaDiariaServicio = {
  async listar(filtros, senal) {
    const datos = await solicitar<unknown>(RUTA, {
      parametros: {
        trabajador_id: filtros.trabajadorId,
        desde: filtros.desde,
        hasta: filtros.hasta,
        estado: filtros.estado,
      },
      senal,
    })
    return extraerLista<AsistenciaDiariaDto>(datos).map(aAsistencia)
  },

  async recalcular(datos) {
    const respuesta = await solicitar<{ count?: number; results?: AsistenciaDiariaDto[] }>(`${RUTA}recalcular/`, {
      metodo: 'POST',
      cuerpo: {
        empresa_id: empresaId(),
        trabajador_id: datos.trabajadorId,
        desde: datos.desde,
        hasta: datos.hasta,
      },
    })
    return respuesta.count ?? respuesta.results?.length ?? 0
  },
}
