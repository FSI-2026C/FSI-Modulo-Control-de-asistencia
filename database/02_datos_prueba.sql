-- =====================================================================
-- ERP FSI · Módulo Control de Asistencia · Datos de prueba SIMULADOS
-- ---------------------------------------------------------------------
-- Equivalente SQL de:  python manage.py cargar_datos_prueba
-- Requiere 01_estructura.sql (o `python manage.py migrate`) aplicado.
-- TODO lo de este archivo es SIMULADO (no son personas ni sedes reales):
-- sedes, centros de costo, roles, trabajadores y jerarquía de jefes
-- (backend/core/simulados/datos.py) más los dispositivos de la demo.
-- Los catálogos (E5Z_*) también los carga la migración 0002; aquí se repiten
-- para poder preparar una base solo con SQL (01 + 02 + 03).
-- El mes de marcaciones SIMULADO se carga solo con el comando:
--     python manage.py cargar_mes_simulado
-- Idempotente: usa ON CONFLICT DO NOTHING.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- Catálogos (equivalente a la migración 0002)
-- ---------------------------------------------------------------------
INSERT INTO asistencia.tipo_marcacion (creado_en, creado_por, codigo, descripcion, estado)
VALUES
    (now(), 'datos_prueba', 'ENT', 'Entrada', 'A'),
    (now(), 'datos_prueba', 'SAL', 'Salida', 'A'),
    (now(), 'datos_prueba', 'IRF', 'Inicio de refrigerio', 'A'),
    (now(), 'datos_prueba', 'FRF', 'Fin de refrigerio', 'A')
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO asistencia.tipo_dispositivo (creado_en, creado_por, codigo, descripcion, requiere_ubicacion, estado)
VALUES
    (now(), 'datos_prueba', 'WEB', 'Aplicación web', 'N', 'A'),
    (now(), 'datos_prueba', 'MOV', 'Aplicación móvil', 'S', 'A'),
    (now(), 'datos_prueba', 'QRC', 'Código QR', 'N', 'A'),
    (now(), 'datos_prueba', 'MAN', 'Registro manual', 'N', 'A'),
    (now(), 'datos_prueba', 'BIO', 'Biométrico (facial o huella)', 'N', 'I')
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO asistencia.estado_asistencia (creado_en, creado_por, codigo, descripcion, cuenta_trabajado, cuenta_falta, estado)
VALUES
    (now(), 'datos_prueba', 'PRE', 'Presente', 'S', 'N', 'A'),
    (now(), 'datos_prueba', 'TAR', 'Tardanza', 'S', 'N', 'A'),
    (now(), 'datos_prueba', 'FAL', 'Falta', 'N', 'S', 'A'),
    (now(), 'datos_prueba', 'FJU', 'Falta justificada', 'N', 'N', 'A'),
    (now(), 'datos_prueba', 'PER', 'Permiso', 'N', 'N', 'A'),
    (now(), 'datos_prueba', 'VAC', 'Vacaciones', 'N', 'N', 'A'),
    (now(), 'datos_prueba', 'DME', 'Descanso médico', 'N', 'N', 'A'),
    (now(), 'datos_prueba', 'FER', 'Feriado', 'N', 'N', 'A'),
    (now(), 'datos_prueba', 'DES', 'Descanso', 'N', 'N', 'A')
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO asistencia.tipo_permiso (creado_en, creado_por, codigo, descripcion, con_goce, requiere_sustento, estado_resultante, estado)
VALUES
    (now(), 'datos_prueba', 'PCG', 'Permiso con goce de haber', 'S', 'N', 'PER', 'A'),
    (now(), 'datos_prueba', 'PSG', 'Permiso sin goce de haber', 'N', 'N', 'PER', 'A'),
    (now(), 'datos_prueba', 'VAC', 'Vacaciones', 'S', 'N', 'VAC', 'A'),
    (now(), 'datos_prueba', 'DME', 'Descanso médico', 'S', 'S', 'DME', 'A'),
    (now(), 'datos_prueba', 'JUS', 'Justificación de falta', 'N', 'S', 'FJU', 'A'),
    (now(), 'datos_prueba', 'LIC', 'Licencia', 'N', 'S', 'PER', 'A')
ON CONFLICT (codigo) DO NOTHING;

-- Las tablas provisionales de la app core de Django se crean sin esquema
-- explícito: quedan en el esquema por defecto del usuario (search_path).
SET search_path TO asistencia, public;

-- Roles (core.rol la publica Personal).
INSERT INTO core_rol (id, codigo, nombre, activo) VALUES
    (1, 'TRB', 'Trabajador', TRUE),
    (2, 'JEF', 'Jefe directo', TRUE),
    (3, 'RRH', 'Personal de RR.HH.', TRUE)
ON CONFLICT (id) DO NOTHING;

-- Sedes provisionales (core.establecimiento la publica Chapter Back).
INSERT INTO core_establecimiento (id, codigo_anexo, nombre, direccion, activo) VALUES
    (1, '0000', 'Sede principal', 'Arequipa', TRUE),
    (2, '0001', 'Sede Cayma', 'Cayma, Arequipa', TRUE),
    (3, '0002', 'Sede Mollendo', 'Mollendo, Arequipa', TRUE)
ON CONFLICT (id) DO NOTHING;

-- Centros de costo provisionales.
INSERT INTO core_centrocosto (id, codigo, descripcion, activo) VALUES
    (1, 'CC-ADM', 'Administración', TRUE),
    (2, 'CC-OPE', 'Operaciones', TRUE),
    (3, 'CC-COM', 'Comercial', TRUE)
ON CONFLICT (id) DO NOTHING;

-- Trabajadores provisionales (core.trabajador la publica Personal), empresa 1.
INSERT INTO core_trabajador
    (id, empresa_id, codigo, tipo_documento, numero_documento, apellidos_nombres,
     fecha_ingreso, fecha_cese, establecimiento_id, centro_costo_id, rol_id, activo)
VALUES
    (1, 1, 'T0001', '1', '12345678', 'QUISPE MAMANI, ANA', DATE '2024-01-02', NULL, 1, 1, 1, TRUE),
    (2, 1, 'T0002', '1', '87654321', 'ROJAS PAZ, LUIS', DATE '2025-03-01', NULL, 1, 1, 1, TRUE),
    (3, 1, 'T0003', '1', '40111222', 'FLORES PAREDES, LUCIA', DATE '2024-06-17', NULL, 1, 1, 1, TRUE),
    (4, 1, 'T0004', '1', '40222333', 'MAMANI CONDORI, CARLOS', DATE '2022-02-07', NULL, 1, 1, 2, TRUE),
    (5, 1, 'T0005', '1', '40333444', 'RAMIREZ SALAS, JORGE', DATE '2023-09-04', NULL, 2, 2, 1, TRUE),
    (6, 1, 'T0006', '1', '40444555', 'CHOQUE APAZA, MARIELA', DATE '2021-11-15', NULL, 2, 2, 2, TRUE),
    (7, 1, 'T0007', '1', '40555666', 'HUAMAN LAZO, DIEGO', DATE '2025-01-13', NULL, 2, 2, 1, TRUE),
    (8, 1, 'T0008', '1', '40666777', 'SALAS TICONA, ROBERTO', DATE '2020-03-02', NULL, 1, 1, 2, TRUE),
    (9, 1, 'T0009', '1', '40777888', 'MENDOZA VERA, CARLA', DATE '2023-04-03', NULL, 1, 1, 3, TRUE),
    (10, 1, 'T0010', '1', '40888999', 'PAREDES QUISPE, ELENA', DATE '2024-08-19', NULL, 3, 3, 1, TRUE)
ON CONFLICT (id) DO NOTHING;

-- Jerarquía SIMULADA: jefe directo de cada trabajador (solo si aún no tiene).
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0004')
 WHERE empresa_id = 1 AND codigo = 'T0001' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0004')
 WHERE empresa_id = 1 AND codigo = 'T0002' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0004')
 WHERE empresa_id = 1 AND codigo = 'T0003' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0008')
 WHERE empresa_id = 1 AND codigo = 'T0004' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0006')
 WHERE empresa_id = 1 AND codigo = 'T0005' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0008')
 WHERE empresa_id = 1 AND codigo = 'T0006' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0006')
 WHERE empresa_id = 1 AND codigo = 'T0007' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0008')
 WHERE empresa_id = 1 AND codigo = 'T0009' AND jefe_directo_id IS NULL;
UPDATE core_trabajador SET jefe_directo_id = (SELECT id FROM core_trabajador WHERE empresa_id = 1 AND codigo = 'T0004')
 WHERE empresa_id = 1 AND codigo = 'T0010' AND jefe_directo_id IS NULL;

-- Dispositivos de la empresa 1 (código único por empresa; es lo que envía el cliente).
INSERT INTO asistencia.dispositivo
    (empresa_id, establecimiento_id, tipo_dispositivo, codigo, nombre, estado, creado_en, creado_por)
VALUES
    (1, 1, 'WEB', 'WEB-01', 'Portal web de asistencia', 'A', now(), 'datos_prueba'),
    (1, 1, 'MOV', 'MOV-01', 'Aplicación móvil',          'A', now(), 'datos_prueba'),
    (1, 1, 'QRC', 'QR-01',  'Lector QR sede principal',  'A', now(), 'datos_prueba')
ON CONFLICT ON CONSTRAINT uq_dispositivo_empresa_codigo DO NOTHING;

-- Ajusta las secuencias si se insertaron ids explícitos.
SELECT setval(pg_get_serial_sequence('core_rol', 'id'), (SELECT MAX(id) FROM core_rol));
SELECT setval(pg_get_serial_sequence('core_establecimiento', 'id'), (SELECT MAX(id) FROM core_establecimiento));
SELECT setval(pg_get_serial_sequence('core_centrocosto', 'id'), (SELECT MAX(id) FROM core_centrocosto));
SELECT setval(pg_get_serial_sequence('core_trabajador', 'id'), (SELECT MAX(id) FROM core_trabajador));

COMMIT;
