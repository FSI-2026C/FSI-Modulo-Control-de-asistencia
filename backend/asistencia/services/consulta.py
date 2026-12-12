"""Reglas de HU-03 · Consulta de marcaciones por rango de fechas (solo lectura).

- CA-02: el rango `desde`..`hasta` es inclusivo y se interpreta en hora de Lima
  (settings.TIME_ZONE); se traduce a instantes UTC para filtrar `fecha_hora`.
- CA-03: parámetros faltantes, con formato inválido o invertidos → 400 con el campo.
- CA-05: trabajador inexistente → 404.
- CA-07: el perfil (ver `services.perfil`) decide a quién se puede consultar.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import QuerySet
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from asistencia.models import Marcacion
from core.models import Trabajador

FORMATO_FECHA = "AAAA-MM-DD"
FECHA_MAXIMA = date.max - timedelta(days=1)


@dataclass(frozen=True)
class FiltrosConsulta:
    trabajador_id: int | None
    empresa_id: int | None
    desde: date
    hasta: date


def _entero_positivo(valor: str | None, campo: str) -> int | None:
    if valor in (None, ""):
        return None
    valor = valor.strip()
    if not valor.isdigit() or int(valor) < 1:
        raise ValidationError({campo: ["Debe ser un número entero positivo."]})
    return int(valor)


def _fecha(valor: str | None, campo: str, errores: dict) -> date | None:
    if valor in (None, ""):
        errores[campo] = [f"Este parámetro es obligatorio (formato {FORMATO_FECHA})."]
        return None
    texto = valor.strip()
    try:
        fecha = date.fromisoformat(texto)
    except ValueError:
        errores[campo] = [f"Fecha inválida «{valor}». Use el formato {FORMATO_FECHA}."]
        return None
    if fecha > FECHA_MAXIMA:
        errores[campo] = [
            f"Fecha inválida «{texto}»: la fecha máxima permitida es {FECHA_MAXIMA:%Y-%m-%d}."
        ]
        return None
    return fecha


def interpretar_filtros(params) -> FiltrosConsulta:
    """Valida los parámetros de consulta (CA-03) y devuelve los filtros tipados."""
    errores: dict[str, list[str]] = {}
    desde = _fecha(params.get("desde"), "desde", errores)
    hasta = _fecha(params.get("hasta"), "hasta", errores)
    if desde and hasta and desde > hasta:
        errores["desde"] = [
            f"«desde» ({desde:%Y-%m-%d}) no puede ser posterior a «hasta» ({hasta:%Y-%m-%d})."
        ]
    if errores:
        raise ValidationError(errores)

    trabajador_id = _entero_positivo(params.get("trabajador_id"), "trabajador_id")
    empresa_id = _entero_positivo(params.get("empresa_id"), "empresa_id")
    return FiltrosConsulta(trabajador_id, empresa_id, desde, hasta)


def rango_utc(desde: date, hasta: date) -> tuple[datetime, datetime]:
    """Instantes [inicio, fin) que cubren los días civiles en hora de Lima (CA-02)."""
    zona = ZoneInfo(settings.TIME_ZONE)
    try:
        inicio = datetime.combine(desde, time.min, tzinfo=zona)
        inicio.astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValidationError(
            {"desde": [f"Fecha inválida «{desde:%Y-%m-%d}»: fuera del rango representable."]}
        ) from exc
    try:
        fin_exclusivo = datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=zona)
        fin_exclusivo.astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValidationError(
            {
                "hasta": [
                    f"Fecha inválida «{hasta:%Y-%m-%d}»: la fecha máxima permitida es {FECHA_MAXIMA:%Y-%m-%d}."
                ]
            }
        ) from exc
    return inicio, fin_exclusivo


def verificar_trabajador(trabajador_id: int) -> Trabajador:
    """CA-05: un trabajador_id que no existe responde 404."""
    trabajador = Trabajador.objects.filter(pk=trabajador_id).first()
    if trabajador is None:
        raise NotFound(f"El trabajador {trabajador_id} no existe.")
    return trabajador


def consultar_marcaciones(params, perfil=None) -> QuerySet[Marcacion]:
    """Marcaciones del rango, ordenadas por fecha_hora ascendente (CA-01).

    Con `perfil` (HU-03 CA-07): quien no es RR.HH. solo puede consultar las
    suyas; RR.HH. puede consultar a cualquier trabajador de su empresa o, sin
    `trabajador_id`, a toda la empresa.
    """
    filtros = interpretar_filtros(params)
    trabajador_id = filtros.trabajador_id
    empresa_id = filtros.empresa_id

    if perfil is not None:
        if not perfil.es_rrhh:
            if perfil.trabajador_id is None:
                raise PermissionDenied(
                    "No se pudo identificar al trabajador de la sesión; solo RR.HH. puede consultar a otros."
                )
            if trabajador_id is None:
                trabajador_id = perfil.trabajador_id
            elif trabajador_id != perfil.trabajador_id:
                raise PermissionDenied(
                    "Solo el personal de RR.HH. puede consultar las marcaciones de otro trabajador."
                )
        elif empresa_id is None:
            empresa_id = perfil.empresa_id

    if trabajador_id is None and empresa_id is None:
        raise ValidationError(
            {"trabajador_id": ["Indique el trabajador a consultar (o empresa_id si es RR.HH.)."]}
        )

    inicio, fin = rango_utc(filtros.desde, filtros.hasta)
    consulta = Marcacion.objects.select_related(
        "dispositivo", "dispositivo__tipo_dispositivo"
    ).filter(fecha_hora__gte=inicio, fecha_hora__lt=fin)

    if trabajador_id is not None:
        trabajador = verificar_trabajador(trabajador_id)
        if perfil is not None and perfil.es_rrhh and perfil.empresa_id is not None:
            if trabajador.empresa_id != perfil.empresa_id:
                raise PermissionDenied("El trabajador pertenece a otra empresa.")
        consulta = consulta.filter(trabajador_id=trabajador_id)
    if empresa_id is not None:
        consulta = consulta.filter(empresa_id=empresa_id)

    return consulta.order_by("fecha_hora", "id")


def nombres_trabajadores(marcaciones) -> dict[int, str]:
    """Nombres para la respuesta sin una consulta por fila."""
    ids = {m.trabajador_id for m in marcaciones}
    if not ids:
        return {}
    return dict(Trabajador.objects.filter(pk__in=ids).values_list("pk", "apellidos_nombres"))


def verificar_acceso(marcacion: Marcacion, perfil) -> None:
    """CA-07 aplicado al detalle: solo RR.HH. (de la empresa) o el propio trabajador."""
    if perfil.es_rrhh:
        if perfil.empresa_id is not None and marcacion.empresa_id != perfil.empresa_id:
            raise PermissionDenied("La marcación pertenece a otra empresa.")
        return
    if perfil.trabajador_id != marcacion.trabajador_id:
        raise PermissionDenied(
            "Solo el personal de RR.HH. puede ver las marcaciones de otro trabajador."
        )
