"""Feriados nacionales SIMULADOS (referenciales, no oficiales).

Los publicará el calendario laboral de Planillas. Fechas fijas (mes, día) más
los feriados móviles de 2026 (Semana Santa).
"""
from datetime import date

# (mes, dia): nombre
FERIADOS_FIJOS = {
    (1, 1): "Año Nuevo",
    (5, 1): "Día del Trabajo",
    (6, 29): "San Pedro y San Pablo",
    (7, 28): "Fiestas Patrias",
    (7, 29): "Fiestas Patrias",
    (8, 30): "Santa Rosa de Lima",
    (10, 8): "Combate de Angamos",
    (11, 1): "Todos los Santos",
    (12, 8): "Inmaculada Concepción",
    (12, 25): "Navidad",
}

FERIADOS_MOVILES = {
    date(2026, 4, 2): "Jueves Santo",
    date(2026, 4, 3): "Viernes Santo",
}


def feriados_entre(desde: date, hasta: date) -> dict[date, str]:
    """Feriados simulados con fecha entre `desde` y `hasta` (ambos inclusivos)."""
    resultado: dict[date, str] = {}
    for anio in range(desde.year, hasta.year + 1):
        for (mes, dia), nombre in FERIADOS_FIJOS.items():
            fecha = date(anio, mes, dia)
            if desde <= fecha <= hasta:
                resultado[fecha] = nombre
    for fecha, nombre in FERIADOS_MOVILES.items():
        if desde <= fecha <= hasta:
            resultado[fecha] = nombre
    return resultado
