"""Rutas del módulo Control de Asistencia: /api/asistencia/<recurso-en-plural>/."""
from rest_framework.routers import DefaultRouter

from asistencia.views import MarcacionViewSet, TurnoViewSet, TrabajadorViewSet, DispositivoViewSet, BitacoraViewSet

app_name = "asistencia"

router = DefaultRouter()
router.register("turnos", TurnoViewSet, basename="turno")
router.register("marcaciones", MarcacionViewSet, basename="marcacion")
router.register("trabajadores", TrabajadorViewSet, basename="trabajador")
router.register("dispositivos", DispositivoViewSet, basename="dispositivo")
router.register("bitacora-cambios", BitacoraViewSet, basename="bitacora-cambio")

urlpatterns = router.urls
