"""Reglas de negocio de HU-04 · Asignación de turnos y feriados (capa de servicios).

- CA-01: asignar un turno activo con fecha de inicio responde 201.
- CA-02: un turno inactivo no se puede asignar (400).
- CA-03: un trabajador no puede tener dos turnos en la misma fecha (400).
- CA-04: la fecha fin no puede ser anterior a la de inicio (400).
- CA-05: cambiar de turno cierra la asignación anterior y conserva el historial.
- CA-06: no se asigna un turno fuera del periodo laboral del trabajador (400).
- CA-07: crear, editar y eliminar (baja lógica) feriados generales o por sede.
- CA-08: no puede haber dos feriados activos en la misma fecha y sede (400).
"""
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from asistencia.models import AsignacionTurno, Estado, Feriado, Turno
from asistencia.services.auditoria import registrar_cambio
from core.models import Establecimiento, Trabajador


def _marcar_actualizado(instancia, actor: str) -> None:
    instancia.actualizado_en = timezone.now()
    instancia.actualizado_por = actor


# ----------------------------------------------------------------------
# Resolución y validación de referencias
# ----------------------------------------------------------------------
def resolver_trabajador_asignacion(trabajador_id: int, empresa_id: int | None = None) -> Trabajador:
    trabajador = Trabajador.objects.filter(pk=trabajador_id).first()
    if trabajador is None:
        raise ValidationError({"trabajador": [f"El trabajador {trabajador_id} no existe."]})
    if empresa_id is not None and trabajador.empresa_id != empresa_id:
        raise ValidationError({"trabajador": ["El trabajador pertenece a otra empresa."]})
    if not trabajador.activo:
        raise ValidationError(
            {"trabajador": [f"El trabajador {trabajador_id} está inactivo y no admite asignaciones."]}
        )
    return trabajador


def resolver_turno_activo(turno_id: int, empresa_id: int) -> Turno:
    turno = Turno.objects.filter(pk=turno_id).first()
    if turno is None:
        raise ValidationError({"turno": [f"El turno {turno_id} no existe."]})
    if turno.empresa_id != empresa_id:
        raise ValidationError({"turno": ["El turno pertenece a otra empresa."]})
    if not turno.activo:
        raise ValidationError(
            {"turno": [f"El turno «{turno.nombre}» está inactivo y no se puede asignar."]}
        )
    return turno


def validar_rango_en_vinculo_laboral(
    trabajador: Trabajador, fecha_inicio: date, fecha_fin: date | None
) -> None:
    """CA-04 y CA-06: rango válido y dentro de [fecha_ingreso, fecha_cese] del trabajador."""
    errores: dict[str, list[str]] = {}
    if fecha_fin is not None and fecha_fin < fecha_inicio:
        errores["fecha_fin"] = [
            f"La fecha de fin ({fecha_fin:%Y-%m-%d}) no puede ser anterior a la fecha de inicio ({fecha_inicio:%Y-%m-%d})."
        ]
    if fecha_inicio < trabajador.fecha_ingreso:
        errores["fecha_inicio"] = [
            f"No se puede asignar un turno antes de la fecha de ingreso del trabajador ({trabajador.fecha_ingreso:%Y-%m-%d})."
        ]
    elif trabajador.fecha_cese is not None and fecha_inicio > trabajador.fecha_cese:
        errores["fecha_inicio"] = [
            f"No se puede asignar un turno después de la fecha de cese del trabajador ({trabajador.fecha_cese:%Y-%m-%d})."
        ]
    if (
        fecha_fin is not None
        and trabajador.fecha_cese is not None
        and fecha_fin > trabajador.fecha_cese
    ):
        errores.setdefault("fecha_fin", []).append(
            f"La fecha de fin ({fecha_fin:%Y-%m-%d}) supera la fecha de cese del trabajador ({trabajador.fecha_cese:%Y-%m-%d})."
        )
    if errores:
        raise ValidationError(errores)


# ----------------------------------------------------------------------
# Asignación de turnos (CA-01 a CA-06)
# ----------------------------------------------------------------------
@transaction.atomic
def asignar_turno(
    *,
    trabajador: Trabajador,
    turno: Turno,
    fecha_inicio: date,
    fecha_fin: date | None = None,
    actor: str = "sistema",
) -> AsignacionTurno:
    """Crea una asignación de turno cerrando automáticamente la vigencia abierta previa (CA-05)
    y rechazando cualquier solapamiento de fechas (CA-03).
    """
    if not turno.activo:
        raise ValidationError(
            {"turno": [f"El turno «{turno.nombre}» está inactivo y no se puede asignar."]}
        )
    if turno.empresa_id != trabajador.empresa_id:
        raise ValidationError({"turno": ["El turno pertenece a otra empresa."]})
    if not trabajador.activo:
        raise ValidationError(
            {"trabajador": [f"El trabajador {trabajador.pk} está inactivo y no admite asignaciones."]}
        )

    validar_rango_en_vinculo_laboral(trabajador, fecha_inicio, fecha_fin)

    fin_efectivo = fecha_fin or date.max
    existentes = list(
        AsignacionTurno.objects.select_for_update()
        .filter(trabajador_id=trabajador.pk)
        .filter(fecha_inicio__lte=fin_efectivo)
        .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=fecha_inicio))
        .order_by("fecha_inicio", "id")
    )

    cerrables: list[AsignacionTurno] = []
    conflictos: list[AsignacionTurno] = []
    for actual in existentes:
        if (
            actual.estado == Estado.ACTIVO
            and actual.fecha_fin is None
            and actual.fecha_inicio < fecha_inicio
        ):
            cerrables.append(actual)
        else:
            conflictos.append(actual)

    if conflictos:
        primero = conflictos[0]
        rango = (
            f"{primero.fecha_inicio:%Y-%m-%d}..{primero.fecha_fin:%Y-%m-%d}"
            if primero.fecha_fin
            else f"desde {primero.fecha_inicio:%Y-%m-%d}"
        )
        raise ValidationError(
            {
                "fecha_inicio": [
                    f"El trabajador ya tiene un turno asignado que se cruza en fechas ({rango})."
                ]
            }
        )

    cierre_previo = fecha_inicio - timedelta(days=1)
    for previa in cerrables:
        previa.fecha_fin = cierre_previo
        previa.estado = Estado.INACTIVO
        _marcar_actualizado(previa, actor)
        previa.save(update_fields=["fecha_fin", "estado", "actualizado_en", "actualizado_por"])

    nueva = AsignacionTurno.objects.create(
        empresa_id=trabajador.empresa_id,
        trabajador_id=trabajador.pk,
        turno=turno,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        estado=Estado.ACTIVO,
        creado_por=actor,
    )
    registrar_cambio(
        empresa_id=nueva.empresa_id,
        entidad="asistencia.asignacion_turno",
        entidad_id=nueva.pk,
        accion="INS",
        actor=actor,
        detalle={
            "trabajador_id": trabajador.pk,
            "turno_id": turno.pk,
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat() if fecha_fin else None,
            "asignaciones_cerradas": [p.pk for p in cerrables],
        },
    )
    return nueva


@transaction.atomic
def cerrar_vigencia_asignacion(
    asignacion: AsignacionTurno, fecha_fin: date, actor: str = "sistema"
) -> AsignacionTurno:
    """Cierra la vigencia (`fecha_fin`) de una asignación activa sin borrar su historial."""
    if fecha_fin < asignacion.fecha_inicio:
        raise ValidationError(
            {
                "fecha_fin": [
                    f"La fecha de fin ({fecha_fin:%Y-%m-%d}) no puede ser anterior a la fecha de inicio ({asignacion.fecha_inicio:%Y-%m-%d})."
                ]
            }
        )
    trabajador = Trabajador.objects.filter(pk=asignacion.trabajador_id).first()
    if trabajador is not None:
        validar_rango_en_vinculo_laboral(trabajador, asignacion.fecha_inicio, fecha_fin)

    solapa = (
        AsignacionTurno.objects.filter(trabajador_id=asignacion.trabajador_id)
        .exclude(pk=asignacion.pk)
        .filter(fecha_inicio__lte=fecha_fin)
        .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=asignacion.fecha_inicio))
        .exists()
    )
    if solapa:
        raise ValidationError(
            {"fecha_fin": ["La fecha de fin se cruza con otra asignación del trabajador."]}
        )

    asignacion.fecha_fin = fecha_fin
    asignacion.estado = Estado.INACTIVO
    _marcar_actualizado(asignacion, actor)
    asignacion.save(update_fields=["fecha_fin", "estado", "actualizado_en", "actualizado_por"])
    registrar_cambio(
        empresa_id=asignacion.empresa_id,
        entidad="asistencia.asignacion_turno",
        entidad_id=asignacion.pk,
        accion="UPD",
        actor=actor,
        detalle={"fecha_fin": fecha_fin.isoformat(), "estado": asignacion.estado},
    )
    return asignacion


def obtener_asignacion_en_fecha(trabajador_id: int, fecha: date) -> AsignacionTurno | None:
    """Devuelve la asignación (activa o histórica cerrada) que rige para el trabajador en `fecha`."""
    return (
        AsignacionTurno.objects.select_related("turno")
        .filter(trabajador_id=trabajador_id, fecha_inicio__lte=fecha)
        .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=fecha))
        .order_by("-fecha_inicio", "-id")
        .first()
    )


# ----------------------------------------------------------------------
# Feriados (CA-07 y CA-08)
# ----------------------------------------------------------------------
def _validar_establecimiento(establecimiento_id: int | None) -> None:
    if establecimiento_id is None:
        return
    sede = Establecimiento.objects.filter(pk=establecimiento_id).first()
    if sede is None:
        raise ValidationError(
            {"establecimiento_id": [f"El establecimiento {establecimiento_id} no existe."]}
        )
    if not sede.activo:
        raise ValidationError(
            {"establecimiento_id": [f"El establecimiento {establecimiento_id} está inactivo."]}
        )


def _verificar_periodo_abierto_para_fecha(empresa_id: int, fecha: date) -> None:
    """RE_FerUni / HU-07 CA-02: si existe un periodo mensual CERRADO para la fecha, bloquea cambios."""
    from django.apps import apps

    if not apps.is_installed("asistencia"):
        return
    try:
        PeriodoAsistencia = apps.get_model("asistencia", "PeriodoAsistencia")
    except LookupError:
        return
    codigo_periodo = f"{fecha.year:04d}{fecha.month:02d}"
    cerrado = PeriodoAsistencia.objects.filter(
        empresa_id=empresa_id, periodo=codigo_periodo, estado="CER"
    ).exists()
    if cerrado:
        raise ValidationError(
            {
                "fecha": [
                    f"El periodo {codigo_periodo} está cerrado y no admite cambios en feriados."
                ]
            }
        )


def _validar_unicidad_feriado(
    empresa_id: int,
    establecimiento_id: int | None,
    fecha: date,
    excluir_id: int | None = None,
) -> None:
    """CA-08: no puede haber dos feriados activos en la misma fecha y sede (o ambos generales)."""
    consulta = Feriado.objects.filter(
        empresa_id=empresa_id,
        fecha=fecha,
        estado=Estado.ACTIVO,
    )
    if establecimiento_id is None:
        consulta = consulta.filter(establecimiento_id__isnull=True)
    else:
        consulta = consulta.filter(establecimiento_id=establecimiento_id)
    if excluir_id is not None:
        consulta = consulta.exclude(pk=excluir_id)
    if consulta.exists():
        alcance = (
            f"la sede {establecimiento_id}"
            if establecimiento_id is not None
            else "toda la empresa"
        )
        raise ValidationError(
            {"fecha": [f"Ya existe un feriado registrado el {fecha:%Y-%m-%d} para {alcance}."]}
        )


@transaction.atomic
def crear_feriado(
    *,
    empresa_id: int,
    fecha: date,
    descripcion: str,
    establecimiento_id: int | None = None,
    actor: str = "sistema",
) -> Feriado:
    _validar_establecimiento(establecimiento_id)
    _verificar_periodo_abierto_para_fecha(empresa_id, fecha)
    _validar_unicidad_feriado(empresa_id, establecimiento_id, fecha)
    try:
        with transaction.atomic():
            feriado = Feriado.objects.create(
                empresa_id=empresa_id,
                establecimiento_id=establecimiento_id,
                fecha=fecha,
                descripcion=descripcion,
                estado=Estado.ACTIVO,
                creado_por=actor,
            )
    except IntegrityError as exc:
        raise ValidationError(
            {"fecha": [f"Ya existe un feriado registrado el {fecha:%Y-%m-%d} para ese alcance."]}
        ) from exc

    registrar_cambio(
        empresa_id=feriado.empresa_id,
        entidad="asistencia.feriado",
        entidad_id=feriado.pk,
        accion="INS",
        actor=actor,
        detalle={
            "fecha": feriado.fecha.isoformat(),
            "establecimiento_id": feriado.establecimiento_id,
            "descripcion": feriado.descripcion,
        },
    )
    return feriado


@transaction.atomic
def actualizar_feriado(
    feriado: Feriado, datos: dict, actor: str = "sistema"
) -> Feriado:
    if not feriado.activo:
        raise ValidationError(
            {"estado": ["El feriado está eliminado (inactivo) y no puede editarse."]}
        )
    _verificar_periodo_abierto_para_fecha(feriado.empresa_id, feriado.fecha)

    nueva_fecha = datos.get("fecha", feriado.fecha)
    nueva_sede = (
        datos["establecimiento_id"]
        if "establecimiento_id" in datos
        else feriado.establecimiento_id
    )
    _validar_establecimiento(nueva_sede)
    _verificar_periodo_abierto_para_fecha(feriado.empresa_id, nueva_fecha)
    _validar_unicidad_feriado(
        feriado.empresa_id, nueva_sede, nueva_fecha, excluir_id=feriado.pk
    )

    for campo, valor in datos.items():
        if campo != "empresa_id":
            setattr(feriado, campo, valor)
    _marcar_actualizado(feriado, actor)
    try:
        with transaction.atomic():
            feriado.save()
    except IntegrityError as exc:
        raise ValidationError(
            {"fecha": [f"Ya existe un feriado registrado el {nueva_fecha:%Y-%m-%d} para ese alcance."]}
        ) from exc

    registrar_cambio(
        empresa_id=feriado.empresa_id,
        entidad="asistencia.feriado",
        entidad_id=feriado.pk,
        accion="UPD",
        actor=actor,
        detalle={
            "fecha": feriado.fecha.isoformat(),
            "establecimiento_id": feriado.establecimiento_id,
            "descripcion": feriado.descripcion,
        },
    )
    return feriado


@transaction.atomic
def eliminar_feriado(feriado: Feriado, actor: str = "sistema") -> Feriado:
    """CA-07 / RE_NoDel: baja lógica del feriado (estado = I), bloqueada si el periodo está cerrado."""
    _verificar_periodo_abierto_para_fecha(feriado.empresa_id, feriado.fecha)
    if not feriado.activo:
        return feriado
    feriado.estado = Estado.INACTIVO
    _marcar_actualizado(feriado, actor)
    feriado.save(update_fields=["estado", "actualizado_en", "actualizado_por"])
    registrar_cambio(
        empresa_id=feriado.empresa_id,
        entidad="asistencia.feriado",
        entidad_id=feriado.pk,
        accion="ANU",
        actor=actor,
        detalle={"fecha": feriado.fecha.isoformat(), "descripcion": feriado.descripcion},
    )
    return feriado


def obtener_feriado_aplicable(
    empresa_id: int, fecha: date, establecimiento_id: int | None = None
) -> Feriado | None:
    """Devuelve el feriado activo que aplica en `fecha` para la empresa (general o de la sede)."""
    condicion_sede = Q(establecimiento_id__isnull=True)
    if establecimiento_id is not None:
        condicion_sede |= Q(establecimiento_id=establecimiento_id)
    return (
        Feriado.objects.filter(empresa_id=empresa_id, fecha=fecha, estado=Estado.ACTIVO)
        .filter(condicion_sede)
        .order_by("establecimiento_id", "id")
        .first()
    )
