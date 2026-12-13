import type { HorariosTrabajadorServicio } from '../contratos'
import type { AsignacionTurno, Feriado } from '@/types/horariosTrabajador'
import { ErrorApi } from '../http/errores'
import { datosDemo, nombreTrabajadorDemo } from './estadoDemo'
import { simularRed } from './simularRed'

function errorValidacion(campo: string, mensaje: string): never {
  throw new ErrorApi(400, { [campo]: [mensaje] })
}

function siguienteId(coleccion: 'asignacionesTurno' | 'feriados'): number {
  const registros = datosDemo()[coleccion]
  return (registros.length ? Math.max(...registros.map((item) => item.id)) : 0) + 1
}

function copiar<T extends AsignacionTurno | Feriado>(registro: T): T {
  return { ...registro }
}

export const horariosTrabajadorDemo: HorariosTrabajadorServicio = {
  async listarAsignaciones(filtro, senal) {
    await simularRed(senal)
    return datosDemo().asignacionesTurno
      .filter((a) => filtro === 'todos' || a.estado === filtro)
      .sort((a, b) => b.fechaInicio.localeCompare(a.fechaInicio))
      .map(copiar)
  },

  async crearAsignacion(datos) {
    await simularRed()
    if (!nombreTrabajadorDemo(datos.trabajadorId)) errorValidacion('trabajador', 'Selecciona un trabajador válido.')
    const turno = datosDemo().turnos.find((item) => item.id === datos.turnoId)
    if (!turno || turno.estado !== 'A') errorValidacion('turno', 'Solo puedes asignar un turno activo.')
    if (datos.fechaFin && datos.fechaFin < datos.fechaInicio) errorValidacion('fecha_fin', 'La fecha fin no puede ser anterior a la fecha inicio.')

    const anterior = datosDemo().asignacionesTurno.find(
      (item) => item.trabajadorId === datos.trabajadorId && item.estado === 'A' && (!item.fechaFin || item.fechaFin >= datos.fechaInicio),
    )
    if (anterior) {
      if (anterior.fechaInicio >= datos.fechaInicio) {
        errorValidacion('trabajador', 'El trabajador ya tiene una asignación en esa fecha. Revisa el historial antes de continuar.')
      }
      anterior.fechaFin = new Date(`${datos.fechaInicio}T12:00:00Z`).toISOString().slice(0, 10)
      const fecha = new Date(`${datos.fechaInicio}T12:00:00Z`)
      fecha.setUTCDate(fecha.getUTCDate() - 1)
      anterior.fechaFin = fecha.toISOString().slice(0, 10)
    }

    const asignacion: AsignacionTurno = {
      id: siguienteId('asignacionesTurno'),
      trabajadorId: datos.trabajadorId,
      trabajadorNombre: nombreTrabajadorDemo(datos.trabajadorId),
      turnoId: turno.id,
      turnoNombre: turno.nombre,
      horaEntrada: turno.horaEntrada,
      horaSalida: turno.horaSalida,
      fechaInicio: datos.fechaInicio,
      fechaFin: datos.fechaFin ?? null,
      estado: 'A',
    }
    datosDemo().asignacionesTurno.push(asignacion)
    return copiar(asignacion)
  },

  async cerrarAsignacion(id, fechaFin) {
    await simularRed()
    const asignacion = datosDemo().asignacionesTurno.find((item) => item.id === id)
    if (!asignacion) throw new ErrorApi(404, { detail: 'No se encontró la asignación.' })
    if (fechaFin < asignacion.fechaInicio) errorValidacion('fecha_fin', 'La fecha fin no puede ser anterior al inicio.')
    asignacion.fechaFin = fechaFin
    return copiar(asignacion)
  },

  async listarFeriados(filtro, senal) {
    await simularRed(senal)
    return datosDemo().feriados
      .filter((f) => filtro === 'todos' || f.estado === filtro)
      .sort((a, b) => a.fecha.localeCompare(b.fecha))
      .map(copiar)
  },

  async crearFeriado(datos) {
    await simularRed()
    if (!datos.descripcion.trim()) errorValidacion('descripcion', 'La descripción es obligatoria.')
    if (datosDemo().feriados.some((f) => f.estado === 'A' && f.fecha === datos.fecha && f.establecimientoId === datos.establecimientoId)) {
      errorValidacion('fecha', 'Ya existe un feriado activo para esa fecha y sede.')
    }
    const sede = datos.establecimientoId === null ? null : datosDemo().sedes.find((item) => item.id === datos.establecimientoId)
    const feriado: Feriado = {
      id: siguienteId('feriados'),
      fecha: datos.fecha,
      descripcion: datos.descripcion.trim(),
      establecimientoId: datos.establecimientoId,
      establecimientoNombre: sede?.nombre ?? null,
      estado: 'A',
    }
    datosDemo().feriados.push(feriado)
    return copiar(feriado)
  },

  async actualizarFeriado(id, datos) {
    await simularRed()
    const feriado = datosDemo().feriados.find((item) => item.id === id)
    if (!feriado) throw new ErrorApi(404, { detail: 'No se encontró el feriado.' })
    if (datosDemo().feriados.some((f) => f.id !== id && f.estado === 'A' && f.fecha === datos.fecha && f.establecimientoId === datos.establecimientoId)) {
      errorValidacion('fecha', 'Ya existe un feriado activo para esa fecha y sede.')
    }
    const sede = datos.establecimientoId === null ? null : datosDemo().sedes.find((item) => item.id === datos.establecimientoId)
    Object.assign(feriado, { ...datos, descripcion: datos.descripcion.trim(), establecimientoNombre: sede?.nombre ?? null })
    return copiar(feriado)
  },

  async darDeBajaFeriado(id) {
    await simularRed()
    const feriado = datosDemo().feriados.find((item) => item.id === id)
    if (!feriado) throw new ErrorApi(404, { detail: 'No se encontró el feriado.' })
    feriado.estado = 'I'
  },
}
