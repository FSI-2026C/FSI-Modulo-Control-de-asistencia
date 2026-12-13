import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { Alerta } from '@/components/ui/Alerta'
import { Boton } from '@/components/ui/Boton'
import { Campo } from '@/components/ui/Campo'
import { claseControl } from '@/components/ui/claseControl'
import { ModalBase } from '@/components/ui/ModalBase'
import { Cargando } from '@/components/ui/Spinner'
import { useDatos } from '@/hooks/useDatos'
import { servicios } from '@/services'
import type {
  CampoFormularioDispositivo,
  Dispositivo,
  ErroresFormularioDispositivo,
  FormularioDispositivo,
  TipoDispositivo,
} from '@/types/dispositivos'
import { describirError, type ErrorUi } from '@/utils/errores'
import { TIPOS_DISPOSITIVO } from '@/utils/textos'
import {
  formularioDesdeDispositivo,
  formularioDispositivoVacio,
  LIMITES_DISPOSITIVO,
  ORDEN_CAMPOS_DISPOSITIVO,
  validarFormularioDispositivo,
} from '@/utils/validacionDispositivo'

/** Campos del formulario tal como los nombra la API, para repartir los errores 400 en cada campo. */
const CAMPO_API_A_FORMULARIO: Record<string, CampoFormularioDispositivo> = {
  codigo: 'codigo',
  nombre: 'nombre',
  tipo_dispositivo: 'tipo',
  establecimiento_id: 'establecimientoId',
}

const ETIQUETAS_API: Record<string, string> = {
  codigo: 'Código',
  nombre: 'Nombre',
  tipo_dispositivo: 'Método de marcación',
  establecimiento_id: 'Sede',
}

const TIPOS: readonly TipoDispositivo[] = ['WEB', 'MOV', 'QRC', 'MAN']

interface Props {
  modo: 'crear' | 'editar'
  /** Dispositivo que se edita (ya viene en el listado: la API lo devuelve completo). */
  dispositivo?: Dispositivo
  onCerrar: () => void
  onGuardado: (dispositivo: Dispositivo, modo: 'crear' | 'editar') => void
}

const idCampo = (campo: CampoFormularioDispositivo) => `dispositivo-${campo}`

/** Panel lateral para crear o editar un dispositivo (punto de marcación). */
export function PanelDispositivo({ modo, dispositivo, onCerrar, onGuardado }: Props) {
  const [valores, setValores] = useState<FormularioDispositivo>(
    dispositivo ? formularioDesdeDispositivo(dispositivo) : formularioDispositivoVacio,
  )
  const [erroresCliente, setErroresCliente] = useState<ErroresFormularioDispositivo>({})
  const [errorServidor, setErrorServidor] = useState<ErrorUi | null>(null)
  const [intentado, setIntentado] = useState(false)
  const [guardando, setGuardando] = useState(false)
  const enviando = useRef(false)
  const zonaError = useRef<HTMLDivElement>(null)

  const sedes = useDatos((senal) => servicios.dispositivos.listarSedes(senal), [], { accion: 'cargar las sedes' })

  const erroresServidor = useMemo(() => {
    const resultado: ErroresFormularioDispositivo = {}
    for (const [campoApi, mensajes] of Object.entries(errorServidor?.porCampo ?? {})) {
      const campo = CAMPO_API_A_FORMULARIO[campoApi]
      if (campo) resultado[campo] = mensajes.join(' ')
    }
    return resultado
  }, [errorServidor])

  // El aviso superior recoge solo lo que no pertenece a ningún campo.
  const mensajesGenerales = useMemo(() => {
    if (!errorServidor) return []
    const yaMostrados = new Set<string>()
    for (const [campoApi, mensajes] of Object.entries(errorServidor.porCampo)) {
      if (!CAMPO_API_A_FORMULARIO[campoApi]) continue
      for (const mensaje of mensajes) yaMostrados.add(`${ETIQUETAS_API[campoApi] ?? campoApi}: ${mensaje}`)
    }
    const restantes = errorServidor.mensajes.filter((mensaje) => !yaMostrados.has(mensaje))
    if (restantes.length === 0 && yaMostrados.size > 0) return ['Corrige los campos marcados en rojo e inténtalo de nuevo.']
    return restantes
  }, [errorServidor])

  useEffect(() => {
    if (errorServidor) zonaError.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [errorServidor])

  const errorDe = (campo: CampoFormularioDispositivo) => erroresCliente[campo] ?? erroresServidor[campo]
  // Con marcaciones registradas, el código y el tipo no cambian (la API también lo rechaza).
  const bloqueado = modo === 'editar' && dispositivo?.tieneMarcaciones === true

  function cambiar<K extends CampoFormularioDispositivo>(campo: K, valor: FormularioDispositivo[K]) {
    const siguiente = { ...valores, [campo]: valor }
    setValores(siguiente)
    if (intentado) setErroresCliente(validarFormularioDispositivo(siguiente).errores)
    if (errorServidor?.porCampo) setErrorServidor(null)
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (enviando.current) return

    setIntentado(true)
    setErrorServidor(null)
    const { errores, datos } = validarFormularioDispositivo(valores)
    setErroresCliente(errores)
    if (!datos) {
      const primero = ORDEN_CAMPOS_DISPOSITIVO.find((campo) => errores[campo])
      if (primero) document.getElementById(idCampo(primero))?.focus()
      return
    }

    enviando.current = true
    setGuardando(true)
    try {
      const guardado =
        modo === 'crear'
          ? await servicios.dispositivos.crear(datos)
          : await servicios.dispositivos.actualizar(dispositivo?.id ?? 0, datos)
      onGuardado(guardado, modo)
    } catch (error) {
      setErrorServidor(
        describirError(error, modo === 'crear' ? 'crear el dispositivo' : 'guardar los cambios', {
          etiquetasCampo: ETIQUETAS_API,
        }),
      )
    } finally {
      enviando.current = false
      setGuardando(false)
    }
  }

  let contenido
  if (sedes.error) {
    contenido = (
      <div className="space-y-4 p-5">
        <Alerta tono="error" titulo={sedes.error.titulo} etiqueta={sedes.error.codigo ?? undefined}>
          {sedes.error.mensajes.map((mensaje) => (
            <p key={mensaje}>{mensaje}</p>
          ))}
        </Alerta>
        <div className="flex gap-2">
          {sedes.error.reintentable && (
            <Boton variante="secundario" onClick={sedes.recargar}>
              Reintentar
            </Boton>
          )}
          <Boton variante="texto" onClick={onCerrar}>
            Cerrar
          </Boton>
        </div>
      </div>
    )
  } else if (!sedes.datos) {
    contenido = <Cargando mensaje="Cargando las sedes…" />
  } else {
    const listaSedes = sedes.datos
    contenido = (
      <form onSubmit={enviar} noValidate className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          <p className="text-sm text-tinta-suave">
            Los campos con <span className="text-rojo-700">*</span> son obligatorios.
          </p>

          {errorServidor && (
            <div ref={zonaError}>
              <Alerta tono="error" titulo={errorServidor.titulo} etiqueta={errorServidor.codigo ?? undefined}>
                {mensajesGenerales.map((mensaje) => (
                  <p key={mensaje}>{mensaje}</p>
                ))}
              </Alerta>
            </div>
          )}

          {bloqueado && (
            <Alerta tono="info" titulo="Este dispositivo ya registró marcaciones">
              <p>Su código y su método no se pueden cambiar. Puedes editar el nombre y la sede.</p>
            </Alerta>
          )}

          <Campo
            id={idCampo('codigo')}
            etiqueta="Código"
            obligatorio
            ayuda="Es el identificador que el dispositivo envía al marcar. Único en la empresa."
            error={errorDe('codigo')}
          >
            {(atributos) => (
              <input
                {...atributos}
                type="text"
                autoComplete="off"
                maxLength={LIMITES_DISPOSITIVO.codigoMax}
                value={valores.codigo}
                onChange={(e) => cambiar('codigo', e.target.value)}
                disabled={guardando || bloqueado}
                placeholder="Por ejemplo: QR-02"
                className={`${claseControl(Boolean(errorDe('codigo')))} h-11 font-mono sm:h-10`}
              />
            )}
          </Campo>

          <Campo id={idCampo('nombre')} etiqueta="Nombre" obligatorio error={errorDe('nombre')}>
            {(atributos) => (
              <input
                {...atributos}
                type="text"
                autoComplete="off"
                value={valores.nombre}
                onChange={(e) => cambiar('nombre', e.target.value)}
                disabled={guardando}
                placeholder="Por ejemplo: Lector QR sede Cayma"
                className={`${claseControl(Boolean(errorDe('nombre')))} h-11 sm:h-10`}
              />
            )}
          </Campo>

          <Campo
            id={idCampo('tipo')}
            etiqueta="Método de marcación"
            obligatorio
            ayuda={valores.tipo ? TIPOS_DISPOSITIVO[valores.tipo].descripcion : undefined}
            error={errorDe('tipo')}
          >
            {(atributos) => (
              <select
                {...atributos}
                value={valores.tipo}
                onChange={(e) => cambiar('tipo', e.target.value as TipoDispositivo | '')}
                disabled={guardando || bloqueado}
                className={`${claseControl(Boolean(errorDe('tipo')))} h-11 sm:h-10`}
              >
                <option value="">Elige un método…</option>
                {TIPOS.map((tipo) => (
                  <option key={tipo} value={tipo}>
                    {TIPOS_DISPOSITIVO[tipo].nombre}
                  </option>
                ))}
              </select>
            )}
          </Campo>

          <Campo id={idCampo('establecimientoId')} etiqueta="Sede" obligatorio error={errorDe('establecimientoId')}>
            {(atributos) => (
              <select
                {...atributos}
                value={valores.establecimientoId}
                onChange={(e) => cambiar('establecimientoId', e.target.value)}
                disabled={guardando}
                className={`${claseControl(Boolean(errorDe('establecimientoId')))} h-11 sm:h-10`}
              >
                <option value="">Elige una sede…</option>
                {listaSedes.map((sede) => (
                  <option key={sede.id} value={sede.id}>
                    {sede.nombre}
                  </option>
                ))}
              </select>
            )}
          </Campo>
        </div>

        <div className="flex flex-col-reverse gap-2 border-t border-borde bg-white px-5 py-4 pb-[calc(1rem+env(safe-area-inset-bottom))] sm:flex-row sm:justify-end">
          <Boton variante="secundario" onClick={onCerrar} disabled={guardando}>
            Cancelar
          </Boton>
          <Boton type="submit" cargando={guardando}>
            {modo === 'crear' ? 'Crear dispositivo' : 'Guardar cambios'}
          </Boton>
        </div>
      </form>
    )
  }

  return (
    <ModalBase
      variante="lateral"
      titulo={modo === 'crear' ? 'Nuevo dispositivo' : 'Editar dispositivo'}
      descripcion={
        modo === 'crear'
          ? 'El dispositivo quedará activo y podrá registrar marcaciones.'
          : 'Los cambios no modifican las marcaciones ya registradas.'
      }
      bloqueado={guardando}
      onCerrar={onCerrar}
    >
      {contenido}
    </ModalBase>
  )
}
