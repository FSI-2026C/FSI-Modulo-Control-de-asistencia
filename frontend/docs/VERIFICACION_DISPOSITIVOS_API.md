# Verificación de Dispositivos y Marcar (móvil/QR) en modo API (issues #65 y #66)

**Fecha:** 12/12/2026 · Se ejecutaron los **servicios reales del frontend** (`src/services/api/*`, modo `api`) contra el backend
local (`python manage.py runserver`, PostgreSQL 16, mes simulado cargado). No se abrió un navegador: lo que se verificó es la
capa de servicios y el contrato, no el dibujo de las pantallas.

## Cómo repetirlo
1. Backend: `python manage.py migrate && python manage.py cargar_mes_simulado && python manage.py runserver`.
2. Frontend (`.env.local`): `VITE_API_MODE=api`, `VITE_CODIGO_DISPOSITIVO_WEB=WEB-01`, `VITE_PRUEBA_EMPRESA_ID=1`,
   `VITE_PRUEBA_TRABAJADOR_ID=9` (RR. HH. simulada) y `VITE_PRUEBA_ES_RRHH=true`. Con `npm run dev` las peticiones `/api` van al backend por el proxy de Vite.
3. Abrir `/dispositivos` (RR. HH.) y `/marcar` (cualquier trabajador).

## Qué se comprobó
| Comprobación | Resultado |
|---|---|
| RR. HH. lista los 10 trabajadores simulados (`GET /trabajadores/`) | Correcto |
| RR. HH. crea un dispositivo QR (201), lo edita (200), un código repetido en minúsculas se rechaza (400), lo da de baja (204) y aparece solo en `?estado=I` | Correcto |
| Un trabajador sin perfil de RR. HH. recibe 403 al crear dispositivos y al listar trabajadores, pero puede listar dispositivos | Correcto |
| Marcar por móvil con ubicación (`MOV-01`, 6 decimales) y por QR (`QR-01`) queda registrado con su método | Correcto |
| Turnos: la empresa 1 ve sus turnos; la empresa 2 ve una lista vacía | Correcto |

## Pendiente / no verificado
- Probar las pantallas en un navegador real, en especial el permiso de ubicación del método móvil (`navigator.geolocation` solo funciona en `https` o `localhost`).
- Las pruebas automáticas del frontend cubren validación, servicios y mapeadores (`npm test`); no hay pruebas de componentes.
