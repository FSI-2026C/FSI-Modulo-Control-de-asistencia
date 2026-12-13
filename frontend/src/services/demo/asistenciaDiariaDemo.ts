import type { AsistenciaDiariaServicio } from '../contratos'
import type { AsistenciaDiaria } from '@/types/asistenciaDiaria'
import { datosDemo } from './estadoDemo'
import { simularRed } from './simularRed'

export const asistenciaDiariaDemo: AsistenciaDiariaServicio = {
  async listar(filtros, senal) {
    await simularRed(senal)
    return datosDemo().asistenciaDiaria
      .filter((fila) => fila.fecha >= filtros.desde && fila.fecha <= filtros.hasta)
      .filter((fila) => filtros.trabajadorId === undefined || fila.trabajadorId === filtros.trabajadorId)
      .filter((fila) => !filtros.estado || fila.estado === filtros.estado)
      .sort((a, b) => a.fecha.localeCompare(b.fecha) || a.trabajadorNombre?.localeCompare(b.trabajadorNombre ?? '') || 0)
      .map((fila) => ({ ...fila }))
  },

  async recalcular(datos) {
    await simularRed()
    return datosDemo().asistenciaDiaria.filter((fila: AsistenciaDiaria) =>
      fila.fecha >= datos.desde && fila.fecha <= datos.hasta && (datos.trabajadorId === undefined || fila.trabajadorId === datos.trabajadorId),
    ).length
  },
}
