import { describe, expect, it } from 'vitest'
import { ErrorUbicacion, obtenerUbicacion, redondearCoordenada } from './ubicacion'

type Exito = (posicion: { coords: { latitude: number; longitude: number } }) => void
type Fallo = (error: { code: number }) => void

/** Geolocalización falsa: solo implementa lo que usa `obtenerUbicacion`. */
const falsa = (getCurrentPosition: (ok: Exito, fallo: Fallo) => void) =>
  ({ getCurrentPosition }) as unknown as Pick<Geolocation, 'getCurrentPosition'>

describe('redondearCoordenada', () => {
  it('deja 6 decimales, que es lo que admite la API', () => {
    expect(redondearCoordenada(-16.40904712345)).toBe(-16.409047)
    expect(redondearCoordenada(-71.5)).toBe(-71.5)
  })
})

describe('obtenerUbicacion', () => {
  it('devuelve latitud y longitud redondeadas', async () => {
    const geo = falsa((ok) => ok({ coords: { latitude: -16.409047123, longitude: -71.537451987 } }))
    await expect(obtenerUbicacion(geo)).resolves.toEqual({ latitud: -16.409047, longitud: -71.537452 })
  })

  it.each([
    [1, /permiso/i],
    [2, /determinar/i],
    [3, /tardó demasiado/i],
  ])('el código de error %i produce un mensaje claro', async (code, mensaje) => {
    const geo = falsa((_ok, fallo) => fallo({ code }))
    const error = await obtenerUbicacion(geo).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ErrorUbicacion)
    expect((error as Error).message).toMatch(mensaje)
  })

  it('un navegador sin geolocalización responde con un error entendible', async () => {
    await expect(obtenerUbicacion(undefined)).rejects.toThrow(/no permite obtener la ubicación/)
  })
})
