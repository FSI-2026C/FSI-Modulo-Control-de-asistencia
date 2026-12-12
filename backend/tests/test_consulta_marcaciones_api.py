"""Pruebas de HU-03 · Consulta de marcaciones (issues #22 y #23): CA-01 a CA-07."""
from datetime import date, datetime, timedelta, timezone as tz
from zoneinfo import ZoneInfo

import pytest
from django.test import override_settings

from asistencia.models import Marcacion

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/marcaciones/"
LIMA = ZoneInfo("America/Lima")
RRHH = {"HTTP_X_PERFIL": "RRHH"}


def _lima(anio, mes, dia, hora=8, minuto=0):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=LIMA)


def _crear(trabajador, dispositivo, cuando, tipo="ENT"):
    return Marcacion.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        fecha_hora=cuando,
        tipo_marcacion_id=tipo,
        dispositivo=dispositivo,
        creado_por="prueba",
    )


def _consultar(api, trabajador_id=None, desde="2026-11-01", hasta="2026-11-30", **cabeceras):
    params = {"desde": desde, "hasta": hasta}
    if trabajador_id is not None:
        params["trabajador_id"] = trabajador_id
    return api.get(URL, params, **cabeceras)


# ----------------------------------------------------------------------
# CA-01 · Lista ordenada por fecha_hora ascendente con los datos pedidos
# ----------------------------------------------------------------------
def test_ca01_lista_ordenada_ascendente_con_tipo_fecha_dispositivo_y_manual(api, trabajador, dispositivo_web, dispositivo_movil):
    _crear(trabajador, dispositivo_movil, _lima(2026, 11, 10, 17, 5), tipo="SAL")
    _crear(trabajador, dispositivo_web, _lima(2026, 11, 10, 8, 2), tipo="ENT")
    _crear(trabajador, dispositivo_web, _lima(2026, 11, 3, 8, 0), tipo="ENT")

    respuesta = _consultar(api, trabajador.pk, **RRHH)
    assert respuesta.status_code == 200, respuesta.data
    filas = respuesta.data["results"]
    assert [f["tipo_marcacion"] for f in filas] == ["ENT", "ENT", "SAL"]
    fechas = [f["fecha_hora"] for f in filas]
    assert fechas == sorted(fechas)
    assert {"tipo_marcacion", "fecha_hora", "dispositivo", "es_manual", "trabajador_nombre"} <= set(filas[0])
    assert filas[0]["dispositivo"] == "WEB-01"
    assert filas[2]["dispositivo"] == "MOV-01"
    assert filas[0]["es_manual"] == "N"
    assert filas[0]["trabajador_nombre"] == "QUISPE MAMANI, ANA"


def test_ca01_fecha_hora_se_presenta_en_hora_de_lima(api, trabajador, dispositivo_web):
    _crear(trabajador, dispositivo_web, datetime(2026, 11, 10, 13, 2, tzinfo=tz.utc))  # 08:02 Lima
    respuesta = _consultar(api, trabajador.pk, **RRHH)
    assert respuesta.data["results"][0]["fecha_hora"].startswith("2026-11-10T08:02:00")
    assert respuesta.data["results"][0]["fecha_hora"].endswith("-05:00")


# ----------------------------------------------------------------------
# CA-02 · Rango inclusivo en hora de Lima
# ----------------------------------------------------------------------
def test_ca02_marcacion_a_las_2330_de_lima_del_ultimo_dia_aparece(api, trabajador, dispositivo_web):
    # 23:30 Lima del 30/11 = 04:30 UTC del 01/12
    tarde = _crear(trabajador, dispositivo_web, _lima(2026, 11, 30, 23, 30))
    assert tarde.fecha_hora.astimezone(tz.utc).day == 1
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-30", hasta="2026-11-30", **RRHH)
    assert respuesta.status_code == 200
    assert [f["id"] for f in respuesta.data["results"]] == [tarde.pk]


def test_ca02_marcacion_a_las_0030_de_lima_del_dia_siguiente_no_aparece(api, trabajador, dispositivo_web):
    _crear(trabajador, dispositivo_web, _lima(2026, 12, 1, 0, 30))
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-30", hasta="2026-11-30", **RRHH)
    assert respuesta.data["count"] == 0


def test_ca02_marcacion_a_las_0000_de_lima_del_primer_dia_aparece(api, trabajador, dispositivo_web):
    # 00:00 Lima del 01/11 = 05:00 UTC del 01/11; el día anterior en Lima (31/10 23:59) no entra.
    _crear(trabajador, dispositivo_web, _lima(2026, 11, 1, 0, 0))
    _crear(trabajador, dispositivo_web, _lima(2026, 10, 31, 23, 59))
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-01", hasta="2026-11-01", **RRHH)
    assert respuesta.data["count"] == 1


# ----------------------------------------------------------------------
# CA-03 · Parámetros inválidos → 400 con el campo y el motivo
# ----------------------------------------------------------------------
def test_ca03_desde_mayor_que_hasta_responde_400(api, trabajador):
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-30", hasta="2026-11-01", **RRHH)
    assert respuesta.status_code == 400
    assert "desde" in respuesta.data


@pytest.mark.parametrize("faltante", ["desde", "hasta"])
def test_ca03_parametro_faltante_responde_400(api, trabajador, faltante):
    params = {"trabajador_id": trabajador.pk, "desde": "2026-11-01", "hasta": "2026-11-30"}
    del params[faltante]
    respuesta = api.get(URL, params, **RRHH)
    assert respuesta.status_code == 400
    assert faltante in respuesta.data
    assert "obligatorio" in respuesta.data[faltante][0]


@pytest.mark.parametrize("valor", ["30/11/2026", "2026-13-01", "2026-11-3x", "ayer"])
def test_ca03_fecha_con_formato_invalido_responde_400(api, trabajador, valor):
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-01", hasta=valor, **RRHH)
    assert respuesta.status_code == 400
    assert "hasta" in respuesta.data
    assert "AAAA-MM-DD" in respuesta.data["hasta"][0]


def test_ca03_trabajador_id_no_numerico_responde_400(api):
    respuesta = _consultar(api, "abc", **RRHH)
    assert respuesta.status_code == 400
    assert "trabajador_id" in respuesta.data


def test_ca03_varios_errores_llegan_juntos(api, trabajador):
    respuesta = api.get(URL, {"trabajador_id": trabajador.pk, "desde": "x"}, **RRHH)
    assert respuesta.status_code == 400
    assert {"desde", "hasta"} <= set(respuesta.data)


def test_ca03_hasta_9999_12_31_responde_400_y_no_500(api, trabajador):
    api.raise_request_exception = True
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-01", hasta="9999-12-31", **RRHH)
    assert respuesta.status_code == 400
    assert "hasta" in respuesta.data
    assert "9999-12-30" in respuesta.data["hasta"][0]


def test_ca03_desde_y_hasta_9999_12_31_reporta_ambos_campos(api, trabajador):
    api.raise_request_exception = True
    respuesta = _consultar(api, trabajador.pk, desde="9999-12-31", hasta="9999-12-31", **RRHH)
    assert respuesta.status_code == 400
    assert {"desde", "hasta"} <= set(respuesta.data)


def test_ca03_ultimo_dia_representable_9999_12_30_responde_200(api, trabajador):
    respuesta = _consultar(api, trabajador.pk, desde="2026-11-01", hasta="9999-12-30", **RRHH)
    assert respuesta.status_code == 200
    assert respuesta.data["count"] == 0


def test_ca03_rango_utc_fuera_de_rango_lanza_validation_error():
    from rest_framework.exceptions import ValidationError

    from asistencia.services.consulta import rango_utc

    with pytest.raises(ValidationError) as exc_hasta:
        rango_utc(date(2026, 11, 1), date.max)
    assert "hasta" in exc_hasta.value.detail

    with override_settings(TIME_ZONE="Asia/Tokyo"):
        with pytest.raises(ValidationError) as exc_desde:
            rango_utc(date.min, date(2026, 11, 1))
        assert "desde" in exc_desde.value.detail


# ----------------------------------------------------------------------
# CA-04 · Sin marcaciones → 200 con lista vacía
# ----------------------------------------------------------------------
def test_ca04_sin_marcaciones_responde_200_con_lista_vacia(api, trabajador):
    respuesta = _consultar(api, trabajador.pk, **RRHH)
    assert respuesta.status_code == 200
    assert respuesta.data == {"count": 0, "next": None, "previous": None, "results": []}


# ----------------------------------------------------------------------
# CA-05 · Trabajador inexistente → 404
# ----------------------------------------------------------------------
def test_ca05_trabajador_inexistente_responde_404(api):
    respuesta = _consultar(api, 9999, **RRHH)
    assert respuesta.status_code == 404
    assert "9999" in respuesta.data["detail"]


# ----------------------------------------------------------------------
# CA-06 · Paginación con total y siguiente página
# ----------------------------------------------------------------------
def test_ca06_resultado_paginado_con_total_y_siguiente(api, trabajador, dispositivo_web, settings):
    tamano = settings.ASISTENCIA_TAMANO_PAGINA
    assert tamano == 50
    base = _lima(2026, 11, 2, 8, 0)
    for i in range(tamano + 2):
        _crear(trabajador, dispositivo_web, base + timedelta(minutes=i))

    primera = _consultar(api, trabajador.pk, **RRHH)
    assert primera.status_code == 200
    assert primera.data["count"] == tamano + 2
    assert len(primera.data["results"]) == tamano
    assert primera.data["next"] is not None and "page=2" in primera.data["next"]
    assert primera.data["previous"] is None

    segunda = api.get(URL, {"trabajador_id": trabajador.pk, "desde": "2026-11-01", "hasta": "2026-11-30", "page": 2}, **RRHH)
    assert segunda.status_code == 200
    assert len(segunda.data["results"]) == 2
    assert segunda.data["next"] is None
    # La segunda página continúa el orden ascendente.
    assert segunda.data["results"][0]["fecha_hora"] > primera.data["results"][-1]["fecha_hora"]


def test_ca06_pagina_inexistente_responde_404(api, trabajador, dispositivo_web):
    _crear(trabajador, dispositivo_web, _lima(2026, 11, 2))
    respuesta = api.get(URL, {"trabajador_id": trabajador.pk, "desde": "2026-11-01", "hasta": "2026-11-30", "page": 9}, **RRHH)
    assert respuesta.status_code == 404


# ----------------------------------------------------------------------
# CA-07 · Permisos por rol
# ----------------------------------------------------------------------
def test_ca07_trabajador_que_consulta_a_otro_recibe_403(api, trabajador, otro_trabajador, dispositivo_web):
    _crear(otro_trabajador, dispositivo_web, _lima(2026, 11, 2))
    respuesta = _consultar(api, otro_trabajador.pk, HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert respuesta.status_code == 403
    assert "RR.HH." in respuesta.data["detail"]


def test_ca07_trabajador_consulta_las_suyas(api, trabajador, otro_trabajador, dispositivo_web):
    mia = _crear(trabajador, dispositivo_web, _lima(2026, 11, 2))
    _crear(otro_trabajador, dispositivo_web, _lima(2026, 11, 2))
    explicita = _consultar(api, trabajador.pk, HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert explicita.status_code == 200
    assert [f["id"] for f in explicita.data["results"]] == [mia.pk]
    # Sin trabajador_id se asumen las propias.
    implicita = _consultar(api, HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert [f["id"] for f in implicita.data["results"]] == [mia.pk]


def test_ca07_sin_identidad_ni_perfil_responde_403(api, trabajador):
    respuesta = _consultar(api, trabajador.pk)
    assert respuesta.status_code == 403


def test_ca07_rrhh_por_cabecera_consulta_a_cualquiera_de_su_empresa(api, trabajador, otro_trabajador, dispositivo_web):
    _crear(otro_trabajador, dispositivo_web, _lima(2026, 11, 2))
    respuesta = _consultar(api, otro_trabajador.pk, HTTP_X_TRABAJADOR=str(trabajador.pk), HTTP_X_PERFIL="rrhh")
    assert respuesta.status_code == 200
    assert respuesta.data["count"] == 1


def test_ca07_rrhh_sin_trabajador_id_ve_toda_su_empresa(api, trabajador, otro_trabajador, trabajador_otra_empresa, dispositivo_web):
    from tests.conftest import crear_dispositivo

    _crear(trabajador, dispositivo_web, _lima(2026, 11, 2))
    _crear(otro_trabajador, dispositivo_web, _lima(2026, 11, 3))
    ajeno = crear_dispositivo("WEB-02", "WEB", empresa_id=2)
    _crear(trabajador_otra_empresa, ajeno, _lima(2026, 11, 4))

    respuesta = _consultar(api, HTTP_X_TRABAJADOR=str(trabajador.pk), HTTP_X_PERFIL="RRHH")
    assert respuesta.status_code == 200
    assert {f["trabajador"] for f in respuesta.data["results"]} == {trabajador.pk, otro_trabajador.pk}


def test_ca07_rrhh_no_puede_consultar_a_otra_empresa(api, trabajador, trabajador_otra_empresa):
    respuesta = _consultar(api, trabajador_otra_empresa.pk, HTTP_X_TRABAJADOR=str(trabajador.pk), HTTP_X_PERFIL="RRHH")
    assert respuesta.status_code == 403


def test_ca07_usuario_autenticado_del_grupo_rrhh_consulta_a_otros(api, trabajador, django_user_model):
    from django.contrib.auth.models import Group

    usuario = django_user_model.objects.create_user(username="rrhh.ana", password="x")
    usuario.groups.add(Group.objects.create(name="RRHH"))
    api.force_authenticate(usuario)
    assert _consultar(api, trabajador.pk).status_code == 200


def test_ca07_usuario_autenticado_sin_grupo_no_consulta_a_otros(api, trabajador, django_user_model):
    usuario = django_user_model.objects.create_user(username="luis", password="x")
    api.force_authenticate(usuario)
    assert _consultar(api, trabajador.pk).status_code == 403


def test_ca07_detalle_de_otro_trabajador_responde_403(api, trabajador, otro_trabajador, dispositivo_web):
    ajena = _crear(otro_trabajador, dispositivo_web, _lima(2026, 11, 2))
    assert api.get(f"{URL}{ajena.pk}/", HTTP_X_TRABAJADOR=str(trabajador.pk)).status_code == 403
    assert api.get(f"{URL}{ajena.pk}/", HTTP_X_TRABAJADOR=str(otro_trabajador.pk)).status_code == 200
    assert api.get(f"{URL}{ajena.pk}/", **RRHH).status_code == 200


# ----------------------------------------------------------------------
# Solo lectura: la consulta no modifica nada
# ----------------------------------------------------------------------
def test_la_consulta_no_modifica_marcaciones(api, trabajador, dispositivo_web):
    m = _crear(trabajador, dispositivo_web, _lima(2026, 11, 2))
    antes = Marcacion.objects.get(pk=m.pk)
    _consultar(api, trabajador.pk, **RRHH)
    despues = Marcacion.objects.get(pk=m.pk)
    assert (antes.fecha_hora, antes.observacion, antes.creado_por) == (despues.fecha_hora, despues.observacion, despues.creado_por)
