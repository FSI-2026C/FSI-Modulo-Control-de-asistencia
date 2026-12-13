import { afterEach, describe, expect, it, vi } from 'vitest'

async function encabezados(entorno: Record<string, string>) {
  vi.resetModules()
  vi.unstubAllEnvs()
  for (const [clave, valor] of Object.entries(entorno)) vi.stubEnv(clave, valor)
  return (await import('./clienteHttp')).encabezadosDeAutenticacion()
}

afterEach(() => vi.unstubAllEnvs())

describe('identidad provisional (issue #63)', () => {
  it('en modo api envía la empresa, el trabajador y el perfil de RR. HH. que el backend ya entiende', async () => {
    expect(
      await encabezados({
        VITE_API_MODE: 'api',
        VITE_PRUEBA_EMPRESA_ID: '1',
        VITE_PRUEBA_TRABAJADOR_ID: '9',
        VITE_PRUEBA_ES_RRHH: 'true',
      }),
    ).toEqual({ 'X-Empresa': '1', 'X-Trabajador': '9', 'X-Usuario': 'trabajador-9', 'X-Perfil': 'RRHH' })
  })

  it('sin perfil de RR. HH. no envía X-Perfil, y sin datos de prueba no envía nada', async () => {
    expect(await encabezados({ VITE_API_MODE: 'api', VITE_PRUEBA_EMPRESA_ID: '2' })).toEqual({ 'X-Empresa': '2' })
    expect(await encabezados({ VITE_API_MODE: 'api' })).toEqual({})
  })

  it('en modo demostración no envía ninguna cabecera', async () => {
    expect(await encabezados({ VITE_API_MODE: 'demo', VITE_PRUEBA_EMPRESA_ID: '1' })).toEqual({})
  })
})
