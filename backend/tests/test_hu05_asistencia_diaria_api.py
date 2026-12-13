"""Pruebas de HU-05 · Consolidación de asistencia diaria y periodos (issue #48): CA-01 a CA-09."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from asistencia.models import (
    AsignacionTurno,
    AsistenciaDiaria,
    EstadoPeriodo,
    Feriado,
    Marcacion,
    PeriodoAsistencia,
    SiNo,
    Turno,
    TurnoDia,
)

pytestmark = pytest.mark.django_db

URL_ASD = "/api/asistencia/asistencia-diaria/"
URL_CALCULAR = "/api/asistencia/asistencia-diaria/calcular/"
URL_RECALCULAR = "/api/asistencia/asistencia-diaria/recalcular/"
URL_PERIODOS = "/api/asistencia/periodos/"
LIMA = ZoneInfo("America/Lima")
RRHH = {"HTTP_X_PERFIL": "RRHH", "HTTP_X_EMPRESA_ID": "1", "HTTP_X_USUARIO": "rrhh.ana"}


def _lima(anio, mes, dia, hora, minuto=0):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=LIMA)


def _marcar(trabajador, dispositivo, cuando, tipo="ENT"):
    return Marcacion.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        fecha_hora=cuando,
        tipo_marcacion_id=tipo,
        dispositivo=dispositivo,
        creado_por="prueba",
    )


def _crear_turno_completo(
    nombre="Mañana",
    entrada=time(8, 0),
    salida=time(17, 0),
    tolerancia_min=10,
    refrigerio_min=60,
    cruza_medianoche=SiNo.NO,
    dias_laborables=(1, 2, 3, 4, 5),
):
    turno = Turno.objects.create(
        empresa_id=1,
        nombre=nombre,
        hora_entrada=entrada,
        hora_salida=salida,
        tolerancia_min=tolerancia_min,
        refrigerio_min=refrigerio_min,
        cruza_medianoche=cruza_medianoche,
        creado_por="seed",
    )
    for d in range(1, 8):
        TurnoDia.objects.create(
            turno=turno,
            dia_semana=d,
            laborable=SiNo.SI if d in dias_laborables else SiNo.NO,
            creado_por="seed",
        )
    return turno


def _asignar(trabajador, turno, inicio=date(2026, 11, 1), fin=None):
    return AsignacionTurno.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        turno=turno,
        fecha_inicio=inicio,
        fecha_fin=fin,
        creado_por="seed",
    )


# ----------------------------------------------------------------------
# CA-01 · Toma la primera entrada y la última salida del día
# ----------------------------------------------------------------------
def test_ca01_toma_primera_entrada_y_ultima_salida_del_dia(api, trabajador, dispositivo_web):
    turno = _crear_turno_completo(refrigerio_min=60)
    _asignar(trabajador, turno)
    # 2026-11-02 es lunes
    e1 = _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 7, 55), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 8, 3), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 17, 0), "SAL")
    s2 = _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 17, 15), "SAL")

    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 200, r.data
    fila = AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 2))
    assert fila.primera_entrada == e1.fecha_hora
    assert fila.ultima_salida == s2.fecha_hora
    # (17:15 - 07:55) = 560 min - 60 min refrigerio turno = 500 min
    assert fila.minutos_trabajados == 500


# ----------------------------------------------------------------------
# CA-02 · Horas trabajadas = salida - entrada - refrigerio (marcado o del turno)
# ----------------------------------------------------------------------
def test_ca02_refrigerio_marcado_prevalece_sobre_el_del_turno(api, trabajador, dispositivo_web):
    turno = _crear_turno_completo(refrigerio_min=60)
    _asignar(trabajador, turno)

    # Día 1 (lunes 2/11): sin IRF/FRF → descuenta los 60 min del turno (540 - 60 = 480)
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 8, 0), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 17, 0), "SAL")

    # Día 2 (martes 3/11): con IRF 13:00 y FRF 13:40 → descuenta 40 min marcados (540 - 40 = 500)
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 8, 0), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 13, 0), "IRF")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 13, 40), "FRF")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 17, 0), "SAL")

    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-03"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 200
    d1, d2 = r.data["results"]
    assert d1["minutos_trabajados"] == 480
    assert d1["horas_trabajadas"] == 8.0
    assert d2["minutos_trabajados"] == 500


# ----------------------------------------------------------------------
# CA-03 · Tardanza si la entrada supera hora_entrada + tolerancia_min
# ----------------------------------------------------------------------
def test_ca03_tardanza_cuando_supera_hora_mas_tolerancia(api, trabajador, dispositivo_web):
    turno = _crear_turno_completo(entrada=time(8, 0), salida=time(17, 0), tolerancia_min=10)
    _asignar(trabajador, turno)

    # Lunes 2/11: exactamente en el límite 08:10 → PRE, 0 min tardanza
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 8, 10), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 17, 0), "SAL")

    # Martes 3/11: 08:25 → supera 08:10 por 15 min → TAR, 15 min tardanza
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 8, 25), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 17, 0), "SAL")

    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-03"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 200
    d1, d2 = r.data["results"]
    assert d1["estado"] == "PRE" and d1["minutos_tardanza"] == 0
    assert d2["estado"] == "TAR" and d2["minutos_tardanza"] == 15


# ----------------------------------------------------------------------
# CA-04 · Prioridad: feriado > descanso > presente/tardanza > falta
# ----------------------------------------------------------------------
def test_ca04_prioridad_de_estados_feriado_descanso_presente_tardanza_falta(
    api, trabajador, dispositivo_web
):
    turno = _crear_turno_completo(dias_laborables=(1, 2, 3, 4, 5))
    _asignar(trabajador, turno)

    # Lunes 2/11: feriado general (incluso sin marcaciones → FER, no FAL)
    Feriado.objects.create(
        empresa_id=1, fecha=date(2026, 11, 2), descripcion="Feriado puente", creado_por="seed"
    )
    # Martes 3/11: presente puntual → PRE
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 8, 0), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 17, 0), "SAL")
    # Miércoles 4/11: entrada tarde → TAR
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 4, 8, 30), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 4, 17, 0), "SAL")
    # Jueves 5/11: día laborable sin marcaciones → FAL
    # Sábado 7/11: día no laborable del turno → DES (incluso si marca visita)
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 7, 9, 0), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 7, 12, 0), "SAL")
    # Domingo 8/11: día no laborable que además es feriado → FER prevalece sobre DES
    Feriado.objects.create(
        empresa_id=1, fecha=date(2026, 11, 8), descripcion="Feriado dominical", creado_por="seed"
    )

    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-08"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 200
    por_fecha = {f["fecha"]: f["estado"] for f in r.data["results"]}
    assert por_fecha["2026-11-02"] == "FER"
    assert por_fecha["2026-11-03"] == "PRE"
    assert por_fecha["2026-11-04"] == "TAR"
    assert por_fecha["2026-11-05"] == "FAL"
    assert por_fecha["2026-11-07"] == "DES"
    assert por_fecha["2026-11-08"] == "FER"


# ----------------------------------------------------------------------
# CA-05 · Turnos que cruzan medianoche cuentan para el día de inicio
# ----------------------------------------------------------------------
def test_ca05_turno_que_cruza_medianoche_consolida_en_dia_de_inicio(
    api, trabajador, dispositivo_web
):
    noche = _crear_turno_completo(
        nombre="Noche",
        entrada=time(22, 0),
        salida=time(6, 0),
        tolerancia_min=10,
        refrigerio_min=45,
        cruza_medianoche=SiNo.SI,
    )
    _asignar(trabajador, noche)

    # Jornada del lunes 2/11: entra 2/11 22:00 y sale 3/11 06:00 (480 - 45 = 435 min)
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 22, 0), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 6, 0), "SAL")

    # Jornada del martes 3/11: entra 3/11 22:20 (tarde 10 min) y sale 4/11 06:00
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 3, 22, 20), "ENT")
    _marcar(trabajador, dispositivo_web, _lima(2026, 11, 4, 6, 0), "SAL")

    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-03"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 200
    d_lun, d_mar = r.data["results"]
    assert d_lun["fecha"] == "2026-11-02"
    assert d_lun["estado"] == "PRE"
    assert d_lun["minutos_trabajados"] == 435
    assert d_mar["fecha"] == "2026-11-03"
    assert d_mar["estado"] == "TAR"
    assert d_mar["minutos_tardanza"] == 10
    # De 22:20 a 06:00 hay 460 min brutos; menos 45 min de refrigerio = 415 min trabajados.
    assert d_mar["minutos_trabajados"] == 415


# ----------------------------------------------------------------------
# CA-06 · Sin turno asignado no se registra falta
# ----------------------------------------------------------------------
def test_ca06_sin_turno_asignado_no_se_registra_falta(api, trabajador):
    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-04"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 200
    assert len(r.data["results"]) == 3
    assert all(f["estado"] != "FAL" and f["turno"] is None for f in r.data["results"])
    assert not AsistenciaDiaria.objects.filter(trabajador_id=trabajador.pk, estado_id="FAL").exists()


# ----------------------------------------------------------------------
# CA-07 · Recalcular no duplica filas ni modifica las marcaciones
# ----------------------------------------------------------------------
def test_ca07_recalcular_actualiza_fila_sin_duplicar_ni_tocar_marcaciones(
    api, trabajador, dispositivo_web
):
    turno = _crear_turno_completo()
    _asignar(trabajador, turno)

    # Primer cálculo sin marcaciones → FAL
    r1 = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
        **RRHH,
    )
    assert r1.status_code == 200
    id_original = r1.data["results"][0]["id"]
    assert r1.data["results"][0]["estado"] == "FAL"

    # Llegan marcaciones y se recalcula → pasa a PRE, misma fila y marcaciones intactas
    m_ent = _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 8, 0), "ENT")
    m_sal = _marcar(trabajador, dispositivo_web, _lima(2026, 11, 2, 17, 0), "SAL")
    snapshot_antes = list(
        Marcacion.objects.filter(trabajador_id=trabajador.pk)
        .order_by("id")
        .values_list("id", "fecha_hora", "tipo_marcacion_id", "observacion")
    )

    r2 = api.post(
        URL_RECALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
        **RRHH,
    )
    assert r2.status_code == 200
    assert AsistenciaDiaria.objects.filter(trabajador_id=trabajador.pk, fecha=date(2026, 11, 2)).count() == 1
    assert r2.data["results"][0]["id"] == id_original
    assert r2.data["results"][0]["estado"] == "PRE"

    snapshot_despues = list(
        Marcacion.objects.filter(trabajador_id=trabajador.pk)
        .order_by("id")
        .values_list("id", "fecha_hora", "tipo_marcacion_id", "observacion")
    )
    assert snapshot_antes == snapshot_despues
    assert {m_ent.pk, m_sal.pk} == {x[0] for x in snapshot_despues}


# ----------------------------------------------------------------------
# CA-08 · Solo se calcula en un periodo mensual abierto
# ----------------------------------------------------------------------
def test_ca08_periodo_cerrado_bloquea_calculo_responde_400(api, trabajador):
    PeriodoAsistencia.objects.create(
        empresa_id=1,
        periodo="202611",
        fecha_inicio=date(2026, 11, 1),
        fecha_fin=date(2026, 11, 30),
        estado=EstadoPeriodo.CERRADO,
        cerrado_en=_lima(2026, 12, 1, 9, 0),
        cerrado_por="rrhh.ana",
        creado_por="rrhh.ana",
    )
    r = api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
        **RRHH,
    )
    assert r.status_code == 400
    assert "periodo" in r.data
    assert AsistenciaDiaria.objects.count() == 0


# ----------------------------------------------------------------------
# CA-09 · RR.HH. ve a todos; el trabajador solo lo suyo
# ----------------------------------------------------------------------
def test_ca09_rrhh_ve_a_todos_y_trabajador_solo_lo_suyo(
    api, trabajador, otro_trabajador, trabajador_otra_empresa
):
    turno = _crear_turno_completo()
    _asignar(trabajador, turno)
    _asignar(otro_trabajador, turno)

    assert (
        api.post(
            URL_CALCULAR,
            {"empresa_id": 1, "desde": "2026-11-02", "hasta": "2026-11-02"},
            format="json",
            **RRHH,
        ).status_code
        == 200
    )

    # RR.HH. ve ambos trabajadores de su empresa
    todos = api.get(URL_ASD, {"desde": "2026-11-02", "hasta": "2026-11-02"}, **RRHH)
    assert todos.status_code == 200
    assert {f["trabajador"] for f in todos.data} == {trabajador.pk, otro_trabajador.pk}

    # RR.HH. no puede consultar ni calcular trabajadores de otra empresa
    assert api.get(URL_ASD, {"trabajador_id": trabajador_otra_empresa.pk}, **RRHH).status_code == 403

    # Trabajador sin perfil RR.HH.: ve lo suyo, 403 al consultar a otro o al intentar recalcular
    cliente_trab = APIClient()
    cliente_trab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))

    propia = cliente_trab.get(URL_ASD, {"desde": "2026-11-02", "hasta": "2026-11-02"})
    assert propia.status_code == 200
    assert [f["trabajador"] for f in propia.data] == [trabajador.pk]

    ajena = cliente_trab.get(URL_ASD, {"trabajador_id": otro_trabajador.pk})
    assert ajena.status_code == 403

    intento_calc = cliente_trab.post(
        URL_CALCULAR,
        {"desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
    )
    assert intento_calc.status_code == 403


def test_endpoints_hu05_visibles_en_esquema_openapi(api):
    respuesta = api.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert respuesta.status_code == 200
    rutas = respuesta.json()["paths"]
    assert "/api/asistencia/periodos/" in rutas
    assert "/api/asistencia/asistencia-diaria/" in rutas
    assert "/api/asistencia/asistencia-diaria/calcular/" in rutas
