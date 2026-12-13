import type { DispositivosServicio } from '../contratos'
import { solicitar } from '../http/clienteHttp'
import type { DispositivoDto, SedeDto } from '@/types/dispositivos'
import { aDispositivo, aDispositivoEscrituraDto, aSede, extraerLista } from './mapeadores'

/** Endpoints de dispositivos (issue #65): GET/POST /dispositivos/ · GET/PUT/PATCH/DELETE /dispositivos/{id}/ */
const RUTA = '/dispositivos/'

export const dispositivosApi: DispositivosServicio = {
  async listar(filtro, senal) {
    const datos = await solicitar<unknown>(RUTA, { parametros: { estado: filtro }, senal })
    return extraerLista<DispositivoDto>(datos).map(aDispositivo)
  },

  async crear(datos) {
    return aDispositivo(await solicitar<DispositivoDto>(RUTA, { metodo: 'POST', cuerpo: aDispositivoEscrituraDto(datos) }))
  },

  async actualizar(id, datos) {
    return aDispositivo(
      await solicitar<DispositivoDto>(`${RUTA}${id}/`, { metodo: 'PUT', cuerpo: aDispositivoEscrituraDto(datos) }),
    )
  },

  async darDeBaja(id) {
    // DELETE = baja lógica (estado I). El dispositivo no se borra de la base de datos.
    await solicitar<null>(`${RUTA}${id}/`, { metodo: 'DELETE' })
  },

  async listarSedes(senal) {
    const datos = await solicitar<unknown>('/sedes/', { senal })
    return extraerLista<SedeDto>(datos).map(aSede)
  },
}
