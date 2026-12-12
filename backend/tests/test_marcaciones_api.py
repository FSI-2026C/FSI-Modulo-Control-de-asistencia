"""Pruebas de HU-02 · Marcación (issues #16, #17, #18): CA-01 a CA-12 de punta a punta."""
from datetime import date, datetime, timedelta, timezone as tz
from decimal import Decimal

import pytest
from django.db import DatabaseError, IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from django.db import connection

from asistencia.models import Marcacion, TipoMarcacion
from asistencia.services import marcaciones as servicio

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/marcaciones/"


def _payload(trabajador, dispositivo, **extra):
    datos = {"trabajador": trabajador.pk, "tipo_marcacion": "ENT", "dispositivo": dispositivo.codigo}
    datos.update(extra)
    return datos


def _marcar(api, trabajador, dispositivo, **extra):
    return api.post(URL, _payload(trabajador, dispositivo, **extra), format="json", HTTP_X_USUARIO="ana.quispe")


def _reloj_controlado(monkeypatch) -> dict:
    """Fija la hora que ve el servicio; el test la avanza con reloj["ahora"] += timedelta(...)."""
    reloj = {"ahora": timezone.now().replace(microsecond=0)}
    monkeypatch.setattr(servicio.timezone, "now", lambda: reloj["ahora"])
    return reloj


def _crear_en_bd(trabajador, dispositivo, tipo="ENT", cuando=None, **extra):
    return Marcacion.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        fecha_hora=cuando or timezone.now(),
        tipo_marcacion_id=tipo,
        dispositivo=dispositivo,
        creado_por="prueba",
        **extra,
    )


# ----------------------------------------------------------------------
# CA-01 · Marcación válida → 201 con hora del servidor y creado_por
# ----------------------------------------------------------------------
def test_ca01_marcacion_valida_responde_201_con_hora_del_servidor(api, trabajador, dispositivo_web):
    antes = timezone.now()
    respuesta = _marcar(api, trabajador, dispositivo_web)
    assert respuesta.status_code == 201, respuesta.data
    datos = respuesta.data
    assert datos["tipo_marcacion"] == "ENT"
    assert datos["dispositivo"] == "WEB-01"
    assert datos["tipo_dispositivo"] == "WEB"
    assert datos["es_manual"] == "N"
    assert datos["creado_por"] == "ana.quispe"
    assert datos["trabajador_nombre"] == "QUISPE MAMANI, ANA"
    assert datos["empresa_id"] == trabajador.empresa_id

    marcacion = Marcacion.objects.get(pk=datos["id"])
    assert antes <= marcacion.fecha_hora <= timezone.now()
    assert marcacion.fecha_hora.tzinfo is not None  # instante con zona (se guarda en UTC)
    assert marcacion.creado_por == "ana.quispe"


def test_ca01_sin_cabecera_x_usuario_registra_sistema(api, trabajador, dispositivo_web):
    respuesta = api.post(URL, _payload(trabajador, dispositivo_web), format="json")
    assert respuesta.status_code == 201
    assert respuesta.data["creado_por"] == "sistema"


def test_ca01_tipo_de_marcacion_se_acepta_en_minusculas(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, tipo_marcacion="sal")
    assert respuesta.status_code == 201
    assert respuesta.data["tipo_marcacion"] == "SAL"


# ----------------------------------------------------------------------
# CA-02 · La hora enviada por el cliente se ignora
# ----------------------------------------------------------------------
def test_ca02_fecha_hora_del_cliente_se_ignora(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, fecha_hora="2000-01-01T00:00:00Z")
    assert respuesta.status_code == 201
    marcacion = Marcacion.objects.get(pk=respuesta.data["id"])
    assert marcacion.fecha_hora.year == timezone.now().year
    assert (timezone.now() - marcacion.fecha_hora) < timedelta(minutes=1)


# ----------------------------------------------------------------------
# CA-03 · Duplicado exacto → 400 y UNIQUE en la BD
# ----------------------------------------------------------------------
def test_ca03_unique_en_bd_rechaza_duplicado_exacto(trabajador, dispositivo_web):
    instante = timezone.now()
    _crear_en_bd(trabajador, dispositivo_web, cuando=instante)
    with pytest.raises(IntegrityError), transaction.atomic():
        _crear_en_bd(trabajador, dispositivo_web, cuando=instante)
    # Mismo instante con otro tipo sí se permite.
    _crear_en_bd(trabajador, dispositivo_web, tipo="SAL", cuando=instante)
    assert Marcacion.objects.count() == 2


@override_settings(ASISTENCIA_VENTANA_ANTIDUPLICADO_SEG=0)
def test_ca03_servicio_traduce_el_unique_a_400(api, trabajador, dispositivo_web, monkeypatch):
    fijo = timezone.now().replace(microsecond=0)
    monkeypatch.setattr(servicio.timezone, "now", lambda: fijo)
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201
    repetida = _marcar(api, trabajador, dispositivo_web)
    assert repetida.status_code == 400
    assert "non_field_errors" in repetida.data
    assert Marcacion.objects.count() == 1


# ----------------------------------------------------------------------
# CA-04 · Ventana anti-duplicado configurable
# ----------------------------------------------------------------------
def test_ca04_segunda_marcacion_del_mismo_tipo_dentro_de_la_ventana_responde_400(api, trabajador, dispositivo_web, monkeypatch):
    reloj = _reloj_controlado(monkeypatch)
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201
    reloj["ahora"] += timedelta(seconds=5)
    segunda = _marcar(api, trabajador, dispositivo_web)
    assert segunda.status_code == 400
    assert "ventana anti-duplicado" in segunda.data["non_field_errors"][0]
    assert Marcacion.objects.count() == 1


def test_ca04_otro_tipo_dentro_de_la_ventana_si_se_acepta(api, trabajador, dispositivo_web):
    assert _marcar(api, trabajador, dispositivo_web, tipo_marcacion="ENT").status_code == 201
    assert _marcar(api, trabajador, dispositivo_web, tipo_marcacion="IRF").status_code == 201


def test_ca04_la_ventana_no_afecta_a_otro_trabajador(api, trabajador, otro_trabajador, dispositivo_web):
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201
    assert _marcar(api, otro_trabajador, dispositivo_web).status_code == 201


def test_ca04_fuera_de_la_ventana_se_acepta(api, trabajador, dispositivo_web):
    _crear_en_bd(trabajador, dispositivo_web, cuando=timezone.now() - timedelta(seconds=servicio.ventana_antiduplicado_seg() + 1))
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201


@override_settings(ASISTENCIA_VENTANA_ANTIDUPLICADO_SEG=0)
def test_ca04_la_ventana_es_un_parametro_configurable(api, trabajador, dispositivo_web, monkeypatch):
    # Instantes controlados y distintos: en Windows el reloj tiene ~15 ms de resolución y dos
    # peticiones seguidas pueden caer en el mismo instante (eso sería el duplicado exacto de CA-03).
    reloj = _reloj_controlado(monkeypatch)
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201
    reloj["ahora"] += timedelta(seconds=1)
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201
    assert Marcacion.objects.count() == 2


# ----------------------------------------------------------------------
# CA-05 · Tipo de marcación inválido o inactivo
# ----------------------------------------------------------------------
@pytest.mark.parametrize("tipo", ["XYZ", "", "ENTRADA", "123"])
def test_ca05_tipo_invalido_responde_400(api, trabajador, dispositivo_web, tipo):
    respuesta = _marcar(api, trabajador, dispositivo_web, tipo_marcacion=tipo)
    assert respuesta.status_code == 400
    assert "tipo_marcacion" in respuesta.data


def test_ca05_tipo_inactivo_responde_400(api, trabajador, dispositivo_web):
    TipoMarcacion.objects.filter(pk="IRF").update(estado="I")
    respuesta = _marcar(api, trabajador, dispositivo_web, tipo_marcacion="IRF")
    assert respuesta.status_code == 400
    assert "inactivo" in respuesta.data["tipo_marcacion"][0]


# ----------------------------------------------------------------------
# CA-06 · Dispositivo inexistente o inactivo
# ----------------------------------------------------------------------
def test_ca06_dispositivo_inexistente_responde_400(api, trabajador, dispositivo_web):
    respuesta = api.post(URL, {**_payload(trabajador, dispositivo_web), "dispositivo": "NO-EXISTE"}, format="json")
    assert respuesta.status_code == 400
    assert "dispositivo" in respuesta.data


def test_ca06_dispositivo_inactivo_responde_400(api, trabajador, dispositivo_inactivo):
    respuesta = _marcar(api, trabajador, dispositivo_inactivo)
    assert respuesta.status_code == 400
    assert "inactivo" in respuesta.data["dispositivo"][0]


def test_ca06_dispositivo_de_otra_empresa_no_sirve(api, trabajador_otra_empresa, dispositivo_web):
    respuesta = _marcar(api, trabajador_otra_empresa, dispositivo_web)
    assert respuesta.status_code == 400
    assert "dispositivo" in respuesta.data


def test_ca06_metodo_biometrico_inactivo_responde_400(api, trabajador):
    from tests.conftest import crear_dispositivo

    bio = crear_dispositivo("BIO-01", "BIO")
    respuesta = _marcar(api, trabajador, bio)
    assert respuesta.status_code == 400
    assert "BIO" in respuesta.data["dispositivo"][0]


# ----------------------------------------------------------------------
# CA-07 · Observación
# ----------------------------------------------------------------------
@pytest.mark.parametrize("observacion", ["con|barra", "con/barra", "con\\barra", "x" * 201])
def test_ca07_observacion_invalida_responde_400(api, trabajador, dispositivo_web, observacion):
    respuesta = _marcar(api, trabajador, dispositivo_web, observacion=observacion)
    assert respuesta.status_code == 400
    assert "observacion" in respuesta.data


def test_ca07_observacion_valida_se_guarda_recortada(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, observacion="  Llegué por la puerta 2  ")
    assert respuesta.status_code == 201
    assert respuesta.data["observacion"] == "Llegué por la puerta 2"


def test_ca07_observacion_vacia_se_guarda_como_nulo(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, observacion="   ")
    assert respuesta.status_code == 201
    assert respuesta.data["observacion"] is None


# ----------------------------------------------------------------------
# CA-08 · Coordenadas (solo método móvil)
# ----------------------------------------------------------------------
def test_ca08_movil_guarda_solo_las_coordenadas_de_la_marcacion(api, trabajador, dispositivo_movil):
    respuesta = _marcar(api, trabajador, dispositivo_movil, latitud="-16.409047", longitud="-71.537451")
    assert respuesta.status_code == 201, respuesta.data
    marcacion = Marcacion.objects.get(pk=respuesta.data["id"])
    assert marcacion.latitud == Decimal("-16.409047")
    assert marcacion.longitud == Decimal("-71.537451")
    assert marcacion.ip_origen is None  # la IP solo se guarda en el método web


@pytest.mark.parametrize(
    "latitud,longitud,campo",
    [("91", "0", "latitud"), ("-90.5", "0", "latitud"), ("0", "180.1", "longitud"), ("0", "-181", "longitud")],
)
def test_ca08_coordenadas_fuera_de_rango_responden_400(api, trabajador, dispositivo_movil, latitud, longitud, campo):
    respuesta = _marcar(api, trabajador, dispositivo_movil, latitud=latitud, longitud=longitud)
    assert respuesta.status_code == 400
    assert campo in respuesta.data


def test_ca08_latitud_sin_longitud_responde_400(api, trabajador, dispositivo_movil):
    respuesta = _marcar(api, trabajador, dispositivo_movil, latitud="-16.4")
    assert respuesta.status_code == 400
    assert "longitud" in respuesta.data


def test_ca08_longitud_sin_latitud_responde_400(api, trabajador, dispositivo_movil):
    respuesta = _marcar(api, trabajador, dispositivo_movil, longitud="-71.5")
    assert respuesta.status_code == 400
    assert "latitud" in respuesta.data


def test_ca08_coordenadas_en_metodo_web_responden_400(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, latitud="-16.4", longitud="-71.5")
    assert respuesta.status_code == 400
    assert "latitud" in respuesta.data


def test_ca08_movil_sin_coordenadas_se_acepta(api, trabajador, dispositivo_movil):
    assert _marcar(api, trabajador, dispositivo_movil).status_code == 201


def test_ca08_check_en_bd_rechaza_coordenadas_invalidas(trabajador, dispositivo_movil):
    with pytest.raises(IntegrityError), transaction.atomic():
        _crear_en_bd(trabajador, dispositivo_movil, latitud=Decimal("95"), longitud=Decimal("0"))
    with pytest.raises(IntegrityError), transaction.atomic():
        _crear_en_bd(trabajador, dispositivo_movil, latitud=Decimal("10"))  # sin longitud


# ----------------------------------------------------------------------
# CA-09 · Inmutabilidad: 405 en la API y rechazo en la BD
# ----------------------------------------------------------------------
@pytest.mark.parametrize("metodo", ["put", "patch", "delete"])
def test_ca09_put_patch_delete_responden_405(api, trabajador, dispositivo_web, metodo):
    marcacion = _crear_en_bd(trabajador, dispositivo_web)
    respuesta = getattr(api, metodo)(f"{URL}{marcacion.pk}/", {"observacion": "x"}, format="json")
    assert respuesta.status_code == 405
    assert Marcacion.objects.filter(pk=marcacion.pk, observacion__isnull=True).exists()


def test_ca09_la_bd_rechaza_update_sobre_marcacion(trabajador, dispositivo_web):
    marcacion = _crear_en_bd(trabajador, dispositivo_web)
    with pytest.raises(DatabaseError, match="inmutable"), transaction.atomic():
        Marcacion.objects.filter(pk=marcacion.pk).update(observacion="editada")
    assert Marcacion.objects.get(pk=marcacion.pk).observacion is None


def test_ca09_la_bd_rechaza_delete_sobre_marcacion(trabajador, dispositivo_web):
    marcacion = _crear_en_bd(trabajador, dispositivo_web)
    with pytest.raises(DatabaseError, match="inmutable"), transaction.atomic():
        Marcacion.objects.filter(pk=marcacion.pk).delete()
    assert Marcacion.objects.filter(pk=marcacion.pk).exists()


# ----------------------------------------------------------------------
# CA-10 · Método web guarda la IP de origen
# ----------------------------------------------------------------------
def test_ca10_web_guarda_la_ip_de_origen(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web)
    assert respuesta.status_code == 201
    assert respuesta.data["ip_origen"] == "127.0.0.1"


def test_ca10_web_prefiere_x_forwarded_for(api, trabajador, dispositivo_web):
    respuesta = api.post(
        URL, _payload(trabajador, dispositivo_web), format="json",
        HTTP_X_FORWARDED_FOR="190.236.10.4, 10.0.0.1",
    )
    assert respuesta.status_code == 201
    assert respuesta.data["ip_origen"] == "190.236.10.4"


def test_ca10_metodo_qr_no_guarda_ip(api, trabajador, dispositivo_qr):
    respuesta = _marcar(api, trabajador, dispositivo_qr)
    assert respuesta.status_code == 201
    assert respuesta.data["ip_origen"] is None


# ----------------------------------------------------------------------
# CA-11 · Solo es_manual = N en el Sprint 1
# ----------------------------------------------------------------------
def test_ca11_es_manual_s_responde_400(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, es_manual="S")
    assert respuesta.status_code == 400
    assert "es_manual" in respuesta.data


def test_ca11_es_manual_valor_desconocido_responde_400(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, es_manual="X")
    assert respuesta.status_code == 400
    assert "es_manual" in respuesta.data


# ----------------------------------------------------------------------
# CA-12 · Trabajador no válido para la fecha (validación provisional)
# ----------------------------------------------------------------------
def test_ca12_trabajador_inexistente_responde_400(api, trabajador, dispositivo_web):
    respuesta = api.post(URL, {**_payload(trabajador, dispositivo_web), "trabajador": 9999}, format="json")
    assert respuesta.status_code == 400
    assert "trabajador" in respuesta.data


def test_ca12_trabajador_antes_de_su_ingreso_responde_400(api, trabajador, dispositivo_web):
    trabajador.fecha_ingreso = date.today() + timedelta(days=30)
    trabajador.save()
    respuesta = _marcar(api, trabajador, dispositivo_web)
    assert respuesta.status_code == 400
    assert "ingreso" in respuesta.data["trabajador"][0]


def test_ca12_trabajador_cesado_responde_400(api, trabajador, dispositivo_web):
    trabajador.fecha_cese = date.today() - timedelta(days=1)
    trabajador.save()
    respuesta = _marcar(api, trabajador, dispositivo_web)
    assert respuesta.status_code == 400
    assert "ces" in respuesta.data["trabajador"][0]


def test_ca12_trabajador_inactivo_responde_400(api, trabajador, dispositivo_web):
    trabajador.activo = False
    trabajador.save()
    respuesta = _marcar(api, trabajador, dispositivo_web)
    assert respuesta.status_code == 400
    assert "inactivo" in respuesta.data["trabajador"][0]


def test_ca12_trabajador_con_cese_futuro_si_puede_marcar(api, trabajador, dispositivo_web):
    trabajador.fecha_cese = date.today() + timedelta(days=10)
    trabajador.save()
    assert _marcar(api, trabajador, dispositivo_web).status_code == 201


# ----------------------------------------------------------------------
# Varios campos inválidos a la vez → un solo 400 con todos los campos
# ----------------------------------------------------------------------
def test_errores_de_varios_campos_llegan_juntos(api, trabajador, dispositivo_web):
    respuesta = _marcar(api, trabajador, dispositivo_web, es_manual="S", observacion="a|b")
    assert respuesta.status_code == 400
    assert {"es_manual", "observacion"} <= set(respuesta.data)
    assert Marcacion.objects.count() == 0


# ----------------------------------------------------------------------
# Swagger / OpenAPI
# ----------------------------------------------------------------------
def test_endpoint_de_marcaciones_visible_en_openapi_sin_put_patch_delete(api):
    respuesta = api.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert respuesta.status_code == 200
    rutas = respuesta.json()["paths"]
    assert set(rutas["/api/asistencia/marcaciones/"]) == {"get", "post"}
    assert set(rutas["/api/asistencia/marcaciones/{id}/"]) == {"get"}
    post = rutas["/api/asistencia/marcaciones/"]["post"]
    ejemplos = post["requestBody"]["content"]["application/json"]["examples"]
    assert any(e["value"].get("dispositivo") == "WEB-01" for e in ejemplos.values())
    assert "fecha_hora" not in next(iter(ejemplos.values()))["value"]

def test_ca09_la_bd_rechaza_truncate_sobre_marcacion(transactional_db, trabajador, dispositivo_web):
    marcacion = _crear_en_bd(trabajador, dispositivo_web)
    with pytest.raises(DatabaseError, match="inmutable"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE asistencia.marcacion")
    assert Marcacion.objects.filter(pk=marcacion.pk).exists()