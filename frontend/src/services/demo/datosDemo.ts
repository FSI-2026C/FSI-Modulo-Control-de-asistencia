import type { Trabajador } from '@/types/comun'
import type { Dispositivo, Sede } from '@/types/dispositivos'
import type { Marcacion, TipoMarcacion } from '@/types/marcaciones'
import type { DiaTurno, NumeroDia, Turno } from '@/types/turnos'
import type { AsignacionTurno, Feriado } from '@/types/horariosTrabajador'
import type { AsistenciaDiaria } from '@/types/asistenciaDiaria'
import type { PeriodoAsistencia, ResumenCentroCosto, ResumenPeriodo } from '@/types/cierrePeriodo'
import { sumarDias } from '@/utils/fechas'
import { DIAS_SEMANA } from '@/utils/textos'

/**
 * DATOS DE DEMOSTRACIÓN. No provienen de ningún servidor ni de la base de datos del proyecto.
 * Existen para poder evaluar las pantallas sin backend y se generan en el navegador.
 */

export interface DatosDemo {
  trabajadores: Trabajador[]
  dispositivos: Dispositivo[]
  sedes: Sede[]
  turnos: Turno[]
  marcaciones: Marcacion[]
  asignacionesTurno: AsignacionTurno[]
  feriados: Feriado[]
  asistenciaDiaria: AsistenciaDiaria[]
  periodos: PeriodoAsistencia[]
  resumenPeriodos: ResumenPeriodo[]
  horasPorCentroCosto: ResumenCentroCosto[]
}

export const TRABAJADORES_DEMO: Trabajador[] = [
  { id: 1, nombre: 'Rosa Quispe Huamán' },
  { id: 2, nombre: 'Carlos Mamani Condori' },
  { id: 3, nombre: 'Lucía Flores Paredes' },
  { id: 4, nombre: 'Jorge Ramírez Salas' },
  { id: 5, nombre: 'Mariela Choque Apaza' },
  { id: 6, nombre: 'Carla Mendoza Vera' },
]

export const SEDES_DEMO: Sede[] = [
  { id: 1, nombre: 'Sede principal', codigo: '0000' },
  { id: 2, nombre: 'Sede Cayma', codigo: '0001' },
  { id: 3, nombre: 'Sede Mollendo', codigo: '0002' },
]

function crearDispositivosDemo(): Dispositivo[] {
  const base = { estado: 'A' as const, tieneMarcaciones: false, creadoEn: '2026-03-02T14:00:00Z', actualizadoEn: null }
  return [
    { ...base, id: 1, codigo: 'WEB-01', nombre: 'Portal web de asistencia', tipo: 'WEB', tipoNombre: 'Aplicación web', requiereUbicacion: false, establecimientoId: 1, establecimientoNombre: 'Sede principal' },
    { ...base, id: 2, codigo: 'MOV-01', nombre: 'Aplicación móvil', tipo: 'MOV', tipoNombre: 'Aplicación móvil', requiereUbicacion: true, establecimientoId: 1, establecimientoNombre: 'Sede principal' },
    { ...base, id: 3, codigo: 'QRC-01', nombre: 'Lector QR sede principal', tipo: 'QRC', tipoNombre: 'Código QR', requiereUbicacion: false, establecimientoId: 1, establecimientoNombre: 'Sede principal' },
    { ...base, id: 4, codigo: 'MAN-01', nombre: 'Registro manual de RR. HH.', tipo: 'MAN', tipoNombre: 'Registro manual', requiereUbicacion: false, establecimientoId: 1, establecimientoNombre: 'Sede principal' },
    { ...base, id: 5, codigo: 'QRC-02', nombre: 'Lector QR almacén (retirado)', tipo: 'QRC', tipoNombre: 'Código QR', requiereUbicacion: false, establecimientoId: 2, establecimientoNombre: 'Sede Cayma', estado: 'I', actualizadoEn: '2026-06-10T15:30:00Z' },
  ]
}

/** Ventana anti-duplicado que simula el servidor demo (en el backend real es un parámetro configurable). */
export const VENTANA_ANTIDUPLICADO_SEGUNDOS = 60

function dias(laborables: NumeroDia[]): DiaTurno[] {
  return DIAS_SEMANA.map(({ numero }) => ({ dia: numero, laborable: laborables.includes(numero) }))
}

function crearTurnosDemo(): Turno[] {
  return [
    {
      id: 1,
      nombre: 'Administrativo diurno',
      horaEntrada: '08:00',
      horaSalida: '17:00',
      cruzaMedianoche: false,
      toleranciaMin: 10,
      refrigerioMin: 60,
      estado: 'A',
      dias: dias([1, 2, 3, 4, 5]),
      creadoEn: '2026-03-02T14:20:00Z',
      actualizadoEn: null,
    },
    {
      id: 2,
      nombre: 'Atención al cliente - tarde',
      horaEntrada: '14:00',
      horaSalida: '22:00',
      cruzaMedianoche: false,
      toleranciaMin: 10,
      refrigerioMin: 45,
      estado: 'A',
      dias: dias([1, 2, 3, 4, 5, 6]),
      creadoEn: '2026-03-02T14:25:00Z',
      actualizadoEn: '2026-06-18T16:02:00Z',
    },
    {
      id: 3,
      nombre: 'Operaciones nocturno',
      horaEntrada: '22:00',
      horaSalida: '06:00',
      cruzaMedianoche: true,
      toleranciaMin: 15,
      refrigerioMin: 60,
      estado: 'A',
      dias: dias([1, 2, 3, 4, 5]),
      creadoEn: '2026-03-09T15:10:00Z',
      actualizadoEn: null,
    },
    {
      id: 4,
      nombre: 'Fin de semana',
      horaEntrada: '09:00',
      horaSalida: '15:00',
      cruzaMedianoche: false,
      toleranciaMin: 5,
      refrigerioMin: 30,
      estado: 'A',
      dias: dias([6, 7]),
      creadoEn: '2026-04-14T13:40:00Z',
      actualizadoEn: null,
    },
    {
      id: 5,
      nombre: 'Medio tiempo mañana',
      horaEntrada: '08:00',
      horaSalida: '13:00',
      cruzaMedianoche: false,
      toleranciaMin: 10,
      refrigerioMin: 0,
      estado: 'A',
      dias: dias([1, 2, 3, 4, 5]),
      creadoEn: '2026-05-05T12:55:00Z',
      actualizadoEn: null,
    },
    {
      id: 6,
      nombre: 'Campaña verano 2026',
      horaEntrada: '07:00',
      horaSalida: '16:00',
      cruzaMedianoche: false,
      toleranciaMin: 10,
      refrigerioMin: 60,
      estado: 'I',
      dias: dias([1, 2, 3, 4, 5]),
      creadoEn: '2026-01-12T14:00:00Z',
      actualizadoEn: '2026-03-31T22:30:00Z',
    },
  ]
}

/** Generador pseudoaleatorio con semilla: los datos son los mismos cada vez que se abre la aplicación. */
function generadorConSemilla(semilla: number): () => number {
  let estado = semilla >>> 0
  return () => {
    estado = (estado + 0x6d2b79f5) >>> 0
    let t = estado
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Lima está en UTC-5 todo el año (no tiene horario de verano); este cálculo es solo para sembrar datos. */
function limaAInstanteUtc(fechaIso: string, segundosDelDia: number): string {
  const [anio = 0, mes = 1, dia = 1] = fechaIso.split('-').map(Number)
  const medianocheUtc = Date.UTC(anio, mes - 1, dia)
  return new Date(medianocheUtc + (segundosDelDia + 5 * 3600) * 1000).toISOString()
}

const DISPOSITIVOS = ['WEB-01', 'MOV-01', 'QRC-01'] as const

/** Marcaciones de lunes a viernes de las últimas tres semanas (sin incluir hoy), relativas a la fecha actual en Lima. */
function crearMarcacionesDemo(hoy: string): Marcacion[] {
  const eventos: Omit<Marcacion, 'id'>[] = []

  for (let atras = 21; atras >= 1; atras--) {
    const fecha = sumarDias(hoy, -atras)
    const diaSemana = new Date(`${fecha}T12:00:00Z`).getUTCDay()
    if (diaSemana === 0 || diaSemana === 6) continue

    for (const trabajador of TRABAJADORES_DEMO) {
      const azar = generadorConSemilla(trabajador.id * 1000 + atras)
      if (azar() < 0.06) continue // días sin asistencia

      const minutoEntrada = 470 + Math.floor(azar() * 32)
      const minutoInicioRefrigerio = 775 + Math.floor(azar() * 20)
      const minutoFinRefrigerio = minutoInicioRefrigerio + 50 + Math.floor(azar() * 15)
      const minutoSalida = 1020 + Math.floor(azar() * 30)

      const secuencia: Array<[TipoMarcacion, number]> = [
        ['ENT', minutoEntrada],
        ['IRF', minutoInicioRefrigerio],
        ['FRF', minutoFinRefrigerio],
        ['SAL', minutoSalida],
      ]

      for (const [tipo, minuto] of secuencia) {
        const segundos = minuto * 60 + Math.floor(azar() * 60)
        // Algunas salidas se muestran como registradas manualmente para poder evaluar la columna «Manual».
        const esManual = tipo === 'SAL' && (trabajador.id + atras) % 17 === 0
        eventos.push({
          tipo,
          fechaHoraUtc: limaAInstanteUtc(fecha, segundos),
          trabajadorId: trabajador.id,
          trabajadorNombre: trabajador.nombre,
          dispositivo: esManual ? 'MAN-01' : (DISPOSITIVOS[Math.floor(azar() * DISPOSITIVOS.length)] ?? 'WEB-01'),
          esManual,
          observacion: esManual ? 'Registrada por RR. HH. por olvido de marcación.' : null,
        })
      }
    }
  }

  eventos.sort((a, b) => a.fechaHoraUtc.localeCompare(b.fechaHoraUtc) || a.trabajadorId - b.trabajadorId)
  return eventos.map((evento, indice) => ({ id: indice + 1, ...evento }))
}

export function crearDatosDemo(hoy: string): DatosDemo {
  const turnos = crearTurnosDemo()
  const periodoActual = hoy.slice(0, 7).replace('-', '')
  const fechaMesAnterior = new Date(Date.UTC(Number(hoy.slice(0, 4)), Number(hoy.slice(5, 7)) - 2, 1))
  const periodoCerrado = `${fechaMesAnterior.getUTCFullYear()}${String(fechaMesAnterior.getUTCMonth() + 1).padStart(2, '0')}`
  const inicioAsignacion = sumarDias(hoy, -90)
  const asignacionesTurno: AsignacionTurno[] = TRABAJADORES_DEMO.map((trabajador) => {
    const turno = turnos[(trabajador.id - 1) % turnos.length]!
    return {
      id: trabajador.id,
      trabajadorId: trabajador.id,
      trabajadorNombre: trabajador.nombre,
      turnoId: turno.id,
      turnoNombre: turno.nombre,
      horaEntrada: turno.horaEntrada,
      horaSalida: turno.horaSalida,
      fechaInicio: inicioAsignacion,
      fechaFin: null,
      estado: 'A',
    }
  })
  const feriados: Feriado[] = [
    { id: 1, fecha: `${hoy.slice(0, 4)}-10-08`, descripcion: 'Combate de Angamos', establecimientoId: null, establecimientoNombre: null, estado: 'A' },
    { id: 2, fecha: `${hoy.slice(0, 4)}-12-08`, descripcion: 'Inmaculada Concepción', establecimientoId: null, establecimientoNombre: null, estado: 'A' },
    { id: 3, fecha: `${hoy.slice(0, 4)}-12-09`, descripcion: 'Feriado de sede', establecimientoId: 2, establecimientoNombre: 'Sede Cayma', estado: 'A' },
  ]
  const asistenciaDiaria: AsistenciaDiaria[] = []
  for (let atras = 14; atras >= 1; atras--) {
    const fecha = sumarDias(hoy, -atras)
    const diaSemana = new Date(`${fecha}T12:00:00Z`).getUTCDay()
    if (diaSemana === 0 || diaSemana === 6) continue
    for (const trabajador of TRABAJADORES_DEMO) {
      const tardanza = (trabajador.id + atras) % 5 === 0 ? 12 : 0
      const falta = (trabajador.id * 3 + atras) % 19 === 0
      const turno = turnos[(trabajador.id - 1) % turnos.length]!
      const estado = falta ? 'FAL' : tardanza ? 'TAR' : 'PRE'
      asistenciaDiaria.push({
        id: asistenciaDiaria.length + 1,
        trabajadorId: trabajador.id,
        trabajadorNombre: trabajador.nombre,
        fecha,
        periodo: fecha.slice(0, 7).replace('-', ''),
        turnoNombre: turno.nombre,
        primeraEntrada: falta ? null : `${turno.horaEntrada}:00`,
        ultimaSalida: falta ? null : `${turno.horaSalida}:00`,
        minutosTrabajados: falta ? 0 : 480,
        horasTrabajadas: falta ? 0 : 8,
        minutosTardanza: tardanza,
        minutosExtra: (trabajador.id + atras) % 7 === 0 ? 30 : 0,
        estado,
        estadoDescripcion: falta ? 'Falta' : tardanza ? 'Tardanza' : 'Presente',
      })
    }
  }
  const periodos: PeriodoAsistencia[] = [
    { id: 1, empresaId: 1, periodo: periodoActual, fechaInicio: `${hoy.slice(0, 7)}-01`, fechaFin: hoy, estado: 'ABI', cerradoEn: null, cerradoPor: null, reaperturas: 0, motivoReapertura: null },
    { id: 2, empresaId: 1, periodo: periodoCerrado, fechaInicio: `${periodoCerrado.slice(0, 4)}-${periodoCerrado.slice(4)}-01`, fechaFin: `${periodoCerrado.slice(0, 4)}-${periodoCerrado.slice(4)}-${new Date(Date.UTC(Number(periodoCerrado.slice(0, 4)), Number(periodoCerrado.slice(4)), 0)).getUTCDate()}`, estado: 'CER', cerradoEn: new Date().toISOString(), cerradoPor: 'rrhh.demo', reaperturas: 0, motivoReapertura: null },
  ]
  const resumenPeriodos: ResumenPeriodo[] = TRABAJADORES_DEMO.map((trabajador, indice) => ({
    periodo: periodoCerrado,
    trabajadorId: trabajador.id,
    trabajadorNombre: trabajador.nombre,
    numeroDocumento: `70${String(trabajador.id).padStart(7, '0')}`,
    centroCostoId: (trabajador.id % 2) + 1,
    centroCostoCodigo: (trabajador.id % 2) + 1 === 1 ? 'CC-ADM' : 'CC-OPS',
    centroCostoDescripcion: (trabajador.id % 2) + 1 === 1 ? 'Administración' : 'Operaciones',
    diasLaborables: 22,
    diasTrabajados: 20 - (indice % 3),
    numTardanzas: indice % 4,
    minutosTardanza: (indice % 4) * 12,
    diasFalta: indice % 2,
    diasFaltaJustificada: 0,
    diasPermiso: indice % 3 === 0 ? 1 : 0,
    diasVacaciones: 0,
    diasDescansoMedico: 0,
    horasTrabajadas: 160 + indice * 2,
    horasExtra: indice % 2 ? 2 : 0,
  }))
  const horasPorCentroCosto: ResumenCentroCosto[] = [
    { periodo: periodoCerrado, centroCostoId: 1, codigo: 'CC-ADM', descripcion: 'Administración', trabajadores: 3, diasTrabajados: 58, horasTrabajadas: 464, horasExtra: 4, horasTotales: 468 },
    { periodo: periodoCerrado, centroCostoId: 2, codigo: 'CC-OPS', descripcion: 'Operaciones', trabajadores: 3, diasTrabajados: 57, horasTrabajadas: 456, horasExtra: 2, horasTotales: 458 },
  ]
  return {
    trabajadores: TRABAJADORES_DEMO.map((t) => ({ ...t })),
    dispositivos: crearDispositivosDemo(),
    sedes: SEDES_DEMO.map((sede) => ({ ...sede })),
    turnos,
    marcaciones: crearMarcacionesDemo(hoy),
    asignacionesTurno,
    feriados,
    asistenciaDiaria,
    periodos,
    resumenPeriodos,
    horasPorCentroCosto,
  }
}
