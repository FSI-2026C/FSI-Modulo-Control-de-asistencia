import { entorno } from '@/config/entorno'
import type { HorariosTrabajadorServicio } from '../contratos'
import { solicitar } from '../http/clienteHttp'
import { ErrorContratoPendiente } from '../http/errores'
import type { AsignacionTurno, Feriado, FiltroEstadoHorario } from '@/types/horariosTrabajador'
import { extraerLista } from './mapeadores'

interface AsignacionDto {
  id: number
  trabajador: number
  trabajador_nombre: string | null
  turno: number
  turno_nombre: string
  hora_entrada: string | null
  hora_salida: string | null
  fecha_inicio: string
  fecha_fin: string | null
  estado: 'A' | 'I'
}

interface FeriadoDto {
  id: number
  fecha: string
  descripcion: string
  establecimiento_id: number | null
  establecimiento_nombre: string | null
  estado: 'A' | 'I'
}

const RUTA_ASIGNACIONES = '/asignaciones-turno/'
const RUTA_FERIADOS = '/feriados/'

function empresaId(): number {
  if (entorno.empresaPruebaId && entorno.empresaPruebaId > 0) return entorno.empresaPruebaId
  throw new ErrorContratoPendiente('Configura VITE_PRUEBA_EMPRESA_ID en frontend/.env.local para usar estas pantallas en modo API.')
}

function aAsignacion(dto: AsignacionDto): AsignacionTurno {
  return {
    id: dto.id,
    trabajadorId: dto.trabajador,
    trabajadorNombre: dto.trabajador_nombre,
    turnoId: dto.turno,
    turnoNombre: dto.turno_nombre,
    horaEntrada: dto.hora_entrada,
    horaSalida: dto.hora_salida,
    fechaInicio: dto.fecha_inicio,
    fechaFin: dto.fecha_fin,
    estado: dto.estado,
  }
}

function aFeriado(dto: FeriadoDto): Feriado {
  return {
    id: dto.id,
    fecha: dto.fecha,
    descripcion: dto.descripcion,
    establecimientoId: dto.establecimiento_id,
    establecimientoNombre: dto.establecimiento_nombre,
    estado: dto.estado,
  }
}

export const horariosTrabajadorApi: HorariosTrabajadorServicio = {
  async listarAsignaciones(filtro: FiltroEstadoHorario, senal) {
    const datos = await solicitar<unknown>(RUTA_ASIGNACIONES, {
      parametros: { estado: filtro, empresa_id: empresaId() },
      senal,
    })
    return extraerLista<AsignacionDto>(datos).map(aAsignacion)
  },

  async crearAsignacion(datos) {
    return aAsignacion(
      await solicitar<AsignacionDto>(RUTA_ASIGNACIONES, {
        metodo: 'POST',
        cuerpo: {
          empresa_id: empresaId(),
          trabajador: datos.trabajadorId,
          turno: datos.turnoId,
          fecha_inicio: datos.fechaInicio,
          fecha_fin: datos.fechaFin || null,
        },
      }),
    )
  },

  async cerrarAsignacion(id, fechaFin) {
    return aAsignacion(
      await solicitar<AsignacionDto>(`${RUTA_ASIGNACIONES}${id}/`, {
        metodo: 'PATCH',
        cuerpo: { fecha_fin: fechaFin },
      }),
    )
  },

  async listarFeriados(filtro: FiltroEstadoHorario, senal) {
    const datos = await solicitar<unknown>(RUTA_FERIADOS, {
      parametros: { estado: filtro, empresa_id: empresaId() },
      senal,
    })
    return extraerLista<FeriadoDto>(datos).map(aFeriado)
  },

  async crearFeriado(datos) {
    return aFeriado(
      await solicitar<FeriadoDto>(RUTA_FERIADOS, {
        metodo: 'POST',
        cuerpo: {
          empresa_id: empresaId(),
          fecha: datos.fecha,
          descripcion: datos.descripcion,
          establecimiento_id: datos.establecimientoId,
        },
      }),
    )
  },

  async actualizarFeriado(id, datos) {
    return aFeriado(
      await solicitar<FeriadoDto>(`${RUTA_FERIADOS}${id}/`, {
        metodo: 'PUT',
        cuerpo: {
          empresa_id: empresaId(),
          fecha: datos.fecha,
          descripcion: datos.descripcion,
          establecimiento_id: datos.establecimientoId,
        },
      }),
    )
  },

  async darDeBajaFeriado(id) {
    await solicitar<null>(`${RUTA_FERIADOS}${id}/`, { metodo: 'DELETE' })
  },
}
