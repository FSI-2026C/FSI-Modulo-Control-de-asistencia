"""Pruebas de HU-06 · Marcación manual, permisos y horas extra (issue #54): CA-01 a CA-09."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from django.db import DatabaseError
from rest_framework.test import APIClient

from asistencia.models import (
    AsignacionTurno,
    AsistenciaDiaria,
    HoraExtra,
    Marcacion,
    SiNo,
    SolicitudPermiso,
    Turno,
    TurnoDia,
)
from core.models import BitacoraCambio
from tests.conftest import crear_trabajador

pytestmark = pytest.mark.django_db

URL_MANUAL = "/api/asistencia/marcaciones/manual/"
URL_PERMISOS = "/api/asistencia/solicitudes-permiso/"
URL_HORAS_EXTRA = "/api/asistencia/horas-extra/"
URL_CALCULAR = "/api/asistencia/asistencia-diaria/calcular/"
LIMA = ZoneInfo("America/Lima")
RRHH = {"HTTP_X_PERFIL": "RRHH", "HTTP_X_EMPRESA_ID": "1", "HTTP_X_USUARIO": "rrhh.ana"}


def _asignar_turno_diurno(trabajador):
    turno = Turno.objects.create(
        empresa_id=trabajador.empresa_id,
        nombre="Diurno Base",
        hora_entrada=time(8, 0),
        hora_salida=time(17, 0),
        tolerancia_min=10,
        refrigerio_min=60,
        creado_por="seed",
    )
    for d in range(1, 8):
        TurnoDia.objects.create(
            turno=turno,
            dia_semana=d,
            laborable=SiNo.SI if d <= 5 else SiNo.NO,
            creado_por="seed",
        )
    AsignacionTurno.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        turno=turno,
        fecha_inicio=date(2026, 11, 1),
        creado_por="seed",
    )
    return turno


@pytest.fixture
def jefe_directo(db):
    return crear_trabajador(
        codigo="J0001",
        numero_documento="99887766",
        apellidos_nombres="TORRES DIAZ, CARLOS",
        rol="JEFE",
    )


# ----------------------------------------------------------------------
# CA-01 · RR.HH. registra marcación manual con motivo, sin borrar original
# ----------------------------------------------------------------------
def test_ca01_rrhh_registra_marcacion_manual_con_motivo_sin_borrar_original(
    api, trabajador, dispositivo_web
):
    original = Marcacion.objects.create(
        empresa_id=1,
        trabajador_id=trabajador.pk,
        fecha_hora=datetime(2026, 11, 2, 8, 0, tzinfo=LIMA),
        tipo_marcacion_id="ENT",
        dispositivo=dispositivo_web,
        creado_por="ana.quispe",
    )

    # Sin motivo responde 400
    sin_motivo = api.post(
        URL_MANUAL,
        {
            "trabajador": trabajador.pk,
            "tipo_marcacion": "SAL",
            "fecha_hora": "2026-11-02T17:00:00-05:00",
            "motivo": "   ",
        },
        format="json",
        **RRHH,
    )
    assert sin_motivo.status_code == 400
    assert "motivo" in sin_motivo.data

    # Sin perfil RR.HH. responde 403
    cliente_trab = APIClient()
    cliente_trab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert (
        cliente_trab.post(
            URL_MANUAL,
            {
                "trabajador": trabajador.pk,
                "tipo_marcacion": "SAL",
                "fecha_hora": "2026-11-02T17:00:00-05:00",
                "motivo": "Intento propio",
            },
            format="json",
        ).status_code
        == 403
    )

    # RR.HH. con motivo válido → 201, es_manual = S y la original sigue intacta
    r = api.post(
        URL_MANUAL,
        {
            "trabajador": trabajador.pk,
            "tipo_marcacion": "SAL",
            "fecha_hora": "2026-11-02T17:00:00-05:00",
            "motivo": "Corte de energía al salir",
        },
        format="json",
        **RRHH,
    )
    assert r.status_code == 201, r.data
    assert r.data["es_manual"] == "S"
    assert r.data["tipo_dispositivo"] == "MAN"
    assert r.data["observacion"] == "Corte de energía al salir"
    assert Marcacion.objects.filter(pk=original.pk, es_manual="N").exists()
    assert Marcacion.objects.filter(trabajador_id=trabajador.pk).count() == 2


# ----------------------------------------------------------------------
# CA-02 · Toda corrección y aprobación queda en bitácora inmutable
# ----------------------------------------------------------------------
def test_ca02_correccion_y_aprobacion_quedan_en_bitacora_inmutable(api, trabajador):
    r_man = api.post(
        URL_MANUAL,
        {
            "trabajador": trabajador.pk,
            "tipo_marcacion": "ENT",
            "fecha_hora": "2026-11-02T08:00:00-05:00",
            "motivo": "Contingencia de red",
        },
        format="json",
        **RRHH,
    )
    assert r_man.status_code == 201
    bit_man = BitacoraCambio.objects.filter(
        entidad="asistencia.marcacion", entidad_id=str(r_man.data["id"]), accion="MAN"
    ).first()
    assert bit_man is not None
    assert bit_man.actor == "rrhh.ana"

    sol = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": "PCG",
            "fecha_inicio": "2026-11-05",
            "fecha_fin": "2026-11-05",
            "motivo": "Cita médica familiar",
        },
        format="json",
        **RRHH,
    ).data
    assert api.post(f"{URL_PERMISOS}{sol['id']}/aprobar/", {}, format="json", **RRHH).status_code == 200
    bit_apr = BitacoraCambio.objects.filter(
        entidad="asistencia.solicitud_permiso", entidad_id=str(sol["id"]), accion="APR"
    ).first()
    assert bit_apr is not None

    with pytest.raises(DatabaseError):
        BitacoraCambio.objects.filter(pk=bit_apr.pk).update(accion="REC")
    with pytest.raises(DatabaseError):
        BitacoraCambio.objects.filter(pk=bit_apr.pk).delete()


# ----------------------------------------------------------------------
# CA-03 · El trabajador solicita permisos/vacaciones/licencias; inician PEN
# ----------------------------------------------------------------------
def test_ca03_trabajador_solicita_permisos_e_inician_pendientes(trabajador, otro_trabajador):
    cliente = APIClient()
    cliente.credentials(
        HTTP_X_EMPRESA_ID="1",
        HTTP_X_TRABAJADOR=str(trabajador.pk),
        HTTP_X_USUARIO="ana.quispe",
    )

    for tipo, sustento in [("PCG", None), ("VAC", None), ("LIC", "RES-2026-004")]:
        r = cliente.post(
            URL_PERMISOS,
            {
                "trabajador": trabajador.pk,
                "tipo_permiso": tipo,
                "fecha_inicio": "2026-11-10",
                "fecha_fin": "2026-11-12",
                "motivo": f"Solicitud {tipo}",
                "sustento_ref": sustento,
            },
            format="json",
        )
        assert r.status_code == 201, r.data
        assert r.data["estado"] == "PEN"
        assert r.data["resuelto_por"] is None

    # No puede registrar solicitud a nombre de otro trabajador
    ajena = cliente.post(
        URL_PERMISOS,
        {
            "trabajador": otro_trabajador.pk,
            "tipo_permiso": "PCG",
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-10",
            "motivo": "Intento ajeno",
        },
        format="json",
    )
    assert ajena.status_code == 403


# ----------------------------------------------------------------------
# CA-04 · Pendiente → aprobar / rechazar / anular; estado final no cambia
# ----------------------------------------------------------------------
@pytest.mark.parametrize("accion,esperado", [("aprobar", "APR"), ("rechazar", "REC"), ("anular", "ANU")])
def test_ca04_transicion_desde_pendiente_y_bloqueo_de_estado_final(
    api, trabajador, accion, esperado
):
    sol = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": "PCG",
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-10",
            "motivo": "Trámite personal",
        },
        format="json",
        **RRHH,
    ).data

    r1 = api.post(
        f"{URL_PERMISOS}{sol['id']}/{accion}/",
        {"observacion": "Resolución registrada"},
        format="json",
        **RRHH,
    )
    assert r1.status_code == 200
    assert r1.data["estado"] == esperado

    # Intentar volver a cambiar un estado final responde 400
    for intento in ("aprobar", "rechazar", "anular"):
        r2 = api.post(f"{URL_PERMISOS}{sol['id']}/{intento}/", {}, format="json", **RRHH)
        assert r2.status_code == 400
        assert "estado" in r2.data


# ----------------------------------------------------------------------
# CA-05 · Se exige sustento cuando el tipo de permiso lo requiere (400)
# ----------------------------------------------------------------------
@pytest.mark.parametrize("tipo_con_sustento", ["DME", "JUS", "LIC"])
def test_ca05_tipo_que_requiere_sustento_sin_sustento_responde_400(
    api, trabajador, tipo_con_sustento
):
    malo = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": tipo_con_sustento,
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-11",
            "motivo": "Descanso o justificación",
        },
        format="json",
        **RRHH,
    )
    assert malo.status_code == 400
    assert "sustento_ref" in malo.data

    bueno = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": tipo_con_sustento,
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-11",
            "motivo": "Descanso con certificado",
            "sustento_ref": "CERT-MED-2026-991",
        },
        format="json",
        **RRHH,
    )
    assert bueno.status_code == 201


# ----------------------------------------------------------------------
# CA-06 · No se aprueban dos permisos que se crucen en fechas (400)
# ----------------------------------------------------------------------
def test_ca06_no_se_aprueban_dos_permisos_cruzados_en_fechas_responde_400(api, trabajador):
    s1 = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": "VAC",
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-15",
            "motivo": "Vacaciones tramo 1",
        },
        format="json",
        **RRHH,
    ).data
    s2 = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": "PCG",
            "fecha_inicio": "2026-11-14",
            "fecha_fin": "2026-11-16",
            "motivo": "Permiso solapado",
        },
        format="json",
        **RRHH,
    ).data

    assert api.post(f"{URL_PERMISOS}{s1['id']}/aprobar/", {}, format="json", **RRHH).status_code == 200
    cruce = api.post(f"{URL_PERMISOS}{s2['id']}/aprobar/", {}, format="json", **RRHH)
    assert cruce.status_code == 400
    assert "fecha_inicio" in cruce.data
    assert SolicitudPermiso.objects.get(pk=s2["id"]).estado == "PEN"


# ----------------------------------------------------------------------
# CA-07 · Solo RR.HH. o el jefe directo simulado aprueban (403)
# ----------------------------------------------------------------------
def test_ca07_solo_rrhh_o_jefe_directo_simulado_aprueban_responde_403(
    api, trabajador, otro_trabajador, jefe_directo
):
    trabajador.jefe_directo = jefe_directo
    trabajador.save()

    sol = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": "PCG",
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-10",
            "motivo": "Permiso por horas",
        },
        format="json",
        **RRHH,
    ).data

    # El propio trabajador no puede auto-aprobarse → 403
    c_propio = APIClient()
    c_propio.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert c_propio.post(f"{URL_PERMISOS}{sol['id']}/aprobar/", {}, format="json").status_code == 403

    # Otro compañero que no es su jefe directo tampoco → 403
    c_companero = APIClient()
    c_companero.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(otro_trabajador.pk))
    assert c_companero.post(f"{URL_PERMISOS}{sol['id']}/aprobar/", {}, format="json").status_code == 403

    # Su jefe directo simulado sí puede aprobar → 200
    c_jefe = APIClient()
    c_jefe.credentials(
        HTTP_X_EMPRESA_ID="1",
        HTTP_X_TRABAJADOR=str(jefe_directo.pk),
        HTTP_X_USUARIO="carlos.torres",
    )
    aprobada = c_jefe.post(f"{URL_PERMISOS}{sol['id']}/aprobar/", {}, format="json")
    assert aprobada.status_code == 200
    assert aprobada.data["estado"] == "APR"
    assert aprobada.data["resuelto_por"] == "carlos.torres"


# ----------------------------------------------------------------------
# CA-08 · Horas extra de 1 a 1440 minutos y solo las aprobadas cuentan
# ----------------------------------------------------------------------
@pytest.mark.parametrize("invalido", [0, -5, 1441])
def test_ca08_horas_extra_fuera_de_1_a_1440_responde_400(api, trabajador, invalido):
    r = api.post(
        URL_HORAS_EXTRA,
        {
            "trabajador": trabajador.pk,
            "fecha": "2026-11-03",
            "minutos": invalido,
            "motivo": "Cierre contable",
        },
        format="json",
        **RRHH,
    )
    assert r.status_code == 400
    assert "minutos" in r.data


def test_ca08_solo_horas_extra_aprobadas_suman_en_asistencia_diaria(api, trabajador):
    _asignar_turno_diurno(trabajador)

    he_pen = api.post(
        URL_HORAS_EXTRA,
        {"trabajador": trabajador.pk, "fecha": "2026-11-03", "minutos": 90, "motivo": "Inventario"},
        format="json",
        **RRHH,
    ).data
    he_rec = api.post(
        URL_HORAS_EXTRA,
        {"trabajador": trabajador.pk, "fecha": "2026-11-03", "minutos": 60, "motivo": "No autorizado"},
        format="json",
        **RRHH,
    ).data
    assert api.post(f"{URL_HORAS_EXTRA}{he_rec['id']}/rechazar/", {}, format="json", **RRHH).status_code == 200

    # Mientras esté PEN (y la otra REC), minutos_extra sigue en 0
    api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-03", "hasta": "2026-11-03"},
        format="json",
        **RRHH,
    )
    assert AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 3)).minutos_extra == 0

    # Al aprobar la de 90 min → minutos_extra pasa a 90
    assert api.post(f"{URL_HORAS_EXTRA}{he_pen['id']}/aprobar/", {}, format="json", **RRHH).status_code == 200
    assert AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 3)).minutos_extra == 90


# ----------------------------------------------------------------------
# CA-09 · Permisos aprobados, horas extra y marcación manual actualizan asistencia diaria
# ----------------------------------------------------------------------
def test_ca09_permisos_aprobados_y_correcciones_actualizan_asistencia_diaria(
    api, trabajador, jefe_directo
):
    _asignar_turno_diurno(trabajador)
    trabajador.jefe_directo = jefe_directo
    trabajador.save()

    # Consolidación inicial sin marcaciones: lunes 2/11 y martes 3/11 quedan como FAL
    api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-03"},
        format="json",
        **RRHH,
    )
    assert AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 2)).estado_id == "FAL"
    assert AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 3)).estado_id == "FAL"

    # 1) Se solicita y aprueba justificación (JUS → FJU) para el lunes 2/11
    sol = api.post(
        URL_PERMISOS,
        {
            "trabajador": trabajador.pk,
            "tipo_permiso": "JUS",
            "fecha_inicio": "2026-11-02",
            "fecha_fin": "2026-11-02",
            "motivo": "Atención de emergencia",
            "sustento_ref": "CONST-HOSP-55",
        },
        format="json",
        **RRHH,
    ).data
    c_jefe = APIClient()
    c_jefe.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(jefe_directo.pk))
    assert c_jefe.post(f"{URL_PERMISOS}{sol['id']}/aprobar/", {}, format="json").status_code == 200

    lun = AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 2))
    assert lun.estado_id == "FJU"
    assert lun.solicitud_id == sol["id"]

    # 2) RR.HH. registra marcaciones manuales el martes 3/11 → FAL pasa automáticamente a PRE (480 min)
    api.post(
        URL_MANUAL,
        {
            "trabajador": trabajador.pk,
            "tipo_marcacion": "ENT",
            "fecha_hora": "2026-11-03T08:00:00-05:00",
            "motivo": "Regularización entrada",
        },
        format="json",
        **RRHH,
    )
    api.post(
        URL_MANUAL,
        {
            "trabajador": trabajador.pk,
            "tipo_marcacion": "SAL",
            "fecha_hora": "2026-11-03T17:00:00-05:00",
            "motivo": "Regularización salida",
        },
        format="json",
        **RRHH,
    )
    mar = AsistenciaDiaria.objects.get(trabajador_id=trabajador.pk, fecha=date(2026, 11, 3))
    assert mar.estado_id == "PRE"
    assert mar.minutos_trabajados == 480


def test_endpoints_hu06_visibles_en_esquema_openapi(api):
    respuesta = api.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert respuesta.status_code == 200
    rutas = respuesta.json()["paths"]
    assert "/api/asistencia/marcaciones/manual/" in rutas
    assert "/api/asistencia/tipos-permiso/" in rutas
    assert "/api/asistencia/solicitudes-permiso/" in rutas
    assert "/api/asistencia/horas-extra/" in rutas
