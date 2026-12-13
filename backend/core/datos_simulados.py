"""Datos externos SIMULADOS. Sustituir este proveedor al integrar Personal y Organización."""
from datetime import date

SEDES = [{"codigo_anexo": "0000", "nombre": "Sede principal", "direccion": "Arequipa"}]
CENTROS_COSTO = [{"codigo": "CC-001", "descripcion": "Administración (SIMULADO)"}]
ROLES = {"JEFE": "Jefatura directa simulada", "TRABAJADOR": "Trabajador simulado", "RRHH": "Recursos Humanos simulado"}
TRABAJADORES = [
    {"codigo": "T0001", "tipo_documento": "1", "numero_documento": "12345678", "apellidos_nombres": "QUISPE MAMANI, ANA", "fecha_ingreso": date(2024, 1, 2), "rol": "JEFE", "jefe_codigo": None},
    {"codigo": "T0002", "tipo_documento": "1", "numero_documento": "87654321", "apellidos_nombres": "ROJAS PAZ, LUIS", "fecha_ingreso": date(2025, 3, 1), "rol": "TRABAJADOR", "jefe_codigo": "T0001"},
]
