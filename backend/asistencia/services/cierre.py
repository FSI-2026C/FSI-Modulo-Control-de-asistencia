"""Reglas de negocio de HU-07 · Cierre mensual, vista resumen y exportación a Excel (#59).

- CA-01: solo RR.HH. puede cerrar un periodo mensual (`403`).
- CA-02: un periodo cerrado (`CER`) bloquea recálculos, marcaciones manuales, permisos, horas extra y feriados.
- CA-03: reabrir exige motivo obligatorio, incrementa `reaperturas` y queda en `BitacoraCambio` (`REA`).
- CA-04: `asistencia.v_resumen_periodo` expone por trabajador y solo de periodos cerrados: días trabajados,
  faltas, tardanzas, permisos, vacaciones, descansos médicos y horas extra.
- CA-05: el Excel incluye una hoja `Detalle` con cada marcación (trabajador, documento, fecha, hora de Lima,
  tipo, dispositivo, manual, observación y ubicación).
- CA-06: el Excel incluye una hoja `Resumen` con los datos de CA-04 y el centro de costo.
- CA-07: la hoja `Detalle` se puede exportar por rango de fechas aunque el mes no esté cerrado.
- CA-08: Contabilidad / RR.HH. pueden consultar las horas agregadas por centro de costo.
"""
from datetime import date
from io import BytesIO
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from rest_framework.exceptions import ValidationError

from asistencia.models import EstadoPeriodo, Marcacion, PeriodoAsistencia
from asistencia.services.auditoria import registrar_cambio
from asistencia.services.consolidacion import (
    calcular_asistencia_rango,
    codigo_periodo_de_fecha,
    rango_mes_de_periodo,
)
from asistencia.services.consulta import rango_utc
from asistencia.validators import validar_texto_libre
from core.models import CentroCosto, Trabajador


# ----------------------------------------------------------------------
# CA-01, CA-02 y CA-03 · Cierre y reapertura de periodo mensual
# ----------------------------------------------------------------------
@transaction.atomic
def cerrar_periodo(
    *,
    empresa_id: int,
    periodo: str,
    actor: str = "sistema",
    consolidar_antes: bool = False,
) -> PeriodoAsistencia:
    inicio_mes, fin_mes = rango_mes_de_periodo(periodo)
    obj, _ = PeriodoAsistencia.objects.select_for_update().get_or_create(
        empresa_id=empresa_id,
        periodo=periodo,
        defaults={
            "fecha_inicio": inicio_mes,
            "fecha_fin": fin_mes,
            "estado": EstadoPeriodo.ABIERTO,
            "creado_por": actor,
        },
    )
    if obj.estado == EstadoPeriodo.CERRADO:
        raise ValidationError(
            {"estado": [f"El periodo {periodo} ya se encuentra cerrado."]}
        )

    if consolidar_antes:
        calcular_asistencia_rango(
            desde=inicio_mes,
            hasta=fin_mes,
            empresa_id=empresa_id,
            actor=actor,
        )

    ahora = timezone.now()
    obj.estado = EstadoPeriodo.CERRADO
    obj.cerrado_en = ahora
    obj.cerrado_por = actor
    obj.actualizado_en = ahora
    obj.actualizado_por = actor
    obj.save()

    registrar_cambio(
        empresa_id=empresa_id,
        entidad="asistencia.periodo_asistencia",
        entidad_id=f"{empresa_id}:{periodo}",
        accion="CIE",
        actor=actor,
        detalle={
            "periodo": periodo,
            "estado_anterior": EstadoPeriodo.ABIERTO,
            "estado_nuevo": EstadoPeriodo.CERRADO,
            "cerrado_en": ahora.isoformat(),
        },
    )
    return obj


@transaction.atomic
def reabrir_periodo(
    *,
    periodo_obj: PeriodoAsistencia,
    motivo: str | None,
    actor: str = "sistema",
) -> PeriodoAsistencia:
    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise ValidationError(
            {"motivo": ["El motivo es obligatorio para reabrir un periodo cerrado."]}
        )
    if len(motivo_limpio) > 300:
        raise ValidationError(
            {"motivo": ["El motivo de reapertura no puede superar 300 caracteres."]}
        )
    validar_texto_libre(motivo_limpio)

    if periodo_obj.estado != EstadoPeriodo.CERRADO:
        raise ValidationError(
            {"estado": [f"El periodo {periodo_obj.periodo} ya está abierto (ABI)."]}
        )

    ahora = timezone.now()
    periodo_obj.estado = EstadoPeriodo.ABIERTO
    periodo_obj.reaperturas = periodo_obj.reaperturas + 1
    periodo_obj.motivo_reapertura = motivo_limpio
    periodo_obj.actualizado_en = ahora
    periodo_obj.actualizado_por = actor
    periodo_obj.save()

    registrar_cambio(
        empresa_id=periodo_obj.empresa_id,
        entidad="asistencia.periodo_asistencia",
        entidad_id=f"{periodo_obj.empresa_id}:{periodo_obj.periodo}",
        accion="REA",
        actor=actor,
        detalle={
            "periodo": periodo_obj.periodo,
            "estado_anterior": EstadoPeriodo.CERRADO,
            "estado_nuevo": EstadoPeriodo.ABIERTO,
            "motivo": motivo_limpio,
            "reaperturas": periodo_obj.reaperturas,
        },
    )
    return periodo_obj


# ----------------------------------------------------------------------
# CA-04 y CA-08 · Consultas sobre asistencia.v_resumen_periodo
# ----------------------------------------------------------------------
def consultar_resumen_periodo(
    *,
    empresa_id: int | None = None,
    periodo: str | None = None,
    periodos: list[str] | None = None,
    trabajador_id: int | None = None,
    centro_costo_id: int | None = None,
) -> list[dict]:
    """Lee `asistencia.v_resumen_periodo` (solo periodos CER) enriquecido con trabajador y centro de costo."""
    filtros = ["1=1"]
    params: list = []

    if empresa_id is not None:
        filtros.append("r.empresa_id = %s")
        params.append(empresa_id)
    if periodo:
        rango_mes_de_periodo(periodo)
        filtros.append("r.periodo = %s")
        params.append(periodo)
    if periodos is not None:
        if not periodos:
            return []
        placeholders = ", ".join(["%s"] * len(periodos))
        filtros.append(f"r.periodo IN ({placeholders})")
        params.extend(periodos)
    if trabajador_id is not None:
        filtros.append("r.trabajador_id = %s")
        params.append(trabajador_id)
    if centro_costo_id is not None:
        filtros.append("r.centro_costo_id = %s")
        params.append(centro_costo_id)

    where_sql = " AND ".join(filtros)
    sql = f"""
        SELECT
            r.empresa_id,
            r.periodo,
            r.trabajador_id,
            t.codigo AS trabajador_codigo,
            t.tipo_documento,
            t.numero_documento,
            t.apellidos_nombres AS trabajador_nombre,
            r.centro_costo_id,
            cc.codigo AS centro_costo_codigo,
            cc.descripcion AS centro_costo_descripcion,
            r.dias_laborables,
            r.dias_trabajados,
            r.num_tardanzas,
            r.min_tardanza,
            r.dias_falta,
            r.dias_falta_just,
            r.dias_permiso,
            r.dias_vacaciones,
            r.dias_desc_medico,
            r.min_trabajados,
            r.min_extra,
            r.cerrado_en
        FROM asistencia.v_resumen_periodo r
        LEFT JOIN core_trabajador t ON t.id = r.trabajador_id
        LEFT JOIN core_centrocosto cc ON cc.id = r.centro_costo_id
        WHERE {where_sql}
        ORDER BY r.periodo DESC, t.apellidos_nombres ASC NULLS LAST, r.trabajador_id ASC
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columnas = [col[0] for col in cursor.description]
        filas = [dict(zip(columnas, row)) for row in cursor.fetchall()]

    for f in filas:
        f["horas_trabajadas"] = round(f["min_trabajados"] / 60.0, 2)
        f["horas_extra"] = round(f["min_extra"] / 60.0, 2)
    return filas


def consultar_horas_por_centro_costo(
    *,
    empresa_id: int | None = None,
    periodo: str | None = None,
) -> list[dict]:
    """CA-08: entrega a Contabilidad las horas trabajadas y horas extra imputables por centro de costo."""
    filtros = ["1=1"]
    params: list = []
    if empresa_id is not None:
        filtros.append("r.empresa_id = %s")
        params.append(empresa_id)
    if periodo:
        rango_mes_de_periodo(periodo)
        filtros.append("r.periodo = %s")
        params.append(periodo)

    where_sql = " AND ".join(filtros)
    sql = f"""
        SELECT
            r.empresa_id,
            r.periodo,
            r.centro_costo_id,
            cc.codigo AS centro_costo_codigo,
            cc.descripcion AS centro_costo_descripcion,
            COUNT(DISTINCT r.trabajador_id)::integer AS trabajadores,
            COALESCE(SUM(r.dias_trabajados), 0)::integer AS dias_trabajados,
            COALESCE(SUM(r.min_trabajados), 0)::integer AS min_trabajados,
            COALESCE(SUM(r.min_extra), 0)::integer AS min_extra
        FROM asistencia.v_resumen_periodo r
        LEFT JOIN core_centrocosto cc ON cc.id = r.centro_costo_id
        WHERE {where_sql}
        GROUP BY r.empresa_id, r.periodo, r.centro_costo_id, cc.codigo, cc.descripcion
        ORDER BY r.periodo DESC, cc.codigo ASC NULLS LAST
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columnas = [col[0] for col in cursor.description]
        filas = [dict(zip(columnas, row)) for row in cursor.fetchall()]

    for f in filas:
        f["horas_trabajadas"] = round(f["min_trabajados"] / 60.0, 2)
        f["horas_extra"] = round(f["min_extra"] / 60.0, 2)
        f["horas_totales"] = round((f["min_trabajados"] + f["min_extra"]) / 60.0, 2)
    return filas


# ----------------------------------------------------------------------
# CA-05, CA-06 y CA-07 · Exportación a Excel (.xlsx) con hojas Detalle y Resumen
# ----------------------------------------------------------------------
def _periodos_en_rango(desde: date, hasta: date) -> list[str]:
    codigos: list[str] = []
    cursor = date(desde.year, desde.month, 1)
    limite = date(hasta.year, hasta.month, 1)
    while cursor <= limite:
        codigos.append(codigo_periodo_de_fecha(cursor))
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)
    return codigos


def _estilizar_cabecera(hoja) -> None:
    relleno = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    fuente = Font(bold=True, color="FFFFFF")
    for celda in hoja[1]:
        celda.fill = relleno
        celda.font = fuente


def generar_excel_asistencia(
    *,
    empresa_id: int | None = None,
    periodo: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    trabajador_id: int | None = None,
) -> tuple[bytes, str]:
    """Construye el archivo `.xlsx` con las hojas `Detalle` (CA-05, CA-07) y `Resumen` (CA-06)."""
    if periodo and (desde is None and hasta is None):
        desde, hasta = rango_mes_de_periodo(periodo)
        periodos = [periodo]
        etiqueta = periodo
    elif desde is not None and hasta is not None:
        if desde > hasta:
            raise ValidationError({"desde": ["«desde» no puede ser posterior a «hasta»."]})
        periodos = [periodo] if periodo else _periodos_en_rango(desde, hasta)
        etiqueta = f"{desde:%Y%m%d}_{hasta:%Y%m%d}"
    else:
        raise ValidationError(
            {"periodo": ["Indique «periodo» (AAAAMM) o el rango «desde» y «hasta» (AAAA-MM-DD)."]}
        )

    zona = ZoneInfo(settings.TIME_ZONE)
    inicio_utc, fin_utc = rango_utc(desde, hasta)

    qs_marcaciones = Marcacion.objects.select_related("dispositivo").filter(
        fecha_hora__gte=inicio_utc,
        fecha_hora__lt=fin_utc,
    )
    if empresa_id is not None:
        qs_marcaciones = qs_marcaciones.filter(empresa_id=empresa_id)
    if trabajador_id is not None:
        qs_marcaciones = qs_marcaciones.filter(trabajador_id=trabajador_id)
    marcaciones = list(qs_marcaciones.order_by("fecha_hora", "id"))

    ids_trab = {m.trabajador_id for m in marcaciones}
    mapa_trab = (
        {
            t.pk: t
            for t in Trabajador.objects.filter(pk__in=ids_trab)
        }
        if ids_trab
        else {}
    )

    wb = Workbook()

    # Hoja 1: Detalle (CA-05 y CA-07: exportable aunque el mes no esté cerrado)
    ws_detalle = wb.active
    ws_detalle.title = "Detalle"
    ws_detalle.append(
        [
            "Trabajador",
            "Código",
            "Tipo Documento",
            "Documento",
            "Fecha",
            "Hora Lima",
            "Tipo",
            "Dispositivo",
            "Manual",
            "Observación",
            "Ubicación",
        ]
    )
    for m in marcaciones:
        trab = mapa_trab.get(m.trabajador_id)
        local_dt = m.fecha_hora.astimezone(zona)
        ubicacion = (
            f"{m.latitud}, {m.longitud}"
            if m.latitud is not None and m.longitud is not None
            else ""
        )
        ws_detalle.append(
            [
                trab.apellidos_nombres if trab else f"Trabajador {m.trabajador_id}",
                trab.codigo if trab else "",
                trab.tipo_documento if trab else "",
                trab.numero_documento if trab else "",
                local_dt.strftime("%Y-%m-%d"),
                local_dt.strftime("%H:%M:%S"),
                m.tipo_marcacion_id,
                m.dispositivo.codigo,
                m.es_manual,
                m.observacion or "",
                ubicacion,
            ]
        )
    _estilizar_cabecera(ws_detalle)

    # Hoja 2: Resumen (CA-06: datos de CA-04 y centro de costo, solo periodos cerrados)
    ws_resumen = wb.create_sheet(title="Resumen")
    ws_resumen.append(
        [
            "Periodo",
            "Trabajador",
            "Documento",
            "Centro de Costo",
            "Días Laborables",
            "Días Trabajados",
            "Faltas",
            "Faltas Justificadas",
            "Tardanzas",
            "Min. Tardanza",
            "Permisos",
            "Vacaciones",
            "Descanso Médico",
            "Min. Trabajados",
            "Horas Trabajadas",
            "Min. Extra",
            "Horas Extra",
        ]
    )
    filas_resumen = consultar_resumen_periodo(
        empresa_id=empresa_id,
        periodos=periodos,
        trabajador_id=trabajador_id,
    )
    for r in filas_resumen:
        cc_texto = (
            f"{r['centro_costo_codigo']} - {r['centro_costo_descripcion']}"
            if r.get("centro_costo_codigo")
            else (str(r["centro_costo_id"]) if r.get("centro_costo_id") else "")
        )
        ws_resumen.append(
            [
                r["periodo"],
                r.get("trabajador_nombre") or f"Trabajador {r['trabajador_id']}",
                r.get("numero_documento") or "",
                cc_texto,
                r["dias_laborables"],
                r["dias_trabajados"],
                r["dias_falta"],
                r["dias_falta_just"],
                r["num_tardanzas"],
                r["min_tardanza"],
                r["dias_permiso"],
                r["dias_vacaciones"],
                r["dias_desc_medico"],
                r["min_trabajados"],
                r["horas_trabajadas"],
                r["min_extra"],
                r["horas_extra"],
            ]
        )
    _estilizar_cabecera(ws_resumen)

    buffer = BytesIO()
    wb.save(buffer)
    nombre_archivo = f"asistencia_{etiqueta}.xlsx"
    return buffer.getvalue(), nombre_archivo
