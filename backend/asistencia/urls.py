"""Rutas del módulo Control de Asistencia: /api/asistencia/<recurso-en-plural>/."""
from rest_framework.routers import DefaultRouter

from asistencia.views import (
    BitacoraCambioViewSet,
    DispositivoViewSet,
    MarcacionViewSet,
    SedeViewSet,
    TrabajadorViewSet,
    TurnoViewSet,
)

app_name = "asistencia"

router = DefaultRouter()
router.register("turnos", TurnoViewSet, basename="turno")
router.register("marcaciones", MarcacionViewSet, basename="marcacion")
router.register("sedes", SedeViewSet, basename="sede")
router.register("trabajadores", TrabajadorViewSet, basename="trabajador")
router.register("dispositivos", DispositivoViewSet, basename="dispositivo")
router.register("bitacora-cambios", BitacoraCambioViewSet, basename="bitacora-cambio")

urlpatterns = router.urls
