# Verificación de `asistencia.bitacora_cambio` solo INSERT y SELECT (issue #53, HU-06)

**Fecha:** 12/12/2026 · **Nota:** el texto de «CA-02 de HU-06» no está en el repositorio. Se interpretó como «la bitácora de cambios solo permite insertar y leer», que es lo que pide el issue #53. Confirmarlo con quien redactó la HU.

## Capas de protección
| Capa | Mecanismo | Dónde está |
|---|---|---|
| API | Solo `GET`; `POST`, `PUT`, `PATCH` y `DELETE` responden 405. Los registros nacen de los servicios (turnos y dispositivos) | `views.py` (`BitacoraCambioViewSet`) |
| ORM | `save()` sobre una fila existente, `delete()`, `QuerySet.update()`, `delete()` y `bulk_update()` lanzan `BitacoraInmutableError` | `models.py` |
| Base de datos | Trigger `BEFORE UPDATE OR DELETE` y `BEFORE TRUNCATE`: rechaza incluso al dueño | migración `0005_bitacora_cambio` |
| Permisos SQL | El rol `asistencia_app` solo tiene `INSERT` y `SELECT` | `database/03_permisos_rol_app.sql` |
| Admin | Sin altas, cambios ni bajas | `admin.py` |

## Resultado de la prueba (base creada solo con `01`, `02` y `03`, PostgreSQL 16)
Como `asistencia_app`:
```
INSERT ... bitacora_cambio                      -> INSERT 0 1
SELECT count(*) ... bitacora_cambio             -> 1
UPDATE asistencia.bitacora_cambio SET ...       -> ERROR: permission denied for table bitacora_cambio
DELETE FROM asistencia.bitacora_cambio          -> ERROR: permission denied for table bitacora_cambio
TRUNCATE asistencia.bitacora_cambio             -> ERROR: permission denied for table bitacora_cambio
```
Como dueño de la tabla (sin la capa de permisos):
```
UPDATE ...   -> ERROR: asistencia.bitacora_cambio es inmutable: no se permite UPDATE (solo INSERT y SELECT)
TRUNCATE ... -> ERROR: asistencia.bitacora_cambio es inmutable: no se permite TRUNCATE (solo INSERT y SELECT)
```
Las pruebas automáticas están en `backend/tests/test_bitacora_cambio.py`.

## Corrección de `03_permisos_rol_app.sql`
La creación del rol usaba `DO $$ ... :'clave_app' ... $$`, que psql no interpola; ahora usa `SELECT format(...) \gexec`, y el `GRANT CONNECT` toma el nombre de la base actual.
