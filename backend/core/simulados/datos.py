"""Datos SIMULADOS de Personal y Chapter Back (no son personas ni sedes reales).

Los documentos de identidad son inventados. T0001 y T0002 se conservan de la
demo del Sprint 1 (mismos documentos y fechas de ingreso).
"""
from datetime import date

# (codigo, nombre)
ROLES = [
    ("TRB", "Trabajador"),
    ("JEF", "Jefe directo"),
    ("RRH", "Personal de RR.HH."),
]

# (codigo_anexo, nombre, direccion)
SEDES = [
    ("0000", "Sede principal", "Arequipa"),
    ("0001", "Sede Cayma", "Cayma, Arequipa"),
    ("0002", "Sede Mollendo", "Mollendo, Arequipa"),
]

# (codigo, descripcion)
CENTROS_COSTO = [
    ("CC-ADM", "Administración"),
    ("CC-OPE", "Operaciones"),
    ("CC-COM", "Comercial"),
]

# codigo, tipo_documento (Tabla 2 SUNAT: 1 = DNI), numero_documento,
# apellidos_nombres, fecha_ingreso, sede (codigo_anexo), centro_costo, rol,
# jefe_directo (codigo del jefe o None)
TRABAJADORES = [
    {"codigo": "T0001", "tipo_documento": "1", "numero_documento": "12345678",
     "apellidos_nombres": "QUISPE MAMANI, ANA", "fecha_ingreso": date(2024, 1, 2),
     "sede": "0000", "centro_costo": "CC-ADM", "rol": "TRB", "jefe": "T0004"},
    {"codigo": "T0002", "tipo_documento": "1", "numero_documento": "87654321",
     "apellidos_nombres": "ROJAS PAZ, LUIS", "fecha_ingreso": date(2025, 3, 1),
     "sede": "0000", "centro_costo": "CC-ADM", "rol": "TRB", "jefe": "T0004"},
    {"codigo": "T0003", "tipo_documento": "1", "numero_documento": "40111222",
     "apellidos_nombres": "FLORES PAREDES, LUCIA", "fecha_ingreso": date(2024, 6, 17),
     "sede": "0000", "centro_costo": "CC-ADM", "rol": "TRB", "jefe": "T0004"},
    {"codigo": "T0004", "tipo_documento": "1", "numero_documento": "40222333",
     "apellidos_nombres": "MAMANI CONDORI, CARLOS", "fecha_ingreso": date(2022, 2, 7),
     "sede": "0000", "centro_costo": "CC-ADM", "rol": "JEF", "jefe": "T0008"},
    {"codigo": "T0005", "tipo_documento": "1", "numero_documento": "40333444",
     "apellidos_nombres": "RAMIREZ SALAS, JORGE", "fecha_ingreso": date(2023, 9, 4),
     "sede": "0001", "centro_costo": "CC-OPE", "rol": "TRB", "jefe": "T0006"},
    {"codigo": "T0006", "tipo_documento": "1", "numero_documento": "40444555",
     "apellidos_nombres": "CHOQUE APAZA, MARIELA", "fecha_ingreso": date(2021, 11, 15),
     "sede": "0001", "centro_costo": "CC-OPE", "rol": "JEF", "jefe": "T0008"},
    {"codigo": "T0007", "tipo_documento": "1", "numero_documento": "40555666",
     "apellidos_nombres": "HUAMAN LAZO, DIEGO", "fecha_ingreso": date(2025, 1, 13),
     "sede": "0001", "centro_costo": "CC-OPE", "rol": "TRB", "jefe": "T0006"},
    {"codigo": "T0008", "tipo_documento": "1", "numero_documento": "40666777",
     "apellidos_nombres": "SALAS TICONA, ROBERTO", "fecha_ingreso": date(2020, 3, 2),
     "sede": "0000", "centro_costo": "CC-ADM", "rol": "JEF", "jefe": None},
    {"codigo": "T0009", "tipo_documento": "1", "numero_documento": "40777888",
     "apellidos_nombres": "MENDOZA VERA, CARLA", "fecha_ingreso": date(2023, 4, 3),
     "sede": "0000", "centro_costo": "CC-ADM", "rol": "RRH", "jefe": "T0008"},
    {"codigo": "T0010", "tipo_documento": "1", "numero_documento": "40888999",
     "apellidos_nombres": "PAREDES QUISPE, ELENA", "fecha_ingreso": date(2024, 8, 19),
     "sede": "0002", "centro_costo": "CC-COM", "rol": "TRB", "jefe": "T0004"},
]
