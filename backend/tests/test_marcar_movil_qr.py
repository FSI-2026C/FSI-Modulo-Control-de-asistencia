"""Issue #66 · Contrato de API que usa la pantalla Marcar con los métodos móvil (con ubicación) y QR (simulado)."""
import pytest
from rest_framework.test import APIClient

from asistencia.models import Marcacion

pytestmark = pytest.mark.django_db
URL = "/api/asistencia/marcaciones/"
SESION = {"HTTP_X_EMPRESA": "1"}


@pytest.fixture
def api():
    return APIClient()


def _marcar(api, trabajador, dispositivo, tipo="ENT", **extra):
    return api.post(
        URL, {"trabajador": trabajador.pk, "tipo_marcacion": tipo, "dispositivo": dispositivo, **extra}, format="json"
    )


def test_la_pantalla_descubre_el_dispositivo_movil_y_el_qr_activos(api, dispositivo_web, dispositivo_movil, dispositivo_qr):
    moviles = api.get("/api/asistencia/dispositivos/", {"tipo_dispositivo": "MOV"}, **SESION)
    qr = api.get("/api/asistencia/dispositivos/", {"tipo_dispositivo": "QRC"}, **SESION)
    assert [d["codigo"] for d in moviles.data] == ["MOV-01"] and moviles.data[0]["requiere_ubicacion"] == "S"
    assert [d["codigo"] for d in qr.data] == ["QR-01"] and qr.data[0]["requiere_ubicacion"] == "N"


def test_marcar_por_movil_guarda_la_ubicacion(api, trabajador, dispositivo_movil):
    respuesta = _marcar(api, trabajador, "MOV-01", latitud="-16.409047", longitud="-71.537451")
    assert respuesta.status_code == 201, respuesta.data
    assert respuesta.data["tipo_dispositivo"] == "MOV"
    marcacion = Marcacion.objects.get(pk=respuesta.data["id"])
    assert float(marcacion.latitud) == pytest.approx(-16.409047)
    assert float(marcacion.longitud) == pytest.approx(-71.537451)


def test_marcar_por_movil_rechaza_coordenadas_fuera_de_rango_o_incompletas(api, trabajador, dispositivo_movil):
    assert _marcar(api, trabajador, "MOV-01", latitud="95", longitud="-71.5").status_code == 400
    assert _marcar(api, trabajador, "MOV-01", latitud="-16.4").status_code == 400


def test_marcar_por_movil_rechaza_mas_de_seis_decimales(api, trabajador, dispositivo_movil):
    # Por eso la pantalla redondea la ubicación del navegador a 6 decimales antes de enviarla.
    assert _marcar(api, trabajador, "MOV-01", latitud="-16.40904712345", longitud="-71.5").status_code == 400


def test_marcar_por_qr_registra_sin_ubicacion_y_no_acepta_coordenadas(api, trabajador, dispositivo_qr):
    ok = _marcar(api, trabajador, "QR-01")
    assert ok.status_code == 201 and ok.data["tipo_dispositivo"] == "QRC"
    assert ok.data["latitud"] is None and ok.data["ip_origen"] is None
    assert _marcar(api, trabajador, "QR-01", tipo="SAL", latitud="-16.4", longitud="-71.5").status_code == 400


def test_las_marcaciones_por_cada_metodo_se_consultan_con_su_tipo(api, trabajador, dispositivo_web, dispositivo_movil, dispositivo_qr):
    _marcar(api, trabajador, "WEB-01", tipo="ENT")
    _marcar(api, trabajador, "MOV-01", tipo="IRF", latitud="-16.4", longitud="-71.5")
    _marcar(api, trabajador, "QR-01", tipo="FRF")
    respuesta = api.get(
        URL, {"trabajador_id": trabajador.pk, "desde": "2000-01-01", "hasta": "2999-12-31"},
        HTTP_X_TRABAJADOR=str(trabajador.pk),
    )
    assert sorted(m["tipo_dispositivo"] for m in respuesta.data["results"]) == ["MOV", "QRC", "WEB"]
