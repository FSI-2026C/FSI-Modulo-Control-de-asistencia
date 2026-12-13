"""Rutas del módulo Control de Asistencia: /api/asistencia/<recurso-en-plural>/."""
from rest_framework.routers import DefaultRouter

from asistencia.views import (
    AsignacionTurnoViewSet,
    AsistenciaDiariaViewSet,
    BitacoraViewSet,
    DispositivoViewSet,
    FeriadoViewSet,
    MarcacionViewSet,
    PeriodoAsistenciaViewSet,
    TrabajadorViewSet,
    TurnoViewSet,
)

app_name = "asistencia"

router = DefaultRouter()
router.register("turnos", TurnoViewSet, basename="turno")
router.register("marcaciones", MarcacionViewSet, basename="marcacion")
router.register("trabajadores", TrabajadorViewSet, basename="trabajador")
router.register("dispositivos", DispositivoViewSet, basename="dispositivo")
router.register("bitacora-cambios", BitacoraViewSet, basename="bitacora-cambio")
router.register("asignaciones-turno", AsignacionTurnoViewSet, basename="asignacion-turno")
router.register("feriados", FeriadoViewSet, basename="feriado")
router.register("periodos", PeriodoAsistenciaViewSet, basename="periodo")
router.register("asistencia-diaria", AsistenciaDiariaViewSet, basename="asistencia-diaria")

urlpatterns = router.urls
