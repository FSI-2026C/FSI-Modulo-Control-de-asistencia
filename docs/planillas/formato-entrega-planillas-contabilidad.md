# HU-07 — Formato de entrega a Planillas y Contabilidad

**Estado: SIMULADO — propuesta técnica, no aprobada por los módulos consumidores.**  
**Versión:** 0.1 · **Fecha:** 12/12/2026

## Alcance

Se propone un archivo Excel `.xlsx` con una fila por trabajador y día del periodo. El formato sirve para validar la integración del módulo de Control de Asistencia; no constituye todavía un contrato de integración ni reemplaza las reglas de cálculo de Planillas.

## Columnas propuestas

| Columna | Tipo / formato | Descripción |
|---|---|---|
| empresa_id | entero | Identificador de empresa |
| periodo | AAAA-MM | Mes de proceso |
| trabajador_id | entero | Identificador provisional del trabajador |
| codigo_trabajador | texto | Código de personal |
| apellidos_nombres | texto | Nombre completo |
| fecha | AAAA-MM-DD | Día consolidado |
| estado_asistencia | texto (PRE/TAR/FAL/FER/DES, etc.) | Resultado diario |
| turno | texto | Turno asignado, incluido turno nocturno |
| hora_entrada | HH:MM:SS | Primera entrada válida; vacío si no aplica |
| hora_salida | HH:MM:SS | Última salida válida; vacío si no aplica |
| minutos_tardanza | entero | Minutos de tardanza calculados; en este ejemplo solo demostrativos |
| sede | texto | Sede del trabajador |
| centro_costo | texto | Centro de costo de imputación |
| observacion | texto | Justificación o condición del día |

## Reglas de intercambio propuestas

- Una fila por trabajador y fecha; no se exportan eventos crudos duplicados.
- Fechas en calendario local `America/Lima`; horas en formato de 24 horas.
- Los identificadores de trabajador, sede y centro de costo son provisionales hasta integrar Personal y Organización.
- Los estados se envían como códigos, no como etiquetas traducidas.
- No se incluyen datos personales sensibles adicionales ni documentos de identidad.
- Las marcaciones originales siguen siendo inmutables; cualquier corrección debe quedar trazada y reflejarse en una nueva versión del consolidado.

## Validación pendiente con Planillas y Contabilidad

Solicitar confirmación de: granularidad diaria o por periodo, nombres definitivos, obligatoriedad de sede/centro de costo, catálogo oficial de estados, tratamiento de feriados y descansos, cálculo de tardanza/horas extra, formato de fecha/hora, moneda o importes (si aplican), codificación y canal de entrega. Hasta recibir respuesta, todos los nombres y reglas anteriores son **SIMULADOS**.

## Archivo de ejemplo

`ejemplo-entrega-planillas-contabilidad.xlsx` contiene una hoja de instrucciones, un diccionario de columnas y registros ficticios de puntualidad, tardanza, falta, feriado y turno nocturno. No usar para planilla real.
