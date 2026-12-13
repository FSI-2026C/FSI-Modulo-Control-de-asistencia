"""Punto ÚNICO por el que el módulo lee los datos de Personal, Chapter Back y el calendario.

Hoy lee las tablas provisionales de `core`, cargadas con datos SIMULADOS
(`core/simulados`). Cuando los otros módulos publiquen su API o sus tablas
reales, solo cambian las funciones de este archivo.
"""
from datetime import date

from django.db.models import Q, QuerySet
from rest_framework.exceptions import ValidationError

from asistencia.services.perfil import Perfil
from core.models import Establecimiento, Rol, Trabajador
from core.simulados.calendario import feriados_entre


def feriados(desde: date, hasta: date) -> dict[date, str]:
    """Feriados entre dos fechas (SIMULADO: `core/simulados/calendario.py`)."""
    return feriados_entre(desde, hasta)


def resolver_establecimiento(establecimiento_id: int) -> Establecimiento:
    """Sede activa existente; si no, ValidationError con mensaje legible."""
    sede = Establecimiento.objects.filter(pk=establecimiento_id).first()
    if sede is None:
        raise ValidationError(f"La sede {establecimiento_id} no existe.")
    if not sede.activo:
        raise ValidationError(f"La sede {establecimiento_id} está inactiva.")
    return sede


def listar_sedes() -> QuerySet[Establecimiento]:
    """Sedes activas (SIMULADAS hasta que Chapter Back publique las reales)."""
    return Establecimiento.objects.filter(activo=True).order_by("codigo_anexo")


def nombres_sedes(ids) -> dict[int, str]:
    return dict(Establecimiento.objects.filter(pk__in=set(ids)).values_list("pk", "nombre"))


def es_jefe_directo(trabajador_id: int | None) -> bool:
    if trabajador_id is None:
        return False
    return Trabajador.objects.filter(pk=trabajador_id, rol__codigo=Rol.JEFE_DIRECTO).exists()


def listar_trabajadores(perfil: Perfil, empresa_id: int, params) -> QuerySet[Trabajador]:
    """Trabajadores visibles para el perfil, siempre de su empresa.

    - RR.HH.: todos los de la empresa.
    - Jefe directo: él mismo y quienes lo tienen como jefe directo.
    - Cualquier otro: 403 (lo decide la vista con `puede_listar_trabajadores`).
    """
    consulta = Trabajador.objects.select_related(
        "establecimiento", "centro_costo", "rol", "jefe_directo"
    ).filter(empresa_id=empresa_id)

    if not perfil.es_rrhh:
        consulta = consulta.filter(Q(pk=perfil.trabajador_id) | Q(jefe_directo_id=perfil.trabajador_id))

    activo = (params.get("activo") or "").strip().lower()
    if activo in ("true", "1", "si", "sí"):
        consulta = consulta.filter(activo=True)
    elif activo in ("false", "0", "no"):
        consulta = consulta.filter(activo=False)
    elif activo:
        raise ValidationError({"activo": ["Valor inválido. Use true o false."]})

    buscar = (params.get("buscar") or "").strip()
    if buscar:
        consulta = consulta.filter(
            Q(apellidos_nombres__icontains=buscar)
            | Q(codigo__icontains=buscar)
            | Q(numero_documento__icontains=buscar)
        )
    return consulta.order_by("apellidos_nombres", "id")


def puede_listar_trabajadores(perfil: Perfil) -> bool:
    return perfil.es_rrhh or es_jefe_directo(perfil.trabajador_id)
