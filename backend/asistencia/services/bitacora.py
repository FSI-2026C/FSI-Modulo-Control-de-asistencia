"""Bitácora de cambios (HU-06, issue #53): registra quién cambió qué en turnos y dispositivos.

Solo inserta y lee; la tabla rechaza UPDATE, DELETE y TRUNCATE (ver modelo y migración 0005).
"""
from rest_framework.exceptions import ValidationError

from asistencia.models import AccionCambio, BitacoraCambio

ENTIDADES = (BitacoraCambio.ENTIDAD_TURNO, BitacoraCambio.ENTIDAD_DISPOSITIVO)


def _serializable(valor):
    if hasattr(valor, "strftime") and hasattr(valor, "hour"):
        return valor.strftime("%H:%M")
    if isinstance(valor, (list, tuple)):
        return [_serializable(v) for v in valor]
    return valor


def diferencias(antes: dict, despues: dict) -> dict:
    """Solo los campos que cambiaron: {campo: {"antes": x, "despues": y}}."""
    cambios = {}
    for campo, nuevo in despues.items():
        previo = antes.get(campo)
        if _serializable(previo) != _serializable(nuevo):
            cambios[campo] = {"antes": _serializable(previo), "despues": _serializable(nuevo)}
    return cambios


def registrar_cambio(
    *, empresa_id: int, entidad: str, entidad_id: int, accion: str, detalle: dict, actor: str
) -> BitacoraCambio:
    """Inserta una fila en la bitácora (única operación de escritura permitida)."""
    return BitacoraCambio.objects.create(
        empresa_id=empresa_id,
        entidad=entidad,
        entidad_id=entidad_id,
        accion=accion,
        detalle=detalle,
        creado_por=actor,
    )


def registrar_creacion(empresa_id: int, entidad: str, entidad_id: int, valores: dict, actor: str):
    detalle = {campo: {"antes": None, "despues": _serializable(v)} for campo, v in valores.items()}
    return registrar_cambio(
        empresa_id=empresa_id, entidad=entidad, entidad_id=entidad_id,
        accion=AccionCambio.CREACION, detalle=detalle, actor=actor,
    )


def registrar_modificacion(empresa_id: int, entidad: str, entidad_id: int, antes: dict, despues: dict, actor: str):
    """Registra la modificación; si nada cambió no escribe nada y devuelve None."""
    cambios = diferencias(antes, despues)
    if not cambios:
        return None
    return registrar_cambio(
        empresa_id=empresa_id, entidad=entidad, entidad_id=entidad_id,
        accion=AccionCambio.MODIFICACION, detalle=cambios, actor=actor,
    )


def registrar_baja(empresa_id: int, entidad: str, entidad_id: int, actor: str):
    return registrar_cambio(
        empresa_id=empresa_id, entidad=entidad, entidad_id=entidad_id,
        accion=AccionCambio.BAJA, detalle={"estado": {"antes": "A", "despues": "I"}}, actor=actor,
    )


def listar_cambios(empresa_id: int, params):
    """Bitácora de la empresa, más reciente primero. Filtros: entidad, entidad_id, accion."""
    consulta = BitacoraCambio.objects.filter(empresa_id=empresa_id)

    entidad = (params.get("entidad") or "").strip().lower()
    if entidad:
        if entidad not in ENTIDADES:
            raise ValidationError({"entidad": [f"Valor inválido. Use uno de: {', '.join(ENTIDADES)}."]})
        consulta = consulta.filter(entidad=entidad)

    entidad_id = (params.get("entidad_id") or "").strip()
    if entidad_id:
        if not entidad_id.isdigit():
            raise ValidationError({"entidad_id": ["Debe ser un número entero positivo."]})
        consulta = consulta.filter(entidad_id=int(entidad_id))

    accion = (params.get("accion") or "").strip().upper()
    if accion:
        if accion not in {a.value for a in AccionCambio}:
            raise ValidationError({"accion": ["Valor inválido. Use C, M o B."]})
        consulta = consulta.filter(accion=accion)

    return consulta.order_by("-creado_en", "-id")
