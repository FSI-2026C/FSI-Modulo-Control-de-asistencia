"""Plan de la simulación: qué turno tiene cada trabajador y cuántas tardanzas y faltas.

Todo es SIMULADO. Cuando exista la asignación real de turnos a trabajadores
(otra historia) este archivo se reemplaza por esa fuente.
"""
from dataclasses import dataclass
from datetime import time

ACTOR = "mes_simulado"
MES_POR_DEFECTO = "2026-10"  # incluye el feriado del 8 de octubre (jueves)
SEMILLA_POR_DEFECTO = 2026
ZONA_HORARIA = "America/Lima"

# Dispositivos que usa la simulación (los crea `asegurar_dispositivos`).
DISPOSITIVOS = [
    ("WEB-01", "WEB", "Portal web de asistencia"),
    ("MOV-01", "MOV", "Aplicación móvil"),
    ("QR-01", "QRC", "Lector QR sede principal"),
]
PESOS_METODO = {"WEB-01": 60, "MOV-01": 25, "QR-01": 15}

# Referencia de Arequipa para las coordenadas del método móvil.
LATITUD_BASE, LONGITUD_BASE = -16.409047, -71.537451


@dataclass(frozen=True)
class TurnoSim:
    nombre: str
    hora_entrada: time
    hora_salida: time
    tolerancia_min: int
    refrigerio_min: int
    cruza_medianoche: bool
    dias_laborables: tuple[int, ...]  # 1 = lunes … 7 = domingo

    @property
    def es_nocturno(self) -> bool:
        return self.cruza_medianoche


TURNOS = {
    t.nombre: t
    for t in [
        TurnoSim("Administrativo diurno", time(8, 0), time(17, 0), 10, 60, False, (1, 2, 3, 4, 5)),
        TurnoSim("Atención tarde", time(14, 0), time(22, 0), 10, 45, False, (1, 2, 3, 4, 5, 6)),
        TurnoSim("Operaciones nocturno", time(22, 0), time(6, 0), 15, 60, True, (1, 2, 3, 4, 5)),
    ]
}

# codigo de trabajador -> (turno, tardanzas del mes, faltas del mes)
PLAN_TRABAJADORES = {
    "T0001": ("Administrativo diurno", 2, 0),
    "T0002": ("Administrativo diurno", 0, 1),
    "T0003": ("Administrativo diurno", 4, 0),
    "T0004": ("Administrativo diurno", 0, 0),
    "T0005": ("Operaciones nocturno", 2, 1),
    "T0006": ("Administrativo diurno", 0, 0),
    "T0007": ("Operaciones nocturno", 1, 0),
    "T0008": ("Administrativo diurno", 1, 0),
    "T0009": ("Administrativo diurno", 1, 1),
    "T0010": ("Atención tarde", 3, 2),
}
