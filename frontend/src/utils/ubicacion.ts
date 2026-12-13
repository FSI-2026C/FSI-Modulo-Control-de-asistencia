import type { Ubicacion } from '@/types/marcaciones'

/** No se pudo obtener la ubicación del equipo (permiso denegado, sin señal, tiempo agotado…). */
export class ErrorUbicacion extends Error {
  constructor(mensaje: string) {
    super(mensaje)
    this.name = 'ErrorUbicacion'
  }
}

/** La API guarda las coordenadas con 6 decimales como máximo. */
export function redondearCoordenada(valor: number): number {
  return Math.round(valor * 1e6) / 1e6
}

const MENSAJE_POR_DEFECTO =
  'No se pudo determinar tu ubicación. Comprueba que el GPS o la conexión estén activos e inténtalo de nuevo.'

const MENSAJES: Record<number, string> = {
  1: 'No diste permiso para usar tu ubicación. Actívalo en el navegador (icono del candado junto a la dirección) y vuelve a intentarlo.',
  2: MENSAJE_POR_DEFECTO,
  3: 'La ubicación tardó demasiado en responder. Inténtalo de nuevo.',
}

/** Pide la ubicación al navegador y la devuelve lista para enviar a la API. */
export function obtenerUbicacion(
  geolocalizacion: Pick<Geolocation, 'getCurrentPosition'> | undefined = typeof navigator === 'undefined'
    ? undefined
    : navigator.geolocation,
): Promise<Ubicacion> {
  return new Promise<Ubicacion>((resolver, rechazar) => {
    if (!geolocalizacion) {
      rechazar(new ErrorUbicacion('Este navegador no permite obtener la ubicación, así que no se puede marcar por móvil.'))
      return
    }
    geolocalizacion.getCurrentPosition(
      ({ coords }) =>
        resolver({ latitud: redondearCoordenada(coords.latitude), longitud: redondearCoordenada(coords.longitude) }),
      (error) => rechazar(new ErrorUbicacion(MENSAJES[error.code] ?? MENSAJE_POR_DEFECTO)),
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 0 },
    )
  })
}
