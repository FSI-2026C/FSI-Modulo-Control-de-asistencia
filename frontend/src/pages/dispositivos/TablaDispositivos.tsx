import { Boton } from '@/components/ui/Boton'
import { IconoBaja, IconoEditar } from '@/components/ui/Iconos'
import { Insignia } from '@/components/ui/Insignia'
import type { Dispositivo } from '@/types/dispositivos'

interface Props {
  dispositivos: Dispositivo[]
  onEditar: (dispositivo: Dispositivo) => void
  onBaja: (dispositivo: Dispositivo) => void
}

function EstadoDispositivo({ dispositivo }: { dispositivo: Dispositivo }) {
  return dispositivo.estado === 'A' ? <Insignia tono="exito">Activo</Insignia> : <Insignia>Inactivo</Insignia>
}

function Metodo({ dispositivo }: { dispositivo: Dispositivo }) {
  return (
    <span>
      <span className="font-medium text-tinta">{dispositivo.tipoNombre}</span>
      {dispositivo.requiereUbicacion && <span className="block text-xs text-tinta-suave">Exige ubicación</span>}
    </span>
  )
}

function Acciones({
  dispositivo,
  onEditar,
  onBaja,
  conIconos = true,
}: { dispositivo: Dispositivo; conIconos?: boolean } & Omit<Props, 'dispositivos'>) {
  return (
    <div className="flex gap-1 whitespace-nowrap">
      <Boton
        variante="texto"
        tamano="sm"
        icono={conIconos ? <IconoEditar width={16} height={16} /> : undefined}
        onClick={() => onEditar(dispositivo)}
        aria-label={`Editar el dispositivo ${dispositivo.codigo}`}
      >
        Editar
      </Boton>
      {dispositivo.estado === 'A' && (
        <Boton
          variante="texto"
          tamano="sm"
          className="!text-rojo-700 hover:!bg-rojo-50"
          icono={conIconos ? <IconoBaja width={16} height={16} /> : undefined}
          onClick={() => onBaja(dispositivo)}
          aria-label={`Dar de baja el dispositivo ${dispositivo.codigo}`}
        >
          Dar de baja
        </Boton>
      )}
    </div>
  )
}

export function TablaDispositivos({ dispositivos, onEditar, onBaja }: Props) {
  return (
    <>
      <div className="hidden overflow-x-auto lg:block">
        <table className="w-full min-w-[46rem] text-left text-sm">
          <caption className="sr-only">Lista de dispositivos de marcación</caption>
          <thead className="border-b border-borde bg-niebla/60 text-tinta-suave">
            <tr>
              <th scope="col" className="px-5 py-3 font-medium">Código</th>
              <th scope="col" className="px-3 py-3 font-medium">Nombre</th>
              <th scope="col" className="px-3 py-3 font-medium">Método</th>
              <th scope="col" className="px-3 py-3 font-medium">Sede</th>
              <th scope="col" className="px-3 py-3 font-medium">Estado</th>
              <th scope="col" className="px-5 py-3 text-right font-medium">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borde">
            {dispositivos.map((dispositivo) => (
              <tr key={dispositivo.id} className="align-middle hover:bg-niebla/40">
                <th scope="row" className="px-5 py-3.5 font-mono text-[13px] font-medium text-tinta">{dispositivo.codigo}</th>
                <td className="px-3 py-3.5 text-tinta">{dispositivo.nombre}</td>
                <td className="px-3 py-3.5"><Metodo dispositivo={dispositivo} /></td>
                <td className="px-3 py-3.5 text-tinta">{dispositivo.establecimientoNombre ?? `Sede ${dispositivo.establecimientoId}`}</td>
                <td className="px-3 py-3.5"><EstadoDispositivo dispositivo={dispositivo} /></td>
                <td className="px-3 py-2.5">
                  <div className="flex justify-end">
                    <Acciones dispositivo={dispositivo} onEditar={onEditar} onBaja={onBaja} conIconos={false} />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="divide-y divide-borde lg:hidden">
        {dispositivos.map((dispositivo) => (
          <li key={dispositivo.id} className="space-y-3 px-4 py-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-mono text-[13px] font-medium text-tinta">{dispositivo.codigo}</p>
                <p className="text-sm text-tinta">{dispositivo.nombre}</p>
              </div>
              <EstadoDispositivo dispositivo={dispositivo} />
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <div>
                <dt className="text-tinta-suave">Método</dt>
                <dd><Metodo dispositivo={dispositivo} /></dd>
              </div>
              <div>
                <dt className="text-tinta-suave">Sede</dt>
                <dd className="text-tinta">{dispositivo.establecimientoNombre ?? `Sede ${dispositivo.establecimientoId}`}</dd>
              </div>
            </dl>
            <Acciones dispositivo={dispositivo} onEditar={onEditar} onBaja={onBaja} />
          </li>
        ))}
      </ul>
    </>
  )
}
