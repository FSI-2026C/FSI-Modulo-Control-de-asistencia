import { Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { AvisosProvider } from '@/context/AvisosContext'
import { SesionProvider } from '@/context/SesionContext'
import { PaginaDispositivos } from '@/pages/dispositivos/PaginaDispositivos'
import { PaginaConsulta } from '@/pages/consulta/PaginaConsulta'
import { PaginaCorrecciones } from '@/pages/correcciones/PaginaCorrecciones'
import { PaginaMarcar } from '@/pages/marcar/PaginaMarcar'
import { PaginaNoEncontrada } from '@/pages/PaginaNoEncontrada'
import { PaginaTurnos } from '@/pages/turnos/PaginaTurnos'
import { PaginaHorariosTrabajador } from '@/pages/horarios/PaginaHorariosTrabajador'
import { PaginaAsistenciaDiaria } from '@/pages/asistenciaDiaria/PaginaAsistenciaDiaria'
import { PaginaCierrePeriodo } from '@/pages/cierrePeriodo/PaginaCierrePeriodo'

export default function App() {
  return (
    <AvisosProvider>
      <SesionProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<Navigate to="/turnos" replace />} />
            <Route path="turnos" element={<PaginaTurnos />} />
            <Route path="marcar" element={<PaginaMarcar />} />
            <Route path="consulta" element={<PaginaConsulta />} />
            <Route path="dispositivos" element={<PaginaDispositivos />} />
            <Route path="correcciones" element={<PaginaCorrecciones />} />
            <Route path="horarios" element={<PaginaHorariosTrabajador />} />
            <Route path="asistencia-diaria" element={<PaginaAsistenciaDiaria />} />
            <Route path="cierre-periodo" element={<PaginaCierrePeriodo />} />
            <Route path="*" element={<PaginaNoEncontrada />} />
          </Route>
        </Routes>
      </SesionProvider>
    </AvisosProvider>
  )
}
