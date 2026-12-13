"""Datos SIMULADOS de asistencia de un mes (HU-05, issue #50).

- `plan.py`      : turnos, asignación a trabajadores y perfil de cada uno (todo SIMULADO).
- `generador.py` : función pura que produce los días y las marcaciones de un mes.
- `carga.py`     : escribe en la base de datos (idempotente).

Comando:  python manage.py cargar_mes_simulado [--mes AAAA-MM]
"""
