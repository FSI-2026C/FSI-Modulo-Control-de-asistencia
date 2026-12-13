-- =====================================================================
-- ERP FSI · Módulo Control de Asistencia · Permisos del rol de aplicación
-- ---------------------------------------------------------------------
-- HU-02 CA-09 y HU-06 CA-02: en la base de datos el rol con el que corre la
-- API solo tiene INSERT y SELECT sobre asistencia.marcacion y sobre
-- asistencia.bitacora_cambio. Este script lo
-- ejecuta el DBA / DevOps una sola vez (no forma parte de las migraciones
-- porque crear roles exige CREATEROLE). El trigger trg_marcacion_inmutable
-- (migración 0003) protege la tabla incluso para el dueño del esquema.
--
-- Uso:   psql -U postgres -d asistencia_db -v clave_app='...' -f database/03_permisos_rol_app.sql
-- Luego, en .env del backend: POSTGRES_USER=asistencia_app / POSTGRES_PASSWORD=<clave_app>
-- (las migraciones se siguen aplicando con el usuario dueño `asistencia`).
-- =====================================================================

-- psql no interpola :'clave_app' dentro de DO $$ ... $$, por eso se usa \gexec.
SELECT format('CREATE ROLE asistencia_app LOGIN PASSWORD %L', :'clave_app')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'asistencia_app')
\gexec

SELECT format('GRANT CONNECT ON DATABASE %I TO asistencia_app', current_database())
\gexec

GRANT USAGE ON SCHEMA asistencia, public TO asistencia_app;

-- Catálogos y configuración: lectura y escritura (baja lógica, nunca DELETE).
GRANT SELECT, INSERT, UPDATE ON
    asistencia.tipo_marcacion, asistencia.tipo_dispositivo,
    asistencia.estado_asistencia, asistencia.tipo_permiso,
    asistencia.dispositivo, asistencia.turno, asistencia.turno_dia
TO asistencia_app;

-- Marcación: SOLO INSERT y SELECT (evento inmutable).
GRANT SELECT, INSERT ON asistencia.marcacion TO asistencia_app;
REVOKE UPDATE, DELETE, TRUNCATE ON asistencia.marcacion FROM asistencia_app;

-- Bitácora de cambios: SOLO INSERT y SELECT (solo se inserta y se lee).
GRANT SELECT, INSERT ON asistencia.bitacora_cambio TO asistencia_app;
REVOKE UPDATE, DELETE, TRUNCATE ON asistencia.bitacora_cambio FROM asistencia_app;

-- Secuencias (ids generados por identidad).
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA asistencia TO asistencia_app;

-- Tablas provisionales de la app core y las de Django (auth, sesiones, admin):
-- se crean en el esquema por defecto del usuario que migra (public o asistencia).
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO asistencia_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO asistencia_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA asistencia TO asistencia_app;
-- …y de nuevo las excepciones: marcación y bitácora solo INSERT y SELECT.
REVOKE UPDATE, DELETE, TRUNCATE ON asistencia.marcacion FROM asistencia_app;
REVOKE UPDATE, DELETE, TRUNCATE ON asistencia.bitacora_cambio FROM asistencia_app;
