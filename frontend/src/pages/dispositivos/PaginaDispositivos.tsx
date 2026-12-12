import { useCallback, useEffect, useState } from 'react'
import { EncabezadoPagina } from '@/components/layout/EncabezadoPagina'
import { Boton } from '@/components/ui/Boton'
import { Campo } from '@/components/ui/Campo'
import { entorno } from '@/config/entorno'
import { useTitulo } from '@/hooks/useTitulo'
import { servicios } from '@/services'
import type { Dispositivo } from '@/types/comun'

export function PaginaDispositivos() {
  useTitulo('Puntos de marcación')
  const [datos, setDatos] = useState<Dispositivo[]>([])
  const [nombre, setNombre] = useState('')
  const [codigo, setCodigo] = useState('')
  const [tipo, setTipo] = useState<'WEB' | 'MOV' | 'QRC'>('WEB')
  const [establecimientoId, setEstablecimientoId] = useState('1')
  const [error, setError] = useState('')

  const cargar = useCallback(async () => {
    try {
      setDatos(await servicios.dispositivos.listar())
      setError('')
    } catch (falla) {
      setError(falla instanceof Error ? falla.message : 'No se pudieron cargar los puntos.')
    }
  }, [])

  useEffect(() => {
    void cargar()
  }, [cargar])

  async function crear() {
    setError('')
    try {
      if (entorno.modo === 'api' && !entorno.empresaPruebaId) {
        throw new Error('Configura VITE_PRUEBA_EMPRESA_ID para administrar puntos en modo API.')
      }
      await servicios.dispositivos.crear({
        empresaId: entorno.empresaPruebaId ?? 1,
        establecimientoId: Number(establecimientoId),
        tipo,
        codigo: codigo.trim(),
        nombre: nombre.trim(),
      })
      setCodigo('')
      setNombre('')
      await cargar()
    } catch (falla) {
      setError(falla instanceof Error ? falla.message : 'No se pudo guardar el punto.')
    }
  }

  async function editar(dispositivo: Dispositivo) {
    const nuevoNombre = window.prompt('Nuevo nombre del punto de marcación:', dispositivo.nombre)
    if (nuevoNombre === null || !nuevoNombre.trim()) return
    try {
      await servicios.dispositivos.actualizar(dispositivo.id, { nombre: nuevoNombre.trim() })
      await cargar()
    } catch (falla) {
      setError(falla instanceof Error ? falla.message : 'No se pudo editar el punto.')
    }
  }

  async function darDeBaja(id: number) {
    try {
      await servicios.dispositivos.darDeBaja(id)
      await cargar()
    } catch (falla) {
      setError(falla instanceof Error ? falla.message : 'No se pudo dar de baja el punto.')
    }
  }

  return (
    <>
      <EncabezadoPagina
        titulo="Puntos de marcación"
        descripcion="Administración de dispositivos y puntos habilitados para registrar asistencia."
      />

      <section className="mb-6 space-y-4 rounded-xl border border-linea bg-superficie p-5">
        <h2 className="font-semibold">Registrar punto de marcación</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Campo id="dispositivo-codigo" etiqueta="Código">
            {(atributos) => (
              <input {...atributos} className="w-full rounded-lg border border-linea p-2" value={codigo} onChange={(e) => setCodigo(e.target.value)} />
            )}
          </Campo>
          <Campo id="dispositivo-nombre" etiqueta="Nombre">
            {(atributos) => (
              <input {...atributos} className="w-full rounded-lg border border-linea p-2" value={nombre} onChange={(e) => setNombre(e.target.value)} />
            )}
          </Campo>
          <Campo id="dispositivo-sede" etiqueta="ID de sede">
            {(atributos) => (
              <input {...atributos} type="number" min="1" className="w-full rounded-lg border border-linea p-2" value={establecimientoId} onChange={(e) => setEstablecimientoId(e.target.value)} />
            )}
          </Campo>
          <Campo id="dispositivo-tipo" etiqueta="Método">
            {(atributos) => (
              <select {...atributos} className="w-full rounded-lg border border-linea p-2" value={tipo} onChange={(e) => setTipo(e.target.value as typeof tipo)}>
                <option value="WEB">Web</option>
                <option value="MOV">Móvil</option>
                <option value="QRC">QR</option>
              </select>
            )}
          </Campo>
        </div>
        <Boton
          onClick={crear}
          disabled={!codigo.trim() || !nombre.trim() || !Number.isInteger(Number(establecimientoId)) || Number(establecimientoId) < 1}
        >
          Crear punto
        </Boton>
        {error && <p role="alert" className="text-sm text-rojo-700">{error}</p>}
      </section>

      <div className="overflow-x-auto rounded-xl border border-linea">
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              <th className="p-3">Código</th>
              <th className="p-3">Nombre</th>
              <th className="p-3">Método</th>
              <th className="p-3">Estado</th>
              <th className="p-3">Acción</th>
            </tr>
          </thead>
          <tbody>
            {datos.map((dispositivo) => (
              <tr key={dispositivo.id} className="border-t border-linea">
                <td className="p-3">{dispositivo.codigo}</td>
                <td className="p-3">{dispositivo.nombre}</td>
                <td className="p-3">{dispositivo.tipo}</td>
                <td className="p-3">{dispositivo.estado === 'A' ? 'Activo' : 'Inactivo'}</td>
                <td className="p-3">
                  {dispositivo.estado === 'A' && (
                    <>
                      <button type="button" className="mr-3 underline" onClick={() => void editar(dispositivo)}>Editar</button>
                      <button type="button" className="text-rojo-700 underline" onClick={() => void darDeBaja(dispositivo.id)}>Dar de baja</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
