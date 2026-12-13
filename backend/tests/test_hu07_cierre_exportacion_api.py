"""Pruebas de HU-07 · Cierre mensual, vista resumen y exportación a Excel (issue #59): CA-01 a CA-08."""
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from asistencia.models import (
    AsignacionTurno,
    EstadoFlujo,
    HoraExtra,
    Marcacion,
    SiNo,
    SolicitudPermiso,
    Turno,
    TurnoDia,
)
from core.models import BitacoraCambio, CentroCosto
from tests.conftest import crear_trabajador

pytestmark = pytest.mark.django_db

URL_PERIODOS = "/api/asistencia/periodos/"
URL_CERRAR = "/api/asistencia/periodos/cerrar/"
URL_REABRIR = "/api/asistencia/periodos/reabrir/"
URL_RESUMEN = "/api/asistencia/resumen-periodo/"
URL_EXCEL = "/api/asistencia/resumen-periodo/exportar-excel/"
URL_CENTRO_COSTO = "/api/asistencia/horas-centro-costo/"
URL_CALCULAR = "/api/asistencia/asistencia-diaria/calcular/"
URL_MANUAL = "/api/asistencia/marcaciones/manual/"
URL_PERMISOS = "/api/asistencia/solicitudes-permiso/"
URL_HORAS_EXTRA = "/api/asistencia/horas-extra/"
URL_FERIADOS = "/api/asistencia/feriados/"

LIMA = ZoneInfo("America/Lima")
RRHH = {"HTTP_X_PERFIL": "RRHH", "HTTP_X_EMPRESA_ID": "1", "HTTP_X_USUARIO": "rrhh.ana"}


def _lima(anio, mes, dia, hora, minuto=0):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=LIMA)


def _preparar_turno_y_asignacion(trabajadores):
    turno = Turno.objects.create(
        empresa_id=1,
        nombre="Administrativo",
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
    for t in trabajadores:
        AsignacionTurno.objects.create(
            empresa_id=t.empresa_id,
            trabajador_id=t.pk,
            turno=turno,
            fecha_inicio=date(2026, 1, 1),
            creado_por="seed",
        )
    return turno


# ----------------------------------------------------------------------
# CA-01 · Solo RR.HH. puede cerrar un periodo mensual (403)
# ----------------------------------------------------------------------
def test_ca01_solo_rrhh_puede_cerrar_periodo_mensual_responde_403(api, trabajador):
    cliente_trab = APIClient()
    cliente_trab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))

    denegado = cliente_trab.post(URL_CERRAR, {"periodo": "202611"}, format="json")
    assert denegado.status_code == 403

    cerrado = api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH)
    assert cerrado.status_code == 200, cerrado.data
    assert cerrado.data["estado"] == "CER"
    assert cerrado.data["cerrado_por"] == "rrhh.ana"
    assert cerrado.data["cerrado_en"] is not None

    # Volver a cerrar un periodo ya cerrado responde 400
    repetido = api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH)
    assert repetido.status_code == 400
    assert "estado" in repetido.data


# ----------------------------------------------------------------------
# CA-02 · Un periodo cerrado bloquea recálculos, manuales, permisos, horas extra y feriados
# ----------------------------------------------------------------------
def test_ca02_periodo_cerrado_bloquea_todas_las_modificaciones_del_mes(api, trabajador):
    assert api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH).status_code == 200

    # 1) Recálculo de asistencia diaria
    assert (
        api.post(
            URL_CALCULAR,
            {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
            format="json",
            **RRHH,
        ).status_code
        == 400
    )

    # 2) Marcación manual
    assert (
        api.post(
            URL_MANUAL,
            {
                "trabajador": trabajador.pk,
                "tipo_marcacion": "ENT",
                "fecha_hora": "2026-11-02T08:00:00-05:00",
                "motivo": "Intento en mes cerrado",
            },
            format="json",
            **RRHH,
        ).status_code
        == 400
    )

    # 3) Solicitud de permiso
    assert (
        api.post(
            URL_PERMISOS,
            {
                "trabajador": trabajador.pk,
                "tipo_permiso": "PCG",
                "fecha_inicio": "2026-11-05",
                "fecha_fin": "2026-11-05",
                "motivo": "Permiso en mes cerrado",
            },
            format="json",
            **RRHH,
        ).status_code
        == 400
    )

    # 4) Horas extra
    assert (
        api.post(
            URL_HORAS_EXTRA,
            {
                "trabajador": trabajador.pk,
                "fecha": "2026-11-05",
                "minutos": 60,
                "motivo": "Extra en mes cerrado",
            },
            format="json",
            **RRHH,
        ).status_code
        == 400
    )

    # 5) Feriados del periodo cerrado
    assert (
        api.post(
            URL_FERIADOS,
            {"empresa_id": 1, "fecha": "2026-11-15", "descripcion": "Feriado bloqueado"},
            format="json",
            **RRHH,
        ).status_code
        == 400
    )


# ----------------------------------------------------------------------
# CA-03 · Reabrir exige un motivo y queda en la bitácora
# ----------------------------------------------------------------------
def test_ca03_reabrir_exige_motivo_y_queda_en_bitacora(api, trabajador):
    cerrado = api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH).data

    # Sin motivo → 400
    sin_motivo = api.post(f"{URL_PERIODOS}{cerrado['id']}/reabrir/", {"motivo": "   "}, format="json", **RRHH)
    assert sin_motivo.status_code == 400
    assert "motivo" in sin_motivo.data

    # Sin perfil RR.HH. → 403
    cliente_trab = APIClient()
    cliente_trab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert (
        cliente_trab.post(
            f"{URL_PERIODOS}{cerrado['id']}/reabrir/",
            {"motivo": "Intento sin permiso"},
            format="json",
        ).status_code
        == 403
    )

    # Con motivo válido → 200, pasa a ABI, incrementa reaperturas y registra REA en bitácora
    reabierto = api.post(
        f"{URL_PERIODOS}{cerrado['id']}/reabrir/",
        {"motivo": "Corrección autorizada por Gerencia RR.HH."},
        format="json",
        **RRHH,
    )
    assert reabierto.status_code == 200, reabierto.data
    assert reabierto.data["estado"] == "ABI"
    assert reabierto.data["reaperturas"] == 1
    assert reabierto.data["motivo_reapertura"] == "Corrección autorizada por Gerencia RR.HH."

    registro_bit = BitacoraCambio.objects.filter(
        entidad="asistencia.periodo_asistencia",
        accion="REA",
    ).first()
    assert registro_bit is not None
    assert registro_bit.detalle["motivo"] == "Corrección autorizada por Gerencia RR.HH."

    # Tras reabrir, ya permite volver a calcular en el periodo
    assert (
        api.post(
            URL_CALCULAR,
            {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
            format="json",
            **RRHH,
        ).status_code
        == 200
    )


# ----------------------------------------------------------------------
# CA-04 · Resumen por trabajador y solo de periodos cerrados
# ----------------------------------------------------------------------
def test_ca04_resumen_muestra_cifras_solo_de_periodos_cerrados(api, trabajador, dispositivo_web):
    cc = CentroCosto.objects.create(codigo="CC-100", descripcion="Operaciones")
    trabajador.centro_costo = cc
    trabajador.save()
    _preparar_turno_y_asignacion([trabajador])

    # Lunes 2/11: PRE (08:00 - 17:00 = 480 min) + 120 min horas extra aprobadas
    Marcacion.objects.create(
        empresa_id=1, trabajador_id=trabajador.pk, fecha_hora=_lima(2026, 11, 2, 8, 0),
        tipo_marcacion_id="ENT", dispositivo=dispositivo_web, creado_por="seed",
    )
    Marcacion.objects.create(
        empresa_id=1, trabajador_id=trabajador.pk, fecha_hora=_lima(2026, 11, 2, 17, 0),
        tipo_marcacion_id="SAL", dispositivo=dispositivo_web, creado_por="seed",
    )
    HoraExtra.objects.create(
        empresa_id=1, trabajador_id=trabajador.pk, fecha=date(2026, 11, 2),
        minutos=120, motivo="Cierre", estado=EstadoFlujo.APROBADA,
        resuelto_por="rrhh.ana", resuelto_en=_lima(2026, 11, 2, 19, 0), creado_por="seed",
    )

    # Martes 3/11: TAR (08:25 - 17:00 = 455 min, tardanza 15 min)
    Marcacion.objects.create(
        empresa_id=1, trabajador_id=trabajador.pk, fecha_hora=_lima(2026, 11, 3, 8, 25),
        tipo_marcacion_id="ENT", dispositivo=dispositivo_web, creado_por="seed",
    )
    Marcacion.objects.create(
        empresa_id=1, trabajador_id=trabajador.pk, fecha_hora=_lima(2026, 11, 3, 17, 0),
        tipo_marcacion_id="SAL", dispositivo=dispositivo_web, creado_por="seed",
    )

    # Miércoles 4/11: FAL (sin marcaciones)
    # Jueves 5/11: PER (PCG aprobado)
    # Viernes 6/11: VAC (VAC aprobado)
    # Lunes 9/11: DME (DME aprobado)
    for codigo_perm, dia in [("PCG", date(2026, 11, 5)), ("VAC", date(2026, 11, 6)), ("DME", date(2026, 11, 9))]:
        SolicitudPermiso.objects.create(
            empresa_id=1,
            trabajador_id=trabajador.pk,
            tipo_permiso_id=codigo_perm,
            fecha_inicio=dia,
            fecha_fin=dia,
            motivo=f"Motivo {codigo_perm}",
            sustento_ref="CERT-1" if codigo_perm == "DME" else None,
            estado=EstadoFlujo.APROBADA,
            resuelto_por="rrhh.ana",
            resuelto_en=_lima(2026, 11, 10, 9, 0),
            creado_por="seed",
        )

    assert (
        api.post(
            URL_CALCULAR,
            {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-09"},
            format="json",
            **RRHH,
        ).status_code
        == 200
    )

    # Mientras el periodo está abierto (ABI), v_resumen_periodo NO expone el periodo
    abierto = api.get(URL_RESUMEN, {"periodo": "202611"}, **RRHH)
    assert abierto.status_code == 200
    assert abierto.data == []

    # Al cerrar el periodo → v_resumen_periodo expone todas las cifras exactas
    assert api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH).status_code == 200
    cerrado = api.get(URL_RESUMEN, {"periodo": "202611"}, **RRHH)
    assert cerrado.status_code == 200
    assert len(cerrado.data) == 1
    fila = cerrado.data[0]
    assert fila["trabajador_id"] == trabajador.pk
    assert fila["centro_costo_codigo"] == "CC-100"
    assert fila["dias_trabajados"] == 2  # PRE + TAR
    assert fila["num_tardanzas"] == 1
    assert fila["min_tardanza"] == 15
    assert fila["dias_falta"] == 1
    assert fila["dias_permiso"] == 1
    assert fila["dias_vacaciones"] == 1
    assert fila["dias_desc_medico"] == 1
    assert fila["min_trabajados"] == 935  # 480 + 455
    assert fila["min_extra"] == 120
    assert fila["horas_extra"] == 2.0


# ----------------------------------------------------------------------
# CA-05 y CA-06 · Excel con hojas Detalle y Resumen completas
# ----------------------------------------------------------------------
def test_ca05_y_ca06_excel_con_hojas_detalle_y_resumen(
    api, trabajador, dispositivo_web, dispositivo_movil
):
    cc = CentroCosto.objects.create(codigo="CC-200", descripcion="Planta")
    trabajador.centro_costo = cc
    trabajador.save()
    _preparar_turno_y_asignacion([trabajador])

    Marcacion.objects.create(
        empresa_id=1,
        trabajador_id=trabajador.pk,
        fecha_hora=_lima(2026, 11, 2, 8, 5),
        tipo_marcacion_id="ENT",
        dispositivo=dispositivo_movil,
        es_manual="N",
        observacion="Ingreso en obra",
        latitud=Decimal("-16.409047"),
        longitud=Decimal("-71.537451"),
        creado_por="ana.quispe",
    )
    Marcacion.objects.create(
        empresa_id=1,
        trabajador_id=trabajador.pk,
        fecha_hora=_lima(2026, 11, 2, 17, 0),
        tipo_marcacion_id="SAL",
        dispositivo=dispositivo_web,
        es_manual="S",
        observacion="Regularizado RRHH",
        creado_por="rrhh.ana",
    )

    api.post(
        URL_CALCULAR,
        {"trabajador_id": trabajador.pk, "desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
        **RRHH,
    )
    api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH)

    respuesta = api.get(URL_EXCEL, {"periodo": "202611"}, **RRHH)
    assert respuesta.status_code == 200
    assert "spreadsheetml.sheet" in respuesta["Content-Type"]

    wb = load_workbook(BytesIO(respuesta.content))
    assert wb.sheetnames == ["Detalle", "Resumen"]

    # CA-05: hoja Detalle con trabajador, documento, fecha, hora de Lima, tipo, dispositivo, manual, observación y ubicación
    filas_det = list(wb["Detalle"].iter_rows(values_only=True))
    assert len(filas_det) == 3  # cabecera + 2 marcaciones
    cab_det = filas_det[0]
    assert "Trabajador" in cab_det and "Documento" in cab_det and "Hora Lima" in cab_det and "Ubicación" in cab_det
    primera = filas_det[1]
    assert trabajador.apellidos_nombres in primera
    assert trabajador.numero_documento in primera
    assert "2026-11-02" in primera
    assert "08:05:00" in primera  # hora de Lima, no 13:05:00 UTC
    assert "ENT" in primera
    assert "MOV-01" in primera
    assert "N" in primera
    assert "Ingreso en obra" in primera
    assert "-16.409047, -71.537451" in primera

    # CA-06: hoja Resumen con los datos de CA-04 y el centro de costo
    filas_res = list(wb["Resumen"].iter_rows(values_only=True))
    assert len(filas_res) == 2  # cabecera + 1 trabajador
    assert "Centro de Costo" in filas_res[0]
    assert "CC-200 - Planta" in filas_res[1]
    assert "202611" in filas_res[1]


# ----------------------------------------------------------------------
# CA-07 · La hoja Detalle se puede exportar por fechas aunque el mes no esté cerrado
# ----------------------------------------------------------------------
def test_ca07_exportar_detalle_por_fechas_con_mes_abierto(api, trabajador, dispositivo_web):
    Marcacion.objects.create(
        empresa_id=1,
        trabajador_id=trabajador.pk,
        fecha_hora=_lima(2026, 12, 5, 8, 12),
        tipo_marcacion_id="ENT",
        dispositivo=dispositivo_web,
        creado_por="ana.quispe",
    )

    # El mes 202612 NO está cerrado; aun así se exporta por fechas
    respuesta = api.get(URL_EXCEL, {"desde": "2026-12-01", "hasta": "2026-12-10"}, **RRHH)
    assert respuesta.status_code == 200
    wb = load_workbook(BytesIO(respuesta.content))
    filas_det = list(wb["Detalle"].iter_rows(values_only=True))
    assert len(filas_det) == 2  # cabecera + 1 marcación
    assert "2026-12-05" in filas_det[1]
    assert "08:12:00" in filas_det[1]

    # La hoja Resumen no expone cifras de periodos abiertos
    filas_res = list(wb["Resumen"].iter_rows(values_only=True))
    assert len(filas_res) == 1  # solo cabecera


# ----------------------------------------------------------------------
# CA-08 · Contabilidad puede obtener las horas por centro de costo
# ----------------------------------------------------------------------
def test_ca08_contabilidad_obtiene_horas_por_centro_de_costo(api, trabajador, dispositivo_web):
    cc_ops = CentroCosto.objects.create(codigo="CC-100", descripcion="Operaciones")
    cc_adm = CentroCosto.objects.create(codigo="CC-300", descripcion="Administración")
    trabajador.centro_costo = cc_ops
    trabajador.save()
    t2 = crear_trabajador(
        codigo="T0010",
        numero_documento="44556677",
        apellidos_nombres="PEREZ LUNA, MARIO",
        centro_costo=cc_ops,
    )
    t3 = crear_trabajador(
        codigo="T0011",
        numero_documento="55667788",
        apellidos_nombres="GOMEZ RIOS, SARA",
        centro_costo=cc_adm,
    )
    _preparar_turno_y_asignacion([trabajador, t2, t3])

    for t in (trabajador, t2, t3):
        Marcacion.objects.create(
            empresa_id=1, trabajador_id=t.pk, fecha_hora=_lima(2026, 11, 2, 8, 0),
            tipo_marcacion_id="ENT", dispositivo=dispositivo_web, creado_por="seed",
        )
        Marcacion.objects.create(
            empresa_id=1, trabajador_id=t.pk, fecha_hora=_lima(2026, 11, 2, 17, 0),
            tipo_marcacion_id="SAL", dispositivo=dispositivo_web, creado_por="seed",
        )
    HoraExtra.objects.create(
        empresa_id=1, trabajador_id=trabajador.pk, fecha=date(2026, 11, 2),
        minutos=120, motivo="Cierre", estado=EstadoFlujo.APROBADA,
        resuelto_por="rrhh.ana", resuelto_en=_lima(2026, 11, 2, 19, 0), creado_por="seed",
    )

    api.post(
        URL_CALCULAR,
        {"empresa_id": 1, "desde": "2026-11-02", "hasta": "2026-11-02"},
        format="json",
        **RRHH,
    )
    api.post(URL_CERRAR, {"periodo": "202611"}, format="json", **RRHH)

    # Perfil CONTABILIDAD obtiene las horas imputables por centro de costo
    cliente_contab = APIClient()
    cliente_contab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_PERFIL="CONTABILIDAD")
    r = cliente_contab.get(URL_CENTRO_COSTO, {"periodo": "202611"})
    assert r.status_code == 200, r.data
    por_cc = {x["centro_costo_codigo"]: x for x in r.data}
    assert por_cc["CC-100"]["trabajadores"] == 2
    assert por_cc["CC-100"]["horas_trabajadas"] == 16.0  # 2 * 8h
    assert por_cc["CC-100"]["horas_extra"] == 2.0  # 120 min
    assert por_cc["CC-100"]["horas_totales"] == 18.0
    assert por_cc["CC-300"]["trabajadores"] == 1
    assert por_cc["CC-300"]["horas_trabajadas"] == 8.0

    # Un trabajador común sin perfil autorizado recibe 403
    cliente_trab = APIClient()
    cliente_trab.credentials(HTTP_X_EMPRESA_ID="1", HTTP_X_TRABAJADOR=str(trabajador.pk))
    assert cliente_trab.get(URL_CENTRO_COSTO, {"periodo": "202611"}).status_code == 403


def test_endpoints_hu07_visibles_en_esquema_openapi(api):
    respuesta = api.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert respuesta.status_code == 200
    rutas = respuesta.json()["paths"]
    assert "/api/asistencia/periodos/cerrar/" in rutas
    assert "/api/asistencia/periodos/reabrir/" in rutas
    assert "/api/asistencia/resumen-periodo/" in rutas
    assert "/api/asistencia/resumen-periodo/exportar-excel/" in rutas
    assert "/api/asistencia/horas-centro-costo/" in rutas
