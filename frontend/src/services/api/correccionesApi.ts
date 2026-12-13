import type { CorreccionesServicio } from '../contratos'
import { solicitar } from '../http/clienteHttp'
import type {
  AccionFlujo,
  DatosHoraExtra,
  DatosMarcacionManual,
  DatosSolicitudPermiso,
  EstadoFlujo,
  HoraExtra,
  SolicitudPermiso,
  TipoPermiso,
} from '@/types/correcciones'

interface TipoPermisoDto {
  codigo: string
  descripcion: string
  con_goce: string | boolean
  requiere_sustento: string | boolean
  estado_resultante: string
}

interface SolicitudPermisoDto {
  id: number
  trabajador: number
  trabajador_nombre?: string | null
  tipo_permiso: string
  tipo_permiso_descripcion: string
  requiere_sustento: string | boolean
  estado_resultante: string
  fecha_inicio: string
  fecha_fin: string
  motivo: string
  sustento_ref?: string | null
  estado: EstadoFlujo
  observacion_resolucion?: string | null
}

interface HoraExtraDto {
  id: number
  trabajador: number
  trabajador_nombre?: string | null
  fecha: string
  minutos: number
  motivo: string
  estado: EstadoFlujo
  resuelto_por?: string | null
  resuelto_en?: string | null
}

function esSi(valor: string | boolean): boolean {
  return valor === true || valor === 'S'
}

function aTipoPermiso(dto: TipoPermisoDto): TipoPermiso {
  return {
    codigo: dto.codigo,
    descripcion: dto.descripcion,
    conGoce: esSi(dto.con_goce),
    requiereSustento: esSi(dto.requiere_sustento),
    estadoResultante: dto.estado_resultante,
  }
}

function aSolicitud(dto: SolicitudPermisoDto): SolicitudPermiso {
  return {
    id: dto.id,
    trabajadorId: dto.trabajador,
    trabajadorNombre: dto.trabajador_nombre ?? null,
    tipoPermiso: dto.tipo_permiso,
    tipoPermisoDescripcion: dto.tipo_permiso_descripcion,
    requiereSustento: esSi(dto.requiere_sustento),
    estadoResultante: dto.estado_resultante,
    fechaInicio: dto.fecha_inicio,
    fechaFin: dto.fecha_fin,
    motivo: dto.motivo,
    sustentoRef: dto.sustento_ref ?? null,
    estado: dto.estado,
    observacionResolucion: dto.observacion_resolucion ?? null,
  }
}

function aHoraExtra(dto: HoraExtraDto): HoraExtra {
  return {
    id: dto.id,
    trabajadorId: dto.trabajador,
    trabajadorNombre: dto.trabajador_nombre ?? null,
    fecha: dto.fecha,
    minutos: dto.minutos,
    motivo: dto.motivo,
    estado: dto.estado,
    resueltoPor: dto.resuelto_por ?? null,
    resueltoEn: dto.resuelto_en ?? null,
  }
}

export const correccionesApi: CorreccionesServicio = {
  async listarTiposPermiso(senal) {
    const datos = await solicitar<TipoPermisoDto[]>('/tipos-permiso/', { senal })
    return datos.map(aTipoPermiso)
  },

  async listarSolicitudes(senal) {
    const datos = await solicitar<SolicitudPermisoDto[]>('/solicitudes-permiso/', { senal })
    return datos.map(aSolicitud)
  },

  async crearSolicitud(datos: DatosSolicitudPermiso) {
    const cuerpo: Record<string, unknown> = {
      trabajador: datos.trabajadorId,
      tipo_permiso: datos.tipoPermiso,
      fecha_inicio: datos.fechaInicio,
      fecha_fin: datos.fechaFin,
      motivo: datos.motivo,
    }
    if (datos.sustentoRef) cuerpo.sustento_ref = datos.sustentoRef
    return aSolicitud(await solicitar<SolicitudPermisoDto>('/solicitudes-permiso/', { metodo: 'POST', cuerpo }))
  },

  async resolverSolicitud(id: number, accion: AccionFlujo, observacion?: string) {
    return aSolicitud(
      await solicitar<SolicitudPermisoDto>(`/solicitudes-permiso/${id}/${accion}/`, {
        metodo: 'POST',
        cuerpo: observacion ? { observacion } : {},
      }),
    )
  },

  async listarHorasExtra(senal) {
    const datos = await solicitar<HoraExtraDto[]>('/horas-extra/', { senal })
    return datos.map(aHoraExtra)
  },

  async crearHoraExtra(datos: DatosHoraExtra) {
    const cuerpo = {
      trabajador: datos.trabajadorId,
      fecha: datos.fecha,
      minutos: datos.minutos,
      motivo: datos.motivo,
    }
    return aHoraExtra(await solicitar<HoraExtraDto>('/horas-extra/', { metodo: 'POST', cuerpo }))
  },

  async resolverHoraExtra(id: number, accion: AccionFlujo) {
    return aHoraExtra(
      await solicitar<HoraExtraDto>(`/horas-extra/${id}/${accion}/`, {
        metodo: 'POST',
        cuerpo: {},
      }),
    )
  },

  async registrarMarcacionManual(datos: DatosMarcacionManual) {
    const cuerpo = {
      trabajador: datos.trabajadorId,
      tipo_marcacion: datos.tipoMarcacion,
      fecha_hora: datos.fechaHora,
      motivo: datos.motivo,
    }
    return solicitar('/marcaciones/manual/', { metodo: 'POST', cuerpo })
  },
}
