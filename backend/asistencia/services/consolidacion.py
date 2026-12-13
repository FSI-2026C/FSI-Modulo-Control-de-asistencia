"""Reglas de negocio de HU-05 · Consolidación de asistencia diaria y periodos (capa de servicios).

- CA-01: primera entrada (ENT) y última salida (SAL) del día.
- CA-02: minutos trabajados = (salida - entrada) - refrigerio (marcado con IRF/FRF o, si no lo hay, el del turno).
- CA-03: hay tardanza si la primera entrada supera `hora_entrada + tolerancia_min`.
- CA-04 / RE_AsdEst: prioridad de estado: solicitud aprobada > feriado (FER) > descanso (DES) > presente/tardanza (PRE/TAR) > falta (FAL).
- CA-05: en turnos con `cruza_medianoche = S`, la jornada completa cuenta para el día de inicio.
- CA-06: sin turno asignado no se registra falta (`estado = DES` si no hay marcaciones, o `PRE` si las hay).
- CA-07: recalcular es idempotente (`update_or_create`) y nunca modifica `asistencia.marcacion`.
- CA-08: solo se calcula o recalcula cuando el periodo mensual (`AAAAMM`) está abierto (`ABI`).
"""
import calendar
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.apps import apps
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from asistencia.models import (
    AsistenciaDiaria,
    Estado,
    EstadoPeriodo,
    Marcacion,
    PeriodoAsistencia,
    SiNo,
    TipoMarcacion,
    Turno,
)
from asistencia.services.auditoria import registrar_cambio
from asistencia.services.horarios import obtener_asignacion_en_fecha, obtener_feriado_aplicable
from core.models import Trabajador

PATRON_PERIODO = re.compile(r"^\d{4}(0[1-9]|1[0-2])$")


def codigo_periodo_de_fecha(fecha: date) -> str:
    return f"{fecha.year:04d}{fecha.month:02d}"


def rango_mes_de_periodo(periodo: str) -> tuple[date, date]:
    texto = (periodo or "").strip()
    if not PATRON_PERIODO.match(texto):
        raise ValidationError(
            {"periodo": [f"Periodo inválido «{periodo}». Use el formato AAAAMM (por ejemplo, 202611)."]}
        )
    anio = int(texto[:4])
    mes = int(texto[4:6])
    ultimo = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, 1), date(anio, mes, ultimo)


@transaction.atomic
def asegurar_periodo_abierto(empresa_id: int, periodo: str, actor: str = "sistema") -> PeriodoAsistencia:
    """Obtiene el periodo `AAAAMM` de la empresa (creándolo en `ABI` si aún no existe) y exige que esté abierto (CA-08)."""
    inicio_mes, fin_mes = rango_mes_de_periodo(periodo)
    obj, _ = PeriodoAsistencia.objects.get_or_create(
        empresa_id=empresa_id,
        periodo=periodo,
        defaults={
            "fecha_inicio": inicio_mes,
            "fecha_fin": fin_mes,
            "estado": EstadoPeriodo.ABIERTO,
            "creado_por": actor,
        },
    )
    if obj.estado != EstadoPeriodo.ABIERTO:
        raise ValidationError(
            {
                "periodo": [
                    f"El periodo {periodo} está cerrado (CER) y no permite recalcular ni modificar la asistencia."
                ]
            }
        )
    return obj


def ventana_jornada_utc(fecha: date, turno: Turno | None) -> tuple[datetime, datetime]:
    """Ventana [inicio, fin) de marcaciones que pertenecen a la jornada de `fecha` (CA-01, CA-05).

    - Sin turno o con `cruza_medianoche = N`: día civil completo `[00:00, +1d 00:00)` en `America/Lima`.
    - Con `cruza_medianoche = S` (ej. 22:00 a 06:00): particiona sin huecos ni solapamientos entre el
      punto medio `(hora_salida_previa, hora_entrada)` del día `fecha` y `(hora_salida, hora_entrada_siguiente)`
      del día `fecha + 1`, de modo que toda la jornada nocturna cuenta para el día de inicio.
    """
    zona = ZoneInfo(settings.TIME_ZONE)
    if turno is None or turno.cruza_medianoche != SiNo.SI:
        inicio = datetime.combine(fecha, time.min, tzinfo=zona)
        fin = datetime.combine(fecha + timedelta(days=1), time.min, tzinfo=zona)
        return inicio, fin

    ent_hoy = datetime.combine(fecha, turno.hora_entrada, tzinfo=zona)
    sal_manana = datetime.combine(fecha + timedelta(days=1), turno.hora_salida, tzinfo=zona)
    if turno.hora_salida < turno.hora_entrada:
        sal_previa = datetime.combine(fecha, turno.hora_salida, tzinfo=zona)
        ent_siguiente = datetime.combine(fecha + timedelta(days=1), turno.hora_entrada, tzinfo=zona)
        inicio = sal_previa + (ent_hoy - sal_previa) / 2
        fin = sal_manana + (ent_siguiente - sal_manana) / 2
    else:
        inicio = ent_hoy - timedelta(hours=4)
        fin = sal_manana + timedelta(hours=4)
    return inicio, fin


def _es_dia_laborable_turno(turno: Turno, fecha: date) -> bool:
    dia_iso = fecha.isoweekday()
    fila = turno.dias.filter(dia_semana=dia_iso, estado=Estado.ACTIVO).first()
    return fila is not None and fila.laborable == SiNo.SI


def _solicitud_aprobada_en_fecha(trabajador_id: int, fecha: date):
    """Hook para HU-06 (RE_AsdEst): devuelve la solicitud APR vigente en `fecha` si el modelo existe."""
    try:
        SolicitudPermiso = apps.get_model("asistencia", "SolicitudPermiso")
    except LookupError:
        return None
    return (
        SolicitudPermiso.objects.select_related("tipo_permiso")
        .filter(
            trabajador_id=trabajador_id,
            estado="APR",
            fecha_inicio__lte=fecha,
            fecha_fin__gte=fecha,
        )
        .order_by("-id")
        .first()
    )


def _minutos_extra_aprobados(trabajador_id: int, fecha: date) -> int:
    """Hook para HU-06 (RE_HexApr): suma los minutos de horas extra en estado APR para `fecha`."""
    try:
        HoraExtra = apps.get_model("asistencia", "HoraExtra")
    except LookupError:
        return 0
    from django.db.models import Sum

    total = (
        HoraExtra.objects.filter(trabajador_id=trabajador_id, fecha=fecha, estado="APR").aggregate(
            s=Sum("minutos")
        )["s"]
        or 0
    )
    return min(1440, max(0, int(total)))


def _calcular_tiempos(
    marcaciones: list[Marcacion], turno: Turno | None
) -> tuple[datetime | None, datetime | None, int]:
    """CA-01 y CA-02: primera ENT, última SAL >= primera ENT, y minutos trabajados descontando refrigerio."""
    entradas = [m.fecha_hora for m in marcaciones if m.tipo_marcacion_id == TipoMarcacion.ENTRADA]
    salidas = [m.fecha_hora for m in marcaciones if m.tipo_marcacion_id == TipoMarcacion.SALIDA]

    primera_entrada = entradas[0] if entradas else None
    if primera_entrada is not None:
        salidas_validas = [s for s in salidas if s >= primera_entrada]
        ultima_salida = salidas_validas[-1] if salidas_validas else None
    else:
        ultima_salida = salidas[-1] if salidas else None

    if primera_entrada is None or ultima_salida is None or ultima_salida < primera_entrada:
        return primera_entrada, ultima_salida, 0

    minutos_brutos = int((ultima_salida - primera_entrada).total_seconds() // 60)

    # CA-02: refrigerio marcado (IRF..FRF dentro de la jornada) o, si no lo hay, el del turno.
    inicios_ref = [
        m.fecha_hora
        for m in marcaciones
        if m.tipo_marcacion_id == TipoMarcacion.INICIO_REFRIGERIO
        and primera_entrada <= m.fecha_hora <= ultima_salida
    ]
    refrigerio_min = None
    if inicios_ref:
        irf = inicios_ref[0]
        fines_ref = [
            m.fecha_hora
            for m in marcaciones
            if m.tipo_marcacion_id == TipoMarcacion.FIN_REFRIGERIO
            and irf <= m.fecha_hora <= ultima_salida
        ]
        if fines_ref:
            refrigerio_min = int((fines_ref[-1] - irf).total_seconds() // 60)

    if refrigerio_min is None:
        refrigerio_min = turno.refrigerio_min if turno is not None else 0

    minutos_trabajados = max(0, min(1440, minutos_brutos - refrigerio_min))
    return primera_entrada, ultima_salida, minutos_trabajados


def _calcular_tardanza(fecha: date, turno: Turno, primera_entrada: datetime) -> int:
    """CA-03: minutos posteriores a `hora_entrada + tolerancia_min` cuando se supera ese umbral."""
    zona = ZoneInfo(settings.TIME_ZONE)
    programada = datetime.combine(fecha, turno.hora_entrada, tzinfo=zona)
    limite = programada + timedelta(minutes=turno.tolerancia_min)
    if primera_entrada <= limite:
        return 0
    diferencia_seg = (primera_entrada - limite).total_seconds()
    return min(1440, max(1, int(diferencia_seg // 60)))


@transaction.atomic
def calcular_dia_trabajador(
    trabajador: Trabajador, fecha: date, actor: str = "sistema"
) -> AsistenciaDiaria:
    """Calcula o recalcula una fila de `asistencia_diaria` para `(trabajador, fecha)`."""
    periodo_cod = codigo_periodo_de_fecha(fecha)
    asegurar_periodo_abierto(trabajador.empresa_id, periodo_cod, actor=actor)

    asignacion = obtener_asignacion_en_fecha(trabajador.pk, fecha)
    turno = asignacion.turno if asignacion is not None else None

    inicio_v, fin_v = ventana_jornada_utc(fecha, turno)
    marcaciones = list(
        Marcacion.objects.filter(
            trabajador_id=trabajador.pk,
            fecha_hora__gte=inicio_v,
            fecha_hora__lt=fin_v,
        ).order_by("fecha_hora", "id")
    )

    primera_entrada, ultima_salida, minutos_trabajados = _calcular_tiempos(marcaciones, turno)
    minutos_extra = _minutos_extra_aprobados(trabajador.pk, fecha)

    # CA-04 / CA-06 / RE_AsdEst: prioridad de estados.
    solicitud = _solicitud_aprobada_en_fecha(trabajador.pk, fecha)
    feriado = obtener_feriado_aplicable(
        trabajador.empresa_id, fecha, trabajador.establecimiento_id
    )

    minutos_tardanza = 0
    solicitud_id = None

    if solicitud is not None:
        estado_codigo = solicitud.tipo_permiso.estado_resultante_id
        solicitud_id = solicitud.pk
    elif feriado is not None:
        estado_codigo = "FER"
    elif turno is None:
        # CA-06: sin turno asignado nunca se registra falta.
        estado_codigo = "PRE" if primera_entrada is not None else "DES"
    elif not _es_dia_laborable_turno(turno, fecha):
        estado_codigo = "DES"
    elif primera_entrada is None:
        estado_codigo = "FAL"
    else:
        minutos_tardanza = _calcular_tardanza(fecha, turno, primera_entrada)
        estado_codigo = "TAR" if minutos_tardanza > 0 else "PRE"

    ahora = timezone.now()
    existente = AsistenciaDiaria.objects.filter(
        trabajador_id=trabajador.pk, fecha=fecha
    ).first()

    if existente is None:
        return AsistenciaDiaria.objects.create(
            trabajador_id=trabajador.pk,
            fecha=fecha,
            empresa_id=trabajador.empresa_id,
            turno=turno,
            primera_entrada=primera_entrada,
            ultima_salida=ultima_salida,
            minutos_trabajados=minutos_trabajados,
            minutos_tardanza=minutos_tardanza,
            minutos_extra=minutos_extra,
            estado_id=estado_codigo,
            periodo=periodo_cod,
            solicitud_id=solicitud_id,
            recalculado_en=ahora,
            creado_por=actor,
        )

    existente.empresa_id = trabajador.empresa_id
    existente.turno = turno
    existente.primera_entrada = primera_entrada
    existente.ultima_salida = ultima_salida
    existente.minutos_trabajados = minutos_trabajados
    existente.minutos_tardanza = minutos_tardanza
    existente.minutos_extra = minutos_extra
    existente.estado_id = estado_codigo
    existente.periodo = periodo_cod
    existente.solicitud_id = solicitud_id
    existente.recalculado_en = ahora
    existente.actualizado_en = ahora
    existente.actualizado_por = actor
    existente.save()
    return existente


@transaction.atomic
def calcular_asistencia_rango(
    *,
    desde: date,
    hasta: date,
    empresa_id: int | None = None,
    trabajador_id: int | None = None,
    actor: str = "sistema",
) -> list[AsistenciaDiaria]:
    """Calcula la asistencia diaria para uno o todos los trabajadores vigentes de la empresa en `[desde, hasta]`."""
    if desde > hasta:
        raise ValidationError(
            {"desde": [f"«desde» ({desde:%Y-%m-%d}) no puede ser posterior a «hasta» ({hasta:%Y-%m-%d})."]}
        )
    if (hasta - desde).days > 366:
        raise ValidationError({"hasta": ["El rango de cálculo no puede superar un año (366 días)."]})

    if trabajador_id is not None:
        trab = Trabajador.objects.filter(pk=trabajador_id).first()
        if trab is None:
            raise NotFound(f"El trabajador {trabajador_id} no existe.")
        if empresa_id is not None and trab.empresa_id != empresa_id:
            raise PermissionDenied("El trabajador pertenece a otra empresa.")
        trabajadores = [trab]
        empresa_objetivo = trab.empresa_id
    else:
        if empresa_id is None:
            raise ValidationError(
                {"empresa_id": ["Indique la empresa o el trabajador a consolidar."]}
            )
        trabajadores = list(
            Trabajador.objects.filter(empresa_id=empresa_id, activo=True).order_by("id")
        )
        empresa_objetivo = empresa_id

    # CA-08: validar por adelantado todos los periodos mensuales tocados por [desde, hasta].
    cursor_mes = date(desde.year, desde.month, 1)
    limite_mes = date(hasta.year, hasta.month, 1)
    while cursor_mes <= limite_mes:
        asegurar_periodo_abierto(empresa_objetivo, codigo_periodo_de_fecha(cursor_mes), actor=actor)
        if cursor_mes.month == 12:
            cursor_mes = date(cursor_mes.year + 1, 1, 1)
        else:
            cursor_mes = date(cursor_mes.year, cursor_mes.month + 1, 1)

    resultados: list[AsistenciaDiaria] = []
    for trab in trabajadores:
        actual = desde
        while actual <= hasta:
            if actual >= trab.fecha_ingreso and (
                trab.fecha_cese is None or actual <= trab.fecha_cese
            ):
                resultados.append(calcular_dia_trabajador(trab, actual, actor=actor))
            actual += timedelta(days=1)

    return resultados
