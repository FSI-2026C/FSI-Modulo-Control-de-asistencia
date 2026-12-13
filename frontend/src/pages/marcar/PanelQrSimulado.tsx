import { Boton } from '@/components/ui/Boton'
import { IconoQr } from '@/components/ui/Iconos'

const LADO = 21

/** Número pseudoaleatorio estable a partir del texto: el mismo código siempre dibuja el mismo cuadro. */
function semilla(texto: string): number {
  let h = 2166136261
  for (const letra of texto) h = Math.imul(h ^ letra.charCodeAt(0), 16777619)
  return h >>> 0
}

function celdas(codigo: string): boolean[][] {
  let estado = semilla(codigo)
  const siguiente = () => {
    estado = (Math.imul(estado, 1664525) + 1013904223) >>> 0
    return estado / 4294967296
  }
  const esBuscador = (f: number, c: number) => {
    const enEsquina = (f < 7 && c < 7) || (f < 7 && c >= LADO - 7) || (f >= LADO - 7 && c < 7)
    if (!enEsquina) return null
    const fl = f < 7 ? f : f - (LADO - 7)
    const cl = c < 7 ? c : c - (LADO - 7)
    const borde = fl === 0 || fl === 6 || cl === 0 || cl === 6
    const centro = fl >= 2 && fl <= 4 && cl >= 2 && cl <= 4
    return borde || centro
  }
  return Array.from({ length: LADO }, (_, f) =>
    Array.from({ length: LADO }, (_, c) => esBuscador(f, c) ?? siguiente() > 0.5),
  )
}

interface Props {
  /** Código del dispositivo QR que "lee" la simulación. */
  codigo: string
  leido: boolean
  deshabilitado: boolean
  onLeer: () => void
}

/**
 * Lectura de QR SIMULADA (issue #66): no usa la cámara. Dibuja un cuadro de ejemplo y, al pulsar el botón,
 * da por leído el código del dispositivo QR. La marcación se registra con ese dispositivo.
 */
export function PanelQrSimulado({ codigo, leido, deshabilitado, onLeer }: Props) {
  const cuadro = celdas(codigo)
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-lg border border-dashed border-borde-fuerte bg-niebla/60 p-4">
      <svg
        viewBox={`0 0 ${LADO} ${LADO}`}
        role="img"
        aria-label={`Código QR de ejemplo del dispositivo ${codigo} (simulado)`}
        className={`size-28 shrink-0 rounded bg-white p-1 ring-1 ring-borde ${leido ? '' : 'opacity-70'}`}
        shapeRendering="crispEdges"
      >
        {cuadro.map((fila, f) =>
          fila.map((activa, c) => (activa ? <rect key={`${f}-${c}`} x={c} y={f} width={1} height={1} fill="#0f172a" /> : null)),
        )}
      </svg>
      <div className="min-w-0 flex-1 space-y-2 text-sm">
        <p className="font-medium text-tinta">QR simulado · no es un código real</p>
        {leido ? (
          <p className="text-verde-700">
            Código leído: <span className="font-mono font-semibold">{codigo}</span>
          </p>
        ) : (
          <p className="text-tinta-suave">Pulsa el botón para simular que escaneas el código del lector.</p>
        )}
        <Boton
          variante="secundario"
          tamano="sm"
          icono={<IconoQr width={16} height={16} />}
          disabled={deshabilitado || leido}
          onClick={onLeer}
        >
          {leido ? 'QR leído' : 'Simular lectura del QR'}
        </Boton>
      </div>
    </div>
  )
}
