import { useState, type FormEvent } from 'react'
import { EncabezadoPagina } from '@/components/layout/EncabezadoPagina'
import { Alerta } from '@/components/ui/Alerta'
import { Boton } from '@/components/ui/Boton'
import { Campo } from '@/components/ui/Campo'
import { claseControl } from '@/components/ui/claseControl'
import { EstadoVacio } from '@/components/ui/EstadoVacio'
import { ConPerfil } from '@/context/SesionContext'
import { useAvisos } from '@/context/avisos'
import { useDatos } from '@/hooks/useDatos'
import { useTitulo } from '@/hooks/useTitulo'
import { esModoDemo } from '@/config/entorno'
import { servicios } from '@/services'
import type { PerfilSesion } from '@/types/comun'
import type { AccionFlujo, EstadoFlujo, HoraExtra, SolicitudPermiso } from '@/types/correcciones'
import { describirError, type ErrorUi } from '@/utils/errores'
import { hoyEnLima } from '@/utils/fechas'

type PestañaBandeja = 'permisos' | 'horas-extra'
type FiltroEstado = 'todos' | EstadoFlujo

const ESTADOS: Record<EstadoFlujo, string> = {
  PEN: 'Pendiente',
  APR: 'Aprobado',
  REC: 'Rechazado',
  ANU: 'Anulado',
}

const ETIQUETAS_ERROR = {
  trabajador: 'Trabajador',
  tipo_permiso: 'Tipo de permiso',
  fecha_inicio: 'Fecha de inicio',
  fecha_fin: 'Fecha de fin',
  fecha_hora: 'Fecha y hora',
  fecha: 'Fecha',
  motivo: 'Motivo',
  sustento_ref: 'Sustento',
  minutos: 'Minutos',
}

function fechaLocal(): string {
  return hoyEnLima()
}

function fechaHoraLocal(): string {
  const partes = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Lima',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date())
  const valor = Object.fromEntries(partes.map(({ type, value }) => [type, value]))
  return `${valor.year}-${valor.month}-${valor.day}T${valor.hour}:${valor.minute}`
}

function aIsoLima(valor: string): string {
  return new Date(`${valor}:00-05:00`).toISOString()
}

function fechaVisible(valor: string): string {
  const [anio, mes, dia] = valor.split('-')
  return `${dia}/${mes}/${anio}`
}

function duracion(minutos: number): string {
  const horas = Math.floor(minutos / 60)
  const resto = minutos % 60
  if (horas === 0) return `${resto} min`
  if (resto === 0) return `${horas} h`
  return `${horas} h ${resto} min`
}

function EtiquetaEstado({ estado }: { estado: EstadoFlujo }) {
  const colores: Record<EstadoFlujo, string> = {
    PEN: 'bg-ambar-100 text-ambar-800',
    APR: 'bg-verde-100 text-verde-800',
    REC: 'bg-rojo-100 text-rojo-700',
    ANU: 'bg-niebla text-tinta-suave',
  }
  return <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${colores[estado]}`}>{ESTADOS[estado]}</span>
}

function PanelModoApi() {
  return (
    <div className="space-y-5">
      <EncabezadoPagina
        titulo="Permisos y correcciones"
        descripcion="Solicita permisos y horas extra, registra correcciones y revisa las aprobaciones."
      />
      <Alerta tono="info" titulo="Esta sección requiere el modo API">
        <p>Configura <code>VITE_API_MODE=api</code> en <code>frontend/.env.local</code> y reinicia el servidor para usar los endpoints de HU-06.</p>
      </Alerta>
    </div>
  )
}

function SelectorTrabajador({
  perfil,
  trabajadores,
  id,
  valor,
  onChange,
}: {
  perfil: PerfilSesion
  trabajadores: { id: number; nombre: string }[] | null
  id: string
  valor: string
  onChange: (valor: string) => void
}) {
  if (!perfil.esRrhh) {
    return (
      <div className="rounded-md bg-niebla px-3 py-2.5 text-sm text-tinta-suave">
        Trabajador: <span className="font-medium text-tinta">{perfil.nombre}</span>
      </div>
    )
  }
  return (
    <Campo id={id} etiqueta="Trabajador" obligatorio>
      {(atributos) => (
        <select {...atributos} className={`${claseControl()} h-11`} value={valor} onChange={(evento) => onChange(evento.target.value)} required>
          <option value="">Selecciona un trabajador</option>
          {(trabajadores ?? []).map((trabajador) => (
            <option key={trabajador.id} value={trabajador.id}>{trabajador.nombre}</option>
          ))}
        </select>
      )}
    </Campo>
  )
}

function ContenidoCorrecciones({ perfil }: { perfil: PerfilSesion }) {
  const { avisar } = useAvisos()
  const catalogo = useDatos((senal) => servicios.correcciones.listarTiposPermiso(senal), [], { accion: 'cargar los tipos de permiso' })
  const trabajadores = useDatos(
    (senal) => (perfil.esRrhh ? servicios.trabajadores.listar(senal) : Promise.resolve([])),
    [perfil.esRrhh],
    { accion: 'cargar los trabajadores' },
  )
  const solicitudes = useDatos((senal) => servicios.correcciones.listarSolicitudes(senal), [], { accion: 'cargar las solicitudes' })
  const horasExtra = useDatos((senal) => servicios.correcciones.listarHorasExtra(senal), [], { accion: 'cargar las horas extra' })

  const [tipoPermiso, setTipoPermiso] = useState('')
  const [fechaInicio, setFechaInicio] = useState(fechaLocal)
  const [fechaFin, setFechaFin] = useState(fechaLocal)
  const [motivoPermiso, setMotivoPermiso] = useState('')
  const [sustentoRef, setSustentoRef] = useState('')
  const [trabajadorPermiso, setTrabajadorPermiso] = useState(perfil.esRrhh ? '' : String(perfil.trabajadorId))
  const [errorPermiso, setErrorPermiso] = useState<ErrorUi | null>(null)
  const [enviandoPermiso, setEnviandoPermiso] = useState(false)

  const [fechaExtra, setFechaExtra] = useState(fechaLocal)
  const [minutosExtra, setMinutosExtra] = useState('60')
  const [motivoExtra, setMotivoExtra] = useState('')
  const [trabajadorExtra, setTrabajadorExtra] = useState(perfil.esRrhh ? '' : String(perfil.trabajadorId))
  const [errorExtra, setErrorExtra] = useState<ErrorUi | null>(null)
  const [enviandoExtra, setEnviandoExtra] = useState(false)

  const [tipoMarcacion, setTipoMarcacion] = useState<'ENT' | 'SAL' | 'IRF' | 'FRF'>('ENT')
  const [fechaHoraManual, setFechaHoraManual] = useState(fechaHoraLocal)
  const [motivoManual, setMotivoManual] = useState('')
  const [trabajadorManual, setTrabajadorManual] = useState(perfil.esRrhh ? '' : String(perfil.trabajadorId))
  const [errorManual, setErrorManual] = useState<ErrorUi | null>(null)
  const [enviandoManual, setEnviandoManual] = useState(false)

  const [pestana, setPestana] = useState<PestañaBandeja>('permisos')
  const [filtroEstado, setFiltroEstado] = useState<FiltroEstado>('todos')
  const [accionando, setAccionando] = useState<string | null>(null)
  const [errorAccion, setErrorAccion] = useState<ErrorUi | null>(null)

  const tipoSeleccionado = catalogo.datos?.find((tipo) => tipo.codigo === tipoPermiso)

  async function enviarSolicitud(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setErrorPermiso(null)
    if (!tipoPermiso) {
      setErrorPermiso({ titulo: 'No se pudo crear la solicitud', mensajes: ['Selecciona un tipo de permiso.'], porCampo: {}, estado: null, codigo: null, reintentable: false })
      return
    }
    if (fechaFin < fechaInicio) {
      setErrorPermiso({ titulo: 'No se pudo crear la solicitud', mensajes: ['La fecha de fin debe ser igual o posterior a la fecha de inicio.'], porCampo: {}, estado: null, codigo: null, reintentable: false })
      return
    }
    if (tipoSeleccionado?.requiereSustento && !sustentoRef.trim()) {
      setErrorPermiso({ titulo: 'No se pudo crear la solicitud', mensajes: ['Este tipo de permiso requiere una referencia de sustento.'], porCampo: {}, estado: null, codigo: null, reintentable: false })
      return
    }
    setEnviandoPermiso(true)
    try {
      await servicios.correcciones.crearSolicitud({
        trabajadorId: perfil.esRrhh ? Number(trabajadorPermiso) : perfil.trabajadorId,
        tipoPermiso,
        fechaInicio,
        fechaFin,
        motivo: motivoPermiso.trim(),
        sustentoRef: sustentoRef.trim() || undefined,
      })
      setMotivoPermiso('')
      setSustentoRef('')
      solicitudes.recargar()
      avisar({ tono: 'exito', titulo: 'Solicitud enviada', detalle: 'Quedó pendiente de revisión.' })
    } catch (error) {
      setErrorPermiso(describirError(error, 'enviar la solicitud', { etiquetasCampo: ETIQUETAS_ERROR }))
    } finally {
      setEnviandoPermiso(false)
    }
  }

  async function enviarHoraExtra(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setErrorExtra(null)
    const minutos = Number(minutosExtra)
    if (!Number.isInteger(minutos) || minutos < 1 || minutos > 1440) {
      setErrorExtra({ titulo: 'No se pudo solicitar la hora extra', mensajes: ['Indica entre 1 y 1440 minutos.'], porCampo: {}, estado: null, codigo: null, reintentable: false })
      return
    }
    setEnviandoExtra(true)
    try {
      await servicios.correcciones.crearHoraExtra({
        trabajadorId: perfil.esRrhh ? Number(trabajadorExtra) : perfil.trabajadorId,
        fecha: fechaExtra,
        minutos,
        motivo: motivoExtra.trim(),
      })
      setMotivoExtra('')
      horasExtra.recargar()
      avisar({ tono: 'exito', titulo: 'Solicitud de horas extra enviada', detalle: 'Quedó pendiente de revisión.' })
    } catch (error) {
      setErrorExtra(describirError(error, 'solicitar las horas extra', { etiquetasCampo: ETIQUETAS_ERROR }))
    } finally {
      setEnviandoExtra(false)
    }
  }

  async function enviarMarcacionManual(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setErrorManual(null)
    setEnviandoManual(true)
    try {
      await servicios.correcciones.registrarMarcacionManual({
        trabajadorId: Number(trabajadorManual),
        tipoMarcacion,
        fechaHora: aIsoLima(fechaHoraManual),
        motivo: motivoManual.trim(),
      })
      setMotivoManual('')
      avisar({ tono: 'exito', titulo: 'Marcación manual registrada', detalle: 'La marcación original se conserva y se registra el cambio en la bitácora.' })
    } catch (error) {
      setErrorManual(describirError(error, 'registrar la marcación manual', { etiquetasCampo: ETIQUETAS_ERROR }))
    } finally {
      setEnviandoManual(false)
    }
  }

  async function resolverPermiso(solicitud: SolicitudPermiso, accion: AccionFlujo) {
    const nombre = accion === 'aprobar' ? 'aprobar' : accion === 'rechazar' ? 'rechazar' : 'anular'
    if (!window.confirm(`¿Quieres ${nombre} la solicitud de ${solicitud.trabajadorNombre ?? `trabajador ${solicitud.trabajadorId}`}?`)) return
    setAccionando(`permiso-${solicitud.id}`)
    setErrorAccion(null)
    try {
      await servicios.correcciones.resolverSolicitud(solicitud.id, accion)
      solicitudes.recargar()
      avisar({ tono: 'exito', titulo: `Solicitud ${accion === 'aprobar' ? 'aprobada' : accion === 'rechazar' ? 'rechazada' : 'anulada'}` })
    } catch (error) {
      setErrorAccion(describirError(error, `${nombre} la solicitud`))
    } finally {
      setAccionando(null)
    }
  }

  async function resolverHora(registro: HoraExtra, accion: AccionFlujo) {
    const nombre = accion === 'aprobar' ? 'aprobar' : accion === 'rechazar' ? 'rechazar' : 'anular'
    if (!window.confirm(`¿Quieres ${nombre} las horas extra de ${registro.trabajadorNombre ?? `trabajador ${registro.trabajadorId}`}?`)) return
    setAccionando(`hora-${registro.id}`)
    setErrorAccion(null)
    try {
      await servicios.correcciones.resolverHoraExtra(registro.id, accion)
      horasExtra.recargar()
      avisar({ tono: 'exito', titulo: `Horas extra ${accion === 'aprobar' ? 'aprobadas' : accion === 'rechazar' ? 'rechazadas' : 'anuladas'}` })
    } catch (error) {
      setErrorAccion(describirError(error, `${nombre} las horas extra`))
    } finally {
      setAccionando(null)
    }
  }

  const solicitudesVisibles = (solicitudes.datos ?? []).filter((item) => filtroEstado === 'todos' || item.estado === filtroEstado)
  const horasVisibles = (horasExtra.datos ?? []).filter((item) => filtroEstado === 'todos' || item.estado === filtroEstado)

  return (
    <div className="space-y-8">
      <EncabezadoPagina
        titulo="Permisos y correcciones"
        descripcion="Solicita permisos y horas extra, registra correcciones y revisa las aprobaciones pendientes."
      />

      {trabajadores.error && perfil.esRrhh && (
        <Alerta tono="error" titulo={trabajadores.error.titulo} etiqueta={trabajadores.error.codigo ?? undefined}>
          {trabajadores.error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}
        </Alerta>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="rounded-xl border border-borde bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-5">
            <h2 className="text-lg font-semibold text-tinta">Solicitar permiso</h2>
            <p className="mt-1 text-sm text-tinta-suave">Vacaciones, licencias y otros permisos comienzan pendientes.</p>
          </div>
          {errorPermiso && <Alerta tono="error" titulo={errorPermiso.titulo} etiqueta={errorPermiso.codigo ?? undefined} className="mb-4">{errorPermiso.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}
          {catalogo.error && <Alerta tono="error" titulo={catalogo.error.titulo} etiqueta={catalogo.error.codigo ?? undefined} className="mb-4">{catalogo.error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}
          <form onSubmit={enviarSolicitud} className="space-y-4">
            <SelectorTrabajador perfil={perfil} trabajadores={trabajadores.datos} id="permiso-trabajador" valor={trabajadorPermiso} onChange={setTrabajadorPermiso} />
            <Campo id="permiso-tipo" etiqueta="Tipo de permiso" obligatorio ayuda={tipoSeleccionado?.requiereSustento ? 'Este permiso requiere una referencia de sustento.' : undefined}>
              {(atributos) => (
                <select {...atributos} className={`${claseControl()} h-11`} value={tipoPermiso} onChange={(evento) => setTipoPermiso(evento.target.value)} required>
                  <option value="">Selecciona un tipo</option>
                  {(catalogo.datos ?? []).map((tipo) => <option key={tipo.codigo} value={tipo.codigo}>{tipo.descripcion}</option>)}
                </select>
              )}
            </Campo>
            <div className="grid gap-4 sm:grid-cols-2">
              <Campo id="permiso-desde" etiqueta="Desde" obligatorio>
                {(atributos) => <input {...atributos} className={`${claseControl()} h-11`} type="date" value={fechaInicio} onChange={(evento) => setFechaInicio(evento.target.value)} required />}
              </Campo>
              <Campo id="permiso-hasta" etiqueta="Hasta" obligatorio>
                {(atributos) => <input {...atributos} className={`${claseControl()} h-11`} type="date" min={fechaInicio} value={fechaFin} onChange={(evento) => setFechaFin(evento.target.value)} required />}
              </Campo>
            </div>
            <Campo id="permiso-motivo" etiqueta="Motivo" obligatorio>
              {(atributos) => <textarea {...atributos} className={`${claseControl()} min-h-20 py-2.5`} maxLength={500} value={motivoPermiso} onChange={(evento) => setMotivoPermiso(evento.target.value)} required />}
            </Campo>
            {tipoSeleccionado?.requiereSustento && (
              <Campo id="permiso-sustento" etiqueta="Referencia del sustento" obligatorio ayuda="Escribe el código o referencia del documento; no adjuntes datos sensibles aquí.">
                {(atributos) => <input {...atributos} className={`${claseControl()} h-11`} maxLength={200} value={sustentoRef} onChange={(evento) => setSustentoRef(evento.target.value)} required />}
              </Campo>
            )}
            <Boton type="submit" cargando={enviandoPermiso} disabled={catalogo.cargando || (perfil.esRrhh && !trabajadorPermiso)}>Enviar solicitud</Boton>
          </form>
        </section>

        <section className="rounded-xl border border-borde bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-5">
            <h2 className="text-lg font-semibold text-tinta">Solicitar horas extra</h2>
            <p className="mt-1 text-sm text-tinta-suave">El tiempo solo se suma a la asistencia después de ser aprobado.</p>
          </div>
          {errorExtra && <Alerta tono="error" titulo={errorExtra.titulo} etiqueta={errorExtra.codigo ?? undefined} className="mb-4">{errorExtra.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}
          <form onSubmit={enviarHoraExtra} className="space-y-4">
            <SelectorTrabajador perfil={perfil} trabajadores={trabajadores.datos} id="extra-trabajador" valor={trabajadorExtra} onChange={setTrabajadorExtra} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Campo id="extra-fecha" etiqueta="Fecha" obligatorio>
                {(atributos) => <input {...atributos} className={`${claseControl()} h-11`} type="date" value={fechaExtra} onChange={(evento) => setFechaExtra(evento.target.value)} required />}
              </Campo>
              <Campo id="extra-minutos" etiqueta="Minutos" obligatorio ayuda="Entre 1 y 1440 minutos.">
                {(atributos) => <input {...atributos} className={`${claseControl()} h-11`} type="number" min={1} max={1440} step={1} value={minutosExtra} onChange={(evento) => setMinutosExtra(evento.target.value)} required />}
              </Campo>
            </div>
            <Campo id="extra-motivo" etiqueta="Motivo" obligatorio>
              {(atributos) => <textarea {...atributos} className={`${claseControl()} min-h-20 py-2.5`} maxLength={300} value={motivoExtra} onChange={(evento) => setMotivoExtra(evento.target.value)} required />}
            </Campo>
            <Boton type="submit" cargando={enviandoExtra} disabled={perfil.esRrhh && !trabajadorExtra}>Enviar solicitud</Boton>
          </form>
        </section>
      </div>

      {perfil.esRrhh && (
        <section className="rounded-xl border border-borde bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-5">
            <h2 className="text-lg font-semibold text-tinta">Registrar marcación manual</h2>
            <p className="mt-1 text-sm text-tinta-suave">Agrega una marcación por contingencia sin borrar ni editar la original. El motivo queda en la bitácora.</p>
          </div>
          {errorManual && <Alerta tono="error" titulo={errorManual.titulo} etiqueta={errorManual.codigo ?? undefined} className="mb-4">{errorManual.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}
          <form onSubmit={enviarMarcacionManual} className="grid gap-4 md:grid-cols-2">
            <SelectorTrabajador perfil={perfil} trabajadores={trabajadores.datos} id="manual-trabajador" valor={trabajadorManual} onChange={setTrabajadorManual} />
            <Campo id="manual-tipo" etiqueta="Tipo de marcación" obligatorio>
              {(atributos) => (
                <select {...atributos} className={`${claseControl()} h-11`} value={tipoMarcacion} onChange={(evento) => setTipoMarcacion(evento.target.value as typeof tipoMarcacion)}>
                  <option value="ENT">Entrada</option>
                  <option value="SAL">Salida</option>
                  <option value="IRF">Inicio de refrigerio</option>
                  <option value="FRF">Fin de refrigerio</option>
                </select>
              )}
            </Campo>
            <Campo id="manual-fecha-hora" etiqueta="Fecha y hora" obligatorio ayuda="Se interpreta en hora de Lima.">
              {(atributos) => <input {...atributos} className={`${claseControl()} h-11`} type="datetime-local" value={fechaHoraManual} onChange={(evento) => setFechaHoraManual(evento.target.value)} required />}
            </Campo>
            <Campo id="manual-motivo" etiqueta="Motivo" obligatorio>
              {(atributos) => <textarea {...atributos} className={`${claseControl()} min-h-11 py-2.5`} maxLength={200} value={motivoManual} onChange={(evento) => setMotivoManual(evento.target.value)} required />}
            </Campo>
            <div className="md:col-span-2"><Boton type="submit" cargando={enviandoManual} disabled={!trabajadorManual}>Registrar marcación</Boton></div>
          </form>
        </section>
      )}

      <section className="overflow-hidden rounded-xl border border-borde bg-white shadow-sm">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-borde px-5 py-4 sm:px-6">
          <div>
            <h2 className="text-lg font-semibold text-tinta">Solicitudes y aprobaciones</h2>
            <p className="mt-1 text-sm text-tinta-suave">Puedes aprobar o rechazar solicitudes de tu equipo si eres su jefe directo; RR. HH. puede revisar las de su empresa.</p>
          </div>
          <Campo id="filtro-estado" etiqueta="Estado">
            {(atributos) => (
              <select {...atributos} className={`${claseControl()} h-10 min-w-40`} value={filtroEstado} onChange={(evento) => setFiltroEstado(evento.target.value as FiltroEstado)}>
                <option value="todos">Todos</option>
                {(Object.entries(ESTADOS) as [EstadoFlujo, string][]).map(([codigo, nombre]) => <option key={codigo} value={codigo}>{nombre}</option>)}
              </select>
            )}
          </Campo>
        </div>

        <div className="flex gap-2 border-b border-borde px-5 pt-3 sm:px-6" role="tablist" aria-label="Tipo de solicitud">
          <button type="button" role="tab" aria-selected={pestana === 'permisos'} onClick={() => setPestana('permisos')} className={`rounded-t-md px-4 py-2 text-sm font-medium ${pestana === 'permisos' ? 'border-b-2 border-petroleo-700 text-petroleo-800' : 'text-tinta-suave hover:text-tinta'}`}>Permisos ({solicitudesVisibles.length})</button>
          <button type="button" role="tab" aria-selected={pestana === 'horas-extra'} onClick={() => setPestana('horas-extra')} className={`rounded-t-md px-4 py-2 text-sm font-medium ${pestana === 'horas-extra' ? 'border-b-2 border-petroleo-700 text-petroleo-800' : 'text-tinta-suave hover:text-tinta'}`}>Horas extra ({horasVisibles.length})</button>
        </div>

        {errorAccion && <Alerta tono="error" titulo={errorAccion.titulo} etiqueta={errorAccion.codigo ?? undefined} className="m-5">{errorAccion.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}

        {pestana === 'permisos' ? (
          <ListaPermisos
            elementos={solicitudesVisibles}
            cargando={solicitudes.cargando}
            error={solicitudes.error}
            recargar={solicitudes.recargar}
            perfil={perfil}
            accionando={accionando}
            resolver={resolverPermiso}
          />
        ) : (
          <ListaHorasExtra
            elementos={horasVisibles}
            cargando={horasExtra.cargando}
            error={horasExtra.error}
            recargar={horasExtra.recargar}
            perfil={perfil}
            accionando={accionando}
            resolver={resolverHora}
          />
        )}
      </section>
    </div>
  )
}

function ListaPermisos({
  elementos,
  cargando,
  error,
  recargar,
  perfil,
  accionando,
  resolver,
}: {
  elementos: SolicitudPermiso[]
  cargando: boolean
  error: ErrorUi | null
  recargar: () => void
  perfil: PerfilSesion
  accionando: string | null
  resolver: (solicitud: SolicitudPermiso, accion: AccionFlujo) => void
}) {
  if (error) return <Alerta tono="error" titulo={error.titulo} etiqueta={error.codigo ?? undefined} className="m-5">{error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}{error.reintentable && <Boton className="mt-3" variante="secundario" tamano="sm" onClick={recargar}>Reintentar</Boton>}</Alerta>
  if (cargando) return <p className="p-6 text-sm text-tinta-suave">Cargando solicitudes…</p>
  if (elementos.length === 0) return <EstadoVacio icono={<span aria-hidden="true">✓</span>} titulo="No hay solicitudes" descripcion="Cuando se envíe una solicitud de permiso, aparecerá aquí." />
  return (
    <ul className="divide-y divide-borde" role="tabpanel">
      {elementos.map((solicitud) => {
        const propia = solicitud.trabajadorId === perfil.trabajadorId
        const puedeResolver = solicitud.estado === 'PEN' && (!propia || perfil.esRrhh)
        const propiaPendiente = solicitud.estado === 'PEN' && propia
        return (
          <li key={solicitud.id} className="flex flex-col gap-4 px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-semibold text-tinta">{solicitud.tipoPermisoDescripcion}</h3>
                <EtiquetaEstado estado={solicitud.estado} />
              </div>
              <p className="text-sm text-tinta-suave">{solicitud.trabajadorNombre ?? `Trabajador ${solicitud.trabajadorId}`} · {fechaVisible(solicitud.fechaInicio)} al {fechaVisible(solicitud.fechaFin)}</p>
              <p className="text-sm text-tinta">{solicitud.motivo}</p>
              {solicitud.sustentoRef && <p className="text-sm text-tinta-suave">Sustento: {solicitud.sustentoRef}</p>}
              {solicitud.observacionResolucion && <p className="text-sm text-tinta-suave">Respuesta: {solicitud.observacionResolucion}</p>}
            </div>
            {(puedeResolver || propiaPendiente) && (
              <div className="flex shrink-0 flex-wrap gap-2">
                {puedeResolver && <><Boton tamano="sm" cargando={accionando === `permiso-${solicitud.id}`} onClick={() => resolver(solicitud, 'aprobar')}>Aprobar</Boton><Boton tamano="sm" variante="peligro" disabled={accionando === `permiso-${solicitud.id}`} onClick={() => resolver(solicitud, 'rechazar')}>Rechazar</Boton></>}
                {propiaPendiente && <Boton tamano="sm" variante="secundario" disabled={accionando === `permiso-${solicitud.id}`} onClick={() => resolver(solicitud, 'anular')}>Anular solicitud</Boton>}
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function ListaHorasExtra({
  elementos,
  cargando,
  error,
  recargar,
  perfil,
  accionando,
  resolver,
}: {
  elementos: HoraExtra[]
  cargando: boolean
  error: ErrorUi | null
  recargar: () => void
  perfil: PerfilSesion
  accionando: string | null
  resolver: (registro: HoraExtra, accion: AccionFlujo) => void
}) {
  if (error) return <Alerta tono="error" titulo={error.titulo} etiqueta={error.codigo ?? undefined} className="m-5">{error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}{error.reintentable && <Boton className="mt-3" variante="secundario" tamano="sm" onClick={recargar}>Reintentar</Boton>}</Alerta>
  if (cargando) return <p className="p-6 text-sm text-tinta-suave">Cargando solicitudes…</p>
  if (elementos.length === 0) return <EstadoVacio icono={<span aria-hidden="true">◷</span>} titulo="No hay solicitudes" descripcion="Cuando se envíe una solicitud de horas extra, aparecerá aquí." />
  return (
    <ul className="divide-y divide-borde" role="tabpanel">
      {elementos.map((registro) => {
        const propia = registro.trabajadorId === perfil.trabajadorId
        const puedeResolver = registro.estado === 'PEN' && (!propia || perfil.esRrhh)
        const propiaPendiente = registro.estado === 'PEN' && propia
        return (
          <li key={registro.id} className="flex flex-col gap-4 px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-semibold text-tinta">{duracion(registro.minutos)} de horas extra</h3>
                <EtiquetaEstado estado={registro.estado} />
              </div>
              <p className="text-sm text-tinta-suave">{registro.trabajadorNombre ?? `Trabajador ${registro.trabajadorId}`} · {fechaVisible(registro.fecha)}</p>
              <p className="text-sm text-tinta">{registro.motivo}</p>
            </div>
            {(puedeResolver || propiaPendiente) && (
              <div className="flex shrink-0 flex-wrap gap-2">
                {puedeResolver && <><Boton tamano="sm" cargando={accionando === `hora-${registro.id}`} onClick={() => resolver(registro, 'aprobar')}>Aprobar</Boton><Boton tamano="sm" variante="peligro" disabled={accionando === `hora-${registro.id}`} onClick={() => resolver(registro, 'rechazar')}>Rechazar</Boton></>}
                {propiaPendiente && <Boton tamano="sm" variante="secundario" disabled={accionando === `hora-${registro.id}`} onClick={() => resolver(registro, 'anular')}>Anular solicitud</Boton>}
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}

export function PaginaCorrecciones() {
  useTitulo('Permisos y correcciones')
  return <ConPerfil>{(perfil) => (esModoDemo ? <PanelModoApi /> : <ContenidoCorrecciones perfil={perfil} />)}</ConPerfil>
}
