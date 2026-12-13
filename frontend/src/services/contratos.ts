import type { Pagina, PerfilSesion, Trabajador } from '@/types/comun'
import type { DatosDispositivo, Dispositivo, Sede } from '@/types/dispositivos'
import type { ConsultaMarcaciones, Marcacion, NuevaMarcacion } from '@/types/marcaciones'
import type { DatosTurno, FiltroEstadoTurno, Turno } from '@/types/turnos'
import type {
  AccionFlujo,
  DatosHoraExtra,
  DatosMarcacionManual,
  DatosSolicitudPermiso,
  HoraExtra,
  SolicitudPermiso,
  TipoPermiso,
} from '@/types/correcciones'

/**
 * Contratos que usan las pantallas. Hay dos implementaciones intercambiables:
 *  - services/api/*   → habla con el backend real.
 *  - services/demo/*  → datos simulados para poder evaluar las pantallas sin backend.
 * Las pantallas solo conocen estas interfaces; no saben cuál implementación están usando.
 */

export interface TurnosServicio {
  listar(filtro: FiltroEstadoTurno, senal?: AbortSignal): Promise<Turno[]>
  /** El detalle incluye los días del turno (HU-01, CA-08). */
  obtener(id: number, senal?: AbortSignal): Promise<Turno>
  crear(datos: DatosTurno): Promise<Turno>
  actualizar(id: number, datos: DatosTurno): Promise<Turno>
  /** Baja lógica: el turno pasa a estado "I", no se elimina. */
  darDeBaja(id: number): Promise<void>
}

export interface MarcacionesServicio {
  /**
   * Registra una marcación. La hora NO se envía: la fija el servidor y viene en la respuesta.
   * El trabajador se recibe por parámetro porque aún no hay autenticación definida.
   */
  registrar(trabajadorId: number, datos: NuevaMarcacion): Promise<Marcacion>
  consultar(consulta: ConsultaMarcaciones, senal?: AbortSignal): Promise<Pagina<Marcacion>>
}

export interface DispositivosServicio {
  /** Puntos de marcación de la empresa. Los puede listar cualquier persona; solo RR. HH. los modifica. */
  listar(filtro: FiltroEstadoTurno, senal?: AbortSignal): Promise<Dispositivo[]>
  crear(datos: DatosDispositivo): Promise<Dispositivo>
  actualizar(id: number, datos: DatosDispositivo): Promise<Dispositivo>
  /** Baja lógica: el dispositivo pasa a estado "I", no se elimina. */
  darDeBaja(id: number): Promise<void>
  /** Sedes para el formulario. */
  listarSedes(senal?: AbortSignal): Promise<Sede[]>
}

export interface TrabajadoresServicio {
  /** Catálogo para el filtro de RR. HH. */
  listar(senal?: AbortSignal): Promise<Trabajador[]>
}

export interface SesionServicio {
  obtenerPerfil(senal?: AbortSignal): Promise<PerfilSesion>
}

export interface CorreccionesServicio {
  listarTiposPermiso(senal?: AbortSignal): Promise<TipoPermiso[]>
  listarSolicitudes(senal?: AbortSignal): Promise<SolicitudPermiso[]>
  crearSolicitud(datos: DatosSolicitudPermiso): Promise<SolicitudPermiso>
  resolverSolicitud(id: number, accion: AccionFlujo, observacion?: string): Promise<SolicitudPermiso>
  listarHorasExtra(senal?: AbortSignal): Promise<HoraExtra[]>
  crearHoraExtra(datos: DatosHoraExtra): Promise<HoraExtra>
  resolverHoraExtra(id: number, accion: AccionFlujo): Promise<HoraExtra>
  registrarMarcacionManual(datos: DatosMarcacionManual): Promise<unknown>
}

export interface Servicios {
  turnos: TurnosServicio
  marcaciones: MarcacionesServicio
  dispositivos: DispositivosServicio
  trabajadores: TrabajadoresServicio
  sesion: SesionServicio
  correcciones: CorreccionesServicio
}
