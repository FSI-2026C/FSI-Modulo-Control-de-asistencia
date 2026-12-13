"""Issue #53 / HU-06 CA-02 · La bitácora de cambios solo permite insertar y leer; jefe directo y roles."""
import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from rest_framework.test import APIClient

from asistencia.models import AccionCambio, BitacoraCambio, BitacoraInmutableError, Turno
from asistencia.services import bitacora as servicio_bitacora
from asistencia.services import turnos as servicio_turnos
from core.models import Rol, Trabajador
from core.simulados.cargador import cargar_datos_externos

pytestmark = pytest.mark.django_db

URL = "/api/asistencia/bitacora-cambios/"
RRHH = {"HTTP_X_EMPRESA": "1", "HTTP_X_PERFIL": "RRHH"}


@pytest.fixture
def cambio():
    return servicio_bitacora.registrar_cambio(
        empresa_id=1, entidad="turno", entidad_id=7, accion=AccionCambio.CREACION,
        detalle={"nombre": {"antes": None, "despues": "Mañana"}}, actor="rrhh.ana",
    )


# ----------------------------------------------------------------------
# CA-02: solo insertar y leer (aplicación)
# ----------------------------------------------------------------------
def test_se_puede_insertar_y_leer(cambio):
    assert BitacoraCambio.objects.get(pk=cambio.pk).detalle["nombre"]["despues"] == "Mañana"
    assert cambio.creado_en is not None


def test_el_orm_no_permite_modificar_una_fila_existente(cambio):
    cambio.creado_por = "otro"
    with pytest.raises(BitacoraInmutableError):
        cambio.save()


def test_el_orm_no_permite_borrar_una_fila(cambio):
    with pytest.raises(BitacoraInmutableError):
        cambio.delete()


def test_el_orm_no_permite_update_ni_delete_masivos(cambio):
    with pytest.raises(BitacoraInmutableError):
        BitacoraCambio.objects.update(creado_por="x")
    with pytest.raises(BitacoraInmutableError):
        BitacoraCambio.objects.all().delete()
    with pytest.raises(BitacoraInmutableError):
        BitacoraCambio.objects.bulk_update([cambio], ["creado_por"])


# ----------------------------------------------------------------------
# CA-02: solo insertar y leer (base de datos, incluso para el dueño)
# ----------------------------------------------------------------------
def test_la_bd_rechaza_update_aunque_se_use_sql_directo(cambio):
    with pytest.raises(DatabaseError, match="inmutable"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("UPDATE asistencia.bitacora_cambio SET creado_por = 'x'")


def test_la_bd_rechaza_delete_aunque_se_use_sql_directo(cambio):
    with pytest.raises(DatabaseError, match="inmutable"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM asistencia.bitacora_cambio")


def test_la_bd_rechaza_truncate(cambio):
    with pytest.raises(DatabaseError, match="inmutable"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE asistencia.bitacora_cambio")
    assert BitacoraCambio.objects.count() == 1


def test_la_bd_rechaza_acciones_y_entidades_invalidas():
    with pytest.raises(IntegrityError), transaction.atomic():
        BitacoraCambio.objects.create(empresa_id=1, entidad="turno", entidad_id=1, accion="X", creado_por="u")
    with pytest.raises(IntegrityError), transaction.atomic():
        BitacoraCambio.objects.create(empresa_id=1, entidad="", entidad_id=1, accion="C", creado_por="u")


# ----------------------------------------------------------------------
# Quién cambió qué: los turnos quedan registrados
# ----------------------------------------------------------------------
def _turno(actor="rrhh.ana"):
    return servicio_turnos.crear_turno(
        {"empresa_id": 1, "nombre": "Mañana", "hora_entrada": "08:00", "hora_salida": "17:00",
         "tolerancia_min": 10, "refrigerio_min": 60, "cruza_medianoche": "N"},
        [{"dia_semana": 1, "laborable": "S"}, {"dia_semana": 6, "laborable": "N"}],
        actor,
    )


def test_crear_editar_y_dar_de_baja_un_turno_queda_en_la_bitacora():
    turno = _turno()
    servicio_turnos.actualizar_turno(turno, {"tolerancia_min": 20}, None, "jefe.luis")
    servicio_turnos.dar_de_baja_turno(turno, "jefe.luis")

    cambios = list(BitacoraCambio.objects.filter(entidad="turno", entidad_id=turno.pk).order_by("id"))
    assert [c.accion for c in cambios] == ["C", "M", "B"]
    assert [c.creado_por for c in cambios] == ["rrhh.ana", "jefe.luis", "jefe.luis"]
    assert cambios[0].detalle["hora_entrada"] == {"antes": None, "despues": "08:00"}
    assert cambios[0].detalle["dias_laborables"]["despues"] == [1]
    assert cambios[1].detalle == {"tolerancia_min": {"antes": 10, "despues": 20}}
    assert cambios[2].detalle == {"estado": {"antes": "A", "despues": "I"}}


def test_editar_los_dias_se_registra_como_cambio_de_dias_laborables():
    turno = _turno()
    servicio_turnos.actualizar_turno(
        turno, {}, [{"dia_semana": 1, "laborable": "S"}, {"dia_semana": 2, "laborable": "S"}], "rrhh.ana"
    )
    modificacion = BitacoraCambio.objects.get(entidad="turno", entidad_id=turno.pk, accion="M")
    assert modificacion.detalle == {"dias_laborables": {"antes": [1], "despues": [1, 2]}}


def test_una_edicion_sin_cambios_no_escribe_en_la_bitacora():
    turno = _turno()
    servicio_turnos.actualizar_turno(turno, {"nombre": "Mañana"}, None, "rrhh.ana")
    assert BitacoraCambio.objects.filter(accion="M").count() == 0


def test_la_baja_repetida_no_duplica_el_registro():
    turno = _turno()
    servicio_turnos.dar_de_baja_turno(turno, "rrhh.ana")
    servicio_turnos.dar_de_baja_turno(turno, "rrhh.ana")
    assert BitacoraCambio.objects.filter(accion="B").count() == 1


def test_el_cambio_por_la_api_registra_al_usuario_que_lo_hizo():
    api = APIClient()
    respuesta = api.post(
        "/api/asistencia/turnos/",
        {"empresa_id": 1, "nombre": "Tarde", "hora_entrada": "14:00", "hora_salida": "22:00",
         "dias": [{"dia_semana": 1, "laborable": "S"}]},
        format="json", HTTP_X_EMPRESA="1", HTTP_X_USUARIO="rrhh.ana",
    )
    assert respuesta.status_code == 201
    assert BitacoraCambio.objects.get(entidad="turno", entidad_id=respuesta.data["id"]).creado_por == "rrhh.ana"


# ----------------------------------------------------------------------
# API de lectura
# ----------------------------------------------------------------------
def test_la_api_solo_lee_y_solo_rrhh(cambio):
    api = APIClient()
    assert api.get(URL).status_code == 403  # sin empresa
    assert api.get(URL, HTTP_X_EMPRESA="1").status_code == 403  # no es RR.HH.
    respuesta = api.get(URL, **RRHH)
    assert respuesta.status_code == 200
    assert respuesta.data["count"] == 1
    assert respuesta.data["results"][0]["creado_por"] == "rrhh.ana"


def test_la_api_no_permite_escribir(cambio):
    api = APIClient()
    assert api.post(URL, {"entidad": "turno"}, format="json", **RRHH).status_code == 405
    assert api.put(f"{URL}{cambio.pk}/", {}, format="json", **RRHH).status_code == 405
    assert api.patch(f"{URL}{cambio.pk}/", {"creado_por": "x"}, format="json", **RRHH).status_code == 405
    assert api.delete(f"{URL}{cambio.pk}/", **RRHH).status_code == 405
    assert BitacoraCambio.objects.get(pk=cambio.pk).creado_por == "rrhh.ana"


def test_la_bitacora_es_por_empresa_y_se_filtra(cambio):
    servicio_bitacora.registrar_cambio(
        empresa_id=2, entidad="turno", entidad_id=1, accion="C", detalle={}, actor="otro"
    )
    servicio_bitacora.registrar_cambio(
        empresa_id=1, entidad="dispositivo", entidad_id=3, accion="B", detalle={}, actor="rrhh.ana"
    )
    api = APIClient()
    assert api.get(URL, **RRHH).data["count"] == 2
    assert api.get(URL, {"entidad": "dispositivo"}, **RRHH).data["count"] == 1
    assert api.get(URL, {"accion": "C"}, **RRHH).data["count"] == 1
    assert api.get(URL, {"entidad_id": 7}, **RRHH).data["count"] == 1
    assert api.get(URL, {"entidad": "otra"}, **RRHH).status_code == 400
    assert api.get(URL, {"accion": "Z"}, **RRHH).status_code == 400
    assert api.get(URL, {"entidad_id": "x"}, **RRHH).status_code == 400
    ajeno = BitacoraCambio.objects.get(empresa_id=2)
    # El detalle de un registro ajeno ni siquiera se encuentra: no se revela que existe.
    assert api.get(f"{URL}{ajeno.pk}/", **RRHH).status_code == 404


# ----------------------------------------------------------------------
# Jefe directo y roles simulados
# ----------------------------------------------------------------------
def test_los_roles_y_la_jerarquia_simulada_se_cargan():
    cargar_datos_externos(1)
    assert set(Rol.objects.values_list("codigo", flat=True)) == {"TRB", "JEF", "RRH"}
    ana = Trabajador.objects.get(codigo="T0001")
    assert ana.rol.codigo == "TRB"
    assert ana.jefe_directo.codigo == "T0004"
    assert ana.jefe_directo.rol.codigo == "JEF"
    director = Trabajador.objects.get(codigo="T0008")
    assert director.jefe_directo is None
    assert Trabajador.objects.get(codigo="T0004").subordinados.count() == 4


def test_nadie_es_su_propio_jefe():
    cargar_datos_externos(1)
    ana = Trabajador.objects.get(codigo="T0001")
    ana.jefe_directo = ana
    with pytest.raises(IntegrityError), transaction.atomic():
        ana.save()


def test_en_la_jerarquia_simulada_todo_jefe_es_de_la_misma_empresa():
    cargar_datos_externos(1)
    for t in Trabajador.objects.exclude(jefe_directo=None):
        assert t.jefe_directo.empresa_id == t.empresa_id
