"""Issue #43 / HU-04 · Datos externos SIMULADOS y API que lista los trabajadores."""
from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from core.models import CentroCosto, Establecimiento, Rol, Trabajador
from core.simulados import datos
from core.simulados.cargador import cargar_datos_externos

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/trabajadores/"
RRHH = {"HTTP_X_EMPRESA": "1", "HTTP_X_PERFIL": "RRHH"}


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def simulados():
    cargar_datos_externos(1)


# ----------------------------------------------------------------------
# Carga de los datos simulados
# ----------------------------------------------------------------------
def test_los_datos_simulados_se_cargan_desde_una_base_vacia():
    resumen = cargar_datos_externos(1)
    assert Trabajador.objects.count() == len(datos.TRABAJADORES) == 10
    assert Establecimiento.objects.count() == len(datos.SEDES)
    assert CentroCosto.objects.count() == len(datos.CENTROS_COSTO)
    assert Rol.objects.count() == len(datos.ROLES)
    assert resumen.creados["trabajador"] == 10


def test_la_carga_es_idempotente_y_no_pisa_cambios_manuales(simulados):
    ana = Trabajador.objects.get(codigo="T0001")
    ana.apellidos_nombres = "NOMBRE EDITADO"
    ana.save()
    resumen = cargar_datos_externos(1)
    assert Trabajador.objects.count() == 10
    assert resumen.creados.get("trabajador", 0) == 0
    assert Trabajador.objects.get(codigo="T0001").apellidos_nombres == "NOMBRE EDITADO"


def test_el_comando_carga_los_datos_y_se_puede_repetir():
    salida = StringIO()
    call_command("cargar_datos_externos_simulados", stdout=salida)
    call_command("cargar_datos_externos_simulados", stdout=salida)
    assert "SIMULADO" in salida.getvalue()
    assert Trabajador.objects.count() == 10


def test_cargar_datos_prueba_incluye_los_datos_externos_y_los_dispositivos():
    call_command("cargar_datos_prueba", stdout=StringIO())
    from asistencia.models import Dispositivo

    assert Trabajador.objects.filter(codigo__in=["T0001", "T0002"]).count() == 2
    assert set(Dispositivo.objects.values_list("codigo", flat=True)) == {"WEB-01", "MOV-01", "QR-01"}


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------
def test_rrhh_lista_los_trabajadores_de_su_empresa(api, simulados):
    respuesta = api.get(URL, **RRHH)
    assert respuesta.status_code == 200
    assert len(respuesta.data) == 10
    ana = next(t for t in respuesta.data if t["codigo"] == "T0001")
    assert ana["nombre_completo"] == "QUISPE MAMANI, ANA"
    assert ana["rol"] == "TRB" and ana["rol_nombre"] == "Trabajador"
    assert ana["establecimiento_nombre"] == "Sede principal"
    assert ana["centro_costo_codigo"] == "CC-ADM"
    assert ana["jefe_directo_nombre"] == "MAMANI CONDORI, CARLOS"
    # El contrato que ya espera el frontend: id y nombre_completo.
    assert {"id", "nombre_completo"} <= set(ana)


def test_el_listado_va_ordenado_por_apellidos_y_nombres(api, simulados):
    nombres = [t["nombre_completo"] for t in api.get(URL, **RRHH).data]
    assert nombres == sorted(nombres)


def test_no_se_listan_trabajadores_de_otra_empresa(api, simulados, trabajador_otra_empresa):
    assert all(t["empresa_id"] == 1 for t in api.get(URL, **RRHH).data)
    otra = api.get(URL, HTTP_X_EMPRESA="2", HTTP_X_PERFIL="RRHH")
    assert [t["codigo"] for t in otra.data] == ["T0003"]
    assert api.get(URL, {"empresa_id": 2}, **RRHH).status_code == 403


def test_filtros_buscar_y_activo(api, simulados):
    Trabajador.objects.filter(codigo="T0003").update(activo=False)
    assert [t["codigo"] for t in api.get(URL, {"buscar": "quispe"}, **RRHH).data] == ["T0010", "T0001"]
    assert [t["codigo"] for t in api.get(URL, {"buscar": "40333444"}, **RRHH).data] == ["T0005"]
    assert [t["codigo"] for t in api.get(URL, {"activo": "false"}, **RRHH).data] == ["T0003"]
    assert len(api.get(URL, {"activo": "true"}, **RRHH).data) == 9
    assert api.get(URL, {"activo": "quizas"}, **RRHH).status_code == 400


def test_un_jefe_directo_ve_a_su_equipo(api, simulados):
    jefe = Trabajador.objects.get(codigo="T0004")
    respuesta = api.get(URL, HTTP_X_TRABAJADOR=str(jefe.pk))
    assert sorted(t["codigo"] for t in respuesta.data) == ["T0001", "T0002", "T0003", "T0004", "T0010"]


def test_un_trabajador_sin_equipo_no_puede_listar(api, simulados):
    ana = Trabajador.objects.get(codigo="T0001")
    assert api.get(URL, HTTP_X_TRABAJADOR=str(ana.pk)).status_code == 403


def test_sin_identificar_la_sesion_se_rechaza(api, simulados):
    assert api.get(URL).status_code == 403


def test_detalle_de_un_trabajador(api, simulados):
    ana = Trabajador.objects.get(codigo="T0001")
    assert api.get(f"{URL}{ana.pk}/", **RRHH).data["codigo"] == "T0001"
    assert api.get(f"{URL}9999/", **RRHH).status_code == 404


def test_la_api_no_permite_escribir(api, simulados):
    assert api.post(URL, {}, format="json", **RRHH).status_code == 405
    assert api.delete(f"{URL}1/", **RRHH).status_code == 405


def test_endpoint_visible_en_el_esquema_openapi(api):
    rutas = api.get("/api/schema/", HTTP_ACCEPT="application/json").json()["paths"]
    assert set(rutas["/api/asistencia/trabajadores/"]) == {"get"}
