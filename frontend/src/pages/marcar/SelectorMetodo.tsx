import type { ReactNode } from 'react'
import { IconoMovil, IconoQr, IconoWeb } from '@/components/ui/Iconos'
import type { MetodoMarcacion } from '@/types/marcaciones'
import { METODOS_MARCACION } from '@/utils/textos'

const ICONOS: Record<MetodoMarcacion, ReactNode> = {
  WEB: <IconoWeb width={22} height={22} />,
  MOV: <IconoMovil width={22} height={22} />,
  QRC: <IconoQr width={22} height={22} />,
}

const ORDEN: readonly MetodoMarcacion[] = ['WEB', 'MOV', 'QRC']

interface Props {
  valor: MetodoMarcacion
  /** Métodos que no se pueden usar y el motivo (por ejemplo, no hay un dispositivo activo de ese tipo). */
  noDisponibles: Partial<Record<MetodoMarcacion, string>>
  deshabilitado: boolean
  onCambiar: (metodo: MetodoMarcacion) => void
}

/** Elige con qué método se marca: web, móvil (con ubicación) o QR (simulado). */
export function SelectorMetodo({ valor, noDisponibles, deshabilitado, onCambiar }: Props) {
  return (
    <fieldset className="space-y-3" disabled={deshabilitado}>
      <legend className="text-base font-semibold text-tinta">Método de marcación</legend>
      <div className="grid gap-3 sm:grid-cols-3">
        {ORDEN.map((metodo) => {
          const motivo = noDisponibles[metodo]
          const seleccionado = valor === metodo
          return (
            <label
              key={metodo}
              className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3.5 transition-colors has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-60 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-petroleo-500/40 ${
                seleccionado ? 'border-petroleo-600 bg-petroleo-50' : 'border-borde-fuerte bg-white hover:border-petroleo-300'
              }`}
            >
              <input
                type="radio"
                name="metodo-marcacion"
                value={metodo}
                checked={seleccionado}
                disabled={Boolean(motivo)}
                onChange={() => onCambiar(metodo)}
                className="sr-only"
              />
              <span aria-hidden="true" className="mt-0.5 text-petroleo-700">
                {ICONOS[metodo]}
              </span>
              <span className="min-w-0 text-sm">
                <span className="block font-semibold text-tinta">{METODOS_MARCACION[metodo].nombre}</span>
                <span className="mt-0.5 block text-tinta-suave">{motivo ?? METODOS_MARCACION[metodo].descripcion}</span>
              </span>
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
