# Verificación de inmutabilidad de `asistencia.marcacion` (Issue #21, HU-02)

**Fecha:** 30/11/2026 · **Responsable:** Alarico Pacheco Camila

## 1. Objetivo
Comprobar que la base de datos impide modificar o borrar marcaciones, y definir la validación provisional del trabajador mientras `core.trabajador` no exista.

## 2. Capas de protección

| Capa | Mecanismo | Dónde está |
|---|---|---|
| API | `PUT`, `PATCH` y `DELETE` responden 405 | `views.py` |
| Permisos | El rol `asistencia_app` solo tiene `INSERT` y `SELECT` | `database/03_permisos_rol_app.sql` |
| Trigger | `trg_marcacion_inmutable` rechaza `UPDATE` y `DELETE` por fila | migración `0003_marcacion` |
| Revocación | `REVOKE UPDATE, DELETE, TRUNCATE ... FROM PUBLIC` | migración `0003_marcacion` |

## 3. Entorno de la prueba
PostgreSQL 16. Migraciones aplicadas con `python manage.py migrate`, datos de `02_datos_prueba.sql` y rol `asistencia_app` creado con `03_permisos_rol_app.sql`. En el contenedor Docker, el usuario del `.env` (`asistencia`) es superusuario y dueño de las tablas.

## 4. Resultados

### 4.1 Con el rol de la aplicación (`asistencia_app`)

| # | Operación | Esperado | Resultado |
|---|---|---|---|
| 1 | `INSERT` en `marcacion` | Permitido | OK (1 fila) |
| 2 | `SELECT` | Permitido | OK |
| 3 | `UPDATE` | Rechazado | `permission denied for table marcacion` |
| 4 | `DELETE` | Rechazado | `permission denied for table marcacion` |
| 5 | `TRUNCATE` | Rechazado | `permission denied for table marcacion` |
| 6 | `DROP TRIGGER` | Rechazado | `must be owner of relation marcacion` |

### 4.2 Con el dueño del esquema (`asistencia`)

| # | Operación | Esperado | Resultado |
|---|---|---|---|
| 7 | `UPDATE` | Rechazado | Excepción del trigger: «asistencia.marcacion es inmutable» |
| 8 | `DELETE` | Rechazado | Excepción del trigger |
| 9 | `TRUNCATE` | Rechazado | **Se ejecutó** (el trigger por fila no se dispara con TRUNCATE) |
| 10 | `ALTER TABLE ... DISABLE TRIGGER` y luego `UPDATE` | Rechazado | Se ejecutó (el dueño controla el trigger) |
| 11 | `SET session_replication_role = replica` y `DELETE` | Rechazado | Se ejecutó (superusuario) |

Las pruebas 9 a 11 se hicieron dentro de una transacción con `ROLLBACK`.

## 5. Hallazgos y acciones

| Hallazgo | Riesgo | Acción |
|---|---|---|
| `03_permisos_rol_app.sql` no creaba el rol, porque psql no interpola `:'clave_app'` dentro de `DO $$` | Alto: sin rol, la API correría como dueño | Corregido con `SELECT format(...) \gexec`, verificado y repetible |
| El dueño puede hacer `TRUNCATE` | Medio | Agregar `trg_marcacion_no_truncate` (trigger `BEFORE TRUNCATE`), probado en la BD |
| El dueño o un superusuario puede deshabilitar el trigger | Bajo si se separan roles | La API debe conectarse como `asistencia_app` en cualquier entorno distinto de desarrollo. Las migraciones se aplican con el dueño |
| `GRANT ... ON ALL TABLES` da `DELETE` a `asistencia_app` en tablas como `turno`, aunque el comentario dice «nunca DELETE» | Bajo | Revisar con Backend si se revoca (solo baja lógica) |

**Conclusión:** la inmutabilidad queda garantizada contra la aplicación y contra el `UPDATE` y `DELETE` del dueño. Contra el `TRUNCATE` del dueño se necesita el trigger adicional. Ninguna restricción de BD protege frente a un superusuario, así que la API no debe usar ese usuario.

## 6. Validación provisional del trabajador
Mientras Personal no publique `core.trabajador`, la API valida contra la tabla provisional `core_trabajador` con `resolver_trabajador()` (`asistencia/services/marcaciones.py`). Responde 400 si:

| Caso | Mensaje |
|---|---|
| El trabajador no existe | «El trabajador N no existe.» |
| Está inactivo | «El trabajador N está inactivo.» |
| La fecha es anterior a su ingreso | «El trabajador aún no está vigente…» |
| La fecha es posterior a su cese | «El trabajador cesó el AAAA-MM-DD…» |

Un trabajador con cese futuro sí puede marcar. `marcacion.trabajador_id` no lleva FK. Cuando Personal publique la tabla, solo cambia `resolver_trabajador()` (de la tabla provisional a su endpoint o a `core.trabajador`) y se agrega la FK en una migración. Pruebas: `test_ca12_*` en `backend/tests/test_marcaciones_api.py` (5 pruebas).

## 7. Cómo reproducir
```bash
docker compose up -d
cd backend && python manage.py migrate && python manage.py cargar_datos_prueba && cd ..
docker exec -i asistencia_db psql -U asistencia -d asistencia_db -v clave_app=MiClave < database/03_permisos_rol_app.sql
docker exec -it -e PGPASSWORD=MiClave asistencia_db psql -h localhost -U asistencia_app -d asistencia_db
```
Dentro de psql, probar `UPDATE`, `DELETE` y `TRUNCATE` sobre `asistencia.marcacion`. Pruebas automáticas: `cd backend && pytest -k "ca09 or ca12"`.