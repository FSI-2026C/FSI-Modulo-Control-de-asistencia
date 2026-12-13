"""Pruebas de HU-04 · Asignación de turnos y feriados (issue #44): CA-01 a CA-09."""
from datetime import date, time

import pytest
from rest_framework.test import APIClient

from asistencia.models import AsignacionTurno, Estado, Feriado, Turno, TurnoDia
from asistencia.services.horarios import obtener_asignacion_en_fecha, obtener_feriado_aplicable
from core.models import Establecimiento

pytestmark = pytest.mark.django_db

URL_ASIGNACIONES = "/api/asistencia/asignaciones-turno/"
URL_FERIADOS = "/api/asistencia/feriados/"
RRHH = {"HTTP_X_PERFIL": "RRHH", "HTTP_X_EMPRESA_ID": "1", "HTTP_X_USUARIO": "rrhh.ana"}


def _crear_turno(nombre="Mañana", entrada=time(8, 0), salida=time(17, 0), estado=Estado.ACTIVO, empresa_id=1):
    turno = Turno.objects.create(
        empresa_id=empresa_id,
        nombre=nombre,
        hora_entrada=entrada,
        hora_salida=salida,
        tolerancia_min=10,
        refrigerio_min=60,
        estado=estado,
        creado_por="seed",
    )
    TurnoDia.objects.create(turno=turno, dia_semana=1, laborable="S", creado_por="seed")
    return turno


@pytest.fixture
def turno_manana(db):
    return _crear_turno("Mañana", time(8, 0), time(17, 0))


@pytest.fixture
def turno_tarde(db):
    return _crear_turno("Tarde", time(14, 0), time(22, 0))


@pytest.fixture
def sede_principal(db):
    return Establecimiento.objects.create(
        codigo_anexo="0001", nombre="Sede Central", direccion="Av. Independencia 100"
    )


@pytest.fixture
def sede_norte(db):
    return Establecimiento.objects.create(
        codigo_anexo="0002", nombre="Sede Norte", direccion="Av. Ejército 500"
    )


# ----------------------------------------------------------------------
# CA-01 · Asignar un turno activo con fecha de inicio responde 201
# ----------------------------------------------------------------------
def test_ca01_asignar_turno_activo_con_fecha_inicio_responde_201(api, trabajador, turno_manana):
    respuesta = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    )
    assert respuesta.status_code == 201, respuesta.data
    assert respuesta.data["trabajador"] == trabajador.pk
    assert respuesta.data["trabajador_nombre"] == trabajador.apellidos_nombres
    assert respuesta.data["turno"] == turno_manana.pk
    assert respuesta.data["turno_nombre"] == "Mañana"
    assert respuesta.data["fecha_inicio"] == "2026-11-01"
    assert respuesta.data["fecha_fin"] is None
    assert respuesta.data["estado"] == "A"
    assert respuesta.data["creado_por"] == "rrhh.ana"


# ----------------------------------------------------------------------
# CA-02 · Un turno inactivo no se puede asignar (400)
# ----------------------------------------------------------------------
def test_ca02_asignar_turno_inactivo_responde_400(api, trabajador):
    inactivo = _crear_turno("Obsoleto", estado=Estado.INACTIVO)
    respuesta = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": inactivo.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    )
    assert respuesta.status_code == 400
    assert "turno" in respuesta.data
    assert AsignacionTurno.objects.count() == 0


def test_ca02_asignar_turno_de_otra_empresa_responde_400(api, trabajador):
    ajeno = _crear_turno("Ajeno", empresa_id=2)
    respuesta = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": ajeno.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    )
    assert respuesta.status_code == 400
    assert "turno" in respuesta.data


# ----------------------------------------------------------------------
# CA-03 · Un trabajador no puede tener dos turnos en la misma fecha (400)
# ----------------------------------------------------------------------
def test_ca03_dos_turnos_en_la_misma_fecha_inicio_responde_400(api, trabajador, turno_manana, turno_tarde):
    r1 = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    )
    assert r1.status_code == 201

    r2 = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_tarde.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    )
    assert r2.status_code == 400
    assert "fecha_inicio" in r2.data


def test_ca03_solapamiento_con_rango_cerrado_o_posterior_responde_400(api, trabajador, turno_manana, turno_tarde):
    r1 = api.post(
        URL_ASIGNACIONES,
        {
            "trabajador": trabajador.pk,
            "turno": turno_manana.pk,
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-20",
        },
        format="json",
        **RRHH,
    )
    assert r1.status_code == 201

    for inicio, fin in [("2026-11-15", "2026-11-25"), ("2026-11-01", "2026-11-10"), ("2026-11-20", None)]:
        r = api.post(
            URL_ASIGNACIONES,
            {
                "trabajador": trabajador.pk,
                "turno": turno_tarde.pk,
                "fecha_inicio": inicio,
                "fecha_fin": fin,
            },
            format="json",
            **RRHH,
        )
        assert r.status_code == 400
        assert "fecha_inicio" in r.data


# ----------------------------------------------------------------------
# CA-04 · La fecha fin no puede ser anterior a la de inicio (400)
# ----------------------------------------------------------------------
def test_ca04_fecha_fin_anterior_a_fecha_inicio_responde_400(api, trabajador, turno_manana):
    respuesta = api.post(
        URL_ASIGNACIONES,
        {
            "trabajador": trabajador.pk,
            "turno": turno_manana.pk,
            "fecha_inicio": "2026-11-15",
            "fecha_fin": "2026-11-10",
        },
        format="json",
        **RRHH,
    )
    assert respuesta.status_code == 400
    assert "fecha_fin" in respuesta.data


# ----------------------------------------------------------------------
# CA-05 · Cambiar de turno cierra la asignación anterior y conserva historial
# ----------------------------------------------------------------------
def test_ca05_cambiar_turno_cierra_vigencia_anterior_y_conserva_historial(
    api, trabajador, turno_manana, turno_tarde
):
    primera = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    )
    assert primera.status_code == 201

    segunda = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_tarde.pk, "fecha_inicio": "2026-11-16"},
        format="json",
        **RRHH,
    )
    assert segunda.status_code == 201, segunda.data

    anterior = AsignacionTurno.objects.get(pk=primera.data["id"])
    actual = AsignacionTurno.objects.get(pk=segunda.data["id"])
    assert anterior.fecha_fin == date(2026, 11, 15)
    assert anterior.estado == "I"
    assert anterior.actualizado_por == "rrhh.ana"
    assert actual.fecha_inicio == date(2026, 11, 16)
    assert actual.fecha_fin is None
    assert actual.estado == "A"

    # El historial completo aparece en la consulta del trabajador.
    listado = api.get(URL_ASIGNACIONES, {"trabajador_id": trabajador.pk}, **RRHH)
    assert listado.status_code == 200
    assert [a["id"] for a in listado.data] == [actual.pk, anterior.pk]

    # Consulta por fecha resuelve el turno vigente en cada tramo histórico.
    assert obtener_asignacion_en_fecha(trabajador.pk, date(2026, 11, 10)).turno_id == turno_manana.pk
    assert obtener_asignacion_en_fecha(trabajador.pk, date(2026, 11, 16)).turno_id == turno_tarde.pk


# ----------------------------------------------------------------------
# CA-06 · No se asigna un turno fuera del periodo laboral del trabajador (400)
# ----------------------------------------------------------------------
def test_ca06_asignar_antes_de_ingreso_o_despues_de_cese_responde_400(api, trabajador, turno_manana):
    trabajador.fecha_ingreso = date(2026, 11, 10)
    trabajador.fecha_cese = date(2026, 11, 25)
    trabajador.save()

    antes = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-09"},
        format="json",
        **RRHH,
    )
    assert antes.status_code == 400
    assert "fecha_inicio" in antes.data

    despues_inicio = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-26"},
        format="json",
        **RRHH,
    )
    assert despues_inicio.status_code == 400
    assert "fecha_inicio" in despues_inicio.data

    despues_fin = api.post(
        URL_ASIGNACIONES,
        {
            "trabajador": trabajador.pk,
            "turno": turno_manana.pk,
            "fecha_inicio": "2026-11-10",
            "fecha_fin": "2026-11-26",
        },
        format="json",
        **RRHH,
    )
    assert despues_fin.status_code == 400
    assert "fecha_fin" in despues_fin.data


# ----------------------------------------------------------------------
# CA-07 · Crear, editar y eliminar feriados, generales o por sede
# ----------------------------------------------------------------------
def test_ca07_crear_editar_y_eliminar_feriados_generales_y_por_sede(api, sede_principal):
    general = api.post(
        URL_FERIADOS,
        {"empresa_id": 1, "fecha": "2026-12-25", "descripcion": "Navidad"},
        format="json",
        **RRHH,
    )
    assert general.status_code == 201, general.data
    assert general.data["es_general"] is True
    assert general.data["establecimiento_id"] is None

    local = api.post(
        URL_FERIADOS,
        {
            "empresa_id": 1,
            "establecimiento_id": sede_principal.pk,
            "fecha": "2026-08-15",
            "descripcion": "Aniversario de Arequipa",
        },
        format="json",
        **RRHH,
    )
    assert local.status_code == 201, local.data
    assert local.data["es_general"] is False
    assert local.data["establecimiento_nombre"] == "Sede Central"

    editado = api.patch(
        f"{URL_FERIADOS}{local.data['id']}/",
        {"descripcion": "Día de Arequipa"},
        format="json",
        **RRHH,
    )
    assert editado.status_code == 200
    assert editado.data["descripcion"] == "Día de Arequipa"
    assert editado.data["actualizado_por"] == "rrhh.ana"

    assert obtener_feriado_aplicable(1, date(2026, 12, 25), sede_principal.pk) is not None
    assert obtener_feriado_aplicable(1, date(2026, 8, 15), sede_principal.pk) is not None
    assert obtener_feriado_aplicable(1, date(2026, 8, 15), None) is None

    borrado = api.delete(f"{URL_FERIADOS}{local.data['id']}/", **RRHH)
    assert borrado.status_code == 204
    assert Feriado.objects.get(pk=local.data["id"]).estado == "I"
    assert [f["id"] for f in api.get(URL_FERIADOS, **RRHH).data] == [general.data["id"]]


# ----------------------------------------------------------------------
# CA-08 · No puede haber dos feriados en la misma fecha y sede (400)
# ----------------------------------------------------------------------
def test_ca08_dos_feriados_en_misma_fecha_y_sede_responde_400(api, sede_principal, sede_norte):
    assert (
        api.post(
            URL_FERIADOS,
            {"empresa_id": 1, "fecha": "2026-12-25", "descripcion": "Navidad"},
            format="json",
            **RRHH,
        ).status_code
        == 201
    )
    dup_general = api.post(
        URL_FERIADOS,
        {"empresa_id": 1, "fecha": "2026-12-25", "descripcion": "Navidad duplicada"},
        format="json",
        **RRHH,
    )
    assert dup_general.status_code == 400
    assert "fecha" in dup_general.data

    assert (
        api.post(
            URL_FERIADOS,
            {
                "empresa_id": 1,
                "establecimiento_id": sede_principal.pk,
                "fecha": "2026-08-15",
                "descripcion": "Feriado sede 1",
            },
            format="json",
            **RRHH,
        ).status_code
        == 201
    )
    dup_sede = api.post(
        URL_FERIADOS,
        {
            "empresa_id": 1,
            "establecimiento_id": sede_principal.pk,
            "fecha": "2026-08-15",
            "descripcion": "Repetido sede 1",
        },
        format="json",
        **RRHH,
    )
    assert dup_sede.status_code == 400
    assert "fecha" in dup_sede.data

    # Otra sede en la misma fecha sí es válida.
    otra_sede = api.post(
        URL_FERIADOS,
        {
            "empresa_id": 1,
            "establecimiento_id": sede_norte.pk,
            "fecha": "2026-08-15",
            "descripcion": "Feriado sede 2",
        },
        format="json",
        **RRHH,
    )
    assert otra_sede.status_code == 201

    # Tras eliminar (baja lógica) sí se puede volver a registrar en esa fecha y sede.
    assert api.delete(f"{URL_FERIADOS}{otra_sede.data['id']}/", **RRHH).status_code == 204
    recreado = api.post(
        URL_FERIADOS,
        {
            "empresa_id": 1,
            "establecimiento_id": sede_norte.pk,
            "fecha": "2026-08-15",
            "descripcion": "Feriado sede 2 recreado",
        },
        format="json",
        **RRHH,
    )
    assert recreado.status_code == 201


# ----------------------------------------------------------------------
# CA-09 · Solo RR.HH. puede hacer estos cambios (403)
# ----------------------------------------------------------------------
def test_ca09_usuario_sin_perfil_rrhh_recibe_403_en_cambios(api, trabajador, otro_trabajador, turno_manana):
    cliente_trab = APIClient()
    cliente_trab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))

    assert (
        cliente_trab.post(
            URL_ASIGNACIONES,
            {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-01"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        cliente_trab.post(
            URL_FERIADOS,
            {"empresa_id": 1, "fecha": "2026-12-25", "descripcion": "Navidad"},
            format="json",
        ).status_code
        == 403
    )

    # RR.HH. crea recursos; el trabajador no puede editarlos ni borrarlos, ni ver asignaciones ajenas.
    asig = api.post(
        URL_ASIGNACIONES,
        {"trabajador": trabajador.pk, "turno": turno_manana.pk, "fecha_inicio": "2026-11-01"},
        format="json",
        **RRHH,
    ).data
    fer = api.post(
        URL_FERIADOS,
        {"empresa_id": 1, "fecha": "2026-12-25", "descripcion": "Navidad"},
        format="json",
        **RRHH,
    ).data

    assert cliente_trab.patch(f"{URL_ASIGNACIONES}{asig['id']}/", {"fecha_fin": "2026-11-30"}, format="json").status_code == 403
    assert cliente_trab.patch(f"{URL_FERIADOS}{fer['id']}/", {"descripcion": "X"}, format="json").status_code == 403
    assert cliente_trab.delete(f"{URL_FERIADOS}{fer['id']}/").status_code == 403

    # Puede consultar sus propias asignaciones y feriados, pero no las de otro trabajador.
    assert cliente_trab.get(URL_ASIGNACIONES).status_code == 200
    assert cliente_trab.get(URL_ASIGNACIONES, {"trabajador_id": otro_trabajador.pk}).status_code == 403
    assert cliente_trab.get(URL_FERIADOS).status_code == 200


def test_endpoints_hu04_visibles_en_esquema_openapi(api):
    respuesta = api.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert respuesta.status_code == 200
    rutas = respuesta.json()["paths"]
    assert "/api/asistencia/asignaciones-turno/" in rutas
    assert "/api/asistencia/feriados/" in rutas
