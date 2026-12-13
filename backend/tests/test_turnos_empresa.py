"""Issue #63 · Seguridad: los turnos se ven, editan y dan de baja solo dentro de la empresa del usuario."""
import pytest
from rest_framework.test import APIClient

from asistencia.models import Estado, Turno

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/turnos/"
EMPRESA_1 = {"HTTP_X_EMPRESA": "1"}
EMPRESA_2 = {"HTTP_X_EMPRESA": "2"}


def _payload(**extra):
    datos = {
        "empresa_id": 1,
        "nombre": "Mañana",
        "hora_entrada": "08:00",
        "hora_salida": "17:00",
        "tolerancia_min": 10,
        "refrigerio_min": 60,
        "cruza_medianoche": "N",
        "dias": [{"dia_semana": d, "laborable": "S"} for d in range(1, 6)],
    }
    datos.update(extra)
    return datos


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def turno_empresa_2():
    return Turno.objects.create(
        empresa_id=2, nombre="Turno ajeno", hora_entrada="09:00", hora_salida="18:00", creado_por="seed"
    )


@pytest.fixture
def turno_empresa_1():
    return Turno.objects.create(
        empresa_id=1, nombre="Turno propio", hora_entrada="08:00", hora_salida="17:00", creado_por="seed"
    )


# ----------------------------------------------------------------------
# Sin empresa identificada, nada se permite
# ----------------------------------------------------------------------
def test_sin_identificar_la_empresa_listar_y_crear_responden_403(api):
    assert api.get(URL).status_code == 403
    assert api.post(URL, _payload(), format="json").status_code == 403
    assert Turno.objects.count() == 0


def test_la_empresa_tambien_se_identifica_por_el_trabajador(api, trabajador, turno_empresa_1, turno_empresa_2):
    respuesta = api.get(URL, HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert respuesta.status_code == 200
    assert [t["id"] for t in respuesta.data] == [turno_empresa_1.pk]


def test_una_cabecera_de_empresa_distinta_a_la_del_trabajador_se_rechaza(api, trabajador):
    respuesta = api.get(URL, HTTP_X_TRABAJADOR=str(trabajador.pk), HTTP_X_EMPRESA="2")
    assert respuesta.status_code == 403
    assert "no coincide" in respuesta.data["detail"]


# ----------------------------------------------------------------------
# Ver
# ----------------------------------------------------------------------
def test_el_listado_solo_trae_turnos_de_la_empresa_de_la_sesion(api, turno_empresa_1, turno_empresa_2):
    propios = api.get(URL, {"estado": "todos"}, **EMPRESA_1)
    ajenos = api.get(URL, {"estado": "todos"}, **EMPRESA_2)
    assert [t["id"] for t in propios.data] == [turno_empresa_1.pk]
    assert [t["id"] for t in ajenos.data] == [turno_empresa_2.pk]


def test_pedir_el_listado_de_otra_empresa_con_empresa_id_responde_403(api, turno_empresa_2):
    respuesta = api.get(URL, {"empresa_id": 2}, **EMPRESA_1)
    assert respuesta.status_code == 403
    assert "otra empresa" in respuesta.data["detail"]


def test_ver_el_detalle_de_un_turno_de_otra_empresa_responde_403(api, turno_empresa_2):
    respuesta = api.get(f"{URL}{turno_empresa_2.pk}/", **EMPRESA_1)
    assert respuesta.status_code == 403
    assert "nombre" not in respuesta.data  # no se filtra ningún dato del turno ajeno


def test_ver_el_detalle_de_un_turno_propio_responde_200(api, turno_empresa_1):
    assert api.get(f"{URL}{turno_empresa_1.pk}/", **EMPRESA_1).status_code == 200


# ----------------------------------------------------------------------
# Editar
# ----------------------------------------------------------------------
def test_editar_con_put_un_turno_de_otra_empresa_responde_403_y_no_cambia_nada(api, turno_empresa_2):
    respuesta = api.put(
        f"{URL}{turno_empresa_2.pk}/", _payload(empresa_id=2, nombre="Hackeado"), format="json", **EMPRESA_1
    )
    assert respuesta.status_code == 403
    turno_empresa_2.refresh_from_db()
    assert turno_empresa_2.nombre == "Turno ajeno"
    assert turno_empresa_2.actualizado_en is None


def test_editar_con_patch_un_turno_de_otra_empresa_responde_403(api, turno_empresa_2):
    respuesta = api.patch(f"{URL}{turno_empresa_2.pk}/", {"tolerancia_min": 99}, format="json", **EMPRESA_1)
    assert respuesta.status_code == 403
    turno_empresa_2.refresh_from_db()
    assert turno_empresa_2.tolerancia_min == 10


def test_no_se_puede_mover_un_turno_propio_a_otra_empresa(api, turno_empresa_1):
    respuesta = api.patch(f"{URL}{turno_empresa_1.pk}/", {"empresa_id": 2}, format="json", **EMPRESA_1)
    assert respuesta.status_code == 403
    turno_empresa_1.refresh_from_db()
    assert turno_empresa_1.empresa_id == 1


def test_editar_un_turno_propio_funciona(api, turno_empresa_1):
    respuesta = api.patch(f"{URL}{turno_empresa_1.pk}/", {"tolerancia_min": 20}, format="json", **EMPRESA_1)
    assert respuesta.status_code == 200
    assert respuesta.data["tolerancia_min"] == 20


# ----------------------------------------------------------------------
# Dar de baja
# ----------------------------------------------------------------------
def test_dar_de_baja_un_turno_de_otra_empresa_responde_403_y_sigue_activo(api, turno_empresa_2):
    respuesta = api.delete(f"{URL}{turno_empresa_2.pk}/", **EMPRESA_1)
    assert respuesta.status_code == 403
    turno_empresa_2.refresh_from_db()
    assert turno_empresa_2.estado == Estado.ACTIVO


def test_dar_de_baja_un_turno_propio_funciona(api, turno_empresa_1):
    assert api.delete(f"{URL}{turno_empresa_1.pk}/", **EMPRESA_1).status_code == 204
    turno_empresa_1.refresh_from_db()
    assert turno_empresa_1.estado == Estado.INACTIVO


# ----------------------------------------------------------------------
# Crear
# ----------------------------------------------------------------------
def test_crear_un_turno_en_otra_empresa_responde_403_y_no_se_guarda(api):
    respuesta = api.post(URL, _payload(empresa_id=2), format="json", **EMPRESA_1)
    assert respuesta.status_code == 403
    assert Turno.objects.count() == 0


def test_crear_un_turno_en_la_empresa_propia_responde_201(api):
    respuesta = api.post(URL, _payload(), format="json", **EMPRESA_1)
    assert respuesta.status_code == 201
    assert Turno.objects.get(pk=respuesta.data["id"]).empresa_id == 1
