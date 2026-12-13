import type { ComponentType, SVGProps } from 'react'
import { IconoCheck, IconoConsulta, IconoDispositivos, IconoMarcar, IconoTurnos } from '@/components/ui/Iconos'

export interface EnlaceNavegacion {
  ruta: string
  texto: string
  icono: ComponentType<SVGProps<SVGSVGElement>>
}

/** Secciones de la aplicación; las usan la barra lateral y la barra inferior móvil. */
export const ENLACES: readonly EnlaceNavegacion[] = [
  { ruta: '/turnos', texto: 'Turnos', icono: IconoTurnos },
  { ruta: '/marcar', texto: 'Marcar', icono: IconoMarcar },
  { ruta: '/consulta', texto: 'Consulta', icono: IconoConsulta },
  { ruta: '/dispositivos', texto: 'Dispositivos', icono: IconoDispositivos },
  { ruta: '/correcciones', texto: 'Permisos', icono: IconoCheck },
  { ruta: '/horarios', texto: 'Horarios', icono: IconoTurnos },
  { ruta: '/asistencia-diaria', texto: 'Asistencia', icono: IconoConsulta },
  { ruta: '/cierre-periodo', texto: 'Cierre', icono: IconoCheck },
]
