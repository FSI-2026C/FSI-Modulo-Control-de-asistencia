import { useState, type FormEvent } from 'react'
import { EncabezadoPagina } from '@/components/layout/EncabezadoPagina'
import { Alerta } from '@/components/ui/Alerta'
import { Boton } from '@/components/ui/Boton'
import { Campo } from '@/components/ui/Campo'
import { DialogoConfirmacion } from '@/components/ui/DialogoConfirmacion'
import { FilasEsqueleto } from '@/components/ui/Esqueleto'
import { EstadoVacio } from '@/components/ui/EstadoVacio'
import { IconoTurnos } from '@/components/ui/Iconos'
import { useAvisos } from '@/context/avisos'
import { ConPerfil } from '@/context/SesionContext'
import { useDatos } from '@/hooks/useDatos'
import { useTitulo } from '@/hooks/useTitulo'
import { servicios } from '@/services'
import type { AsignacionTurno, DatosFeriado, Feriado, FiltroEstadoHorario } from '@/types/horariosTrabajador'
import { describirError, type ErrorUi } from '@/utils/errores'
import { hoyEnLima } from '@/utils/fechas'

type Seccion = 'asignaciones' | 'feriados'
const ESTADOS: Array<{ valor: FiltroEstadoHorario; texto: string }> = [
  { valor: 'todos', texto: 'Todos' },
  { valor: 'A', texto: 'Activos' },
  { valor: 'I', texto: 'Inactivos' },
]
const CLASE_CONTROL = 'h-11 w-full rounded-md border border-borde-fuerte bg-white px-3 text-sm text-tinta shadow-sm focus-visible:border-petroleo-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-petroleo-600/20'

function EstadoError({ error, reintentar }: { error: ErrorUi; reintentar: () => void }) {
  return (
    <Alerta tono="error" titulo={error.titulo} etiqueta={error.codigo ?? undefined} acciones={<Boton variante="secundario" tamano="sm" onClick={reintentar}>Reintentar</Boton>}>
      {error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}
    </Alerta>
  )
}

function ContenidoHorarios({ esRrhh }: { esRrhh: boolean }) {
  const { avisar } = useAvisos()
  const [seccion, setSeccion] = useState<Seccion>('asignaciones')
  const [filtro, setFiltro] = useState<FiltroEstadoHorario>('todos')
  const [trabajadorId, setTrabajadorId] = useState('')
  const [turnoId, setTurnoId] = useState('')
  const [fechaInicio, setFechaInicio] = useState(hoyEnLima())
  const [fechaFin, setFechaFin] = useState('')
  const [datosFeriado, setDatosFeriado] = useState<DatosFeriado>({ fecha: hoyEnLima(), descripcion: '', establecimientoId: null })
  const [feriadoEditando, setFeriadoEditando] = useState<number | null>(null)
  const [feriadoABaja, setFeriadoABaja] = useState<Feriado | null>(null)
  const [asignacionACerrar, setAsignacionACerrar] = useState<AsignacionTurno | null>(null)
  const [guardando, setGuardando] = useState(false)
  const [errorAccion, setErrorAccion] = useState<ErrorUi | null>(null)
  const [errorFormulario, setErrorFormulario] = useState<ErrorUi | null>(null)

  const trabajadores = useDatos((senal) => servicios.trabajadores.listar(senal), [], { accion: 'cargar trabajadores' })
  const turnos = useDatos((senal) => servicios.turnos.listar('A', senal), [], { accion: 'cargar turnos activos' })
  const sedes = useDatos((senal) => servicios.dispositivos.listarSedes(senal), [], { accion: 'cargar sedes' })
  const asignaciones = useDatos((senal) => servicios.horariosTrabajador.listarAsignaciones(filtro, senal), [filtro], { accion: 'cargar el historial de asignaciones' })
  const feriados = useDatos((senal) => servicios.horariosTrabajador.listarFeriados(filtro, senal), [filtro], { accion: 'cargar feriados' })

  function reiniciarFeriado() {
    setDatosFeriado({ fecha: hoyEnLima(), descripcion: '', establecimientoId: null })
    setFeriadoEditando(null)
    setErrorFormulario(null)
  }

  async function guardarAsignacion(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!trabajadorId || !turnoId || !fechaInicio) {
      setErrorFormulario(describirError(new Error('Elige un trabajador, un turno y la fecha de inicio.'), 'validar la asignación'))
      return
    }
    if (fechaFin && fechaFin < fechaInicio) {
      setErrorFormulario(describirError(new Error('La fecha de fin no puede ser anterior a la fecha de inicio.'), 'validar la asignación'))
      return
    }
    setGuardando(true)
    setErrorFormulario(null)
    try {
      const nueva = await servicios.horariosTrabajador.crearAsignacion({
        trabajadorId: Number(trabajadorId),
        turnoId: Number(turnoId),
        fechaInicio,
        fechaFin: fechaFin || null,
      })
      avisar({ tono: 'exito', titulo: 'Turno asignado', detalle: `${nueva.trabajadorNombre ?? 'El trabajador'} quedó asignado a «${nueva.turnoNombre}».` })
      setFechaFin('')
      asignaciones.recargar()
    } catch (error) {
      setErrorFormulario(describirError(error, 'crear la asignación'))
    } finally {
      setGuardando(false)
    }
  }

  async function guardarFeriado(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!datosFeriado.fecha || !datosFeriado.descripcion.trim()) {
      setErrorFormulario(describirError(new Error('Completa la fecha y la descripción del feriado.'), 'validar el feriado'))
      return
    }
    setGuardando(true)
    setErrorFormulario(null)
    try {
      if (feriadoEditando === null) {
        await servicios.horariosTrabajador.crearFeriado(datosFeriado)
        avisar({ tono: 'exito', titulo: 'Feriado registrado', detalle: 'El feriado quedó guardado.' })
      } else {
        await servicios.horariosTrabajador.actualizarFeriado(feriadoEditando, datosFeriado)
        avisar({ tono: 'exito', titulo: 'Feriado actualizado', detalle: 'Los cambios quedaron guardados.' })
      }
      reiniciarFeriado()
      feriados.recargar()
    } catch (error) {
      setErrorFormulario(describirError(error, feriadoEditando === null ? 'crear el feriado' : 'editar el feriado'))
    } finally {
      setGuardando(false)
    }
  }

  async function confirmarBajaFeriado() {
    if (!feriadoABaja) return
    setGuardando(true)
    setErrorAccion(null)
    try {
      await servicios.horariosTrabajador.darDeBajaFeriado(feriadoABaja.id)
      avisar({ tono: 'exito', titulo: 'Feriado eliminado', detalle: `«${feriadoABaja.descripcion}» quedó inactivo.` })
      setFeriadoABaja(null)
      feriados.recargar()
    } catch (error) {
      setErrorAccion(describirError(error, 'eliminar el feriado'))
    } finally {
      setGuardando(false)
    }
  }

  async function confirmarCierreAsignacion() {
    if (!asignacionACerrar) return
    setGuardando(true)
    setErrorAccion(null)
    try {
      await servicios.horariosTrabajador.cerrarAsignacion(asignacionACerrar.id, hoyEnLima())
      avisar({ tono: 'exito', titulo: 'Vigencia finalizada', detalle: `Se conservó el historial de «${asignacionACerrar.trabajadorNombre ?? 'trabajador'}».` })
      setAsignacionACerrar(null)
      asignaciones.recargar()
    } catch (error) {
      setErrorAccion(describirError(error, 'finalizar la asignación'))
    } finally {
      setGuardando(false)
    }
  }

  function editarFeriado(feriado: Feriado) {
    setFeriadoEditando(feriado.id)
    setDatosFeriado({ fecha: feriado.fecha, descripcion: feriado.descripcion, establecimientoId: feriado.establecimientoId })
    setErrorFormulario(null)
  }

  return (
    <div className="space-y-5">
      <div role="tablist" aria-label="Gestión de horarios" className="flex flex-wrap gap-2">
        {(['asignaciones', 'feriados'] as const).map((valor) => (
          <button key={valor} type="button" role="tab" aria-selected={seccion === valor} onClick={() => { setSeccion(valor); setErrorFormulario(null) }} className={`rounded-full px-4 py-2 text-sm font-medium ${seccion === valor ? 'bg-petroleo-700 text-white' : 'bg-white text-tinta ring-1 ring-borde hover:bg-niebla'}`}>
            {valor === 'asignaciones' ? 'Asignación de turnos' : 'Feriados'}
          </button>
        ))}
      </div>

      {seccion === 'asignaciones' ? (
        <>
          <section className="rounded-lg border border-borde bg-white p-4 sm:p-5">
            <h2 className="text-base font-semibold text-tinta">Asignar un turno</h2>
            <p className="mt-1 text-sm text-tinta-suave">El sistema conserva la asignación anterior como historial si cambia el turno del trabajador.</p>
            {!esRrhh && <Alerta className="mt-4" tono="aviso" titulo="Acceso de solo lectura">Solo RR. HH. puede crear o cambiar asignaciones.</Alerta>}
            {errorFormulario && <div className="mt-4"><EstadoError error={errorFormulario} reintentar={() => setErrorFormulario(null)} /></div>}
            {trabajadores.error && <div className="mt-4"><EstadoError error={trabajadores.error} reintentar={trabajadores.recargar} /></div>}
            {turnos.error && <div className="mt-4"><EstadoError error={turnos.error} reintentar={turnos.recargar} /></div>}
            <form className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5" onSubmit={guardarAsignacion}>
              <Campo id="asig-trabajador" etiqueta="Trabajador" obligatorio>
                {(attrs) => <select {...attrs} className={CLASE_CONTROL} value={trabajadorId} onChange={(e) => setTrabajadorId(e.target.value)} disabled={!esRrhh || trabajadores.cargando}>
                  <option value="">Selecciona…</option>{(trabajadores.datos ?? []).map((t) => <option key={t.id} value={t.id}>{t.nombre}</option>)}
                </select>}
              </Campo>
              <Campo id="asig-turno" etiqueta="Turno activo" obligatorio>
                {(attrs) => <select {...attrs} className={CLASE_CONTROL} value={turnoId} onChange={(e) => setTurnoId(e.target.value)} disabled={!esRrhh || turnos.cargando}>
                  <option value="">Selecciona…</option>{(turnos.datos ?? []).map((t) => <option key={t.id} value={t.id}>{t.nombre} ({t.horaEntrada}–{t.horaSalida})</option>)}
                </select>}
              </Campo>
              <Campo id="asig-inicio" etiqueta="Fecha de inicio" obligatorio>
                {(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" value={fechaInicio} onChange={(e) => setFechaInicio(e.target.value)} disabled={!esRrhh} />}
              </Campo>
              <Campo id="asig-fin" etiqueta="Fecha de fin" ayuda="Déjala vacía si sigue vigente.">
                {(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" min={fechaInicio} value={fechaFin} onChange={(e) => setFechaFin(e.target.value)} disabled={!esRrhh} />}
              </Campo>
              <div className="flex items-end"><Boton type="submit" cargando={guardando} disabled={!esRrhh}>Asignar turno</Boton></div>
            </form>
          </section>

          <section aria-label="Historial de asignaciones" className="overflow-hidden rounded-lg border border-borde bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borde px-4 py-3 sm:px-5">
              <h2 className="font-semibold text-tinta">Historial de asignaciones</h2>
              <div className="flex gap-1 rounded-md bg-niebla p-0.5">{ESTADOS.map(({ valor, texto }) => <button key={valor} type="button" aria-pressed={filtro === valor} onClick={() => setFiltro(valor)} className={`rounded px-3 py-1.5 text-sm ${filtro === valor ? 'bg-white font-medium text-petroleo-800 shadow-sm' : 'text-tinta-suave'}`}>{texto}</button>)}</div>
            </div>
            {asignaciones.error ? <div className="p-4"><EstadoError error={asignaciones.error} reintentar={asignaciones.recargar} /></div> : asignaciones.datos === null ? <FilasEsqueleto filas={4} columnas={5} /> : asignaciones.datos.length === 0 ? <EstadoVacio icono={<IconoTurnos />} titulo="No hay asignaciones" descripcion="Las asignaciones nuevas y anteriores aparecerán aquí." /> : (
              <div className="overflow-x-auto"><table className="min-w-full divide-y divide-borde text-sm"><thead className="bg-niebla text-left text-xs uppercase tracking-wide text-tinta-suave"><tr><th className="px-4 py-3">Trabajador</th><th className="px-4 py-3">Turno</th><th className="px-4 py-3">Vigencia</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3">Acción</th></tr></thead><tbody className="divide-y divide-borde">{asignaciones.datos.map((item) => <tr key={item.id}><td className="whitespace-nowrap px-4 py-3 font-medium text-tinta">{item.trabajadorNombre ?? `Trabajador ${item.trabajadorId}`}</td><td className="whitespace-nowrap px-4 py-3">{item.turnoNombre}<span className="block text-xs text-tinta-suave">{item.horaEntrada ?? '—'} – {item.horaSalida ?? '—'}</span></td><td className="whitespace-nowrap px-4 py-3">{item.fechaInicio} – {item.fechaFin ?? 'Sin fecha fin'}</td><td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-xs font-medium ${item.estado === 'A' ? 'bg-verde-50 text-verde-700' : 'bg-niebla text-tinta-suave'}`}>{item.estado === 'A' ? 'Registrada' : 'Inactiva'}</span></td><td className="px-4 py-3">{esRrhh && !item.fechaFin && item.fechaInicio <= hoyEnLima() ? <Boton variante="secundario" tamano="sm" onClick={() => setAsignacionACerrar(item)}>Finalizar hoy</Boton> : <span className="text-tinta-suave">—</span>}</td></tr>)}</tbody></table></div>
            )}
          </section>
        </>
      ) : (
        <>
          <section className="rounded-lg border border-borde bg-white p-4 sm:p-5">
            <h2 className="text-base font-semibold text-tinta">{feriadoEditando === null ? 'Registrar un feriado' : 'Editar feriado'}</h2>
            <p className="mt-1 text-sm text-tinta-suave">Los feriados pueden ser generales para la empresa o aplicarse a una sede.</p>
            {errorFormulario && <div className="mt-4"><EstadoError error={errorFormulario} reintentar={() => setErrorFormulario(null)} /></div>}
            {sedes.error && <div className="mt-4"><EstadoError error={sedes.error} reintentar={sedes.recargar} /></div>}
            <form className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4" onSubmit={guardarFeriado}>
              <Campo id="feriado-fecha" etiqueta="Fecha" obligatorio>
                {(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" value={datosFeriado.fecha} onChange={(e) => setDatosFeriado((d) => ({ ...d, fecha: e.target.value }))} disabled={!esRrhh} />}
              </Campo>
              <Campo id="feriado-descripcion" etiqueta="Nombre o motivo" obligatorio>
                {(attrs) => <input {...attrs} className={CLASE_CONTROL} maxLength={150} value={datosFeriado.descripcion} onChange={(e) => setDatosFeriado((d) => ({ ...d, descripcion: e.target.value }))} disabled={!esRrhh} placeholder="Ej. Feriado regional" />}
              </Campo>
              <Campo id="feriado-sede" etiqueta="Alcance" ayuda="Sin sede, aplica a toda la empresa.">
                {(attrs) => <select {...attrs} className={CLASE_CONTROL} value={datosFeriado.establecimientoId ?? ''} onChange={(e) => setDatosFeriado((d) => ({ ...d, establecimientoId: e.target.value ? Number(e.target.value) : null }))} disabled={!esRrhh || sedes.cargando}>
                  <option value="">Toda la empresa</option>{(sedes.datos ?? []).map((sede) => <option key={sede.id} value={sede.id}>{sede.nombre}</option>)}
                </select>}
              </Campo>
              <div className="flex items-end gap-2"><Boton type="submit" cargando={guardando} disabled={!esRrhh}>{feriadoEditando === null ? 'Guardar feriado' : 'Guardar cambios'}</Boton>{feriadoEditando !== null && <Boton variante="secundario" onClick={reiniciarFeriado}>Cancelar</Boton>}</div>
            </form>
            {!esRrhh && <Alerta className="mt-4" tono="aviso" titulo="Acceso de solo lectura">Solo RR. HH. puede crear, editar o eliminar feriados.</Alerta>}
          </section>

          <section aria-label="Feriados registrados" className="overflow-hidden rounded-lg border border-borde bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borde px-4 py-3 sm:px-5"><h2 className="font-semibold text-tinta">Feriados registrados</h2><div className="flex gap-1 rounded-md bg-niebla p-0.5">{ESTADOS.map(({ valor, texto }) => <button key={valor} type="button" aria-pressed={filtro === valor} onClick={() => setFiltro(valor)} className={`rounded px-3 py-1.5 text-sm ${filtro === valor ? 'bg-white font-medium text-petroleo-800 shadow-sm' : 'text-tinta-suave'}`}>{texto}</button>)}</div></div>
            {feriados.error ? <div className="p-4"><EstadoError error={feriados.error} reintentar={feriados.recargar} /></div> : feriados.datos === null ? <FilasEsqueleto filas={4} columnas={4} /> : feriados.datos.length === 0 ? <EstadoVacio icono={<IconoTurnos />} titulo="No hay feriados" descripcion="Registra un feriado para que se considere al calcular la asistencia." /> : <div className="overflow-x-auto"><table className="min-w-full divide-y divide-borde text-sm"><thead className="bg-niebla text-left text-xs uppercase tracking-wide text-tinta-suave"><tr><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Descripción</th><th className="px-4 py-3">Alcance</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3">Acciones</th></tr></thead><tbody className="divide-y divide-borde">{feriados.datos.map((item) => <tr key={item.id}><td className="whitespace-nowrap px-4 py-3">{item.fecha}</td><td className="px-4 py-3 font-medium text-tinta">{item.descripcion}</td><td className="px-4 py-3">{item.establecimientoNombre ?? 'Toda la empresa'}</td><td className="px-4 py-3">{item.estado === 'A' ? 'Activo' : 'Inactivo'}</td><td className="whitespace-nowrap px-4 py-3"><div className="flex gap-2">{esRrhh && item.estado === 'A' && <><Boton variante="secundario" tamano="sm" onClick={() => editarFeriado(item)}>Editar</Boton><Boton variante="peligro" tamano="sm" onClick={() => { setFeriadoABaja(item); setErrorAccion(null) }}>Eliminar</Boton></>}</div></td></tr>)}</tbody></table></div>}
          </section>
        </>
      )}

      {feriadoABaja && <DialogoConfirmacion titulo="¿Eliminar este feriado?" tono="peligro" textoConfirmar="Eliminar feriado" enviando={guardando} error={errorAccion} onConfirmar={confirmarBajaFeriado} onCancelar={() => { setFeriadoABaja(null); setErrorAccion(null) }} descripcion={<p>El feriado <strong className="text-tinta">«{feriadoABaja.descripcion}»</strong> se marcará como inactivo y dejará de aplicarse a nuevos cálculos.</p>} />}
      {asignacionACerrar && <DialogoConfirmacion titulo="¿Finalizar esta asignación hoy?" tono="peligro" textoConfirmar="Finalizar vigencia" enviando={guardando} error={errorAccion} onConfirmar={confirmarCierreAsignacion} onCancelar={() => { setAsignacionACerrar(null); setErrorAccion(null) }} descripcion={<p>Se cerrará la vigencia de <strong className="text-tinta">{asignacionACerrar.trabajadorNombre}</strong> para el turno <strong className="text-tinta">{asignacionACerrar.turnoNombre}</strong>. El registro permanecerá en el historial.</p>} />}
    </div>
  )
}

export function PaginaHorariosTrabajador() {
  useTitulo('Asignaciones y feriados')
  return <><EncabezadoPagina titulo="Asignaciones y feriados" descripcion="Asigna turnos a cada trabajador, conserva el historial y administra feriados generales o por sede." /><ConPerfil>{(perfil) => <ContenidoHorarios esRrhh={perfil.esRrhh} />}</ConPerfil></>
}
