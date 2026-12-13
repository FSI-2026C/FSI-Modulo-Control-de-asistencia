"""Issue #65 · API de dispositivos: RR.HH. crea, edita y da de baja puntos de marcación de su empresa."""
import pytest
from rest_framework.test import APIClient

from asistencia.models import BitacoraCambio, Dispositivo, Estado
from core.models import Establecimiento
from tests.conftest import crear_dispositivo

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/dispositivos/"
RRHH = {"HTTP_X_EMPRESA": "1", "HTTP_X_PERFIL": "RRHH", "HTTP_X_USUARIO": "rrhh.ana"}
TRABAJADOR = {"HTTP_X_EMPRESA": "1"}
RRHH_EMPRESA_2 = {"HTTP_X_EMPRESA": "2", "HTTP_X_PERFIL": "RRHH"}


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def sede(db):
    return Establecimiento.objects.create(codigo_anexo="0000", nombre="Sede principal", direccion="Arequipa")


def _datos(sede, **extra):
    datos = {"codigo": "QR-02", "nombre": "Lector QR Cayma", "tipo_dispositivo": "QRC", "establecimiento_id": sede.pk}
    datos.update(extra)
    return datos


# ----------------------------------------------------------------------
# Crear
# ----------------------------------------------------------------------
def test_rrhh_crea_un_dispositivo_activo_con_auditoria(api, sede):
    respuesta = api.post(URL, _datos(sede), format="json", **RRHH)
    assert respuesta.status_code == 201, respuesta.data
    datos = respuesta.data
    assert datos["estado"] == "A"
    assert datos["empresa_id"] == 1
    assert datos["creado_por"] == "rrhh.ana"
    assert datos["tipo_dispositivo"] == "QRC"
    assert datos["requiere_ubicacion"] == "N"
    assert datos["establecimiento_nombre"] == "Sede principal"
    assert datos["tiene_marcaciones"] is False


def test_la_empresa_sale_de_la_sesion_aunque_el_cuerpo_diga_otra(api, sede):
    respuesta = api.post(URL, _datos(sede, empresa_id=2), format="json", **RRHH)
    assert respuesta.status_code == 201
    assert Dispositivo.objects.get(pk=respuesta.data["id"]).empresa_id == 1


def test_el_metodo_movil_exige_ubicacion(api, sede):
    respuesta = api.post(URL, _datos(sede, codigo="MOV-02", tipo_dispositivo="MOV"), format="json", **RRHH)
    assert respuesta.status_code == 201
    assert respuesta.data["requiere_ubicacion"] == "S"


@pytest.mark.parametrize(
    "cambios, campo",
    [
        ({"codigo": "qr-01"}, "codigo"),  # repetido sin distinguir mayúsculas
        ({"codigo": "con espacio"}, "codigo"),
        ({"codigo": "a/b"}, "codigo"),
        ({"codigo": ""}, "codigo"),
        ({"nombre": "Lector | QR"}, "nombre"),
        ({"nombre": "   "}, "nombre"),
        ({"tipo_dispositivo": "XYZ"}, "tipo_dispositivo"),
        ({"tipo_dispositivo": "BIO"}, "tipo_dispositivo"),  # inactivo en la v1
        ({"establecimiento_id": 9999}, "establecimiento_id"),
        ({"establecimiento_id": 0}, "establecimiento_id"),
    ],
)
def test_datos_invalidos_responden_400_indicando_el_campo(api, sede, dispositivo_qr, cambios, campo):
    respuesta = api.post(URL, _datos(sede, **cambios), format="json", **RRHH)
    assert respuesta.status_code == 400
    assert campo in respuesta.data


def test_faltan_campos_obligatorios_responde_400(api):
    respuesta = api.post(URL, {}, format="json", **RRHH)
    assert respuesta.status_code == 400
    assert {"codigo", "nombre", "tipo_dispositivo", "establecimiento_id"} <= set(respuesta.data)


def test_una_sede_inactiva_se_rechaza(api, sede):
    sede.activo = False
    sede.save()
    respuesta = api.post(URL, _datos(sede), format="json", **RRHH)
    assert respuesta.status_code == 400
    assert "inactiva" in str(respuesta.data["establecimiento_id"])


def test_el_mismo_codigo_puede_existir_en_otra_empresa(api, sede, dispositivo_qr):
    respuesta = api.post(URL, _datos(sede, codigo="QR-01"), format="json", **RRHH_EMPRESA_2)
    assert respuesta.status_code == 201


# ----------------------------------------------------------------------
# Permisos
# ----------------------------------------------------------------------
def test_sin_identificar_la_empresa_se_rechaza(api, sede):
    assert api.get(URL).status_code == 403
    assert api.post(URL, _datos(sede), format="json").status_code == 403


def test_quien_no_es_rrhh_puede_listar_pero_no_modificar(api, sede, dispositivo_qr):
    assert api.get(URL, **TRABAJADOR).status_code == 200
    assert api.get(f"{URL}{dispositivo_qr.pk}/", **TRABAJADOR).status_code == 200
    assert api.post(URL, _datos(sede), format="json", **TRABAJADOR).status_code == 403
    assert api.put(f"{URL}{dispositivo_qr.pk}/", _datos(sede), format="json", **TRABAJADOR).status_code == 403
    assert api.patch(f"{URL}{dispositivo_qr.pk}/", {"nombre": "x"}, format="json", **TRABAJADOR).status_code == 403
    assert api.delete(f"{URL}{dispositivo_qr.pk}/", **TRABAJADOR).status_code == 403
    dispositivo_qr.refresh_from_db()
    assert dispositivo_qr.estado == Estado.ACTIVO


def test_rrhh_de_otra_empresa_no_ve_ni_modifica_dispositivos_ajenos(api, dispositivo_qr):
    assert api.get(URL, **RRHH_EMPRESA_2).data == []
    assert api.get(f"{URL}{dispositivo_qr.pk}/", **RRHH_EMPRESA_2).status_code == 403
    assert api.patch(f"{URL}{dispositivo_qr.pk}/", {"nombre": "x"}, format="json", **RRHH_EMPRESA_2).status_code == 403
    assert api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH_EMPRESA_2).status_code == 403
    dispositivo_qr.refresh_from_db()
    assert dispositivo_qr.estado == Estado.ACTIVO


# ----------------------------------------------------------------------
# Editar
# ----------------------------------------------------------------------
def test_editar_con_patch_actualiza_auditoria_y_conserva_el_id(api, dispositivo_qr):
    respuesta = api.patch(f"{URL}{dispositivo_qr.pk}/", {"nombre": "Lector principal"}, format="json", **RRHH)
    assert respuesta.status_code == 200
    assert respuesta.data["id"] == dispositivo_qr.pk
    assert respuesta.data["nombre"] == "Lector principal"
    assert respuesta.data["actualizado_por"] == "rrhh.ana"
    assert respuesta.data["actualizado_en"] is not None


def test_editar_con_put_reemplaza_los_campos(api, sede, dispositivo_qr):
    respuesta = api.put(
        f"{URL}{dispositivo_qr.pk}/", _datos(sede, codigo="QR-01", nombre="Otro nombre"), format="json", **RRHH
    )
    assert respuesta.status_code == 200
    assert respuesta.data["nombre"] == "Otro nombre"


def test_se_puede_conservar_el_propio_codigo_al_editar(api, dispositivo_qr):
    respuesta = api.patch(f"{URL}{dispositivo_qr.pk}/", {"codigo": "QR-01"}, format="json", **RRHH)
    assert respuesta.status_code == 200


def test_editar_con_el_codigo_de_otro_dispositivo_responde_400(api, dispositivo_qr, dispositivo_web):
    respuesta = api.patch(f"{URL}{dispositivo_qr.pk}/", {"codigo": "WEB-01"}, format="json", **RRHH)
    assert respuesta.status_code == 400
    assert "codigo" in respuesta.data


def test_con_marcaciones_no_cambian_el_codigo_ni_el_tipo_pero_si_el_nombre(api, trabajador, dispositivo_web):
    marcar = APIClient().post(
        "/api/asistencia/marcaciones/",
        {"trabajador": trabajador.pk, "tipo_marcacion": "ENT", "dispositivo": "WEB-01"},
        format="json",
    )
    assert marcar.status_code == 201
    detalle = api.get(f"{URL}{dispositivo_web.pk}/", **RRHH)
    assert detalle.data["tiene_marcaciones"] is True

    codigo = api.patch(f"{URL}{dispositivo_web.pk}/", {"codigo": "WEB-99"}, format="json", **RRHH)
    tipo = api.patch(f"{URL}{dispositivo_web.pk}/", {"tipo_dispositivo": "MOV"}, format="json", **RRHH)
    nombre = api.patch(f"{URL}{dispositivo_web.pk}/", {"nombre": "Portal"}, format="json", **RRHH)
    assert codigo.status_code == 400 and "codigo" in codigo.data
    assert tipo.status_code == 400 and "tipo_dispositivo" in tipo.data
    assert nombre.status_code == 200


# ----------------------------------------------------------------------
# Dar de baja y reactivar
# ----------------------------------------------------------------------
def test_delete_es_baja_logica_y_no_borra_de_la_bd(api, dispositivo_qr):
    assert api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH).status_code == 204
    dispositivo_qr.refresh_from_db()
    assert dispositivo_qr.estado == Estado.INACTIVO
    assert dispositivo_qr.actualizado_por == "rrhh.ana"
    assert Dispositivo.objects.filter(pk=dispositivo_qr.pk).exists()


def test_la_baja_es_idempotente_y_se_registra_una_sola_vez_en_la_bitacora(api, dispositivo_qr):
    api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH)
    assert api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH).status_code == 204
    assert BitacoraCambio.objects.filter(entidad="dispositivo", accion="B").count() == 1


def test_un_dispositivo_dado_de_baja_ya_no_acepta_marcaciones(api, trabajador, dispositivo_qr):
    api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH)
    respuesta = APIClient().post(
        "/api/asistencia/marcaciones/",
        {"trabajador": trabajador.pk, "tipo_marcacion": "ENT", "dispositivo": "QR-01"},
        format="json",
    )
    assert respuesta.status_code == 400
    assert "inactivo" in str(respuesta.data["dispositivo"])


def test_se_puede_reactivar_con_patch_estado(api, dispositivo_qr):
    api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH)
    respuesta = api.patch(f"{URL}{dispositivo_qr.pk}/", {"estado": "A"}, format="json", **RRHH)
    assert respuesta.status_code == 200 and respuesta.data["estado"] == "A"


def test_dar_de_baja_un_dispositivo_inexistente_responde_404(api):
    assert api.delete(f"{URL}9999/", **RRHH).status_code == 404


# ----------------------------------------------------------------------
# Listado
# ----------------------------------------------------------------------
def test_el_listado_filtra_por_estado_tipo_y_sede(api, dispositivo_web, dispositivo_movil, dispositivo_qr):
    api.delete(f"{URL}{dispositivo_qr.pk}/", **RRHH)
    assert [d["codigo"] for d in api.get(URL, **RRHH).data] == ["MOV-01", "WEB-01"]
    assert [d["codigo"] for d in api.get(URL, {"estado": "I"}, **RRHH).data] == ["QR-01"]
    assert len(api.get(URL, {"estado": "todos"}, **RRHH).data) == 3
    assert [d["codigo"] for d in api.get(URL, {"tipo_dispositivo": "MOV"}, **RRHH).data] == ["MOV-01"]
    assert len(api.get(URL, {"establecimiento_id": 1, "estado": "todos"}, **RRHH).data) == 3
    assert api.get(URL, {"estado": "Z"}, **RRHH).status_code == 400
    assert api.get(URL, {"establecimiento_id": "abc"}, **RRHH).status_code == 400


# ----------------------------------------------------------------------
# Bitácora y OpenAPI
# ----------------------------------------------------------------------
def test_crear_editar_y_dar_de_baja_quedan_en_la_bitacora(api, sede):
    creado = api.post(URL, _datos(sede), format="json", **RRHH).data
    api.patch(f"{URL}{creado['id']}/", {"nombre": "Lector renombrado"}, format="json", **RRHH)
    api.delete(f"{URL}{creado['id']}/", **RRHH)

    cambios = list(BitacoraCambio.objects.filter(entidad="dispositivo", entidad_id=creado["id"]).order_by("id"))
    assert [c.accion for c in cambios] == ["C", "M", "B"]
    assert cambios[1].detalle == {"nombre": {"antes": "Lector QR Cayma", "despues": "Lector renombrado"}}
    assert all(c.creado_por == "rrhh.ana" and c.empresa_id == 1 for c in cambios)


def test_editar_sin_cambios_no_escribe_en_la_bitacora(api, dispositivo_qr):
    api.patch(f"{URL}{dispositivo_qr.pk}/", {"nombre": dispositivo_qr.nombre}, format="json", **RRHH)
    assert not BitacoraCambio.objects.filter(accion="M").exists()


def test_endpoints_de_dispositivos_visibles_en_el_esquema_openapi(api):
    rutas = api.get("/api/schema/", HTTP_ACCEPT="application/json").json()["paths"]
    assert set(rutas["/api/asistencia/dispositivos/"]) == {"get", "post"}
    assert set(rutas["/api/asistencia/dispositivos/{id}/"]) == {"get", "put", "patch", "delete"}


def test_el_formulario_obtiene_las_sedes_activas(api, sede):
    inactiva = Establecimiento.objects.create(codigo_anexo="0009", nombre="Cerrada", activo=False)
    respuesta = api.get("/api/asistencia/sedes/", **TRABAJADOR)
    assert respuesta.status_code == 200
    assert [s["nombre"] for s in respuesta.data] == ["Sede principal"]
    assert inactiva.pk not in [s["id"] for s in respuesta.data]
    assert api.get("/api/asistencia/sedes/").status_code == 403
