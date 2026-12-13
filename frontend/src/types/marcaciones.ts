/** Tipos de marcación del catálogo `tipo_marcacion` (HU-02, CA-05). */
export type TipoMarcacion = 'ENT' | 'SAL' | 'IRF' | 'FRF'

/** Método con el que se marca: web (este equipo), móvil (con ubicación) o QR (simulado). */
export type MetodoMarcacion = 'WEB' | 'MOV' | 'QRC'

/** Coordenadas del método móvil. Se envían con 6 decimales, que es lo que admite la API. */
export interface Ubicacion {
  latitud: number
  longitud: number
}

export interface Marcacion {
  id: number
  tipo: TipoMarcacion
  /** Instante en UTC tal como lo devuelve el servidor. Se convierte a hora de Lima solo para mostrarlo. */
  fechaHoraUtc: string
  trabajadorId: number
  trabajadorNombre: string | null
  /** Código del dispositivo con el que se registró (por ejemplo, el web). */
  dispositivo: string | null
  /** Método del dispositivo (WEB, MOV, QRC, MAN) si la API lo informa. */
  metodo?: string
  esManual: boolean
  observacion: string | null
}

/** Lo único que decide la persona al marcar. La hora NUNCA se envía: la fija el servidor (HU-02, CA-02). */
export interface NuevaMarcacion {
  tipo: TipoMarcacion
  observacion?: string
  /** Código del dispositivo elegido (móvil o QR). Sin él se usa el dispositivo web configurado. */
  dispositivo?: string
  /** Obligatoria con el método móvil: la API la guarda junto a la marcación. */
  ubicacion?: Ubicacion
}

export interface ConsultaMarcaciones {
  /** Solo lo usa RR. HH.; si se omite, la API decide qué devuelve según el rol. */
  trabajadorId?: number
  /** Fecha en formato AAAA-MM-DD, interpretada por el servidor en hora de Lima. */
  desde: string
  hasta: string
  pagina: number
}

/* ------------------------------------------------------------------ */
/* Contrato con la API (SUPUESTO: nombres propuestos, aún no definitivos) */
/* ------------------------------------------------------------------ */

export interface MarcacionDto {
  id: number
  /** Id del trabajador. */
  trabajador: number
  /** Nombre para mostrar; no está definido en las historias (ver docs/CONTRATOS_PENDIENTES.md). */
  trabajador_nombre?: string | null
  tipo_marcacion: TipoMarcacion
  /** Instante generado por el servidor (UTC). */
  fecha_hora: string
  dispositivo?: string | null
  /** Método del dispositivo: WEB, MOV, QRC o MAN. */
  tipo_dispositivo?: string | null
  es_manual: 'S' | 'N'
  observacion?: string | null
}

/** Cuerpo de POST /marcaciones/. No incluye fecha_hora a propósito. */
export interface MarcacionCrearDto {
  trabajador: number
  tipo_marcacion: TipoMarcacion
  dispositivo: string
  observacion?: string
  /** Solo método móvil: texto con 6 decimales. */
  latitud?: string
  longitud?: string
}

/** Forma paginada habitual de Django REST Framework. */
export interface PaginaDto<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}
