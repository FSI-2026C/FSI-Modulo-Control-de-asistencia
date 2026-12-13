-- =====================================================================
-- ERP FSI · Módulo Control de Asistencia · Permisos del rol de aplicación
-- ---------------------------------------------------------------------
-- HU-02 CA-09: en la base de datos el rol con el que corre la API solo
-- tiene INSERT y SELECT sobre asistencia.marcacion. Este script lo
-- ejecuta el DBA / DevOps una sola vez (no forma parte de las migraciones
-- porque crear roles exige CREATEROLE). El trigger trg_marcacion_inmutable
-- (migración 0003) protege la tabla incluso para el dueño del esquema.
--
-- Uso:   psql -U postgres -d asistencia_db -v clave_app='...' -f database/03_permisos_rol_app.sql
-- Luego, en .env del backend: POSTGRES_USER=asistencia_app / POSTGRES_PASSWORD=<clave_app>
-- (las migraciones se siguen aplicando con el usuario dueño `asistencia`).
-- =====================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'asistencia_app') THEN
        EXECUTE format('CREATE ROLE asistencia_app LOGIN PASSWORD %L', :'clave_app');
    END IF;
END
$$;

GRANT CONNECT ON DATABASE asistencia_db TO asistencia_app;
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

-- Secuencias (ids generados por identidad).
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA asistencia TO asistencia_app;

-- Tablas provisionales de la app core y las de Django (auth, sesiones, admin):
-- se crean en el esquema por defecto del usuario que migra (public o asistencia).
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO asistencia_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO asistencia_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA asistencia TO asistencia_app;
-- …y de nuevo la excepción: marcación solo INSERT y SELECT.
REVOKE UPDATE, DELETE, TRUNCATE ON asistencia.marcacion FROM asistencia_app;


-- HU-06: bitácora de cambios: únicamente inserción y lectura.
GRANT SELECT, INSERT ON public.bitacora_cambio TO asistencia_app;
REVOKE UPDATE, DELETE, TRUNCATE ON public.bitacora_cambio FROM asistencia_app;
GRANT USAGE, SELECT ON SEQUENCE public.bitacora_cambio_id_seq TO asistencia_app;
