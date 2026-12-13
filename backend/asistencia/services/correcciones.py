"""Reglas de negocio de HU-06 · Marcación manual, permisos y horas extra (capa de servicios).

- CA-01: RR.HH. registra una marcación manual (`es_manual = S`) con motivo, sin borrar ni editar la original.
- CA-02: toda corrección, aprobación, rechazo o anulación queda registrada en `BitacoraCambio` (append-only).
- CA-03: las solicitudes de permiso inician en estado pendiente (`PEN`).
- CA-04: una solicitud pendiente puede aprobarse (`APR`), rechazarse (`REC`) o anularse (`ANU`); un estado final no cambia (`400`).
- CA-05: se exige `sustento_ref` cuando `tipo_permiso.requiere_sustento = S` (`400`).
- CA-06: no se aprueban dos permisos que se crucen en fechas para el mismo trabajador (`400`).
- CA-07: solo RR.HH. o el jefe directo simulado (`trabajador.jefe_directo_id`) aprueban o rechazan (`403`).
- CA-08: horas extra de 1 a 1440 minutos; solo las aprobadas (`APR`) cuentan en `asistencia_diaria`.
- CA-09: aprobar permisos u horas extra (y registrar marcaciones manuales) actualiza `asistencia_diaria`.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from asistencia.models import (
    Dispositivo,
    Estado,
    EstadoFlujo,
    HoraExtra,
    Marcacion,
    SiNo,
    SolicitudPermiso,
    TipoDispositivo,
    TipoMarcacion,
    TipoPermiso,
)
from asistencia.services.auditoria import registrar_cambio
from asistencia.services.consolidacion import (
    asegurar_periodo_abierto,
    calcular_dia_trabajador,
    codigo_periodo_de_fecha,
)
from asistencia.services.horarios import obtener_asignacion_en_fecha
from asistencia.services.marcaciones import resolver_tipo_marcacion
from core.models import Trabajador


def _marcar_actualizado(instancia, actor: str) -> None:
    instancia.actualizado_en = timezone.now()
    instancia.actualizado_por = actor


def _resolver_trabajador_vigente_en_rango(
    trabajador_id: int,
    fecha_inicio: date,
    fecha_fin: date,
    empresa_id: int | None = None,
) -> Trabajador:
    trabajador = Trabajador.objects.filter(pk=trabajador_id).first()
    if trabajador is None:
        raise ValidationError({"trabajador": [f"El trabajador {trabajador_id} no existe."]})
    if empresa_id is not None and trabajador.empresa_id != empresa_id:
        raise ValidationError({"trabajador": ["El trabajador pertenece a otra empresa."]})
    if not trabajador.activo:
        raise ValidationError({"trabajador": [f"El trabajador {trabajador_id} está inactivo."]})
    if fecha_inicio < trabajador.fecha_ingreso:
        raise ValidationError(
            {
                "fecha_inicio": [
                    f"La fecha ({fecha_inicio:%Y-%m-%d}) es anterior al ingreso del trabajador ({trabajador.fecha_ingreso:%Y-%m-%d})."
                ]
            }
        )
    if trabajador.fecha_cese is not None and fecha_fin > trabajador.fecha_cese:
        raise ValidationError(
            {
                "fecha_fin": [
                    f"La fecha ({fecha_fin:%Y-%m-%d}) es posterior al cese del trabajador ({trabajador.fecha_cese:%Y-%m-%d})."
                ]
            }
        )
    return trabajador


def _asegurar_periodos_abiertos_en_rango(
    empresa_id: int, desde: date, hasta: date, actor: str = "sistema"
) -> None:
    cursor = date(desde.year, desde.month, 1)
    limite = date(hasta.year, hasta.month, 1)
    while cursor <= limite:
        asegurar_periodo_abierto(empresa_id, codigo_periodo_de_fecha(cursor), actor=actor)
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)


def verificar_aprobador_autorizado(perfil, trabajador_solicitante: Trabajador) -> None:
    """CA-07: solo RR.HH. (de la empresa) o el jefe directo simulado del trabajador aprueban o rechazan."""
    if perfil.es_rrhh:
        if perfil.empresa_id is not None and perfil.empresa_id != trabajador_solicitante.empresa_id:
            raise PermissionDenied("No puede resolver solicitudes de otra empresa.")
        return
    if (
        perfil.trabajador_id is not None
        and trabajador_solicitante.jefe_directo_id is not None
        and perfil.trabajador_id == trabajador_solicitante.jefe_directo_id
    ):
        return
    raise PermissionDenied(
        "Solo el personal de RR.HH. o el jefe directo del trabajador pueden aprobar o rechazar."
    )


def verificar_puede_anular(perfil, trabajador_solicitante: Trabajador) -> None:
    """El propio trabajador solicitante, su jefe directo o RR.HH. pueden anular una solicitud pendiente."""
    if perfil.trabajador_id == trabajador_solicitante.pk:
        return
    verificar_aprobador_autorizado(perfil, trabajador_solicitante)


# ----------------------------------------------------------------------
# CA-01 y CA-02 · Marcación manual por RR.HH. con motivo y bitácora
# ----------------------------------------------------------------------
def _resolver_dispositivo_manual(trabajador: Trabajador, codigo: str | None, actor: str) -> Dispositivo:
    if codigo:
        disp = (
            Dispositivo.objects.select_related("tipo_dispositivo")
            .filter(empresa_id=trabajador.empresa_id, codigo=codigo.strip())
            .first()
        )
        if disp is None:
            raise ValidationError(
                {"dispositivo": [f"No existe un dispositivo con código «{codigo}» en la empresa {trabajador.empresa_id}."]}
            )
        if not disp.activo:
            raise ValidationError(
                {"dispositivo": [f"El dispositivo «{codigo}» está inactivo."]}
            )
        if disp.tipo_dispositivo_id != TipoDispositivo.MANUAL:
            raise ValidationError(
                {
                    "dispositivo": [
                        f"La marcación manual exige un dispositivo de tipo MAN; «{disp.codigo}» es {disp.tipo_dispositivo_id}."
                    ]
                }
            )
        return disp

    existente = (
        Dispositivo.objects.select_related("tipo_dispositivo")
        .filter(
            empresa_id=trabajador.empresa_id,
            tipo_dispositivo_id=TipoDispositivo.MANUAL,
            estado=Estado.ACTIVO,
        )
        .order_by("id")
        .first()
    )
    if existente is not None:
        return existente

    tipo_man = TipoDispositivo.objects.get(pk=TipoDispositivo.MANUAL)
    sede_id = trabajador.establecimiento_id or 1
    disp, _ = Dispositivo.objects.get_or_create(
        empresa_id=trabajador.empresa_id,
        codigo="MAN-01",
        defaults={
            "establecimiento_id": sede_id,
            "tipo_dispositivo": tipo_man,
            "nombre": "Registro manual RR.HH.",
            "estado": Estado.ACTIVO,
            "creado_por": actor,
        },
    )
    if not disp.activo or disp.tipo_dispositivo_id != TipoDispositivo.MANUAL:
        raise ValidationError(
            {"dispositivo": ["El dispositivo MAN-01 no está activo como registro manual."]}
        )
    return disp


@transaction.atomic
def registrar_marcacion_manual(
    *,
    trabajador_id: int,
    tipo_codigo: str,
    fecha_hora: datetime,
    motivo: str,
    actor: str,
    codigo_dispositivo: str | None = None,
    ip_origen: str | None = None,
    empresa_sesion: int | None = None,
) -> Marcacion:
    """Inserta una nueva marcación con `es_manual = S`, sin modificar marcaciones previas,
    registra en `BitacoraCambio` (MAN) y recalcula la asistencia diaria afectada.
    """
    zona = ZoneInfo(settings.TIME_ZONE)
    if timezone.is_naive(fecha_hora):
        fecha_hora = fecha_hora.replace(tzinfo=zona)
    instante_local = fecha_hora.astimezone(zona)
    fecha_local = instante_local.date()

    trabajador = _resolver_trabajador_vigente_en_rango(
        trabajador_id, fecha_local, fecha_local, empresa_id=empresa_sesion
    )
    try:
        tipo = resolver_tipo_marcacion(tipo_codigo.strip().upper())
    except Exception as exc:
        detalle = getattr(exc, "detail", str(exc))
        raise ValidationError({"tipo_marcacion": detalle if isinstance(detalle, list) else [str(detalle)]}) from exc

    asegurar_periodo_abierto(trabajador.empresa_id, codigo_periodo_de_fecha(fecha_local), actor=actor)
    dispositivo = _resolver_dispositivo_manual(trabajador, codigo_dispositivo, actor)

    try:
        with transaction.atomic():
            marcacion = Marcacion.objects.create(
                empresa_id=trabajador.empresa_id,
                trabajador_id=trabajador.pk,
                fecha_hora=fecha_hora,
                tipo_marcacion=tipo,
                dispositivo=dispositivo,
                es_manual=SiNo.SI,
                observacion=motivo,
                ip_origen=ip_origen,
                creado_por=actor,
            )
    except IntegrityError as exc:
        raise ValidationError(
            {
                "fecha_hora": [
                    f"Ya existe una marcación {tipo.codigo} para este trabajador en ese instante exacto."
                ]
            }
        ) from exc

    registrar_cambio(
        empresa_id=trabajador.empresa_id,
        entidad="asistencia.marcacion",
        entidad_id=marcacion.pk,
        accion="MAN",
        actor=actor,
        detalle={
            "trabajador_id": trabajador.pk,
            "tipo_marcacion": tipo.codigo,
            "fecha_hora": instante_local.isoformat(),
            "dispositivo": dispositivo.codigo,
            "motivo": motivo,
        },
    )

    # CA-09: actualizar la asistencia diaria del día afectado (y día previo si es salida de turno nocturno).
    dia_previo = fecha_local - timedelta(days=1)
    asig_previa = obtener_asignacion_en_fecha(trabajador.pk, dia_previo)
    if (
        asig_previa is not None
        and asig_previa.turno.cruza_medianoche == SiNo.SI
        and dia_previo >= trabajador.fecha_ingreso
    ):
        try:
            calcular_dia_trabajador(trabajador, dia_previo, actor=actor)
        except ValidationError:
            pass
    calcular_dia_trabajador(trabajador, fecha_local, actor=actor)
    return marcacion


# ----------------------------------------------------------------------
# CA-03 a CA-07 y CA-09 · Solicitudes de permiso
# ----------------------------------------------------------------------
def resolver_tipo_permiso(codigo: str) -> TipoPermiso:
    tipo = TipoPermiso.objects.filter(pk=(codigo or "").strip().upper()).first()
    if tipo is None:
        validos = ", ".join(
            TipoPermiso.objects.filter(estado=Estado.ACTIVO).values_list("pk", flat=True)
        )
        raise ValidationError(
            {"tipo_permiso": [f"Tipo de permiso «{codigo}» no válido. Use uno de: {validos}."]}
        )
    if not tipo.activo:
        raise ValidationError(
            {"tipo_permiso": [f"El tipo de permiso «{tipo.codigo}» está inactivo."]}
        )
    return tipo


@transaction.atomic
def crear_solicitud_permiso(
    *,
    trabajador_id: int,
    tipo_codigo: str,
    fecha_inicio: date,
    fecha_fin: date,
    motivo: str,
    sustento_ref: str | None = None,
    actor: str = "sistema",
    empresa_sesion: int | None = None,
) -> SolicitudPermiso:
    if fecha_fin < fecha_inicio:
        raise ValidationError(
            {"fecha_fin": ["La fecha de fin no puede ser anterior a la fecha de inicio."]}
        )
    trabajador = _resolver_trabajador_vigente_en_rango(
        trabajador_id, fecha_inicio, fecha_fin, empresa_id=empresa_sesion
    )
    tipo = resolver_tipo_permiso(tipo_codigo)

    # CA-05: se exige sustento cuando el tipo de permiso lo requiere.
    sustento_limpio = (sustento_ref or "").strip() or None
    if tipo.requiere_sustento == SiNo.SI and not sustento_limpio:
        raise ValidationError(
            {
                "sustento_ref": [
                    f"El tipo de permiso {tipo.codigo} ({tipo.descripcion}) exige referencia de sustento."
                ]
            }
        )

    _asegurar_periodos_abiertos_en_rango(trabajador.empresa_id, fecha_inicio, fecha_fin, actor=actor)

    solicitud = SolicitudPermiso.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        tipo_permiso=tipo,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        motivo=motivo,
        sustento_ref=sustento_limpio,
        estado=EstadoFlujo.PENDIENTE,
        creado_por=actor,
    )
    registrar_cambio(
        empresa_id=solicitud.empresa_id,
        entidad="asistencia.solicitud_permiso",
        entidad_id=solicitud.pk,
        accion="INS",
        actor=actor,
        detalle={
            "trabajador_id": trabajador.pk,
            "tipo_permiso": tipo.codigo,
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
            "estado": solicitud.estado,
        },
    )
    return solicitud


def _exigir_pendiente(instancia, nombre_entidad: str) -> None:
    if instancia.estado != EstadoFlujo.PENDIENTE:
        raise ValidationError(
            {
                "estado": [
                    f"La {nombre_entidad} ya se encuentra en un estado final ({instancia.estado}) y no puede cambiar."
                ]
            }
        )


@transaction.atomic
def aprobar_solicitud_permiso(
    solicitud: SolicitudPermiso,
    *,
    perfil,
    actor: str,
    observacion: str | None = None,
) -> SolicitudPermiso:
    trabajador = Trabajador.objects.get(pk=solicitud.trabajador_id)
    verificar_aprobador_autorizado(perfil, trabajador)
    _exigir_pendiente(solicitud, "solicitud")
    _asegurar_periodos_abiertos_en_rango(
        solicitud.empresa_id, solicitud.fecha_inicio, solicitud.fecha_fin, actor=actor
    )

    # CA-06: no se aprueban dos permisos que se crucen en fechas.
    cruce = (
        SolicitudPermiso.objects.select_for_update()
        .filter(
            trabajador_id=solicitud.trabajador_id,
            estado=EstadoFlujo.APROBADA,
            fecha_inicio__lte=solicitud.fecha_fin,
            fecha_fin__gte=solicitud.fecha_inicio,
        )
        .exclude(pk=solicitud.pk)
        .first()
    )
    if cruce is not None:
        raise ValidationError(
            {
                "fecha_inicio": [
                    f"El trabajador ya tiene un permiso aprobado (#{cruce.pk}: "
                    f"{cruce.fecha_inicio:%Y-%m-%d}..{cruce.fecha_fin:%Y-%m-%d}) que se cruza en fechas."
                ]
            }
        )

    ahora = timezone.now()
    solicitud.estado = EstadoFlujo.APROBADA
    solicitud.resuelto_por = actor
    solicitud.resuelto_en = ahora
    solicitud.observacion_resolucion = (observacion or "").strip() or None
    _marcar_actualizado(solicitud, actor)
    solicitud.save()

    registrar_cambio(
        empresa_id=solicitud.empresa_id,
        entidad="asistencia.solicitud_permiso",
        entidad_id=solicitud.pk,
        accion="APR",
        actor=actor,
        detalle={
            "trabajador_id": solicitud.trabajador_id,
            "tipo_permiso": solicitud.tipo_permiso_id,
            "fecha_inicio": solicitud.fecha_inicio.isoformat(),
            "fecha_fin": solicitud.fecha_fin.isoformat(),
            "estado_anterior": EstadoFlujo.PENDIENTE,
            "estado_nuevo": EstadoFlujo.APROBADA,
        },
    )

    # CA-09: actualizar asistencia_diaria en todos los días cubiertos por el permiso aprobado.
    dia = solicitud.fecha_inicio
    while dia <= solicitud.fecha_fin:
        calcular_dia_trabajador(trabajador, dia, actor=actor)
        dia += timedelta(days=1)

    return solicitud


@transaction.atomic
def rechazar_solicitud_permiso(
    solicitud: SolicitudPermiso,
    *,
    perfil,
    actor: str,
    observacion: str | None = None,
) -> SolicitudPermiso:
    trabajador = Trabajador.objects.get(pk=solicitud.trabajador_id)
    verificar_aprobador_autorizado(perfil, trabajador)
    _exigir_pendiente(solicitud, "solicitud")
    _asegurar_periodos_abiertos_en_rango(
        solicitud.empresa_id, solicitud.fecha_inicio, solicitud.fecha_fin, actor=actor
    )

    ahora = timezone.now()
    solicitud.estado = EstadoFlujo.RECHAZADA
    solicitud.resuelto_por = actor
    solicitud.resuelto_en = ahora
    solicitud.observacion_resolucion = (observacion or "").strip() or None
    _marcar_actualizado(solicitud, actor)
    solicitud.save()

    registrar_cambio(
        empresa_id=solicitud.empresa_id,
        entidad="asistencia.solicitud_permiso",
        entidad_id=solicitud.pk,
        accion="REC",
        actor=actor,
        detalle={
            "trabajador_id": solicitud.trabajador_id,
            "estado_anterior": EstadoFlujo.PENDIENTE,
            "estado_nuevo": EstadoFlujo.RECHAZADA,
            "observacion": solicitud.observacion_resolucion,
        },
    )
    return solicitud


@transaction.atomic
def anular_solicitud_permiso(
    solicitud: SolicitudPermiso,
    *,
    perfil,
    actor: str,
    observacion: str | None = None,
) -> SolicitudPermiso:
    trabajador = Trabajador.objects.get(pk=solicitud.trabajador_id)
    verificar_puede_anular(perfil, trabajador)
    _exigir_pendiente(solicitud, "solicitud")
    _asegurar_periodos_abiertos_en_rango(
        solicitud.empresa_id, solicitud.fecha_inicio, solicitud.fecha_fin, actor=actor
    )

    solicitud.estado = EstadoFlujo.ANULADA
    solicitud.observacion_resolucion = (observacion or "").strip() or None
    _marcar_actualizado(solicitud, actor)
    solicitud.save()

    registrar_cambio(
        empresa_id=solicitud.empresa_id,
        entidad="asistencia.solicitud_permiso",
        entidad_id=solicitud.pk,
        accion="ANU",
        actor=actor,
        detalle={
            "trabajador_id": solicitud.trabajador_id,
            "estado_anterior": EstadoFlujo.PENDIENTE,
            "estado_nuevo": EstadoFlujo.ANULADA,
            "motivo": solicitud.observacion_resolucion,
        },
    )
    return solicitud


# ----------------------------------------------------------------------
# CA-08 y CA-09 · Horas extra (1 a 1440 minutos, solo APR cuentan)
# ----------------------------------------------------------------------
@transaction.atomic
def crear_hora_extra(
    *,
    trabajador_id: int,
    fecha: date,
    minutos: int,
    motivo: str,
    actor: str = "sistema",
    empresa_sesion: int | None = None,
) -> HoraExtra:
    if minutos < HoraExtra.MINUTOS_MIN or minutos > HoraExtra.MINUTOS_MAX:
        raise ValidationError(
            {"minutos": [f"Los minutos de horas extra deben estar entre {HoraExtra.MINUTOS_MIN} y {HoraExtra.MINUTOS_MAX}."]}
        )
    trabajador = _resolver_trabajador_vigente_en_rango(
        trabajador_id, fecha, fecha, empresa_id=empresa_sesion
    )
    asegurar_periodo_abierto(trabajador.empresa_id, codigo_periodo_de_fecha(fecha), actor=actor)

    registro = HoraExtra.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        fecha=fecha,
        minutos=minutos,
        motivo=motivo,
        estado=EstadoFlujo.PENDIENTE,
        creado_por=actor,
    )
    registrar_cambio(
        empresa_id=registro.empresa_id,
        entidad="asistencia.hora_extra",
        entidad_id=registro.pk,
        accion="INS",
        actor=actor,
        detalle={
            "trabajador_id": trabajador.pk,
            "fecha": fecha.isoformat(),
            "minutos": minutos,
            "estado": registro.estado,
        },
    )
    return registro


@transaction.atomic
def aprobar_hora_extra(
    registro: HoraExtra,
    *,
    perfil,
    actor: str,
) -> HoraExtra:
    trabajador = Trabajador.objects.get(pk=registro.trabajador_id)
    verificar_aprobador_autorizado(perfil, trabajador)
    _exigir_pendiente(registro, "hora extra")
    asegurar_periodo_abierto(registro.empresa_id, codigo_periodo_de_fecha(registro.fecha), actor=actor)

    ahora = timezone.now()
    registro.estado = EstadoFlujo.APROBADA
    registro.resuelto_por = actor
    registro.resuelto_en = ahora
    _marcar_actualizado(registro, actor)
    registro.save()

    registrar_cambio(
        empresa_id=registro.empresa_id,
        entidad="asistencia.hora_extra",
        entidad_id=registro.pk,
        accion="APR",
        actor=actor,
        detalle={
            "trabajador_id": registro.trabajador_id,
            "fecha": registro.fecha.isoformat(),
            "minutos": registro.minutos,
            "estado_anterior": EstadoFlujo.PENDIENTE,
            "estado_nuevo": EstadoFlujo.APROBADA,
        },
    )

    # CA-09: actualizar asistencia_diaria para reflejar los minutos extra aprobados.
    calcular_dia_trabajador(trabajador, registro.fecha, actor=actor)
    return registro


@transaction.atomic
def rechazar_hora_extra(
    registro: HoraExtra,
    *,
    perfil,
    actor: str,
) -> HoraExtra:
    trabajador = Trabajador.objects.get(pk=registro.trabajador_id)
    verificar_aprobador_autorizado(perfil, trabajador)
    _exigir_pendiente(registro, "hora extra")
    asegurar_periodo_abierto(registro.empresa_id, codigo_periodo_de_fecha(registro.fecha), actor=actor)

    ahora = timezone.now()
    registro.estado = EstadoFlujo.RECHAZADA
    registro.resuelto_por = actor
    registro.resuelto_en = ahora
    _marcar_actualizado(registro, actor)
    registro.save()

    registrar_cambio(
        empresa_id=registro.empresa_id,
        entidad="asistencia.hora_extra",
        entidad_id=registro.pk,
        accion="REC",
        actor=actor,
        detalle={
            "trabajador_id": registro.trabajador_id,
            "fecha": registro.fecha.isoformat(),
            "minutos": registro.minutos,
            "estado_anterior": EstadoFlujo.PENDIENTE,
            "estado_nuevo": EstadoFlujo.RECHAZADA,
        },
    )
    return registro


@transaction.atomic
def anular_hora_extra(
    registro: HoraExtra,
    *,
    perfil,
    actor: str,
) -> HoraExtra:
    trabajador = Trabajador.objects.get(pk=registro.trabajador_id)
    verificar_puede_anular(perfil, trabajador)
    _exigir_pendiente(registro, "hora extra")
    asegurar_periodo_abierto(registro.empresa_id, codigo_periodo_de_fecha(registro.fecha), actor=actor)

    registro.estado = EstadoFlujo.ANULADA
    _marcar_actualizado(registro, actor)
    registro.save()

    registrar_cambio(
        empresa_id=registro.empresa_id,
        entidad="asistencia.hora_extra",
        entidad_id=registro.pk,
        accion="ANU",
        actor=actor,
        detalle={
            "trabajador_id": registro.trabajador_id,
            "fecha": registro.fecha.isoformat(),
            "minutos": registro.minutos,
            "estado_anterior": EstadoFlujo.PENDIENTE,
            "estado_nuevo": EstadoFlujo.ANULADA,
        },
    )
    return registro
