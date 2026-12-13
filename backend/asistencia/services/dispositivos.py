"""Reglas de negocio del mantenimiento de dispositivos (puntos de marcación) · issue #65.

RR.HH. crea, edita y da de baja los puntos de marcación de su empresa. El
dispositivo no se borra (baja lógica, estado I) y sus cambios quedan en la
bitácora. El código y el tipo de un dispositivo que ya tiene marcaciones no
cambian: las marcaciones históricas dejarían de ser coherentes.
"""
from django.db import transaction
from django.db.models import Exists, OuterRef, QuerySet
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from asistencia.models import BitacoraCambio, Dispositivo, Estado, Marcacion, TipoDispositivo
from asistencia.services import bitacora

FILTRO_TODOS = "todos"
CAMPOS_BITACORA = ("codigo", "nombre", "tipo_dispositivo_id", "establecimiento_id", "estado")


def consultar(empresa_id: int, params) -> QuerySet[Dispositivo]:
    """Dispositivos de la empresa. Filtros: estado (A por defecto, I, todos), tipo_dispositivo, establecimiento_id."""
    consulta = (
        Dispositivo.objects.select_related("tipo_dispositivo")
        .filter(empresa_id=empresa_id)
        .annotate(tiene_marcaciones=Exists(Marcacion.objects.filter(dispositivo=OuterRef("pk"))))
    )

    estado = (params.get("estado") or Estado.ACTIVO.value).strip()
    estado = FILTRO_TODOS if estado.lower() == FILTRO_TODOS else estado.upper()
    if estado not in (Estado.ACTIVO.value, Estado.INACTIVO.value, FILTRO_TODOS):
        raise ValidationError({"estado": ["Valor inválido. Use A (activos), I (inactivos) o todos."]})
    if estado != FILTRO_TODOS:
        consulta = consulta.filter(estado=estado)

    tipo = (params.get("tipo_dispositivo") or "").strip().upper()
    if tipo:
        consulta = consulta.filter(tipo_dispositivo_id=tipo)

    sede = (params.get("establecimiento_id") or "").strip()
    if sede:
        if not sede.isdigit():
            raise ValidationError({"establecimiento_id": ["Debe ser un número entero positivo."]})
        consulta = consulta.filter(establecimiento_id=int(sede))

    return consulta.order_by("codigo")


def resolver_tipo(codigo: str) -> TipoDispositivo:
    """El tipo debe existir y estar activo (BIO está inactivo en la v1)."""
    tipo = TipoDispositivo.objects.filter(pk=codigo).first()
    if tipo is None:
        validos = ", ".join(TipoDispositivo.objects.filter(estado=Estado.ACTIVO).values_list("pk", flat=True))
        raise ValidationError(f"Tipo de dispositivo «{codigo}» no válido. Use uno de: {validos}.")
    if not tipo.activo:
        raise ValidationError(f"El tipo de dispositivo «{codigo}» no está habilitado en esta versión.")
    return tipo


def verificar_codigo_unico(empresa_id: int, codigo: str, excluir_id: int | None = None) -> None:
    repetido = Dispositivo.objects.filter(empresa_id=empresa_id, codigo__iexact=codigo)
    if excluir_id is not None:
        repetido = repetido.exclude(pk=excluir_id)
    existente = repetido.first()
    if existente is not None:
        sufijo = " (está dado de baja)" if existente.estado == Estado.INACTIVO else ""
        raise ValidationError(
            f"Ya existe un dispositivo con el código «{existente.codigo}» en la empresa {empresa_id}{sufijo}."
        )


def _instantanea(dispositivo: Dispositivo) -> dict:
    return {campo: getattr(dispositivo, campo) for campo in CAMPOS_BITACORA}


def _marcar_actualizado(dispositivo: Dispositivo, actor: str) -> None:
    dispositivo.actualizado_en = timezone.now()
    dispositivo.actualizado_por = actor


@transaction.atomic
def crear(datos: dict, empresa_id: int, actor: str) -> Dispositivo:
    dispositivo = Dispositivo.objects.create(
        empresa_id=empresa_id,
        estado=datos.get("estado", Estado.ACTIVO),
        creado_por=actor,
        **{k: v for k, v in datos.items() if k != "estado"},
    )
    bitacora.registrar_creacion(
        empresa_id, BitacoraCambio.ENTIDAD_DISPOSITIVO, dispositivo.pk, _instantanea(dispositivo), actor
    )
    return dispositivo


def tiene_marcaciones(dispositivo: Dispositivo) -> bool:
    return Marcacion.objects.filter(dispositivo=dispositivo).exists()


@transaction.atomic
def actualizar(dispositivo: Dispositivo, datos: dict, actor: str) -> Dispositivo:
    antes = _instantanea(dispositivo)
    for campo, valor in datos.items():
        setattr(dispositivo, campo, valor)
    _marcar_actualizado(dispositivo, actor)
    dispositivo.save()
    bitacora.registrar_modificacion(
        dispositivo.empresa_id, BitacoraCambio.ENTIDAD_DISPOSITIVO, dispositivo.pk,
        antes, _instantanea(dispositivo), actor,
    )
    return dispositivo


@transaction.atomic
def dar_de_baja(dispositivo: Dispositivo, actor: str) -> Dispositivo:
    """Baja lógica: el dispositivo ya no acepta marcaciones, pero se conserva su historia."""
    if dispositivo.estado == Estado.INACTIVO:
        return dispositivo
    dispositivo.estado = Estado.INACTIVO
    _marcar_actualizado(dispositivo, actor)
    dispositivo.save(update_fields=["estado", "actualizado_en", "actualizado_por"])
    bitacora.registrar_baja(
        dispositivo.empresa_id, BitacoraCambio.ENTIDAD_DISPOSITIVO, dispositivo.pk, actor
    )
    return dispositivo
