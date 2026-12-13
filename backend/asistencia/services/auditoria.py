"""Resolución del actor (usuario) que realiza una operación, para auditoría.

Mientras el proyecto no tenga autenticación, el actor se toma en este orden:
1. `request.user.username` si el usuario está autenticado.
2. Cabecera HTTP `X-Usuario` enviada por el cliente.
3. El valor por defecto `sistema`.
Cuando se agregue login, el punto 1 se activa solo, sin tocar el código.
"""

ACTOR_POR_DEFECTO = "sistema"
LONGITUD_MAXIMA_ACTOR = 128


def obtener_actor(request) -> str:
    """Devuelve el identificador del usuario que ejecuta la petición."""
    if request is None:
        return ACTOR_POR_DEFECTO

    usuario = getattr(request, "user", None)
    if usuario is not None and getattr(usuario, "is_authenticated", False):
        nombre = usuario.get_username()
        if nombre:
            return nombre[:LONGITUD_MAXIMA_ACTOR]

    cabecera = (request.headers.get("X-Usuario") or "").strip()
    if cabecera:
        return cabecera[:LONGITUD_MAXIMA_ACTOR]

    return ACTOR_POR_DEFECTO


def obtener_ip_origen(request) -> str | None:
    """IP del cliente (CA-10 de HU-02): primer salto de X-Forwarded-For o REMOTE_ADDR."""
    if request is None:
        return None
    reenviada = (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
    ip = reenviada or (request.META.get("REMOTE_ADDR") or "").strip()
    return ip[:45] or None

def registrar_cambio(*, empresa_id, entidad, entidad_id, accion, actor, detalle=None):
    """Puente de compatibilidad para servicios que aún invocan auditoria.registrar_cambio."""
    from asistencia.models import AccionCambio, BitacoraCambio

    mapa_accion = {
        "INS": AccionCambio.CREACION,
        "UPD": AccionCambio.MODIFICACION,
        "ANU": AccionCambio.BAJA,
    }
    accion_normalizada = mapa_accion.get(accion, accion)
    entidad_normalizada = entidad.split(".")[-1]

    if entidad_normalizada not in (
        BitacoraCambio.ENTIDAD_TURNO,
        BitacoraCambio.ENTIDAD_DISPOSITIVO,
    ):
        return None

    return BitacoraCambio.objects.create(
        empresa_id=empresa_id,
        entidad=entidad_normalizada,
        entidad_id=int(entidad_id),
        accion=accion_normalizada,
        detalle=detalle or {},
        creado_por=actor,
    )