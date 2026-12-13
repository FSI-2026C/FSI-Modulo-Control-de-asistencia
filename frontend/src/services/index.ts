import { entorno, type ModoApi } from '@/config/entorno'
import type { Servicios } from './contratos'
import { dispositivosApi } from './api/dispositivosApi'
import { correccionesApi } from './api/correccionesApi'
import { marcacionesApi } from './api/marcacionesApi'
import { sesionApi } from './api/sesionApi'
import { trabajadoresApi } from './api/trabajadoresApi'
import { turnosApi } from './api/turnosApi'
import { horariosTrabajadorApi } from './api/horariosTrabajadorApi'
import { asistenciaDiariaApi } from './api/asistenciaDiariaApi'
import { cierrePeriodoApi } from './api/cierrePeriodoApi'
import { dispositivosDemo } from './demo/dispositivosDemo'
import { correccionesDemo } from './demo/correccionesDemo'
import { marcacionesDemo } from './demo/marcacionesDemo'
import { sesionDemo } from './demo/sesionDemo'
import { trabajadoresDemo } from './demo/trabajadoresDemo'
import { turnosDemo } from './demo/turnosDemo'
import { horariosTrabajadorDemo } from './demo/horariosTrabajadorDemo'
import { asistenciaDiariaDemo } from './demo/asistenciaDiariaDemo'
import { cierrePeriodoDemo } from './demo/cierrePeriodoDemo'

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
      horariosTrabajador: horariosTrabajadorApi,
      asistenciaDiaria: asistenciaDiariaApi,
      cierrePeriodo: cierrePeriodoApi,
    }
  }
  return {
    turnos: turnosDemo,
    marcaciones: marcacionesDemo,
    dispositivos: dispositivosDemo,
    trabajadores: trabajadoresDemo,
    sesion: sesionDemo,
    correcciones: correccionesDemo,
    horariosTrabajador: horariosTrabajadorDemo,
    asistenciaDiaria: asistenciaDiariaDemo,
    cierrePeriodo: cierrePeriodoDemo,
  }
}

export const servicios: Servicios = crearServicios(entorno.modo)
