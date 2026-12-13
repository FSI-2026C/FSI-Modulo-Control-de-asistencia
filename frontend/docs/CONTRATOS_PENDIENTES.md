# Contratos pendientes con el backend

El frontend se construyó a partir de las historias de usuario **HU-01** (turnos), **HU-02** (marcación) y **HU-03** (consulta). La API de Turnos ya está integrada en `main` y su flujo se probó desde la pantalla contra Django y PostgreSQL en un entorno local; el registro reproducible está en [VERIFICACION_TURNOS_API.md](VERIFICACION_TURNOS_API.md). Las APIs de marcaciones, trabajadores y sesión siguen pendientes. **No se ha comprobado el módulo completo contra el backend real.**

Este documento separa tres cosas:

1. Lo que las historias **sí** definen y el frontend respeta.
2. Lo que el frontend **tuvo que suponer** (hay que confirmarlo con backend).
3. Lo que **falta por completo** y bloquea la conexión.

Todas las suposiciones están aisladas: cuando backend confirme o cambie algo, solo se toca el archivo indicado en la columna «Dónde se corrige».

---

## 1. Lo que las historias sí definen (el frontend ya lo respeta)

| Tema | Regla | Dónde se aplica |
|---|---|---|
| Turno: tolerancia | Entero de 0 a 120 minutos | `utils/validacionTurno.ts` |
| Turno: refrigerio | Entero de 0 a 180 minutos | `utils/validacionTurno.ts` |
| Turno: nombre | No admite los caracteres `\|` `/` `\` | `utils/validacionTurno.ts` |
| Turno: horas | Salida anterior a entrada solo si el turno cruza la medianoche | `utils/validacionTurno.ts` |
| Turno: días | Siete días (1 a 7), cada uno laborable `S` o `N` | `services/api/mapeadores.ts` |
| Turno: estado | `A` activo, `I` inactivo; `DELETE` es baja lógica | `services/api/turnosApi.ts` |
| Turno: detalle | El detalle incluye los días; por eso editar pide primero el detalle | `pages/turnos/PanelTurno.tsx` |
| Marcación: datos enviados | Trabajador, tipo (`ENT`, `SAL`, `IRF`, `FRF`) y código de dispositivo | `services/api/marcacionesApi.ts` |
| Marcación: hora | La fija el servidor en UTC; el cliente **nunca** la envía | `services/api/marcacionesApi.ts` (hay una prueba que lo verifica) |
| Marcación: observación | Máximo 200 caracteres, sin `\|` `/` `\` | `utils/validacionMarcacion.ts` |
| Marcación: duplicado | Dos del mismo tipo dentro de la ventana anti-duplicado: la segunda responde 400 | `utils/errores.ts` muestra el mensaje |
| Marcación: inmutable | No se puede editar ni eliminar | Texto de la confirmación en `pages/marcar` |
| Consulta: filtros | Trabajador (RR. HH.), `desde`, `hasta` (AAAA-MM-DD) | `services/api/marcacionesApi.ts` |
| Consulta: rango | Inclusivo y en hora de Lima | `utils/validacionConsulta.ts` |
| Consulta: orden | Ascendente por fecha y hora | `TablaMarcaciones.tsx` (conserva el orden del servidor) |
| Consulta: errores | 400 (fechas faltantes, inválidas o invertidas), 403 (consultar a otro sin ser RR. HH.), 404 (trabajador inexistente) | `utils/errores.ts`, `PaginaConsulta.tsx` |

---

## 2. Contratos conocidos y suposiciones pendientes

### 2.1 Nombres de campos de Turno
La API de Turnos integrada en `main` define el siguiente contrato:

```json
{
  "id": 1,
  "empresa_id": 1,
  "nombre": "Administrativo diurno",
  "hora_entrada": "08:00:00",
  "hora_salida": "17:00:00",
  "cruza_medianoche": "N",
  "tolerancia_min": 10,
  "refrigerio_min": 60,
  "estado": "A",
  "dias": [{ "dia_semana": 1, "laborable": "S" }],
  "creado_en": "2026-03-02T14:20:00Z",
  "actualizado_en": null
}
```

- `tolerancia_min`, `refrigerio_min`, `dia_semana`, `S`/`N` y el máximo de 100 caracteres del nombre coinciden con el serializer integrado.
- El backend exige `empresa_id` al crear o editar. Hasta que la sesión aporte la empresa, el modo API requiere `VITE_PRUEBA_EMPRESA_ID` para pruebas locales. No se usa un identificador fijo en el código.
- Issue #63: el backend ya limita los turnos a la empresa de la sesión (403 si es de otra empresa). En modo api el cliente envía `X-Empresa`, `X-Trabajador`, `X-Perfil` y `X-Usuario` (ver `encabezadosDeAutenticacion()`). Sigue siendo identidad provisional: no es autenticación real.

**Dónde se corrige:** `src/types/turnos.ts` (interfaces `TurnoDto`, `TurnoEscrituraDto`) y `src/services/api/mapeadores.ts`.

### 2.2 Listado de turnos
- El backend implementa `GET /turnos/?estado=A|I|todos&empresa_id=...`; sin `estado` devuelve los activos. La interfaz usa una sola petición para cada filtro.
- El serializer devuelve los días del turno. Si una versión futura omite `dias` en el listado, la tabla muestra «No incluido en el listado».

**Dónde se corrige:** `src/services/api/turnosApi.ts`.

### 2.3 Respuesta al registrar una marcación
Se asume que `POST /marcaciones/` devuelve `201` con la marcación creada, incluyendo `fecha_hora`:

```json
{
  "id": 9,
  "trabajador": 4,
  "tipo_marcacion": "ENT",
  "fecha_hora": "2026-11-20T13:02:11Z",
  "dispositivo": "…",
  "es_manual": "N",
  "observacion": null
}
```

- Si `fecha_hora` no viene, la pantalla Marcar muestra un aviso y **no inventa una hora**.
- Se asume que `fecha_hora` es un instante con zona (`Z` o `+hh:mm`). Si llegara sin zona, el frontend lo interpreta como UTC.

**Dónde se corrige:** `src/types/marcaciones.ts` (`MarcacionDto`) y `src/services/api/mapeadores.ts`.

### 2.4 Consulta de marcaciones
- Parámetros: `trabajador_id`, `desde`, `hasta`, `page`.
- Paginación estilo DRF: `{ "count": 25, "next": "…", "previous": null, "results": [] }`. También se acepta una lista simple. Si backend usa `limit`/`offset`, se cambia en un solo lugar.
- El tamaño de página no se informa en la respuesta: el frontend lo **deduce** de la primera página para mostrar «Página 2 de 5».
- Se necesita el **nombre del trabajador** en cada fila (`trabajador_nombre`). Las historias no lo mencionan; sin él la tabla solo puede mostrar «Trabajador 3».
- Se necesita `dispositivo` como texto legible (código o nombre). Si backend devuelve un objeto, hay que ajustar el mapeador.
- Quien **no** es de RR. HH. siempre envía su propio `trabajador_id`. Para RR. HH., dejar el filtro vacío **omite** el parámetro: se asume que entonces se devuelven las marcaciones de toda su empresa. **Confirmar.**

**Dónde se corrige:** `src/services/api/marcacionesApi.ts` y `mapeadores.ts`.

### 2.4b Dispositivos y método de marcación (issues #65 y #66)
- `GET/POST /dispositivos/`, `GET/PUT/PATCH/DELETE /dispositivos/{id}/` y `GET /sedes/`. La empresa sale de la sesión: no se envía en el cuerpo. `DELETE` es baja lógica. Solo RR. HH. escribe (403 en otro caso); listar está abierto a cualquier persona identificada.
- Campos: `codigo`, `nombre`, `tipo_dispositivo` (`WEB`, `MOV`, `QRC`, `MAN`), `establecimiento_id`, `estado` y, de solo lectura, `tipo_dispositivo_nombre`, `requiere_ubicacion` (`S`/`N`), `establecimiento_nombre`, `tiene_marcaciones`.
- Pantalla Marcar: Web usa `VITE_CODIGO_DISPOSITIVO_WEB`; Móvil y QR usan el primer dispositivo **activo** de su tipo según `/dispositivos/`. Móvil envía `latitud` y `longitud` como texto con 6 decimales; QR no envía coordenadas. El QR es **simulado**: no usa la cámara.
- `tipo_dispositivo` en la respuesta de una marcación se muestra como «Método» en el resultado.

**Dónde se corrige:** `types/dispositivos.ts`, `services/api/dispositivosApi.ts`, `services/api/mapeadores.ts`.

### 2.5 Formato de errores
El error 400 por nombre de Turno duplicado se comprobó con el formato estándar de DRF y se mostró junto al campo correspondiente. Los demás errores de Turnos y los de APIs todavía pendientes deben verificarse al integrarse:

```json
{ "nombre": ["Ya existe un turno con ese nombre."] }
{ "non_field_errors": ["…"] }
{ "detail": "…" }
```

Los mensajes de 401, 403, 404, 405 y 5xx se muestran con textos propios en español, para no exponer mensajes en inglés del framework. Los mensajes del 400 sí se muestran tal cual los envía el servidor.

**Dónde se corrige:** `src/utils/errores.ts` y `CAMPO_API_A_FORMULARIO` en `pages/turnos/FormularioTurno.tsx`.

### 2.6 Desarrollo local
- En desarrollo, Vite reenvía `/api` a `VITE_API_PROXY_TARGET` (por defecto `http://localhost:8000`), así que no hace falta configurar CORS en el backend para trabajar en local.
- Si backend publica la API en otro origen (sin proxy), tendrá que habilitar CORS.

---

## 3. Lo que falta para completar la integración del módulo

| # | Qué falta | Por qué importa | Solución temporal en el frontend |
|---|---|---|---|
| 1 | **Autenticación y sesión**: cómo se identifica quién usa la pantalla | Marcar necesita el id del trabajador; Consulta necesita saber si es RR. HH. | Variables `VITE_PRUEBA_TRABAJADOR_ID`, `VITE_PRUEBA_TRABAJADOR_NOMBRE`, `VITE_PRUEBA_ES_RRHH` (solo para pruebas locales). Sin ellas, la pantalla muestra «Configuración pendiente». |
| 1a | **Empresa de la sesión** | Turnos requiere `empresa_id`; no debe elegirse un valor fijo para todos | `VITE_PRUEBA_EMPRESA_ID` solo para pruebas locales. Sin ella, Turnos muestra «Configuración pendiente». |
| 2 | **Roles**: quién puede ver/usar Turnos | El texto dice que «un responsable administra los turnos», pero no hay regla de acceso | La pantalla Turnos se muestra a todos los de la empresa (issue #63 solo aísla por empresa, no por rol). Dispositivos sí es solo de RR. HH. |
| 3 | **Código del dispositivo web** | Es dato obligatorio al marcar | `VITE_CODIGO_DISPOSITIVO_WEB`. Si está vacío, marcar falla con un mensaje claro y **no llama a la red**. |
| 4 | ~~Endpoint del catálogo de trabajadores~~ **Resuelto (issue #43):** `GET /trabajadores/` con `{ id, nombre_completo, … }`, datos SIMULADOS | El selector de RR. HH. necesita la lista | `VITE_API_RUTA_TRABAJADORES` (por defecto `/trabajadores/`). Si se deja vacía, aparece el campo «ID del trabajador (opcional)». |
| 5 | **Mecanismo de credenciales** (cookie de sesión, token…) y protección CSRF si aplica | Sin esto las peticiones reales serán rechazadas | Hay un único punto preparado: `encabezadosDeAutenticacion()` en `src/services/http/clienteHttp.ts`. **No se guardó ninguna clave ni token.** |
| 6 | Valor del **parámetro de ventana anti-duplicado** y texto del mensaje | Solo informativo | En demostración se usa 60 s (`services/demo/datosDemo.ts`). |

---

## 4. Reglas que son **solo del frontend** (no vienen de las historias)

Conviene que el equipo las confirme o las quite:

- El formulario de turno exige **al menos un día laborable**.
- Avisos no bloqueantes al editar horas: salida igual a entrada, o «cruza la medianoche» con salida posterior a la entrada.
- Longitud máxima del nombre del turno: 100 caracteres.
- Orden de las acciones de Marcar: se agruparon en «Jornada» (entrada, salida) y «Refrigerio» (inicio, fin).

---

## 5. Cómo pasar de «demostración» a la API real

1. Copia `.env.example` como `.env.local`.
2. Cambia `VITE_API_MODE=api`.
3. Para probar Turnos, configura `VITE_PRUEBA_EMPRESA_ID` con un identificador de empresa válido en el entorno de prueba. `VITE_API_PROXY_TARGET` debe apuntar al backend. Marcaciones y Consulta requieren además las demás variables `VITE_*` cuando sus APIs estén disponibles.
4. Reinicia `npm run dev` y comprueba las peticiones de Turnos en la pestaña *Red* del navegador; sigue el procedimiento de [VERIFICACION_TURNOS_API.md](VERIFICACION_TURNOS_API.md).
5. Ajusta `mapeadores.ts` y los tipos `*Dto` si algún nombre de campo difiere.

Ninguna pantalla cambia: solo la capa `src/services/`.

## 6. Alcance de la verificación

- Turnos: se verificaron en local listado, creación, edición, rechazo de nombre duplicado y baja lógica desde la pantalla con la API real. Esto no prueba autorización multiempresa ni despliegue en producción.
- Los contratos de marcaciones y trabajadores siguen sin verificar contra sus APIs reales.
- El comportamiento con autenticación real.
- Las pruebas automáticas del frontend validan el cliente HTTP con `fetch` simulado y los servicios de demostración; **no** prueban por sí solas el backend. La verificación manual de Turnos y las pruebas del backend se registran por separado.
