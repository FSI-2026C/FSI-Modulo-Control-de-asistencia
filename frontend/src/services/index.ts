import { entorno, type ModoApi } from '@/config/entorno'
import type { Servicios } from './contratos'
import { dispositivosApi } from './api/dispositivosApi'
import { correccionesApi } from './api/correccionesApi'
import { marcacionesApi } from './api/marcacionesApi'
import { sesionApi } from './api/sesionApi'
import { trabajadoresApi } from './api/trabajadoresApi'
import { turnosApi } from './api/turnosApi'
import { dispositivosDemo } from './demo/dispositivosDemo'
import { correccionesDemo } from './demo/correccionesDemo'
import { marcacionesDemo } from './demo/marcacionesDemo'
import { sesionDemo } from './demo/sesionDemo'
import { trabajadoresDemo } from './demo/trabajadoresDemo'
import { turnosDemo } from './demo/turnosDemo'

/**
 * Punto único donde se decide si la aplicación usa la API real o los datos de demostración.
 * Para pasar a la API real basta con definir VITE_API_MODE=api (ver .env.example); ninguna pantalla cambia.
 */
export function crearServicios(modo: ModoApi): Servicios {
  if (modo === 'api') {
    return {
      turnos: turnosApi,
      marcaciones: marcacionesApi,
      dispositivos: dispositivosApi,
      trabajadores: trabajadoresApi,
      sesion: sesionApi,
      correcciones: correccionesApi,
    }
  }
  return {
    turnos: turnosDemo,
    marcaciones: marcacionesDemo,
    dispositivos: dispositivosDemo,
    trabajadores: trabajadoresDemo,
    sesion: sesionDemo,
    correcciones: correccionesDemo,
  }
}

export const servicios: Servicios = crearServicios(entorno.modo)
