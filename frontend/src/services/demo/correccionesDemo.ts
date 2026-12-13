import type { CorreccionesServicio } from '../contratos'
import { ErrorContratoPendiente } from '../http/errores'

function requiereApi(): never {
  throw new ErrorContratoPendiente('Las correcciones, permisos y horas extra están disponibles al usar VITE_API_MODE=api.')
}

export const correccionesDemo: CorreccionesServicio = {
  async listarTiposPermiso() {
    return requiereApi()
  },
  async listarSolicitudes() {
    return requiereApi()
  },
  async crearSolicitud() {
    return requiereApi()
  },
  async resolverSolicitud() {
    return requiereApi()
  },
  async listarHorasExtra() {
    return requiereApi()
  },
  async crearHoraExtra() {
    return requiereApi()
  },
  async resolverHoraExtra() {
    return requiereApi()
  },
  async registrarMarcacionManual() {
    return requiereApi()
  },
}
