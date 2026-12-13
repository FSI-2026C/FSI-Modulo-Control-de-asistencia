import type { CierrePeriodoServicio } from '../contratos'
import type { PeriodoAsistencia } from '@/types/cierrePeriodo'
import { ErrorApi } from '../http/errores'
import { datosDemo } from './estadoDemo'
import { simularRed } from './simularRed'

function rangoMes(codigo: string): { inicio: string; fin: string } {
  if (!/^\d{6}$/.test(codigo)) throw new ErrorApi(400, { periodo: ['Usa el formato AAAAMM.'] })
  const anio = Number(codigo.slice(0, 4))
  const mes = Number(codigo.slice(4))
  if (mes < 1 || mes > 12) throw new ErrorApi(400, { periodo: ['El mes debe estar entre 01 y 12.'] })
  const ultimoDia = new Date(Date.UTC(anio, mes, 0)).getUTCDate()
  return { inicio: `${codigo.slice(0, 4)}-${codigo.slice(4)}-01`, fin: `${codigo.slice(0, 4)}-${codigo.slice(4)}-${String(ultimoDia).padStart(2, '0')}` }
}

function siguienteId(): number {
  const periodos = datosDemo().periodos
  return (periodos.length ? Math.max(...periodos.map((periodo) => periodo.id)) : 0) + 1
}

export const cierrePeriodoDemo: CierrePeriodoServicio = {
  async listarPeriodos(senal) {
    await simularRed(senal)
    return datosDemo().periodos.map((periodo) => ({ ...periodo })).sort((a, b) => b.periodo.localeCompare(a.periodo))
  },

  async abrirPeriodo(periodo) {
    await simularRed()
    const rango = rangoMes(periodo)
    if (datosDemo().periodos.some((item) => item.periodo === periodo)) {
      throw new ErrorApi(400, { periodo: [`El periodo ${periodo} ya existe.`] })
    }
    const nuevo: PeriodoAsistencia = { id: siguienteId(), empresaId: 1, periodo, fechaInicio: rango.inicio, fechaFin: rango.fin, estado: 'ABI', cerradoEn: null, cerradoPor: null, reaperturas: 0, motivoReapertura: null }
    datosDemo().periodos.push(nuevo)
    return { ...nuevo }
  },

  async cerrarPeriodo(id) {
    await simularRed()
    const periodo = datosDemo().periodos.find((item) => item.id === id)
    if (!periodo) throw new ErrorApi(404, { detail: 'No se encontró el periodo.' })
    if (periodo.estado === 'CER') throw new ErrorApi(400, { estado: ['El periodo ya está cerrado.'] })
    periodo.estado = 'CER'
    periodo.cerradoEn = new Date().toISOString()
    periodo.cerradoPor = 'rrhh.demo'
    return { ...periodo }
  },

  async reabrirPeriodo(id, motivo) {
    await simularRed()
    const periodo = datosDemo().periodos.find((item) => item.id === id)
    if (!periodo) throw new ErrorApi(404, { detail: 'No se encontró el periodo.' })
    if (!motivo.trim()) throw new ErrorApi(400, { motivo: ['El motivo es obligatorio para reabrir el periodo.'] })
    if (periodo.estado !== 'CER') throw new ErrorApi(400, { estado: ['El periodo ya está abierto.'] })
    periodo.estado = 'ABI'
    periodo.reaperturas += 1
    periodo.motivoReapertura = motivo.trim()
    periodo.cerradoEn = null
    periodo.cerradoPor = null
    return { ...periodo }
  },

  async consultarResumen(periodo, senal) {
    await simularRed(senal)
    if (datosDemo().periodos.find((item) => item.periodo === periodo)?.estado !== 'CER') return []
    return datosDemo().resumenPeriodos.filter((item) => item.periodo === periodo).map((item) => ({ ...item }))
  },

  async horasPorCentroCosto(periodo, senal) {
    await simularRed(senal)
    if (datosDemo().periodos.find((item) => item.periodo === periodo)?.estado !== 'CER') return []
    return datosDemo().horasPorCentroCosto.filter((item) => item.periodo === periodo).map((item) => ({ ...item }))
  },

  async exportarExcel(filtros) {
    await simularRed()
    const periodo = filtros.periodo ?? (filtros.periodoId === undefined
      ? undefined
      : datosDemo().periodos.find((item) => item.id === filtros.periodoId)?.periodo)
    const registros = periodo
      ? datosDemo().marcaciones.filter((fila) => fila.fechaHoraUtc.slice(0, 7).replace('-', '') === periodo)
      : datosDemo().marcaciones.filter((fila) => {
          const fecha = fila.fechaHoraUtc.slice(0, 10)
          return fecha >= (filtros.desde ?? '') && fecha <= (filtros.hasta ?? '9999-12-31')
        })
    const encabezado = ['Trabajador', 'Fecha UTC', 'Tipo', 'Dispositivo', 'Manual', 'Observación']
    const filas = registros.map((item) => [item.trabajadorNombre, item.fechaHoraUtc, item.tipo, item.dispositivo, item.esManual ? 'Sí' : 'No', item.observacion ?? ''])
    const csv = [encabezado, ...filas].map((fila) => fila.map((valor) => `"${String(valor).replaceAll('"', '""')}"`).join(';')).join('\r\n')
    const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' })
    return { blob, nombre: `asistencia-demo-${periodo ?? `${filtros.desde}_${filtros.hasta}`}.csv` }
  },
}
