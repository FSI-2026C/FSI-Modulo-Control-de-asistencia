import { afterEach, describe, expect, it, vi } from 'vitest'
import { dispositivosApi } from './dispositivosApi'

afterEach(() => vi.unstubAllGlobals())

describe('dispositivosApi', () => {
  it('lista los puntos de marcación y mapea nombres de API', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify([{id:1,empresa_id:1,establecimiento_id:1,tipo_dispositivo:'MOV',codigo:'MOV-01',nombre:'Móvil',estado:'A'}]))))
    await expect(dispositivosApi.listar()).resolves.toMatchObject([{id:1,empresaId:1,tipo:'MOV',codigo:'MOV-01'}])
  })
  it('crea un punto con el contrato snake_case', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({id:2,empresa_id:1,establecimiento_id:1,tipo_dispositivo:'QRC',codigo:'QR-02',nombre:'QR sede',estado:'A'}),{status:201})))
    await dispositivosApi.crear({empresaId:1,establecimientoId:1,tipo:'QRC',codigo:'QR-02',nombre:'QR sede'})
    const cuerpo=JSON.parse(String(vi.mocked(fetch).mock.calls[0]?.[1]?.body)) as Record<string,unknown>
    expect(cuerpo).toMatchObject({empresa_id:1,tipo_dispositivo:'QRC',codigo:'QR-02'})
  })
  it('da de baja un punto mediante DELETE (baja lógica del servidor)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null,{status:204})))
    await dispositivosApi.darDeBaja(2)
    expect(vi.mocked(fetch).mock.calls[0]?.[1]?.method).toBe('DELETE')
  })
})
