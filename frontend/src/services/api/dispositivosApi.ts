import type { Dispositivo } from '@/types/comun'
import type { DispositivosServicio } from '../contratos'
import { solicitar } from '../http/clienteHttp'
type Dto = {id:number; empresa_id:number; establecimiento_id:number; tipo_dispositivo:string; codigo:string; nombre:string; estado:'A'|'I'}
const mapear = (d:Dto):Dispositivo => ({id:d.id, empresaId:d.empresa_id, establecimientoId:d.establecimiento_id, tipo:d.tipo_dispositivo as Dispositivo['tipo'], codigo:d.codigo, nombre:d.nombre, estado:d.estado})
const ruta='/dispositivos/'
export const dispositivosApi:DispositivosServicio={
 async listar(senal){const d=await solicitar<Dto[]>(ruta,{senal});return d.map(mapear)},
 async crear(d){return mapear(await solicitar<Dto>(ruta,{metodo:'POST',cuerpo:{empresa_id:d.empresaId,establecimiento_id:d.establecimientoId,tipo_dispositivo:d.tipo,codigo:d.codigo,nombre:d.nombre}}))},
 async actualizar(id,d){return mapear(await solicitar<Dto>(`${ruta}${id}/`,{metodo:'PATCH',cuerpo:{...(d.nombre?{nombre:d.nombre}:{}),...(d.tipo?{tipo_dispositivo:d.tipo}:{}),...(d.estado?{estado:d.estado}:{})}}))},
 async darDeBaja(id){await solicitar(`${ruta}${id}/`,{metodo:'DELETE'})},
}
