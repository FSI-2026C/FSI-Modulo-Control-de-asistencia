# Formato de entrega para Planillas y Contabilidad (HU-07 · issue #58)

> **Estado: SIMULADO.** Las columnas y el formato son una propuesta del módulo de asistencia. **No se han confirmado con
> Planillas ni con Contabilidad**: cuando lo revisen, se quita esta marca y se ajusta lo que pidan. El archivo de ejemplo
> usa datos simulados: `ejemplo-entrega-planillas-contabilidad.xlsx` (mes 2026-10 cargado con `python manage.py cargar_mes_simulado`).

## 1. Qué se entrega
Un libro Excel (`.xlsx`) por empresa y periodo, con estas hojas:

| Hoja | Para quién | Contenido |
|---|---|---|
| `Resumen_periodo` | Planillas | Una fila por trabajador y periodo (cuadro de la sección 2). |
| `Horas_centro_costo` | Contabilidad | Trabajadores, días trabajados, faltas y horas por centro de costo. |
| `Detalle_diario` | Ambos (auditoría) | Un día programado del turno por fila, con su estado y horas. |
| `Diccionario` | Ambos | Tipo, formato y regla de cada columna. |

Convenciones: periodo `AAAAMM` como texto; documentos y códigos como texto (conservan los ceros); horas en decimal con
punto (`171.67`); fechas `dd/mm/aaaa`; horas de Lima (`America/Lima`); primera fila con los nombres de columna; sin
celdas combinadas. En el ejemplo, las cifras son fórmulas sobre `Detalle_diario`.

## 2. Columnas de `Resumen_periodo`
| Columna | Tipo | Regla |
|---|---|---|
| `empresa_id` | entero | Empresa del trabajador. |
| `periodo` | texto `AAAAMM` | Mes de la asistencia. |
| `codigo_trabajador` | texto | Código en Personal. |
| `tipo_documento` / `numero_documento` | texto | Tabla 2 de SUNAT (1 = DNI) y número. |
| `apellidos_nombres` | texto | Como en Personal. |
| `centro_costo` | texto | Para distribuir el costo (Contabilidad). |
| `establecimiento_anexo` | texto | Código de anexo SUNAT de 4 dígitos. |
| `dias_programados` | entero | Días del turno en el mes, incluidos los feriados. |
| `dias_feriado` | entero | Programados que son feriado: no se marca ni cuenta como falta. |
| `dias_trabajados` | entero | Estados `PRE` y `TAR` (`cuenta_trabajado = S`). |
| `dias_falta` | entero | Estado `FAL` (`cuenta_falta = S`). |
| `cantidad_tardanzas` / `minutos_tardanza` | entero | Días `TAR` y suma de sus minutos. |
| `horas_trabajadas` | decimal | Entrada a salida menos refrigerio. |
| `turnos_nocturnos` | entero | Días trabajados en turno que cruza la medianoche; cuenta el día en que empezó. |

Control incluido: `dias_programados = dias_feriado + dias_trabajados + dias_falta`.

## 3. Supuestos y preguntas abiertas para Planillas y Contabilidad
1. **Minutos de tardanza:** se miden desde la hora de entrada del turno, sin descontar la tolerancia. ¿Planillas descuenta desde la entrada o desde el fin de la tolerancia?
2. **Horas extra y recargo nocturno:** no se calculan; solo se entregan las horas trabajadas y los turnos nocturnos. ¿Se necesitan por separado?
3. **Faltas justificadas, permisos, vacaciones y descansos médicos:** hoy el módulo no los gestiona (catálogos `FJU`, `PER`, `VAC`, `DME` existen pero sin datos). Cuando existan, se agregan columnas.
4. **Identificación del trabajador:** ¿basta `codigo_trabajador` + documento, o Planillas usa otro código?
5. **Cierre del periodo:** no hay un cierre que congele el libro; ¿se entrega al cerrar el mes o a demanda?
6. **Entrega:** archivo manual o carga/API. Por ahora es el archivo.
7. **Feriados:** vienen del calendario simulado (`core/simulados/calendario.py`), no del oficial.
