# FSI — Control de Asistencia

Módulo de Control de Asistencia del ERP académico (Fundamentos de Sistemas de Información, UNSA). Registra marcaciones, consolida la asistencia diaria y entrega datos a Planillas y Contabilidad.

## Tecnologías
- Backend: Python + Django REST Framework
- Frontend: React + Vite + TypeScript
- Base de datos: PostgreSQL 16 (Docker)
- Estilos: Tailwind CSS

## Estructura
- `backend/`: API (Django REST Framework)
- `frontend/`: aplicación web (React + Vite)
- `database/`: scripts SQL (estructura y datos de prueba)
- `docs/`: informe, diccionario de datos y arquitectura
- `.github/`: plantillas de Pull Request

## Cómo levantar el proyecto
1. Copia `.env.example` a `.env` y completa los valores:
   ```bash
   cp .env.example .env   # Windows: copy .env.example .env
   ```
2. Levanta la base de datos PostgreSQL 16 con Docker:
   ```bash
   docker compose up -d
   ```
3. Backend:
   ```bash
   cd backend
   python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py runserver    # http://localhost:8000
   ```
4. Frontend:
   ```bash
   cd frontend
   npm install
   npm run dev    # http://localhost:5173
   ```

> El frontend arranca en modo demostración. La API de **Turnos** ya está integrada y se puede probar con `VITE_API_MODE=api` y `VITE_PRUEBA_EMPRESA_ID=1` en `frontend/.env.local`. Consulta [la verificación de Turnos](frontend/docs/VERIFICACION_TURNOS_API.md) para reproducir el flujo. Las APIs de marcaciones, trabajadores y sesión siguen pendientes; consulta también [los contratos pendientes](frontend/docs/CONTRATOS_PENDIENTES.md).

## API disponible

Documentación interactiva (Swagger): `http://localhost:8000/api/docs/`

### HU-01 · Turnos (`/api/asistencia/turnos/`)

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/asistencia/turnos/` | Lista turnos activos. Filtros: `?estado=A\|I\|todos`, `?empresa_id=1` |
| POST | `/api/asistencia/turnos/` | Crea un turno con sus días (`dias: [{dia_semana, laborable}]`) |
| GET | `/api/asistencia/turnos/{id}/` | Detalle del turno con sus días |
| PUT / PATCH | `/api/asistencia/turnos/{id}/` | Edita el turno (actualiza `actualizado_en/por`) |
| DELETE | `/api/asistencia/turnos/{id}/` | Baja lógica: `estado = I`, no se borra de la BD |

Mientras no exista autenticación, el usuario de auditoría (`creado_por`, `actualizado_por`)
se toma de la cabecera `X-Usuario`; si no se envía se registra `sistema`.

```bash
curl -X POST http://localhost:8000/api/asistencia/turnos/ \
  -H "Content-Type: application/json" -H "X-Usuario: rrhh.ana" \
  -d '{"empresa_id":1,"nombre":"Mañana","hora_entrada":"08:00","hora_salida":"17:00",
       "tolerancia_min":10,"refrigerio_min":60,"cruza_medianoche":"N",
       "dias":[{"dia_semana":1,"laborable":"S"},{"dia_semana":6,"laborable":"N"}]}'
```

### HU-02 · Marcaciones (`/api/asistencia/marcaciones/`)

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/asistencia/marcaciones/` | Registra una marcación (201). Contrato mínimo: `trabajador`, `tipo_marcacion` (ENT, SAL, IRF, FRF) y `dispositivo` (código). La hora la fija el servidor |
| GET | `/api/asistencia/marcaciones/{id}/` | Detalle de una marcación |
| PUT / PATCH / DELETE | `/api/asistencia/marcaciones/{id}/` | **405**: la marcación es inmutable (también en la BD: trigger + solo INSERT/SELECT) |

Reglas (400 con mensaje legible): tipo o dispositivo inexistente o inactivo; observación con `| / \` o de más
de 200 caracteres; coordenadas fuera de rango, latitud sin longitud o coordenadas en un dispositivo que no es
móvil; `es_manual = S` (Sprint 1); trabajador inexistente, inactivo o fuera de su vínculo laboral; dos
marcaciones del mismo tipo dentro de la ventana anti-duplicado (`ASISTENCIA_VENTANA_ANTIDUPLICADO_SEG`,
120 s por defecto). En el método web se guarda la IP de origen.

```bash
curl -X POST http://localhost:8000/api/asistencia/marcaciones/ \
  -H "Content-Type: application/json" -H "X-Usuario: ana.quispe" \
  -d '{"trabajador":1,"tipo_marcacion":"ENT","dispositivo":"WEB-01"}'
```

### HU-03 · Consulta de marcaciones (`GET /api/asistencia/marcaciones/`)

| Parámetro | Descripción |
|---|---|
| `desde`, `hasta` | Obligatorios, `AAAA-MM-DD`, rango inclusivo en hora de Lima |
| `trabajador_id` | Trabajador a consultar. Un trabajador solo puede consultarse a sí mismo (403 si pide a otro); RR.HH. puede omitirlo para ver toda su empresa |
| `empresa_id` | Solo RR.HH., cuando no se indica `trabajador_id` |
| `page`, `page_size` | Paginación (50 por página por defecto, `ASISTENCIA_TAMANO_PAGINA`) |

Respuesta `{ "count", "next", "previous", "results": [...] }` ordenada por `fecha_hora` ascendente; 400 si faltan
parámetros, la fecha es inválida o `desde > hasta`; 404 si el trabajador no existe; 403 sin permiso.

**Identidad provisional (hasta que Arquitectura defina el login):** el cliente envía `X-Trabajador` (id del
trabajador de la sesión) y, si corresponde, `X-Perfil: RRHH`. Con usuarios de Django, el perfil RR.HH. lo da
`is_staff` o el grupo `ASISTENCIA_GRUPO_RRHH` (por defecto `RRHH`).

```bash
curl "http://localhost:8000/api/asistencia/marcaciones/?trabajador_id=1&desde=2026-11-01&hasta=2026-11-30" \
  -H "X-Trabajador: 1"
```

### Datos de prueba

Los catálogos (`tipo_marcacion`, `tipo_dispositivo`, `estado_asistencia`, `tipo_permiso`) se cargan con
`python manage.py migrate`. Para la demo del sprint (sede, trabajadores T0001/T0002 y dispositivos
`WEB-01`, `MOV-01`, `QR-01` de la empresa 1):

```bash
cd backend
python manage.py cargar_datos_prueba        # equivalente SQL: database/02_datos_prueba.sql
```

`database/03_permisos_rol_app.sql` crea el rol `asistencia_app` con solo INSERT y SELECT sobre `marcacion`
(lo ejecuta el DBA; las migraciones siguen corriendo con el usuario dueño).

### Pruebas

```bash
cd backend
pytest            # requiere PostgreSQL levantado (docker compose up -d)
```

## HU-04 a HU-07 · Integraciones simuladas y administración

- `GET /api/asistencia/trabajadores/` lista trabajadores activos de la empresa identificada por `X-Empresa-ID`.
- `/api/asistencia/dispositivos/` permite a RR. HH. listar, crear, editar y dar de baja lógicamente puntos de marcación. Requiere `X-Perfil: RRHH` (o usuario Django `is_staff`) y `X-Empresa-ID`.
- `/api/asistencia/bitacora-cambios/` es de solo lectura. La escritura se realiza mediante `asistencia.services.auditoria.registrar_cambio`; la base de datos rechaza UPDATE y DELETE.
- `core/datos_simulados.py` concentra sedes, centros de costo, trabajadores, roles y jerarquía provisional. Se reemplaza al integrar Personal/Organización.
- `python manage.py cargar_mes_simulado --empresa 1 --anio 2026 --mes 11` genera un mes demostrativo idempotente con estados PRE, TAR, FAL, FER y DES, y turnos diurno/nocturno.
- El contrato de Planillas/Contabilidad y el Excel de ejemplo están en `docs/planillas/`; ambos están marcados **SIMULADO**, pendientes de revisión de los módulos consumidores.

**Identidad multiempresa provisional:** hasta integrar autenticación, el backend usa `X-Empresa-ID` como contexto de empresa para Turnos, Trabajadores, Dispositivos y Bitácora. En producción este valor debe ser derivado del usuario autenticado en el servidor; no debe confiarse en un encabezado que el cliente pueda modificar.

Para modo API en frontend, configura `VITE_API_MODE=api`, `VITE_PRUEBA_EMPRESA_ID=1`, `VITE_PRUEBA_ES_RRHH=true`, `VITE_PRUEBA_TRABAJADOR_ID=1` y `VITE_CODIGO_DISPOSITIVO_WEB=WEB-01` en `.env.local`.
