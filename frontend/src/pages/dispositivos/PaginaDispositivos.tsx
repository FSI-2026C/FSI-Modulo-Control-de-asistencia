import { useState } from 'react'
import { EncabezadoPagina } from '@/components/layout/EncabezadoPagina'
import { Alerta } from '@/components/ui/Alerta'
import { Boton } from '@/components/ui/Boton'
import { DialogoConfirmacion } from '@/components/ui/DialogoConfirmacion'
import { FilasEsqueleto } from '@/components/ui/Esqueleto'
import { EstadoVacio } from '@/components/ui/EstadoVacio'
import { IconoDispositivos, IconoMas } from '@/components/ui/Iconos'
import { useAvisos } from '@/context/avisos'
import { ConPerfil } from '@/context/SesionContext'
import { useDatos } from '@/hooks/useDatos'
import { useTitulo } from '@/hooks/useTitulo'
import { servicios } from '@/services'
import type { Dispositivo } from '@/types/dispositivos'
import type { FiltroEstadoTurno } from '@/types/turnos'
import { describirError, type ErrorUi } from '@/utils/errores'
import { pluralizar } from '@/utils/textos'
import { PanelDispositivo } from './PanelDispositivo'
import { TablaDispositivos } from './TablaDispositivos'

type Panel = { modo: 'crear' } | { modo: 'editar'; dispositivo: Dispositivo }

const FILTROS: ReadonlyArray<{ valor: FiltroEstadoTurno; texto: string }> = [
  { valor: 'A', texto: 'Activos' },
  { valor: 'I', texto: 'Inactivos' },
  { valor: 'todos', texto: 'Todos' },
]

const VACIO: Record<FiltroEstadoTurno, { titulo: string; descripcion: string }> = {
  A: {
    titulo: 'Todavía no hay dispositivos activos',
    descripcion: 'Registra el primer punto de marcación (web, móvil o QR) para que las personas puedan marcar.',
  },
  I: {
    titulo: 'No hay dispositivos inactivos',
    descripcion: 'Los dispositivos que des de baja aparecerán aquí. Su historial de marcaciones se conserva.',
  },
  todos: { titulo: 'No hay dispositivos registrados', descripcion: 'Registra el primer punto de marcación para empezar.' },
}

function ContenidoDispositivos() {
  const { avisar } = useAvisos()
  const [filtro, setFiltro] = useState<FiltroEstadoTurno>('A')
  const [panel, setPanel] = useState<Panel | null>(null)
  const [aBaja, setABaja] = useState<Dispositivo | null>(null)
  const [dandoDeBaja, setDandoDeBaja] = useState(false)
  const [errorBaja, setErrorBaja] = useState<ErrorUi | null>(null)

  const { datos: dispositivos, cargando, error, recargar } = useDatos(
    (senal) => servicios.dispositivos.listar(filtro, senal),
    [filtro],
    { accion: 'cargar los dispositivos' },
  )

  function alGuardar(dispositivo: Dispositivo, modo: 'crear' | 'editar') {
    setPanel(null)
    recargar()
    avisar(
      modo === 'crear'
        ? { tono: 'exito', titulo: 'Dispositivo creado', detalle: `«${dispositivo.codigo}» quedó activo.` }
        : { tono: 'exito', titulo: 'Cambios guardados', detalle: `Se actualizó «${dispositivo.codigo}».` },
    )
  }

  async function confirmarBaja() {
    if (!aBaja || dandoDeBaja) return
    setDandoDeBaja(true)
    setErrorBaja(null)
    try {
      await servicios.dispositivos.darDeBaja(aBaja.id)
      avisar({
        tono: 'exito',
        titulo: 'Dispositivo dado de baja',
        detalle: `«${aBaja.codigo}» ya no acepta marcaciones.`,
      })
      setABaja(null)
      recargar()
    } catch (falla) {
      setErrorBaja(describirError(falla, 'dar de baja el dispositivo'))
    } finally {
      setDandoDeBaja(false)
    }
  }

  const hayDatos = dispositivos !== null
  const recargando = cargando && hayDatos

  let contenido
  if (error) {
    contenido = (
      <div className="p-5">
        <Alerta
          tono="error"
          titulo={error.titulo}
          etiqueta={error.codigo ?? undefined}
          acciones={
            error.reintentable ? (
              <Boton variante="secundario" tamano="sm" onClick={recargar}>
                Reintentar
              </Boton>
            ) : undefined
          }
        >
          {error.mensajes.map((mensaje) => (
            <p key={mensaje}>{mensaje}</p>
          ))}
        </Alerta>
      </div>
    )
  } else if (!hayDatos) {
    contenido = <FilasEsqueleto filas={4} columnas={6} />
  } else if (dispositivos.length === 0) {
    contenido = (
      <EstadoVacio
        icono={<IconoDispositivos />}
        titulo={VACIO[filtro].titulo}
        descripcion={VACIO[filtro].descripcion}
        accion={
          filtro !== 'I' ? (
            <Boton icono={<IconoMas />} onClick={() => setPanel({ modo: 'crear' })}>
              Nuevo dispositivo
            </Boton>
          ) : undefined
        }
      />
    )
  } else {
    contenido = (
      <div aria-busy={recargando} className={recargando ? 'opacity-60 transition-opacity' : 'transition-opacity'}>
        <TablaDispositivos
          dispositivos={dispositivos}
          onEditar={(dispositivo) => setPanel({ modo: 'editar', dispositivo })}
          onBaja={setABaja}
        />
      </div>
    )
  }

  return (
    <>
      <div className="mb-6 flex justify-end">
        <Boton icono={<IconoMas />} onClick={() => setPanel({ modo: 'crear' })}>
          Nuevo dispositivo
        </Boton>
      </div>

      <section aria-label="Lista de dispositivos" className="overflow-hidden rounded-lg border border-borde bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borde px-4 py-3 sm:px-5">
          <div role="group" aria-label="Filtrar por estado" className="inline-flex rounded-md bg-niebla p-0.5 ring-1 ring-inset ring-borde">
            {FILTROS.map(({ valor, texto }) => (
              <button
                key={valor}
                type="button"
                aria-pressed={filtro === valor}
                onClick={() => setFiltro(valor)}
                className={`h-9 rounded px-3.5 text-sm font-medium transition-colors ${
                  filtro === valor ? 'bg-white text-petroleo-800 shadow-sm ring-1 ring-borde' : 'text-tinta-suave hover:text-tinta'
                }`}
              >
                {texto}
              </button>
            ))}
          </div>
          <p className="text-sm text-tinta-suave" aria-live="polite">
            {hayDatos && !error ? pluralizar(dispositivos.length, 'dispositivo', 'dispositivos') : ''}
          </p>
        </div>
        {contenido}
      </section>

      {panel && (
        <PanelDispositivo
          modo={panel.modo}
          dispositivo={panel.modo === 'editar' ? panel.dispositivo : undefined}
          onCerrar={() => setPanel(null)}
          onGuardado={alGuardar}
        />
      )}

      {aBaja && (
        <DialogoConfirmacion
          titulo="¿Dar de baja este dispositivo?"
          tono="peligro"
          textoConfirmar="Dar de baja"
          enviando={dandoDeBaja}
          error={errorBaja}
          onConfirmar={confirmarBaja}
          onCancelar={() => {
            setABaja(null)
            setErrorBaja(null)
          }}
          descripcion={
            <>
              <p>
                Vas a dar de baja el dispositivo <strong className="text-tinta">«{aBaja.codigo}»</strong> ({aBaja.nombre}).
              </p>
              <p>
                Dejará de aceptar marcaciones. No se elimina: queda guardado como inactivo y sus marcaciones anteriores
                se conservan.
              </p>
            </>
          }
        />
      )}
    </>
  )
}

export function PaginaDispositivos() {
  useTitulo('Dispositivos')

  return (
    <>
      <EncabezadoPagina
        titulo="Dispositivos"
        descripcion="Puntos de marcación de la empresa: web, móvil y QR. RR. HH. los crea, los edita y los da de baja; un dispositivo dado de baja deja de aceptar marcaciones."
      />
      <ConPerfil>
        {(perfil) =>
          perfil.esRrhh ? (
            <ContenidoDispositivos />
          ) : (
            <Alerta tono="aviso" titulo="Solo para personal de RR. HH.">
              <p>La administración de dispositivos solo está disponible para el personal de RR. HH. de tu empresa.</p>
            </Alerta>
          )
        }
      </ConPerfil>
    </>
  )
}
