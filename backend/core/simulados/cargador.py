"""Carga idempotente de los datos externos simulados en las tablas de `core`.

Es seguro ejecutarlo varias veces: lo que ya existe no se duplica ni se
sobrescribe (el rol y el jefe directo solo se completan si estaban vacíos).
"""
from dataclasses import dataclass, field

from core.models import CentroCosto, Establecimiento, Rol, Trabajador
from core.simulados import datos


@dataclass
class ResumenCarga:
    creados: dict[str, int] = field(default_factory=dict)
    existentes: dict[str, int] = field(default_factory=dict)

    def contar(self, entidad: str, creado: bool) -> None:
        destino = self.creados if creado else self.existentes
        destino[entidad] = destino.get(entidad, 0) + 1


def cargar_datos_externos(empresa_id: int = 1) -> ResumenCarga:
    """Crea roles, sedes, centros de costo, trabajadores y su jerarquía de jefes."""
    resumen = ResumenCarga()

    roles = {}
    for codigo, nombre in datos.ROLES:
        roles[codigo], creado = Rol.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre})
        resumen.contar("rol", creado)

    sedes = {}
    for anexo, nombre, direccion in datos.SEDES:
        sedes[anexo], creado = Establecimiento.objects.get_or_create(
            codigo_anexo=anexo, defaults={"nombre": nombre, "direccion": direccion}
        )
        resumen.contar("sede", creado)

    centros = {}
    for codigo, descripcion in datos.CENTROS_COSTO:
        centros[codigo], creado = CentroCosto.objects.get_or_create(
            codigo=codigo, defaults={"descripcion": descripcion}
        )
        resumen.contar("centro_costo", creado)

    por_codigo: dict[str, Trabajador] = {}
    for fila in datos.TRABAJADORES:
        trabajador, creado = Trabajador.objects.get_or_create(
            empresa_id=empresa_id,
            tipo_documento=fila["tipo_documento"],
            numero_documento=fila["numero_documento"],
            defaults={
                "codigo": fila["codigo"],
                "apellidos_nombres": fila["apellidos_nombres"],
                "fecha_ingreso": fila["fecha_ingreso"],
                "establecimiento": sedes[fila["sede"]],
                "centro_costo": centros[fila["centro_costo"]],
                "rol": roles[fila["rol"]],
            },
        )
        resumen.contar("trabajador", creado)
        if not creado and trabajador.rol_id is None:
            trabajador.rol = roles[fila["rol"]]
            trabajador.save(update_fields=["rol"])
        if not creado and trabajador.centro_costo_id is None:
            trabajador.centro_costo = centros[fila["centro_costo"]]
            trabajador.save(update_fields=["centro_costo"])
        por_codigo[fila["codigo"]] = trabajador

    # Jerarquía: segunda pasada, cuando todos los trabajadores ya existen.
    for fila in datos.TRABAJADORES:
        trabajador = por_codigo[fila["codigo"]]
        if fila["jefe"] and trabajador.jefe_directo_id is None:
            trabajador.jefe_directo = por_codigo[fila["jefe"]]
            trabajador.save(update_fields=["jefe_directo"])
            resumen.contar("jefe_directo", True)

    return resumen
