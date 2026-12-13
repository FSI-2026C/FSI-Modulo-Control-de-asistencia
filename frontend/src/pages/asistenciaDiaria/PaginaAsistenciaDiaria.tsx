import { useState, type FormEvent } from 'react'
import { EncabezadoPagina } from '@/components/layout/EncabezadoPagina'
import { Alerta } from '@/components/ui/Alerta'
import { Boton } from '@/components/ui/Boton'
import { Campo } from '@/components/ui/Campo'
import { FilasEsqueleto } from '@/components/ui/Esqueleto'
import { EstadoVacio } from '@/components/ui/EstadoVacio'
import { ConPerfil } from '@/context/SesionContext'
import { useAvisos } from '@/context/avisos'
import { useDatos } from '@/hooks/useDatos'
import { useTitulo } from '@/hooks/useTitulo'
import { servicios } from '@/services'
import type { PerfilSesion } from '@/types/comun'
import { describirError } from '@/utils/errores'
import { formatearFechaIso, hoyEnLima, primerDiaDelMes } from '@/utils/fechas'
import { IconoConsulta, IconoRefrescar } from '@/components/ui/Iconos'

interface ValoresFiltros {
  trabajadorId: string
  desde: string
  hasta: string
  estado: string
}

const CLASE_CONTROL = 'h-11 w-full rounded-md border border-borde-fuerte bg-white px-3 text-sm text-tinta shadow-sm focus-visible:border-petroleo-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-petroleo-600/20'
const ESTADOS = [
  { valor: '', texto: 'Todos los estados' },
  { valor: 'PRE', texto: 'Presente' },
  { valor: 'TAR', texto: 'Tardanza' },
  { valor: 'FAL', texto: 'Falta' },
  { valor: 'FER', texto: 'Feriado' },
  { valor: 'DES', texto: 'Descanso' },
]

function valorEstado(estado: string, descripcion: string): string {
  return descripcion || ({ PRE: 'Presente', TAR: 'Tardanza', FAL: 'Falta', FER: 'Feriado', DES: 'Descanso' }[estado] ?? estado)
}

function ContenidoAsistencia({ perfil }: { perfil: PerfilSesion }) {
  const { avisar } = useAvisos()
  const [valores, setValores] = useState<ValoresFiltros>({ trabajadorId: '', desde: primerDiaDelMes(hoyEnLima()), hasta: hoyEnLima(), estado: '' })
  const [aplicados, setAplicados] = useState<ValoresFiltros>({ ...valores })
  const [recalculando, setRecalculando] = useState(false)
  const [errorAccion, setErrorAccion] = useState<string | null>(null)

  const trabajadores = useDatos(
    (senal) => perfil.esRrhh ? servicios.trabajadores.listar(senal) : Promise.resolve([]),
    [perfil.esRrhh],
    { accion: 'cargar trabajadores' },
  )
  const asistencia = useDatos(
    (senal) => servicios.asistenciaDiaria.listar({
      trabajadorId: perfil.esRrhh ? (aplicados.trabajadorId ? Number(aplicados.trabajadorId) : undefined) : perfil.trabajadorId,
      desde: aplicados.desde,
      hasta: aplicados.hasta,
      estado: aplicados.estado || undefined,
    }, senal),
    [perfil.esRrhh, perfil.trabajadorId, aplicados],
    { accion: 'consultar la asistencia diaria', conservarDatos: true },
  )

  function consultar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!valores.desde || !valores.hasta || valores.desde > valores.hasta) {
      setErrorAccion('Indica un rango de fechas válido: la fecha inicial debe ser anterior o igual a la final.')
      return
    }
    setErrorAccion(null)
    setAplicados({ ...valores })
  }

  async function recalcular() {
    setRecalculando(true)
    setErrorAccion(null)
    try {
      const cantidad = await servicios.asistenciaDiaria.recalcular({
        trabajadorId: valores.trabajadorId ? Number(valores.trabajadorId) : undefined,
        desde: valores.desde,
        hasta: valores.hasta,
      })
      avisar({ tono: 'exito', titulo: 'Asistencia recalculada', detalle: `Se procesaron ${cantidad} registros para el rango seleccionado.` })
      setAplicados({ ...valores })
    } catch (error) {
      const errorUi = describirError(error, 'recalcular la asistencia diaria')
      setErrorAccion(errorUi.mensajes.join(' '))
    } finally {
      setRecalculando(false)
    }
  }

  const filas = asistencia.datos ?? []

  return (
    <div className="space-y-5">
      <section className="rounded-lg border border-borde bg-white p-4 sm:p-5">
        <form onSubmit={consultar} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {perfil.esRrhh && <Campo id="asistencia-trabajador" etiqueta="Trabajador">
            {(attrs) => <select {...attrs} className={CLASE_CONTROL} value={valores.trabajadorId} onChange={(e) => setValores((v) => ({ ...v, trabajadorId: e.target.value }))}>
              <option value="">Toda la empresa</option>{(trabajadores.datos ?? []).map((t) => <option key={t.id} value={t.id}>{t.nombre}</option>)}
            </select>}
          </Campo>}
          <Campo id="asistencia-desde" etiqueta="Desde" obligatorio>
            {(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" value={valores.desde} onChange={(e) => setValores((v) => ({ ...v, desde: e.target.value }))} />}
          </Campo>
          <Campo id="asistencia-hasta" etiqueta="Hasta" obligatorio>
            {(attrs) => <input {...attrs} className={CLASE_CONTROL} type="date" value={valores.hasta} onChange={(e) => setValores((v) => ({ ...v, hasta: e.target.value }))} />}
          </Campo>
          <Campo id="asistencia-estado" etiqueta="Estado del día">
            {(attrs) => <select {...attrs} className={CLASE_CONTROL} value={valores.estado} onChange={(e) => setValores((v) => ({ ...v, estado: e.target.value }))}>{ESTADOS.map((estado) => <option key={estado.valor} value={estado.valor}>{estado.texto}</option>)}</select>}
          </Campo>
          <div className="flex items-end gap-2"><Boton type="submit">Consultar</Boton>{perfil.esRrhh && <Boton variante="secundario" type="button" icono={<IconoRefrescar />} cargando={recalculando} onClick={recalcular}>Recalcular</Boton>}</div>
        </form>
        {errorAccion && <Alerta className="mt-4" tono="error" titulo="No se pudo completar la acción">{errorAccion}</Alerta>}
        {asistencia.error && <Alerta className="mt-4" tono="error" titulo={asistencia.error.titulo} etiqueta={asistencia.error.codigo ?? undefined} acciones={<Boton variante="secundario" tamano="sm" onClick={asistencia.recargar}>Reintentar</Boton>}>{asistencia.error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}
        {perfil.esRrhh && trabajadores.error && <Alerta className="mt-4" tono="error" titulo={trabajadores.error.titulo}>{trabajadores.error.mensajes.map((mensaje) => <p key={mensaje}>{mensaje}</p>)}</Alerta>}
      </section>

      <section aria-label="Asistencia diaria por trabajador" className="overflow-hidden rounded-lg border border-borde bg-white">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borde px-4 py-3 sm:px-5">
          <div><h2 className="font-semibold text-tinta">Asistencia diaria</h2><p className="mt-0.5 text-sm text-tinta-suave">Del {formatearFechaIso(aplicados.desde)} al {formatearFechaIso(aplicados.hasta)}</p></div>
          <span className="text-sm text-tinta-suave" aria-live="polite">{asistencia.datos ? `${filas.length} registros` : ''}</span>
        </div>
        {asistencia.datos === null ? <FilasEsqueleto filas={6} columnas={7} /> : filas.length === 0 ? <EstadoVacio icono={<IconoConsulta />} titulo="No hay asistencia en este rango" descripcion="Prueba otras fechas o selecciona otro trabajador." /> : (
          <div className="overflow-x-auto"><table className="min-w-full divide-y divide-borde text-sm"><thead className="bg-niebla text-left text-xs uppercase tracking-wide text-tinta-suave"><tr>
            {perfil.esRrhh && <th className="px-4 py-3">Trabajador</th>}<th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3">Turno</th><th className="px-4 py-3">Entrada / salida</th><th className="px-4 py-3">Horas</th><th className="px-4 py-3">Tardanza</th><th className="px-4 py-3">Extra</th>
          </tr></thead><tbody className="divide-y divide-borde">{filas.map((fila) => <tr key={fila.id}>
            {perfil.esRrhh && <td className="whitespace-nowrap px-4 py-3 font-medium text-tinta">{fila.trabajadorNombre ?? `Trabajador ${fila.trabajadorId}`}</td>}
            <td className="whitespace-nowrap px-4 py-3">{formatearFechaIso(fila.fecha)}</td>
            <td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-xs font-medium ${fila.estado === 'FAL' ? 'bg-rojo-50 text-rojo-700' : fila.estado === 'TAR' ? 'bg-ambar-50 text-ambar-800' : 'bg-verde-50 text-verde-700'}`}>{valorEstado(fila.estado, fila.estadoDescripcion)}</span></td>
            <td className="whitespace-nowrap px-4 py-3">{fila.turnoNombre ?? 'Sin turno'}</td>
            <td className="whitespace-nowrap px-4 py-3">{fila.primeraEntrada?.slice(0, 5) ?? '—'} / {fila.ultimaSalida?.slice(0, 5) ?? '—'}</td>
            <td className="whitespace-nowrap px-4 py-3">{fila.horasTrabajadas.toFixed(2)} h</td>
            <td className="whitespace-nowrap px-4 py-3">{fila.minutosTardanza ? `${fila.minutosTardanza} min` : '—'}</td>
            <td className="whitespace-nowrap px-4 py-3">{fila.minutosExtra ? `${fila.minutosExtra} min` : '—'}</td>
          </tr>)}</tbody></table></div>
        )}
      </section>
    </div>
  )
}

export function PaginaAsistenciaDiaria() {
  useTitulo('Asistencia diaria')
  return <><EncabezadoPagina titulo="Asistencia diaria" descripcion="Consulta las horas trabajadas, tardanzas y faltas. RR. HH. puede recalcular periodos que sigan abiertos." /><ConPerfil>{(perfil) => <ContenidoAsistencia key={`${perfil.trabajadorId}-${perfil.esRrhh}`} perfil={perfil} />}</ConPerfil></>
}
