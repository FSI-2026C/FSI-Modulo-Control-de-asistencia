"""Aislamiento por empresa y permisos de RR.HH. (issue #63 y #65).

Todo recurso del módulo pertenece a una empresa. Quien hace la petición solo
puede ver o modificar recursos de SU empresa; la empresa sale del perfil (ver
`services.perfil`), nunca del cuerpo de la petición.
"""
from rest_framework.exceptions import PermissionDenied

from asistencia.services.perfil import Perfil
from core.models import Trabajador


def empresa_de_la_sesion(perfil: Perfil) -> int:
    """Empresa de quien consulta. Sin empresa identificada, la petición se rechaza (403).

    Si la sesión trae un trabajador, la empresa indicada debe coincidir con la
    del trabajador: no se puede usar una cabecera para entrar a otra empresa.
    """
    if perfil.empresa_id is None:
        raise PermissionDenied(
            "No se pudo identificar la empresa de la sesión. Identifíquese con el "
            "trabajador (X-Trabajador) o la empresa (X-Empresa)."
        )
    if perfil.trabajador_id is not None:
        empresa_trabajador = (
            Trabajador.objects.filter(pk=perfil.trabajador_id)
            .values_list("empresa_id", flat=True)
            .first()
        )
        if empresa_trabajador is not None and empresa_trabajador != perfil.empresa_id:
            raise PermissionDenied("La empresa indicada no coincide con la del trabajador de la sesión.")
    return perfil.empresa_id


def verificar_misma_empresa(empresa_recurso: int, empresa_sesion: int, recurso: str) -> None:
    """Rechaza (403) el acceso a un recurso de otra empresa."""
    if empresa_recurso != empresa_sesion:
        raise PermissionDenied(f"El {recurso} pertenece a otra empresa.")


def exigir_rrhh(perfil: Perfil, accion: str) -> None:
    """Solo el personal de RR.HH. puede realizar `accion` (403 en otro caso)."""
    if not perfil.es_rrhh:
        raise PermissionDenied(f"Solo el personal de RR.HH. puede {accion}.")
