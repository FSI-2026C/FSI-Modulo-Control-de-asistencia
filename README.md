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

**Identidad provisional (hasta que Arquitectura defina el login):** el cliente envía las cabeceras
`X-Trabajador` (id del trabajador de la sesión), `X-Empresa` (empresa de la sesión), `X-Perfil: RRHH` (si es
personal de RR.HH.) y `X-Usuario` (quién hace el cambio, para la auditoría). Con usuarios de Django, el perfil
RR.HH. lo da `is_staff` o el grupo `ASISTENCIA_GRUPO_RRHH` (por defecto `RRHH`). Si llegan `X-Trabajador` y
`X-Empresa` y no coinciden con la empresa del trabajador, la petición se rechaza (403). **No es seguridad real:**
cualquiera puede enviar estas cabeceras; sirve para trabajar mientras no exista autenticación.

```bash
curl "http://localhost:8000/api/asistencia/marcaciones/?trabajador_id=1&desde=2026-11-01&hasta=2026-11-30" \
  -H "X-Trabajador: 1"
```

### Turnos solo de la empresa del usuario (issue #63)

Todos los endpoints de `/turnos/` exigen una empresa identificada (`X-Empresa` o `X-Trabajador`); sin ella
responden 403. El listado solo trae los turnos de esa empresa; ver, editar o dar de baja un turno de otra
empresa, crear un turno con otro `empresa_id` o mover un turno a otra empresa responden 403 y no cambian nada.

### HU-04 · Trabajadores y sedes (`/api/asistencia/trabajadores/`, `/sedes/`) · datos SIMULADOS (issue #43)

`GET /trabajadores/` lista los trabajadores de la empresa con sede, centro de costo, rol (`TRB`, `JEF`, `RRH`) y
jefe directo. RR.HH. ve a toda la empresa; un jefe directo ve a su equipo; los demás reciben 403. Filtros:
`activo=true|false` y `buscar` (nombre, código o documento). `GET /sedes/` lista las sedes activas.

Estos datos los publicarán Personal y Chapter Back. Mientras tanto son SIMULADOS y viven separados en
`backend/core/simulados/` (datos, feriados y cargador); el módulo los lee solo a través de
`asistencia/services/personal.py`, así que reemplazarlos es cambiar ese archivo y borrar el paquete.

### Issue #65 · Dispositivos (`/api/asistencia/dispositivos/`)

RR.HH. crea (`POST`), edita (`PUT`/`PATCH`) y da de baja (`DELETE` = baja lógica, estado `I`) los puntos de
marcación de su empresa. Cualquier persona identificada puede listarlos (`?estado=A|I|todos`, `?tipo_dispositivo=`,
`?establecimiento_id=`); la pantalla Marcar los usa para elegir el dispositivo móvil o QR. El código es único por
empresa (sin distinguir mayúsculas); con marcaciones registradas, el código y el tipo no cambian. En el frontend:
pantalla **Dispositivos** (`/dispositivos`).

### HU-06 · Jefe directo, roles y bitácora de cambios (issue #53)

`core_trabajador` tiene `rol` y `jefe_directo` (SIMULADOS, con la restricción de que nadie es su propio jefe).
`asistencia.bitacora_cambio` registra quién creó, modificó o dio de baja un turno o un dispositivo, con los valores
antes y después. **Solo permite insertar y leer:** el ORM rechaza modificar o borrar, un trigger de la base
rechaza `UPDATE`, `DELETE` y `TRUNCATE` incluso al dueño, y `database/03_permisos_rol_app.sql` deja al rol de la
aplicación solo con `INSERT` y `SELECT`. `GET /bitacora-cambios/` (solo RR.HH.) la consulta; cualquier otro
método responde 405. Verificación: `docs/verificacion-inmutabilidad-bitacora.md`.

### Issue #66 · Marcar por móvil y QR

La pantalla Marcar permite elegir el método: **Web**, **Móvil** (pide la ubicación al navegador y la envía con la
marcación) o **QR** (lectura simulada, sin cámara). Móvil y QR usan el primer dispositivo activo de su tipo.

### HU-07 · Formato de entrega para Planillas y Contabilidad (issue #58)

`docs/formato-entrega-planillas-contabilidad.md` y `docs/ejemplo-entrega-planillas-contabilidad.xlsx`.
Marcado como **SIMULADO**: pendiente de revisión con los otros módulos.

### Datos de prueba

Los catálogos (`tipo_marcacion`, `tipo_dispositivo`, `estado_asistencia`, `tipo_permiso`) se cargan con
`python manage.py migrate`. Todo lo demás es **SIMULADO**:

```bash
cd backend
python manage.py cargar_datos_externos_simulados   # roles, sedes, centros de costo, 10 trabajadores y jefe directo (HU-04)
python manage.py cargar_datos_prueba               # lo anterior + dispositivos WEB-01, MOV-01 y QR-01; equivalente SQL: database/02_datos_prueba.sql
python manage.py cargar_mes_simulado               # HU-05: un mes de marcaciones (por defecto 2026-10)
python manage.py cargar_mes_simulado --mes 2026-09 --semilla 7
```

`cargar_mes_simulado` funciona desde una base recién migrada (crea lo que necesita) y es idempotente: un mes ya
cargado no se vuelve a cargar, porque las marcaciones son inmutables. Genera puntualidad, tardanzas, faltas,
feriados (calendario simulado) y turnos nocturnos que cruzan la medianoche; solo acepta meses cerrados.
Las reglas del generador están en `backend/asistencia/simulados/generador.py`.

`database/03_permisos_rol_app.sql` crea el rol `asistencia_app` con solo INSERT y SELECT sobre `marcacion` y
`bitacora_cambio` (lo ejecuta el DBA; las migraciones siguen corriendo con el usuario dueño).

### Pruebas

```bash
cd backend
pytest            # requiere PostgreSQL levantado (docker compose up -d)
```
