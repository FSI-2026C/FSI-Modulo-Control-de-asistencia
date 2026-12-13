"""Datos EXTERNOS SIMULADOS (HU-04, issue #43).

Trabajadores, sedes, centros de costo, roles, jefe directo y feriados los
publicarán otros módulos (Personal, Chapter Back, Planillas). Hasta entonces
viven aquí, separados del código de asistencia:

- `datos.py`      : los datos (constantes, nada de lógica).
- `calendario.py` : feriados nacionales simulados.
- `cargador.py`   : los escribe en las tablas provisionales de `core`.

Para reemplazarlos cuando llegue el módulo real: borrar este paquete y ajustar
solo `asistencia/services/personal.py`, que es el único punto por el que el
módulo de asistencia lee estos datos.
"""
