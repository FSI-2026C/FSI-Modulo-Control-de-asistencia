"""Perfil (identidad y rol) de quien hace la petición · HU-03 CA-07.

Mientras Arquitectura no defina la autenticación, el perfil se resuelve así:
1. Usuario autenticado de Django: es RR.HH. si es `is_staff` o pertenece al
   grupo `settings.ASISTENCIA_GRUPO_RRHH` (por defecto «RRHH»).
2. Cabeceras provisionales enviadas por el cliente (igual que `X-Usuario`):
   - `X-Trabajador`: id del trabajador de la sesión.
   - `X-Perfil: RRHH`: la sesión tiene perfil de RR.HH.
   - `X-Empresa`: empresa de la sesión (si no se envía, se toma del trabajador).
Cuando exista login real, el punto 1 manda y las cabeceras pueden retirarse.
"""
from dataclasses import dataclass

from django.conf import settings

from core.models import Trabajador

PERFIL_RRHH = "RRHH"


@dataclass(frozen=True)
class Perfil:
    trabajador_id: int | None
    empresa_id: int | None
    es_rrhh: bool

    @property
    def identificado(self) -> bool:
        return self.trabajador_id is not None or self.es_rrhh


def _entero(valor: str | None) -> int | None:
    valor = (valor or "").strip()
    return int(valor) if valor.isdigit() and int(valor) > 0 else None


def _usuario_es_rrhh(usuario) -> bool:
    if usuario is None or not getattr(usuario, "is_authenticated", False):
        return False
    if getattr(usuario, "is_staff", False):
        return True
    grupo = getattr(settings, "ASISTENCIA_GRUPO_RRHH", PERFIL_RRHH)
    return usuario.groups.filter(name=grupo).exists()


def obtener_perfil(request) -> Perfil:
    """Devuelve el perfil de la petición (nunca falla: sin datos, perfil anónimo)."""
    if request is None:
        return Perfil(None, None, False)

    es_rrhh = _usuario_es_rrhh(getattr(request, "user", None))
    if (request.headers.get("X-Perfil") or "").strip().upper() == PERFIL_RRHH:
        es_rrhh = True

    trabajador_id = _entero(request.headers.get("X-Trabajador"))
    empresa_usuaria = getattr(getattr(request, "user", None), "empresa_id", None)
    empresa_id = (
        _entero(request.headers.get("X-Empresa"))
        or _entero(request.headers.get("X-Empresa-ID"))
        or (_entero(str(empresa_usuaria)) if empresa_usuaria is not None else None)
    )
    if trabajador_id is not None:
        fila = (
            Trabajador.objects.filter(pk=trabajador_id)
            .values_list("empresa_id", "rol__codigo")
            .first()
        )
        if fila is not None:
            if empresa_id is None:
                empresa_id = fila[0]
            if str(fila[1] or "").strip().upper() == PERFIL_RRHH:
                es_rrhh = True
    return Perfil(trabajador_id, empresa_id, es_rrhh)
