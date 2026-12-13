"""Rutas del módulo Control de Asistencia: /api/asistencia/<recurso-en-plural>/."""
from rest_framework.routers import DefaultRouter

from asistencia.views import (
    AsignacionTurnoViewSet,
    AsistenciaDiariaViewSet,
    BitacoraViewSet,
    DispositivoViewSet,
    FeriadoViewSet,
    HoraExtraViewSet,
    HorasCentroCostoViewSet,
    MarcacionViewSet,
    PeriodoAsistenciaViewSet,
    ResumenPeriodoViewSet,
    SolicitudPermisoViewSet,
    TipoPermisoViewSet,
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
router.register("tipos-permiso", TipoPermisoViewSet, basename="tipo-permiso")
router.register("solicitudes-permiso", SolicitudPermisoViewSet, basename="solicitud-permiso")
router.register("horas-extra", HoraExtraViewSet, basename="hora-extra")
router.register("resumen-periodo", ResumenPeriodoViewSet, basename="resumen-periodo")
router.register("horas-centro-costo", HorasCentroCostoViewSet, basename="horas-centro-costo")

urlpatterns = router.urls
