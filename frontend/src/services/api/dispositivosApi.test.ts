import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const DISPOSITIVO = {
  id: 7, codigo: 'QR-02', nombre: 'Lector QR Cayma', tipo_dispositivo: 'QRC', tipo_dispositivo_nombre: 'Código QR',
  requiere_ubicacion: 'N', establecimiento_id: 2, establecimiento_nombre: 'Sede Cayma', estado: 'A', tiene_marcaciones: false,
}

async function cargar(entorno: Record<string, string> = {}) {
  vi.resetModules()
  vi.stubEnv('VITE_API_MODE', 'api')
  for (const [clave, valor] of Object.entries(entorno)) vi.stubEnv(clave, valor)
  return (await import('./dispositivosApi')).dispositivosApi
}

function respuesta(cuerpo: unknown, estado = 200) {
  vi.mocked(fetch).mockResolvedValueOnce(new Response(cuerpo === null ? null : JSON.stringify(cuerpo), { status: estado }))
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

describe('dispositivosApi', () => {
  it('listar pide el estado y traduce los campos al modelo de la interfaz', async () => {
    const api = await cargar()
    respuesta([DISPOSITIVO])
    const lista = await api.listar('A')

    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe('/api/asistencia/dispositivos/?estado=A')
    expect(lista).toEqual([
      expect.objectContaining({
        id: 7, codigo: 'QR-02', tipo: 'QRC', tipoNombre: 'Código QR', requiereUbicacion: false,
        establecimientoId: 2, establecimientoNombre: 'Sede Cayma', estado: 'A', tieneMarcaciones: false,
      }),
    ])
  })

  it('crear envía solo los datos del dispositivo: la empresa la toma el servidor de la sesión', async () => {
    const api = await cargar({ VITE_PRUEBA_EMPRESA_ID: '1' })
    respuesta(DISPOSITIVO, 201)
    await api.crear({ codigo: 'QR-02', nombre: 'Lector QR Cayma', tipo: 'QRC', establecimientoId: 2 })

    const llamada = vi.mocked(fetch).mock.calls[0]
    expect(llamada?.[1]?.method).toBe('POST')
    expect(JSON.parse(String(llamada?.[1]?.body))).toEqual({
      codigo: 'QR-02', nombre: 'Lector QR Cayma', tipo_dispositivo: 'QRC', establecimiento_id: 2,
    })
  })

  it('actualizar usa PUT sobre el detalle', async () => {
    const api = await cargar()
    respuesta(DISPOSITIVO)
    await api.actualizar(7, { codigo: 'QR-02', nombre: 'Otro', tipo: 'QRC', establecimientoId: 2 })
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe('/api/asistencia/dispositivos/7/')
    expect(vi.mocked(fetch).mock.calls[0]?.[1]?.method).toBe('PUT')
  })

  it('darDeBaja usa DELETE (baja lógica) y acepta la respuesta 204 sin cuerpo', async () => {
    const api = await cargar()
    respuesta(null, 204)
    await expect(api.darDeBaja(7)).resolves.toBeUndefined()
    expect(vi.mocked(fetch).mock.calls[0]?.[1]?.method).toBe('DELETE')
  })

  it('listarSedes lee /sedes/ y devuelve id, nombre y código', async () => {
    const api = await cargar()
    respuesta([{ id: 2, codigo_anexo: '0001', nombre: 'Sede Cayma', direccion: 'Cayma' }])
    expect(await api.listarSedes()).toEqual([{ id: 2, nombre: 'Sede Cayma', codigo: '0001' }])
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe('/api/asistencia/sedes/')
  })

  it('un 403 (no es RR. HH.) llega como ErrorApi con el estado', async () => {
    const api = await cargar()
    respuesta({ detail: 'Solo el personal de RR.HH. puede crear, editar o dar de baja dispositivos.' }, 403)
    await expect(api.crear({ codigo: 'X', nombre: 'X', tipo: 'WEB', establecimientoId: 1 })).rejects.toMatchObject({ estado: 403 })
  })
})
