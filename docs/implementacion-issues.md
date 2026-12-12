# Implementación de issues de Control de Asistencia

**Entrega local:** 12/12/2026 · **Estado:** cambios preparados en el repositorio; revisión e integración remota pendientes.

## Resumen

| Issue | Implementación incluida | Evidencia automatizada/documental |
|---|---|---|
| #43 | Proveedor desacoplado `backend/core/datos_simulados.py`; sedes, centros de costo, trabajadores, roles y jefe directo; `GET /api/asistencia/trabajadores/`. | `backend/tests/test_issues_hu04_hu06_hu05.py` |
| #50 | `cargar_mes_simulado` idempotente; consolida puntualidad, tardanza, falta, feriado, descanso y turno nocturno; inserta eventos de marcación. | Prueba de comando desde base de pruebas limpia en `test_issues_hu04_hu06_hu05.py` |
| #53 | Rol y jefe directo simulados; `BitacoraCambio`; servicio de inserción, API de lectura y triggers que impiden UPDATE, DELETE y TRUNCATE. | Prueba de lectura, rechazo de escritura y trigger en `test_issues_hu04_hu06_hu05.py` |
| #58 | Contrato de columnas y reglas de exportación marcado SIMULADO; Excel con LEEME, diccionario y filas de ejemplo. | `docs/planillas/formato-entrega-planillas-contabilidad.md` y `ejemplo-entrega-planillas-contabilidad.xlsx` |
| #63 | `TurnoViewSet` limita consulta, detalle, edición y baja al tenant de la sesión (`request.user.empresa_id` o `X-Empresa-ID` provisional); impide crear/trasladar turnos a otra empresa. | `backend/tests/test_turnos_multiempresa_issue63.py` |
| #65 | CRUD API de dispositivos con baja lógica; administración React en `/dispositivos`; acceso de escritura restringido a RR. HH. | `test_issues_hu04_hu06_hu05.py`; Demo y API comparten contrato frontend |
| #66 | Selector Móvil/QR en pantalla Marcar; Móvil obtiene geolocalización del navegador y QR usa punto `QR-01` simulado. | Flujo integrado en `frontend/src/pages/marcar/PaginaMarcar.tsx` |

## Textos sugeridos para Pull Requests

Cada PR debe revisarse y aprobarse antes de integrar. El archivo ZIP no contiene un repositorio Git conectado ni credenciales de GitHub; por tanto, estos textos no crean PR ni marcan issues como cerrados.

### #43
`feat(core): agregar catalogos externos simulados y api de trabajadores`

Closes #43

### #50
`feat(asistencia): cargar un mes de marcaciones simuladas`

Closes #50

### #53
`feat(core): agregar jerarquia simulada y bitacora append-only`

Closes #53

### #58
`docs(planillas): documentar formato simulado de entrega`

Closes #58

### #63
`fix(asistencia): restringir turnos por empresa`

Closes #63

### #65
`feat(asistencia): administrar puntos de marcacion`

Closes #65

### #66
`feat(frontend): seleccionar marcacion movil o qr`

Closes #66

**Nota de especificación HU-06:** el ZIP no contiene la descripción completa de HU-06 ni el texto de CA-02. Se implementó la interpretación verificable a partir del issue resumido (jerarquía/roles simulados y bitácora append-only), pero el equipo debe contrastar el detalle exacto de CA-02 con el issue original antes de aprobar el PR.

## Limitaciones de verificación de esta entrega

El entorno de ejecución de esta sesión no tiene Django REST Framework, dependencias npm del frontend, Docker ni PostgreSQL. Se comprobó la sintaxis Python con `compileall`, pero no fue posible ejecutar `pytest`, migraciones sobre PostgreSQL ni el comando mensual contra una base real. `npm ci --offline` no pudo completar porque faltaba un paquete en la caché; por ello tampoco se pudieron ejecutar Vitest, ESLint ni el build de Vite. Estas comprobaciones deben ejecutarse en el entorno del equipo antes de aprobar los PR.

La identidad multiempresa y el perfil RR. HH. usan encabezados provisionales mientras no exista autenticación integrada. En producción, `empresa_id` y roles deben provenir exclusivamente de la sesión autenticada del servidor.
