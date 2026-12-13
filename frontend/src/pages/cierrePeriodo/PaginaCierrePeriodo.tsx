import { useState, type FormEvent } from 'react'
import { EncabezadoPagina } from '@/components/layout/EncabezadoPagina'
import { Alerta } from '@/components/ui/Alerta'
import { Boton } from '@/components/ui/Boton'
import { Campo } from '@/components/ui/Campo'
import { DialogoConfirmacion } from '@/components/ui/DialogoConfirmacion'
import { FilasEsqueleto } from '@/components/ui/Esqueleto'
import { EstadoVacio } from '@/components/ui/EstadoVacio'
import { IconoConsulta } from '@/components/ui/Iconos'
import { ConPerfil } from '@/context/SesionContext'
import { useAvisos } from '@/context/avisos'
import { useDatos } from '@/hooks/useDatos'
import { useTitulo } from '@/hooks/useTitulo'
import { servicios } from '@/services'
import type { PeriodoAsistencia } from '@/types/cierrePeriodo'
import type { PerfilSesion } from '@/types/comun'
import { describirError, type ErrorUi } from '@/utils/errores'
import { hoyEnLima } from '@/utils/fechas'

const CLASE_CONTROL = 'h-11 w-full rounded-md border border-borde-fuerte bg-white px-3 text-sm text-tinta shadow-sm focus-visible:border-petroleo-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-petroleo-600/20'

function mesActual(): string {
  return hoyEnLima().slice(0, 7).replace('-', '')
}

function nombrePeriodo(periodo: string): string {
  if (!/^\d{6}$/.test(periodo)) return periodo
  const fecha = new Date(Date.UTC(Number(periodo.slice(0, 4)), Number(periodo.slice(4)) - 1, 1))
  return new Intl.DateTimeFormat('es-PE', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(fecha)
}

function descargar(blob: Blob, nombre: string) {
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  document.body.append(enlace)
  enlace.click()
  enlace.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function EstadoError({ error, reintentar }: { error: ErrorUi; reintentar: () => void }) {
  return <Alerta tono="error" titulo={error.titulo} etiqueta={error.codigo ?? undefined} acciones={<Boton variante="secundario" tamano="sm" onClick={reintentar}>Reintentar</Boton>}>{error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>
}

function ContenidoCierre({ perfil }: { perfil: PerfilSesion }) {
  const { avisar } = useAvisos()
  const [seleccion, setSeleccion] = useState('')
  const [nuevoPeriodo, setNuevoPeriodo] = useState(mesActual())
  const [consolidarAntes, setConsolidarAntes] = useState(true)
  const [reabrir, setReabrir] = useState<PeriodoAsistencia | null>(null)
  const [motivo, setMotivo] = useState('')
  const [periodoACerrar, setPeriodoACerrar] = useState<PeriodoAsistencia | null>(null)
  const [guardando, setGuardando] = useState(false)
  const [errorAccion, setErrorAccion] = useState<ErrorUi | null>(null)
  const [errorExportar, setErrorExportar] = useState<ErrorUi | null>(null)
  const [desde, setDesde] = useState(`${hoyEnLima().slice(0, 7)}-01`)
  const [hasta, setHasta] = useState(hoyEnLima())

  const periodos = useDatos((senal) => servicios.cierrePeriodo.listarPeriodos(senal), [], { accion: 'cargar periodos de asistencia' })
  const codigoPeriodo = seleccion || periodos.datos?.[0]?.periodo || mesActual()
  const periodoSeleccionado = periodos.datos?.find((item) => item.periodo === codigoPeriodo) ?? null
  const resumen = useDatos((senal) => servicios.cierrePeriodo.consultarResumen(codigoPeriodo, senal), [codigoPeriodo], { accion: 'cargar el resumen del periodo', conservarDatos: true })
  const horasCentro = useDatos((senal) => servicios.cierrePeriodo.horasPorCentroCosto(codigoPeriodo, senal), [codigoPeriodo], { accion: 'cargar horas por centro de costo', conservarDatos: true })

  async function abrir(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!/^\d{6}$/.test(nuevoPeriodo) || Number(nuevoPeriodo.slice(4)) < 1 || Number(nuevoPeriodo.slice(4)) > 12) {
      setErrorAccion(describirError(new Error('Escribe el periodo como AAAAMM, por ejemplo 202612.'), 'validar el periodo'))
      return
    }
    setGuardando(true)
    setErrorAccion(null)
    try {
      const creado = await servicios.cierrePeriodo.abrirPeriodo(nuevoPeriodo)
      setSeleccion(creado.periodo)
      periodos.recargar()
      avisar({ tono: 'exito', titulo: 'Periodo abierto', detalle: `${nombrePeriodo(creado.periodo)} está listo para registrar cálculos.` })
    } catch (error) {
      setErrorAccion(describirError(error, 'abrir el periodo'))
    } finally {
      setGuardando(false)
    }
  }

  async function confirmarCierre() {
    if (!periodoACerrar) return
    setGuardando(true)
    setErrorAccion(null)
    try {
      const cerrado = await servicios.cierrePeriodo.cerrarPeriodo(periodoACerrar.id, consolidarAntes)
      setPeriodoACerrar(null)
      periodos.recargar()
      avisar({ tono: 'exito', titulo: 'Periodo cerrado', detalle: `${nombrePeriodo(cerrado.periodo)} quedó bloqueado para cambios.` })
    } catch (error) {
      setErrorAccion(describirError(error, 'cerrar el periodo'))
    } finally {
      setGuardando(false)
    }
  }

  async function confirmarReapertura(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!reabrir) return
    if (!motivo.trim()) {
      setErrorAccion(describirError(new Error('Escribe el motivo de la reapertura.'), 'validar la reapertura'))
      return
    }
    setGuardando(true)
    setErrorAccion(null)
    try {
      const abierto = await servicios.cierrePeriodo.reabrirPeriodo(reabrir.id, motivo.trim())
      avisar({ tono: 'exito', titulo: 'Periodo reabierto', detalle: `Se guardó el motivo y el periodo ${abierto.periodo} quedó abierto.` })
      setReabrir(null)
      setMotivo('')
      periodos.recargar()
    } catch (error) {
      setErrorAccion(describirError(error, 'reabrir el periodo'))
    } finally {
      setGuardando(false)
    }
  }

  async function exportarPorPeriodo() {
    if (!periodoSeleccionado) return
    setGuardando(true)
    setErrorExportar(null)
    try {
      const archivo = await servicios.cierrePeriodo.exportarExcel({ periodoId: periodoSeleccionado.id })
      descargar(archivo.blob, archivo.nombre)
    } catch (error) {
      setErrorExportar(describirError(error, 'descargar el Excel'))
    } finally {
      setGuardando(false)
    }
  }

  async function exportarPorFechas(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!desde || !hasta || desde > hasta) {
      setErrorExportar(describirError(new Error('El rango de fechas no es válido.'), 'validar la exportación'))
      return
    }
    setGuardando(true)
    setErrorExportar(null)
    try {
      const archivo = await servicios.cierrePeriodo.exportarExcel({ desde, hasta })
      descargar(archivo.blob, archivo.nombre)
      avisar({ tono: 'exito', titulo: 'Detalle descargado', detalle: 'Se descargó el detalle de marcaciones para las fechas elegidas.' })
    } catch (error) {
      setErrorExportar(describirError(error, 'exportar el detalle por fechas'))
    } finally {
      setGuardando(false)
    }
  }

  const puedeAdministrar = perfil.esRrhh

  return (
    <div className="space-y-5">
      {!puedeAdministrar && <Alerta tono="info" titulo="Consulta de periodos">Tu perfil puede consultar los datos disponibles, pero cerrar, reabrir y exportar requieren permisos de RR. HH.</Alerta>}
      {periodos.error && <EstadoError error={periodos.error} reintentar={periodos.recargar} />}
      {errorAccion && !reabrir && <Alerta tono="error" titulo={errorAccion.titulo} etiqueta={errorAccion.codigo ?? undefined}>{errorAccion.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}

      {puedeAdministrar && <section className="grid gap-4 lg:grid-cols-2">
        <form onSubmit={abrir} className="rounded-lg border border-borde bg-white p-4 sm:p-5">
          <h2 className="font-semibold text-tinta">Abrir periodo mensual</h2>
          <p className="mt-1 text-sm text-tinta-suave">Prepara un periodo para el cálculo de asistencia antes de cerrarlo.</p>
          <div className="mt-4 flex flex-wrap items-end gap-3"><Campo id="nuevo-periodo" etiqueta="Periodo (AAAAMM)" obligatorio className="w-full sm:max-w-52">{(attrs) => <input {...attrs} className={CLASE_CONTROL} inputMode="numeric" maxLength={6} pattern="\d{6}" value={nuevoPeriodo} onChange={(e) => setNuevoPeriodo(e.target.value.replace(/\D/g, '').slice(0, 6))} />}</Campo><Boton type="submit" cargando={guardando}>Abrir periodo</Boton></div>
        </form>
        <section className="rounded-lg border border-borde bg-white p-4 sm:p-5">
          <h2 className="font-semibold text-tinta">Periodo que estás gestionando</h2>
          <p className="mt-1 text-sm text-tinta-suave">Cerrar bloquea cambios; reabrir exige un motivo y queda registrado.</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
            <Campo id="periodo-seleccionado" etiqueta="Seleccionar periodo">{(attrs) => <select {...attrs} className={CLASE_CONTROL} value={codigoPeriodo} onChange={(e) => setSeleccion(e.target.value)} disabled={periodos.cargando || !periodos.datos?.length}>
              {periodos.datos?.length ? periodos.datos.map((p) => <option key={p.id} value={p.periodo}>{nombrePeriodo(p.periodo)} — {p.estado === 'CER' ? 'Cerrado' : 'Abierto'}</option>) : <option value={codigoPeriodo}>{nombrePeriodo(codigoPeriodo)} — aún sin periodo</option>}
            </select>}</Campo>
            {periodoSeleccionado?.estado === 'ABI' ? <Boton variante="peligro" onClick={() => { setPeriodoACerrar(periodoSeleccionado); setErrorAccion(null) }}>Cerrar periodo</Boton> : periodoSeleccionado?.estado === 'CER' ? <Boton variante="secundario" onClick={() => { setReabrir(periodoSeleccionado); setErrorAccion(null); setMotivo('') }}>Reabrir periodo</Boton> : <span className="pb-2 text-sm text-tinta-suave">Abre el periodo para gestionarlo.</span>}
          </div>
          <label className="mt-3 flex items-center gap-2 text-sm text-tinta"><input type="checkbox" checked={consolidarAntes} onChange={(e) => setConsolidarAntes(e.target.checked)} />Recalcular asistencia antes del cierre</label>
          {periodoSeleccionado?.estado === 'CER' && <p className="mt-3 text-sm text-tinta-suave">Cerrado el {periodoSeleccionado.cerradoEn ? new Date(periodoSeleccionado.cerradoEn).toLocaleString('es-PE') : '—'}{periodoSeleccionado.reaperturas ? ` · Reaperturas: ${periodoSeleccionado.reaperturas}` : ''}</p>}
        </section>
      </section>}

      {errorExportar && <Alerta tono="error" titulo={errorExportar.titulo} etiqueta={errorExportar.codigo ?? undefined}>{errorExportar.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}

      <section aria-label="Resumen de asistencia del periodo" className="overflow-hidden rounded-lg border border-borde bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borde px-4 py-3 sm:px-5"><div><h2 className="font-semibold text-tinta">Resumen de asistencia</h2><p className="text-sm text-tinta-suave">{nombrePeriodo(codigoPeriodo)} · disponible para periodos cerrados</p></div>{puedeAdministrar && <Boton variante="secundario" onClick={exportarPorPeriodo} cargando={guardando} disabled={!periodoSeleccionado}>Descargar Excel del periodo</Boton>}</div>
        {resumen.error ? <div className="p-4"><EstadoError error={resumen.error} reintentar={resumen.recargar} /></div> : resumen.datos === null ? <FilasEsqueleto filas={4} columnas={7} /> : resumen.datos.length === 0 ? <EstadoVacio icono={<IconoConsulta />} titulo="El resumen todavía no está disponible" descripcion="El resumen se genera para periodos cerrados. Cierra el periodo cuando la asistencia esté completa." /> : <div className="overflow-x-auto"><table className="min-w-full divide-y divide-borde text-sm"><thead className="bg-niebla text-left text-xs uppercase tracking-wide text-tinta-suave"><tr><th className="px-4 py-3">Trabajador</th><th className="px-4 py-3">Centro de costo</th><th className="px-4 py-3">Días trabajados</th><th className="px-4 py-3">Faltas</th><th className="px-4 py-3">Tardanzas</th><th className="px-4 py-3">Permisos</th><th className="px-4 py-3">Horas trabajadas</th><th className="px-4 py-3">Horas extra</th></tr></thead><tbody className="divide-y divide-borde">{resumen.datos.map((item) => <tr key={item.trabajadorId}><td className="whitespace-nowrap px-4 py-3 font-medium text-tinta">{item.trabajadorNombre ?? `Trabajador ${item.trabajadorId}`}<span className="block text-xs text-tinta-suave">{item.numeroDocumento ?? 'Sin documento'}</span></td><td className="px-4 py-3">{item.centroCostoCodigo ? `${item.centroCostoCodigo} · ${item.centroCostoDescripcion ?? ''}` : item.centroCostoDescripcion ?? 'Sin centro'}</td><td className="px-4 py-3">{item.diasTrabajados} / {item.diasLaborables}</td><td className="px-4 py-3">{item.diasFalta}</td><td className="px-4 py-3">{item.numTardanzas} ({item.minutosTardanza} min)</td><td className="px-4 py-3">{item.diasPermiso}</td><td className="px-4 py-3">{item.horasTrabajadas.toFixed(2)} h</td><td className="px-4 py-3">{item.horasExtra.toFixed(2)} h</td></tr>)}</tbody></table></div>}
      </section>

      <section aria-label="Horas por centro de costo" className="overflow-hidden rounded-lg border border-borde bg-white">
        <div className="border-b border-borde px-4 py-3 sm:px-5"><h2 className="font-semibold text-tinta">Horas por centro de costo</h2><p className="text-sm text-tinta-suave">Vista para coordinación con Contabilidad.</p></div>
        {horasCentro.error ? <div className="p-4"><EstadoError error={horasCentro.error} reintentar={horasCentro.recargar} /></div> : horasCentro.datos === null ? <FilasEsqueleto filas={2} columnas={5} /> : horasCentro.datos.length === 0 ? <p className="px-4 py-5 text-sm text-tinta-suave">No hay horas consolidadas para este periodo.</p> : <div className="overflow-x-auto"><table className="min-w-full divide-y divide-borde text-sm"><thead className="bg-niebla text-left text-xs uppercase tracking-wide text-tinta-suave"><tr><th className="px-4 py-3">Centro de costo</th><th className="px-4 py-3">Trabajadores</th><th className="px-4 py-3">Días</th><th className="px-4 py-3">Horas trabajadas</th><th className="px-4 py-3">Horas extra</th><th className="px-4 py-3">Total</th></tr></thead><tbody className="divide-y divide-borde">{horasCentro.datos.map((fila, indice) => <tr key={`${fila.centroCostoId ?? 'sin-centro'}-${indice}`}><td className="px-4 py-3">{fila.codigo ? `${fila.codigo} · ${fila.descripcion ?? ''}` : fila.descripcion ?? 'Sin centro'}</td><td className="px-4 py-3">{fila.trabajadores}</td><td className="px-4 py-3">{fila.diasTrabajados}</td><td className="px-4 py-3">{fila.horasTrabajadas.toFixed(2)} h</td><td className="px-4 py-3">{fila.horasExtra.toFixed(2)} h</td><td className="px-4 py-3 font-semibold">{fila.horasTotales.toFixed(2)} h</td></tr>)}</tbody></table></div>}
      </section>

      {puedeAdministrar && <form onSubmit={exportarPorFechas} className="rounded-lg border border-borde bg-white p-4 sm:p-5"><h2 className="font-semibold text-tinta">Descargar detalle por fechas</h2><p className="mt-1 text-sm text-tinta-suave">Permite exportar marcaciones incluso si el periodo sigue abierto.</p><div className="mt-4 grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end"><Campo id="excel-desde" etiqueta="Desde" obligatorio>{(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />}</Campo><Campo id="excel-hasta" etiqueta="Hasta" obligatorio>{(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} />}</Campo><Boton type="submit" variante="secundario" cargando={guardando}>Exportar detalle</Boton></div></form>}

      {periodoACerrar && <DialogoConfirmacion titulo={`¿Cerrar ${nombrePeriodo(periodoACerrar.periodo)}?`} tono="peligro" textoConfirmar="Cerrar periodo" enviando={guardando} error={errorAccion} onConfirmar={confirmarCierre} onCancelar={() => { setPeriodoACerrar(null); setErrorAccion(null) }} descripcion={<><p>El periodo quedará bloqueado para cambios en marcaciones, permisos, horas extra y feriados.</p><p>Esta pantalla {consolidarAntes ? 'recalculará la asistencia antes de cerrar.' : 'cerrará sin recalcular la asistencia.'}</p></>} />}
      {reabrir && <DialogoConfirmacion titulo={`Reabrir ${nombrePeriodo(reabrir.periodo)}`} tono="peligro" textoConfirmar="Reabrir periodo" enviando={guardando} error={errorAccion} onConfirmar={() => { const formulario = document.getElementById('form-reapertura') as HTMLFormElement | null; formulario?.requestSubmit() }} onCancelar={() => { setReabrir(null); setMotivo(''); setErrorAccion(null) }} descripcion={<p>La reapertura se registrará en la bitácora. Escribe una justificación breve.</p>}><form id="form-reapertura" onSubmit={confirmarReapertura}><Campo id="motivo-reapertura" etiqueta="Motivo" obligatorio>{(attrs) => <textarea {...attrs} className="min-h-24 w-full rounded-md border border-borde-fuerte p-3 text-sm text-tinta focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-petroleo-600/20" maxLength={300} value={motivo} onChange={(e) => setMotivo(e.target.value)} />}</Campo></form></DialogoConfirmacion>}
    </div>
  )
}

export function PaginaCierrePeriodo() {
  useTitulo('Cierre de periodos')
  return <><EncabezadoPagina titulo="Cierre y entrega" descripcion="Cierra el periodo mensual, revisa el resumen y exporta la asistencia para Planillas y Contabilidad." /><ConPerfil>{(perfil) => <ContenidoCierre key={`${perfil.trabajadorId}-${perfil.esRrhh}`} perfil={perfil} />}</ConPerfil></>
}
