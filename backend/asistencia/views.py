"""Vistas del módulo Control de Asistencia.

- HU-01 · Turnos: CRUD con baja lógica.
- HU-02 · Marcaciones: solo POST (y lectura); PUT, PATCH y DELETE responden 405.

Las vistas solo orquestan la petición: validan con el serializer y delegan
las reglas de negocio a `asistencia.services`.
"""
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from django.db.models import Exists, OuterRef

from asistencia.models import BitacoraCambio, Dispositivo, Estado, Marcacion, Turno
from asistencia.paginacion import PaginacionMarcaciones
from asistencia.serializers import (
    BitacoraCambioSerializer,
    DispositivoSerializer,
    MarcacionSerializer,
    SedeSerializer,
    TrabajadorSerializer,
    TurnoSerializer,
)
from asistencia.services import acceso as servicio_acceso
from asistencia.services import bitacora as servicio_bitacora
from asistencia.services import consulta as servicio_consulta
from asistencia.services import dispositivos as servicio_dispositivos
from asistencia.services import personal as servicio_personal
from asistencia.services import turnos as servicio_turnos
from asistencia.services.auditoria import obtener_actor, obtener_ip_origen
from asistencia.services.perfil import obtener_perfil
from core.models import Trabajador

FILTRO_ESTADO_TODOS = "todos"
VALORES_FILTRO_ESTADO = (Estado.ACTIVO.value, Estado.INACTIVO.value, FILTRO_ESTADO_TODOS)

EJEMPLO_PETICION = OpenApiExample(
    "Turno Mañana (lunes a viernes)",
    summary="Crear turno de mañana",
    description="Entrada 08:00, salida 17:00, 10 min de tolerancia, 60 min de refrigerio.",
    value={
        "empresa_id": 1,
        "nombre": "Mañana",
        "hora_entrada": "08:00",
        "hora_salida": "17:00",
        "tolerancia_min": 10,
        "refrigerio_min": 60,
        "cruza_medianoche": "N",
        "dias": [
            {"dia_semana": 1, "laborable": "S"},
            {"dia_semana": 2, "laborable": "S"},
            {"dia_semana": 3, "laborable": "S"},
            {"dia_semana": 4, "laborable": "S"},
            {"dia_semana": 5, "laborable": "S"},
            {"dia_semana": 6, "laborable": "N"},
            {"dia_semana": 7, "laborable": "N"},
        ],
    },
    request_only=True,
)

EJEMPLO_PETICION_NOCHE = OpenApiExample(
    "Turno Noche (cruza medianoche)",
    summary="Crear turno nocturno 22:00 a 06:00",
    value={
        "empresa_id": 1,
        "nombre": "Noche",
        "hora_entrada": "22:00",
        "hora_salida": "06:00",
        "tolerancia_min": 10,
        "refrigerio_min": 45,
        "cruza_medianoche": "S",
        "dias": [{"dia_semana": d, "laborable": "S"} for d in range(1, 6)],
    },
    request_only=True,
)

EJEMPLO_RESPUESTA = OpenApiExample(
    "Turno creado",
    value={
        "id": 1,
        "empresa_id": 1,
        "nombre": "Mañana",
        "hora_entrada": "08:00",
        "hora_salida": "17:00",
        "tolerancia_min": 10,
        "refrigerio_min": 60,
        "cruza_medianoche": "N",
        "estado": "A",
        "dias": [
            {"id": 1, "dia_semana": 1, "laborable": "S"},
            {"id": 2, "dia_semana": 2, "laborable": "S"},
            {"id": 3, "dia_semana": 3, "laborable": "S"},
            {"id": 4, "dia_semana": 4, "laborable": "S"},
            {"id": 5, "dia_semana": 5, "laborable": "S"},
            {"id": 6, "dia_semana": 6, "laborable": "N"},
            {"id": 7, "dia_semana": 7, "laborable": "N"},
        ],
        "creado_en": "2026-11-22T09:15:00-05:00",
        "creado_por": "rrhh.ana",
        "actualizado_en": None,
        "actualizado_por": None,
    },
    response_only=True,
)

EJEMPLO_ERROR_400 = OpenApiExample(
    "Errores de validación",
    value={
        "nombre": ["Ya existe un turno con el nombre «Mañana» en la empresa 1."],
        "hora_salida": [
            "La hora de salida debe ser posterior a la hora de entrada. "
            "Si el turno termina al día siguiente, envíe cruza_medianoche = S."
        ],
        "tolerancia_min": ["Asegúrese de que este valor es menor o igual a 120."],
        "dias": ["El día de la semana no puede repetirse en el mismo turno: 1 (lunes)."],
    },
    response_only=True,
    status_codes=["400"],
)

PARAMETRO_ESTADO = OpenApiParameter(
    name="estado",
    type=str,
    location=OpenApiParameter.QUERY,
    enum=list(VALORES_FILTRO_ESTADO),
    description=(
        "Filtra por estado del turno. `A` = activos (por defecto), "
        "`I` = dados de baja, `todos` = ambos."
    ),
    required=False,
)

PARAMETRO_EMPRESA = OpenApiParameter(
    name="empresa_id",
    type=int,
    location=OpenApiParameter.QUERY,
    description="Devuelve solo los turnos de esa empresa.",
    required=False,
)


@extend_schema_view(
    list=extend_schema(
        summary="Listar turnos",
        description=(
            "Lista los turnos de **la empresa de la sesión**. Por defecto solo devuelve los **activos** "
            "(estado A); los dados de baja se consultan con `?estado=I` o `?estado=todos` (CA-07, CA-08).\n\n"
            "Seguridad (#63): la empresa sale de la sesión (cabeceras provisionales `X-Trabajador` o "
            "`X-Empresa`). Sin empresa identificada, o pidiendo `empresa_id` de otra empresa, responde 403. "
            "Detalle, edición y baja de un turno de otra empresa también responden 403."
        ),
        parameters=[PARAMETRO_ESTADO, PARAMETRO_EMPRESA],
        responses={200: TurnoSerializer(many=True), 400: OpenApiResponse(description="Filtro inválido")},
        tags=["Turnos"],
    ),
    create=extend_schema(
        summary="Crear turno",
        description=(
            "Crea un turno con sus días. El turno queda activo (estado A) con `creado_en` "
            "y `creado_por` completos (CA-01). Reglas: nombre único por empresa y sin `| / \\` "
            "(CA-02, CA-09); si `hora_salida` es anterior a `hora_entrada` debe enviarse "
            "`cruza_medianoche = S` (CA-03); tolerancia 0-120 y refrigerio 0-180 (CA-04); "
            "días 1 = lunes … 7 = domingo sin repetir y con al menos un día laborable (CA-05, #62).\n\n"
            "Mientras no haya autenticación, el actor de auditoría se toma de la cabecera "
            "`X-Usuario`; si falta se registra `sistema`."
        ),
        examples=[EJEMPLO_PETICION, EJEMPLO_PETICION_NOCHE, EJEMPLO_RESPUESTA, EJEMPLO_ERROR_400],
        responses={201: TurnoSerializer, 400: OpenApiResponse(description="Datos inválidos")},
        tags=["Turnos"],
    ),
    retrieve=extend_schema(
        summary="Detalle de un turno",
        description="Devuelve el turno (activo o inactivo) con sus días vigentes (CA-08).",
        examples=[EJEMPLO_RESPUESTA],
        tags=["Turnos"],
    ),
    update=extend_schema(
        summary="Editar turno (completo)",
        description=(
            "Reemplaza todos los campos de un turno activo (un turno dado de baja no puede editarse, #62). "
            "Los días quedan exactamente como la lista recibida (con al menos un día laborable; "
            "los que ya no vienen pasan a estado I). Actualiza `actualizado_en` y `actualizado_por`; "
            "el `id` no cambia (CA-06)."
        ),
        examples=[EJEMPLO_PETICION, EJEMPLO_RESPUESTA, EJEMPLO_ERROR_400],
        tags=["Turnos"],
    ),
    partial_update=extend_schema(
        summary="Editar turno (parcial)",
        description=(
            "Modifica solo los campos enviados sobre un turno activo (un turno dado de baja responde 400, #62). "
            "Actualiza `actualizado_en` y `actualizado_por` (CA-06)."
        ),
        examples=[
            OpenApiExample(
                "Cambiar tolerancia",
                value={"tolerancia_min": 15},
                request_only=True,
            ),
            EJEMPLO_RESPUESTA,
        ],
        tags=["Turnos"],
    ),
    destroy=extend_schema(
        summary="Dar de baja un turno (baja lógica)",
        description=(
            "No borra el registro: cambia `estado` a I. El turno deja de aparecer en el listado "
            "por defecto y no puede asignarse a nuevos trabajadores (CA-07). "
            "Si ya estaba dado de baja, la operación es idempotente."
        ),
        responses={204: OpenApiResponse(description="Turno dado de baja")},
        tags=["Turnos"],
    ),
)
class TurnoViewSet(viewsets.ModelViewSet):
    """CRUD de turnos con baja lógica. Endpoints: /api/asistencia/turnos/."""

    serializer_class = TurnoSerializer
    queryset = Turno.objects.all().prefetch_related("dias")
    pagination_class = None
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    # ------------------------------------------------------------------
    # Seguridad (issue #63): solo turnos de la empresa de la sesión
    # ------------------------------------------------------------------
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.empresa_sesion = servicio_acceso.empresa_de_la_sesion(obtener_perfil(request))

    def get_object(self):
        turno = super().get_object()
        servicio_acceso.verificar_misma_empresa(turno.empresa_id, self.empresa_sesion, "turno")
        return turno

    def _verificar_empresa_del_cuerpo(self, serializer):
        empresa = serializer.validated_data.get("empresa_id")
        if empresa is not None:
            servicio_acceso.verificar_misma_empresa(empresa, self.empresa_sesion, "turno")

    # ------------------------------------------------------------------
    # Consulta
    # ------------------------------------------------------------------
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            # Detalle, edición y baja operan sobre cualquier turno, activo o no
            # (get_object rechaza los de otra empresa).
            return queryset

        estado = (self.request.query_params.get("estado") or Estado.ACTIVO.value).strip()
        if estado.lower() == FILTRO_ESTADO_TODOS:
            estado = FILTRO_ESTADO_TODOS
        else:
            estado = estado.upper()
        if estado not in VALORES_FILTRO_ESTADO:
            raise ValidationError(
                {"estado": ["Valor inválido. Use A (activos), I (inactivos) o todos."]}
            )
        if estado != FILTRO_ESTADO_TODOS:
            queryset = queryset.filter(estado=estado)

        empresa_id = self.request.query_params.get("empresa_id")
        if empresa_id not in (None, ""):
            if not empresa_id.isdigit():
                raise ValidationError({"empresa_id": ["Debe ser un número entero positivo."]})
            servicio_acceso.verificar_misma_empresa(int(empresa_id), self.empresa_sesion, "turno")

        return queryset.filter(empresa_id=self.empresa_sesion).order_by("nombre")

    # ------------------------------------------------------------------
    # Escritura (el actor de auditoría viaja al serializer)
    # ------------------------------------------------------------------
    def perform_create(self, serializer):
        self._verificar_empresa_del_cuerpo(serializer)
        serializer.save(actor=obtener_actor(self.request))

    def perform_update(self, serializer):
        self._verificar_empresa_del_cuerpo(serializer)
        serializer.save(actor=obtener_actor(self.request))

    def destroy(self, request, *args, **kwargs):
        turno = self.get_object()
        servicio_turnos.dar_de_baja_turno(turno, obtener_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


# ======================================================================
# HU-02 · Marcaciones
# ======================================================================
EJEMPLO_MARCACION_PETICION = OpenApiExample(
    "Marcar entrada desde la web",
    summary="Contrato mínimo: trabajador, tipo y código de dispositivo",
    description="La fecha y hora NO se envían: las fija el servidor (CA-02).",
    value={"trabajador": 1, "tipo_marcacion": "ENT", "dispositivo": "WEB-01"},
    request_only=True,
)

EJEMPLO_MARCACION_MOVIL = OpenApiExample(
    "Marcar salida desde el móvil con coordenadas",
    value={
        "trabajador": 1,
        "tipo_marcacion": "SAL",
        "dispositivo": "MOV-01",
        "latitud": -16.409047,
        "longitud": -71.537451,
        "observacion": "Salida desde obra",
    },
    request_only=True,
)

EJEMPLO_MARCACION_RESPUESTA = OpenApiExample(
    "Marcación registrada",
    value={
        "id": 9,
        "empresa_id": 1,
        "trabajador": 1,
        "trabajador_nombre": "QUISPE MAMANI, ANA",
        "tipo_marcacion": "ENT",
        "fecha_hora": "2026-11-29T08:02:11.483201-05:00",
        "dispositivo": "WEB-01",
        "dispositivo_nombre": "Portal web",
        "tipo_dispositivo": "WEB",
        "es_manual": "N",
        "observacion": None,
        "latitud": None,
        "longitud": None,
        "ip_origen": "190.236.10.4",
        "creado_en": "2026-11-29T08:02:11.483201-05:00",
        "creado_por": "ana.quispe",
    },
    response_only=True,
)

EJEMPLO_MARCACION_ERROR_400 = OpenApiExample(
    "Errores de validación",
    value={
        "tipo_marcacion": ["Tipo de marcación «XYZ» no válido. Use uno de: ENT, FRF, IRF, SAL."],
        "dispositivo": ["El dispositivo «WEB-99» está inactivo y no acepta marcaciones."],
        "observacion": ["No se admiten los caracteres | / \\ en este campo."],
        "longitud": ["La longitud es obligatoria cuando se envía latitud."],
        "es_manual": ["En este sprint solo se aceptan marcaciones automáticas (es_manual = N). ..."],
        "non_field_errors": [
            "Ya se registró una marcación ENT de este trabajador hace 12 s "
            "(ventana anti-duplicado de 120 s): se considera el mismo evento."
        ],
    },
    response_only=True,
    status_codes=["400"],
)


PARAMETROS_CONSULTA = [
    OpenApiParameter(
        name="trabajador_id",
        type=int,
        location=OpenApiParameter.QUERY,
        required=False,
        description=(
            "Trabajador a consultar. Un trabajador solo puede consultarse a sí mismo (403 en otro caso); "
            "RR.HH. puede omitirlo para ver toda su empresa."
        ),
    ),
    OpenApiParameter(
        name="desde", type=str, location=OpenApiParameter.QUERY, required=True,
        description="Primer día del rango, AAAA-MM-DD, en hora de Lima (inclusivo).",
    ),
    OpenApiParameter(
        name="hasta", type=str, location=OpenApiParameter.QUERY, required=True,
        description="Último día del rango, AAAA-MM-DD, en hora de Lima (inclusivo).",
    ),
    OpenApiParameter(
        name="empresa_id", type=int, location=OpenApiParameter.QUERY, required=False,
        description="Solo RR.HH.: empresa cuyas marcaciones se consultan cuando no se indica trabajador_id.",
    ),
]

EJEMPLO_CONSULTA_RESPUESTA = OpenApiExample(
    "Página de marcaciones",
    value={
        "count": 52,
        "next": "http://localhost:8000/api/asistencia/marcaciones/?trabajador_id=1&desde=2026-11-01&hasta=2026-11-30&page=2",
        "previous": None,
        "results": [EJEMPLO_MARCACION_RESPUESTA.value],
    },
    response_only=True,
)


@extend_schema_view(
    list=extend_schema(
        summary="Consultar marcaciones por rango de fechas",
        description=(
            "Lista las marcaciones de un trabajador entre `desde` y `hasta` (ambos inclusivos, "
            "interpretados en hora de Lima: una marcación a las 23:30 del último día aparece aunque "
            "en UTC ya sea el día siguiente), ordenadas por `fecha_hora` ascendente y paginadas "
            "(CA-01, CA-02, CA-06). Sin marcaciones responde 200 con `results` vacío (CA-04).\n\n"
            "Errores: 400 si falta un parámetro, una fecha es inválida o `desde` > `hasta` (CA-03); "
            "404 si el trabajador no existe (CA-05); 403 si quien consulta no es RR.HH. y pide a otro "
            "trabajador (CA-07).\n\n"
            "Identidad provisional mientras no haya autenticación: cabeceras `X-Trabajador` (id del "
            "trabajador de la sesión) y `X-Perfil: RRHH` (perfil de RR.HH.). Con login, el perfil RR.HH. "
            "lo da el grupo de Django configurado en `ASISTENCIA_GRUPO_RRHH` o `is_staff`."
        ),
        parameters=PARAMETROS_CONSULTA,
        examples=[EJEMPLO_CONSULTA_RESPUESTA],
        responses={
            200: MarcacionSerializer(many=True),
            400: OpenApiResponse(description="Parámetros inválidos"),
            403: OpenApiResponse(description="Sin permiso para consultar a ese trabajador"),
            404: OpenApiResponse(description="Trabajador inexistente"),
        },
        tags=["Marcaciones"],
    ),
    create=extend_schema(
        summary="Registrar una marcación",
        description=(
            "Inserta un evento crudo e **inmutable** de marcación. La fecha y hora la fija el "
            "servidor en UTC y se devuelve en hora de Lima (CA-01, CA-02).\n\n"
            "Reglas: tipo ENT/SAL/IRF/FRF activo (CA-05); dispositivo activo de la empresa del "
            "trabajador (CA-06); observación sin `| / \\` y de hasta 200 caracteres (CA-07); "
            "coordenadas solo en método móvil, en rango y siempre latitud con longitud (CA-08); "
            "en método web se guarda la IP de origen (CA-10); solo `es_manual = N` (CA-11); el "
            "trabajador debe estar vigente en la fecha (CA-12). Dos marcaciones del mismo tipo "
            "dentro de la ventana anti-duplicado cuentan como una: la segunda responde 400 (CA-03, CA-04).\n\n"
            "Mientras no haya autenticación, el actor de auditoría se toma de la cabecera `X-Usuario`."
        ),
        examples=[
            EJEMPLO_MARCACION_PETICION,
            EJEMPLO_MARCACION_MOVIL,
            EJEMPLO_MARCACION_RESPUESTA,
            EJEMPLO_MARCACION_ERROR_400,
        ],
        responses={201: MarcacionSerializer, 400: OpenApiResponse(description="Datos inválidos")},
        tags=["Marcaciones"],
    ),
    retrieve=extend_schema(
        summary="Detalle de una marcación",
        description="Devuelve una marcación registrada. No existe edición ni borrado: PUT, PATCH y DELETE responden 405 (CA-09).",
        examples=[EJEMPLO_MARCACION_RESPUESTA],
        tags=["Marcaciones"],
    ),
)
class MarcacionViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Marcaciones: solo inserción y lectura. Endpoint: /api/asistencia/marcaciones/."""

    serializer_class = MarcacionSerializer
    queryset = Marcacion.objects.select_related("dispositivo", "dispositivo__tipo_dispositivo")
    pagination_class = PaginacionMarcaciones
    # CA-09: sin PUT, PATCH ni DELETE → DRF responde 405 Method Not Allowed.
    http_method_names = ["get", "post", "head", "options"]

    # ------------------------------------------------------------------
    # Consulta (HU-03)
    # ------------------------------------------------------------------
    def get_queryset(self):
        if self.action != "list":
            return super().get_queryset()
        # CA-07: el trabajador ve solo las suyas; RR.HH. las de su empresa.
        return servicio_consulta.consultar_marcaciones(
            self.request.query_params, obtener_perfil(self.request)
        )

    def get_object(self):
        marcacion = super().get_object()
        servicio_consulta.verificar_acceso(marcacion, obtener_perfil(self.request))
        return marcacion

    def paginate_queryset(self, queryset):
        pagina = super().paginate_queryset(queryset)
        if pagina is not None:
            self._nombres = servicio_consulta.nombres_trabajadores(pagina)
        return pagina

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        nombres = getattr(self, "_nombres", None)
        if nombres is not None:
            contexto["nombres_trabajadores"] = nombres
        return contexto

    def perform_create(self, serializer):
        serializer.save(
            actor=obtener_actor(self.request),
            ip_origen=obtener_ip_origen(self.request),
        )


# ======================================================================
# HU-04 · Trabajadores (datos de Personal, hoy SIMULADOS)
# ======================================================================
class TrabajadorViewSet(viewsets.ReadOnlyModelViewSet):
    """Listado de trabajadores. Endpoint: /api/asistencia/trabajadores/."""

    serializer_class = TrabajadorSerializer
    pagination_class = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.perfil = obtener_perfil(request)
        self.empresa_sesion = servicio_acceso.empresa_de_la_sesion(self.perfil)
        if not servicio_personal.puede_listar_trabajadores(self.perfil):
            raise PermissionDenied(
                "Solo RR.HH. o un jefe directo pueden consultar el listado de trabajadores."
            )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Trabajador.objects.none()
        empresa_param = self.request.query_params.get("empresa_id")
        if empresa_param not in (None, ""):
            if not empresa_param.isdigit():
                raise ValidationError({"empresa_id": ["Debe ser un número entero positivo."]})
            servicio_acceso.verificar_misma_empresa(int(empresa_param), self.empresa_sesion, "trabajador")
        return servicio_personal.listar_trabajadores(
            self.perfil, self.empresa_sesion, self.request.query_params
        )


TrabajadorViewSet = extend_schema_view(
    list=extend_schema(
        summary="Listar trabajadores",
        description=(
            "Trabajadores de la empresa de la sesión con su sede, centro de costo, rol y jefe directo. "
            "**Datos SIMULADOS** hasta que Personal publique los reales (`core/simulados`). "
            "RR.HH. ve a toda la empresa; un jefe directo ve a su equipo; otros perfiles reciben 403. "
            "Filtros: `activo=true|false`, `buscar` (nombre, código o documento)."
        ),
        parameters=[
            OpenApiParameter("activo", str, OpenApiParameter.QUERY, required=False, enum=["true", "false"]),
            OpenApiParameter("buscar", str, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Trabajadores"],
    ),
    retrieve=extend_schema(summary="Detalle de un trabajador", tags=["Trabajadores"]),
)(TrabajadorViewSet)


# ======================================================================
# Issue #65 · Dispositivos (puntos de marcación)
# ======================================================================
@extend_schema_view(
    list=extend_schema(
        summary="Listar dispositivos",
        description=(
            "Puntos de marcación de la empresa de la sesión. Por defecto solo los activos; "
            "`?estado=I|todos`, `?tipo_dispositivo=MOV` y `?establecimiento_id=1` filtran. "
            "Cualquier persona identificada de la empresa puede listarlos (la pantalla Marcar los usa)."
        ),
        parameters=[
            OpenApiParameter("estado", str, OpenApiParameter.QUERY, required=False, enum=["A", "I", "todos"]),
            OpenApiParameter("tipo_dispositivo", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("establecimiento_id", int, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Dispositivos"],
    ),
    create=extend_schema(
        summary="Crear un dispositivo",
        description=(
            "Solo RR.HH. La empresa sale de la sesión. Código único por empresa (sin distinguir mayúsculas); "
            "el tipo debe estar activo y la sede existir."
        ),
        examples=[
            OpenApiExample(
                "Lector QR de la sede Cayma",
                value={"codigo": "QR-02", "nombre": "Lector QR Cayma", "tipo_dispositivo": "QRC", "establecimiento_id": 2},
                request_only=True,
            )
        ],
        tags=["Dispositivos"],
    ),
    retrieve=extend_schema(summary="Detalle de un dispositivo", tags=["Dispositivos"]),
    update=extend_schema(summary="Editar dispositivo (completo)", tags=["Dispositivos"]),
    partial_update=extend_schema(
        summary="Editar dispositivo (parcial)",
        description="Con marcaciones registradas, el código y el tipo no cambian. `estado` permite reactivar.",
        tags=["Dispositivos"],
    ),
    destroy=extend_schema(
        summary="Dar de baja un dispositivo (baja lógica)",
        description="Cambia `estado` a I; el dispositivo deja de aceptar marcaciones y se conserva su historia. Idempotente.",
        responses={204: OpenApiResponse(description="Dispositivo dado de baja")},
        tags=["Dispositivos"],
    ),
)
class DispositivoViewSet(viewsets.ModelViewSet):
    """Mantenimiento de dispositivos. Endpoint: /api/asistencia/dispositivos/."""

    serializer_class = DispositivoSerializer
    queryset = Dispositivo.objects.select_related("tipo_dispositivo")
    pagination_class = None
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.perfil = obtener_perfil(request)
        self.empresa_sesion = servicio_acceso.empresa_de_la_sesion(self.perfil)
        if request.method not in SAFE_METHODS:
            servicio_acceso.exigir_rrhh(self.perfil, "crear, editar o dar de baja dispositivos")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Dispositivo.objects.none()
        if self.action == "list":
            return servicio_dispositivos.consultar(self.empresa_sesion, self.request.query_params)
        return self.queryset.annotate(
            tiene_marcaciones=Exists(Marcacion.objects.filter(dispositivo=OuterRef("pk")))
        )

    def get_object(self):
        dispositivo = super().get_object()
        servicio_acceso.verificar_misma_empresa(dispositivo.empresa_id, self.empresa_sesion, "dispositivo")
        return dispositivo

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        contexto["empresa_id"] = getattr(self, "empresa_sesion", None)
        return contexto

    def perform_create(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def perform_update(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def destroy(self, request, *args, **kwargs):
        dispositivo = self.get_object()
        servicio_dispositivos.dar_de_baja(dispositivo, obtener_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


# ======================================================================
# HU-06 · Bitácora de cambios (solo lectura)
# ======================================================================
@extend_schema_view(
    list=extend_schema(
        summary="Consultar la bitácora de cambios",
        description=(
            "Quién cambió qué y cuándo en turnos y dispositivos de la empresa de la sesión, del más reciente "
            "al más antiguo. Solo RR.HH. La bitácora solo se inserta y se lee: POST, PUT, PATCH y DELETE "
            "responden 405, y la base de datos rechaza UPDATE, DELETE y TRUNCATE."
        ),
        parameters=[
            OpenApiParameter("entidad", str, OpenApiParameter.QUERY, required=False, enum=["turno", "dispositivo"]),
            OpenApiParameter("entidad_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("accion", str, OpenApiParameter.QUERY, required=False, enum=["C", "M", "B"]),
        ],
        tags=["Bitácora"],
    ),
    retrieve=extend_schema(summary="Detalle de un cambio", tags=["Bitácora"]),
)
class BitacoraCambioViewSet(viewsets.ReadOnlyModelViewSet):
    """Bitácora de cambios. Endpoint: /api/asistencia/bitacora-cambios/."""

    serializer_class = BitacoraCambioSerializer
    queryset = BitacoraCambio.objects.all()
    pagination_class = PaginacionMarcaciones
    http_method_names = ["get", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        perfil = obtener_perfil(request)
        self.empresa_sesion = servicio_acceso.empresa_de_la_sesion(perfil)
        servicio_acceso.exigir_rrhh(perfil, "consultar la bitácora de cambios")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return BitacoraCambio.objects.none()
        return servicio_bitacora.listar_cambios(self.empresa_sesion, self.request.query_params)

    def get_object(self):
        cambio = super().get_object()
        servicio_acceso.verificar_misma_empresa(cambio.empresa_id, self.empresa_sesion, "registro de bitácora")
        return cambio


# ======================================================================
# Sedes (datos de Chapter Back, hoy SIMULADOS): las usa el formulario de dispositivos
# ======================================================================
@extend_schema_view(
    list=extend_schema(
        summary="Listar sedes activas",
        description="Sedes donde puede haber puntos de marcación. **Datos SIMULADOS** hasta que Chapter Back publique las reales.",
        tags=["Sedes"],
    )
)
class SedeViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Sedes activas. Endpoint: /api/asistencia/sedes/."""

    serializer_class = SedeSerializer
    pagination_class = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        servicio_acceso.empresa_de_la_sesion(obtener_perfil(request))

    def get_queryset(self):
        return servicio_personal.listar_sedes()
        qs = super().get_queryset(); empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        return qs.filter(empresa_id=empresa) if empresa else qs.none()


# ======================================================================
# HU-04 · Asignación de turnos y feriados
# ======================================================================
from datetime import date as _date
from django.db.models import Q as _Q
from rest_framework.exceptions import PermissionDenied
from asistencia.models import AsignacionTurno, Feriado
from asistencia.serializers import AsignacionTurnoSerializer, FeriadoSerializer
from asistencia.services import horarios as servicio_horarios
from core.models import Establecimiento


def _entero_query(valor: str | None, campo: str) -> int | None:
    if valor in (None, ""):
        return None
    texto = str(valor).strip()
    if not texto.isdigit() or int(texto) < 1:
        raise ValidationError({campo: ["Debe ser un número entero positivo."]})
    return int(texto)


def _fecha_query(valor: str | None, campo: str) -> _date | None:
    if valor in (None, ""):
        return None
    try:
        return _date.fromisoformat(str(valor).strip())
    except ValueError as exc:
        raise ValidationError({campo: ["Fecha inválida. Use el formato AAAA-MM-DD."]}) from exc


EJEMPLO_ASIGNACION_PETICION = OpenApiExample(
    "Asignar turno de mañana",
    value={"trabajador": 1, "turno": 1, "fecha_inicio": "2026-11-01", "fecha_fin": None},
    request_only=True,
)

EJEMPLO_FERIADO_PETICION = OpenApiExample(
    "Registrar feriado nacional",
    value={"empresa_id": 1, "fecha": "2026-12-25", "descripcion": "Navidad", "establecimiento_id": None},
    request_only=True,
)


@extend_schema_view(
    list=extend_schema(
        summary="Listar asignaciones e historial de turnos",
        description=(
            "Devuelve las asignaciones de turno (vigentes e históricas cerradas) ordenadas de más "
            "reciente a más antigua (CA-05). RR.HH. consulta toda su empresa; un trabajador solo las suyas."
        ),
        parameters=[
            OpenApiParameter("trabajador_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("turno_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("estado", str, OpenApiParameter.QUERY, enum=list(VALORES_FILTRO_ESTADO), required=False),
            OpenApiParameter("fecha", str, OpenApiParameter.QUERY, description="Filtra la asignación vigente en AAAA-MM-DD.", required=False),
        ],
        tags=["Horarios"],
    ),
    retrieve=extend_schema(summary="Detalle de una asignación de turno", tags=["Horarios"]),
    create=extend_schema(
        summary="Asignar turno a un trabajador",
        description=(
            "Crea una asignación de turno activo (201, CA-01). Rechaza turnos inactivos (CA-02), "
            "cruces de fechas (CA-03), `fecha_fin < fecha_inicio` (CA-04) y fechas fuera del vínculo "
            "laboral del trabajador (CA-06). Si el trabajador tenía una asignación abierta previa "
            "anterior a `fecha_inicio`, la cierra automáticamente en `fecha_inicio - 1 día` y conserva "
            "el historial (CA-05). Solo RR.HH. (403, CA-09)."
        ),
        examples=[EJEMPLO_ASIGNACION_PETICION],
        tags=["Horarios"],
    ),
    partial_update=extend_schema(
        summary="Cerrar vigencia de una asignación de turno",
        description="Fija `fecha_fin` y cierra la vigencia sin eliminar el historial. Solo RR.HH. (403, CA-09).",
        tags=["Horarios"],
    ),
)
class AsignacionTurnoViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Asignaciones e historial de turnos por trabajador. Endpoint: /api/asistencia/asignaciones-turno/."""

    serializer_class = AsignacionTurnoSerializer
    queryset = AsignacionTurno.objects.select_related("turno").all()
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            perfil = obtener_perfil(request)
            if not perfil.es_rrhh:
                raise PermissionDenied(
                    "Solo el personal de RR.HH. puede asignar o modificar turnos de trabajadores."
                )

    def get_queryset(self):
        queryset = super().get_queryset()
        perfil = obtener_perfil(self.request)

        if not perfil.es_rrhh:
            if perfil.trabajador_id is None:
                raise PermissionDenied(
                    "Solo el personal de RR.HH. o el propio trabajador pueden consultar asignaciones."
                )
            pedido = _entero_query(self.request.query_params.get("trabajador_id"), "trabajador_id")
            if pedido is not None and pedido != perfil.trabajador_id:
                raise PermissionDenied(
                    "Solo el personal de RR.HH. puede consultar las asignaciones de otro trabajador."
                )
            queryset = queryset.filter(trabajador_id=perfil.trabajador_id)
        else:
            empresa_id = perfil.empresa_id or _entero_query(
                self.request.query_params.get("empresa_id"), "empresa_id"
            )
            if empresa_id is not None:
                queryset = queryset.filter(empresa_id=empresa_id)

        if self.action != "list":
            return queryset

        trabajador_id = _entero_query(self.request.query_params.get("trabajador_id"), "trabajador_id")
        if trabajador_id is not None:
            queryset = queryset.filter(trabajador_id=trabajador_id)

        turno_id = _entero_query(self.request.query_params.get("turno_id"), "turno_id")
        if turno_id is not None:
            queryset = queryset.filter(turno_id=turno_id)

        estado_raw = (self.request.query_params.get("estado") or FILTRO_ESTADO_TODOS).strip()
        estado = FILTRO_ESTADO_TODOS if estado_raw.lower() == FILTRO_ESTADO_TODOS else estado_raw.upper()
        if estado not in VALORES_FILTRO_ESTADO:
            raise ValidationError({"estado": ["Valor inválido. Use A, I o todos."]})
        if estado != FILTRO_ESTADO_TODOS:
            queryset = queryset.filter(estado=estado)

        fecha = _fecha_query(self.request.query_params.get("fecha"), "fecha")
        if fecha is not None:
            queryset = queryset.filter(fecha_inicio__lte=fecha).filter(
                _Q(fecha_fin__isnull=True) | _Q(fecha_fin__gte=fecha)
            )

        return queryset.order_by("-fecha_inicio", "-id")

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        perfil = obtener_perfil(self.request)
        if perfil.empresa_id is not None:
            contexto["empresa_id"] = perfil.empresa_id
        return contexto

    def perform_create(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def perform_update(self, serializer):
        serializer.save(actor=obtener_actor(self.request))


@extend_schema_view(
    list=extend_schema(
        summary="Listar feriados",
        description="Lista los feriados activos por defecto (`?estado=A|I|todos`), generales o por sede (CA-07).",
        parameters=[
            OpenApiParameter("estado", str, OpenApiParameter.QUERY, enum=list(VALORES_FILTRO_ESTADO), required=False),
            OpenApiParameter("establecimiento_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("desde", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("hasta", str, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Feriados"],
    ),
    retrieve=extend_schema(summary="Detalle de un feriado", tags=["Feriados"]),
    create=extend_schema(
        summary="Crear feriado",
        description=(
            "Crea un feriado general (`establecimiento_id = null`) o de sede (CA-07). "
            "No permite dos feriados activos en la misma fecha y sede (400, CA-08). Solo RR.HH. (403, CA-09)."
        ),
        examples=[EJEMPLO_FERIADO_PETICION],
        tags=["Feriados"],
    ),
    update=extend_schema(summary="Editar feriado (completo)", tags=["Feriados"]),
    partial_update=extend_schema(summary="Editar feriado (parcial)", tags=["Feriados"]),
    destroy=extend_schema(
        summary="Eliminar feriado (baja lógica)",
        description="Pasa el feriado a `estado = I` (baja lógica). Solo RR.HH. (403, CA-09).",
        responses={204: OpenApiResponse(description="Feriado eliminado")},
        tags=["Feriados"],
    ),
)
class FeriadoViewSet(viewsets.ModelViewSet):
    """CRUD de feriados generales o por sede. Endpoint: /api/asistencia/feriados/."""

    serializer_class = FeriadoSerializer
    queryset = Feriado.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            perfil = obtener_perfil(request)
            if not perfil.es_rrhh:
                raise PermissionDenied(
                    "Solo el personal de RR.HH. puede crear, editar o eliminar feriados."
                )

    def get_queryset(self):
        queryset = super().get_queryset()
        perfil = obtener_perfil(self.request)
        empresa_id = perfil.empresa_id or _entero_query(
            self.request.query_params.get("empresa_id"), "empresa_id"
        )
        if empresa_id is not None:
            queryset = queryset.filter(empresa_id=empresa_id)

        if self.action != "list":
            return queryset

        estado_raw = (self.request.query_params.get("estado") or Estado.ACTIVO.value).strip()
        estado = FILTRO_ESTADO_TODOS if estado_raw.lower() == FILTRO_ESTADO_TODOS else estado_raw.upper()
        if estado not in VALORES_FILTRO_ESTADO:
            raise ValidationError({"estado": ["Valor inválido. Use A, I o todos."]})
        if estado != FILTRO_ESTADO_TODOS:
            queryset = queryset.filter(estado=estado)

        sede_id = _entero_query(
            self.request.query_params.get("establecimiento_id"), "establecimiento_id"
        )
        if sede_id is not None:
            queryset = queryset.filter(
                _Q(establecimiento_id__isnull=True) | _Q(establecimiento_id=sede_id)
            )

        desde = _fecha_query(self.request.query_params.get("desde"), "desde")
        hasta = _fecha_query(self.request.query_params.get("hasta"), "hasta")
        if desde and hasta and desde > hasta:
            raise ValidationError({"desde": ["«desde» no puede ser posterior a «hasta»."]})
        if desde is not None:
            queryset = queryset.filter(fecha__gte=desde)
        if hasta is not None:
            queryset = queryset.filter(fecha__lte=hasta)

        return queryset.order_by("fecha", "id")

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        perfil = obtener_perfil(self.request)
        if perfil.empresa_id is not None:
            contexto["empresa_id"] = perfil.empresa_id
        return contexto

    def perform_create(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def perform_update(self, serializer):
        serializer.save(actor=obtener_actor(self.request))

    def destroy(self, request, *args, **kwargs):
        feriado = self.get_object()
        servicio_horarios.eliminar_feriado(feriado, actor=obtener_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


# ======================================================================
# HU-05 · Periodos de asistencia y consolidación diaria
# ======================================================================
from rest_framework.decorators import action
from asistencia.models import AsistenciaDiaria, PeriodoAsistencia
from asistencia.serializers import (
    AsistenciaDiariaSerializer,
    CalculoAsistenciaSerializer,
    PeriodoAsistenciaSerializer,
)
from asistencia.services import consolidacion as servicio_consolidacion


@extend_schema_view(
    list=extend_schema(summary="Listar periodos mensuales de asistencia", tags=["Periodos"]),
    retrieve=extend_schema(summary="Detalle de un periodo de asistencia", tags=["Periodos"]),
    create=extend_schema(
        summary="Abrir periodo mensual de asistencia",
        description="Registra un periodo mensual `AAAAMM` en estado abierto (`ABI`). Solo RR.HH. (403).",
        tags=["Periodos"],
    ),
)
class PeriodoAsistenciaViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Periodos mensuales de asistencia (`AAAAMM`). Endpoint: /api/asistencia/periodos/."""

    serializer_class = PeriodoAsistenciaSerializer
    queryset = PeriodoAsistencia.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if not obtener_perfil(request).es_rrhh:
                raise PermissionDenied("Solo el personal de RR.HH. puede administrar periodos de asistencia.")

    def get_queryset(self):
        queryset = super().get_queryset()
        perfil = obtener_perfil(self.request)
        if not perfil.identificado and perfil.empresa_id is None:
            raise PermissionDenied("Debe identificarse para consultar periodos.")
        empresa_id = perfil.empresa_id or _entero_query(
            self.request.query_params.get("empresa_id"), "empresa_id"
        )
        if empresa_id is not None:
            queryset = queryset.filter(empresa_id=empresa_id)
        estado = (self.request.query_params.get("estado") or "").strip().upper()
        if estado:
            if estado not in ("ABI", "CER"):
                raise ValidationError({"estado": ["Valor inválido. Use ABI o CER."]})
            queryset = queryset.filter(estado=estado)
        periodo = (self.request.query_params.get("periodo") or "").strip()
        if periodo:
            queryset = queryset.filter(periodo=periodo)
        return queryset.order_by("-periodo", "empresa_id")

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        perfil = obtener_perfil(self.request)
        if perfil.empresa_id is not None:
            contexto["empresa_id"] = perfil.empresa_id
        return contexto

    def perform_create(self, serializer):
        serializer.save(actor=obtener_actor(self.request))


@extend_schema_view(
    list=extend_schema(
        summary="Consultar asistencia diaria consolidada",
        description=(
            "Consulta la asistencia diaria calculada por trabajador y rango de fechas o periodo. "
            "RR.HH. ve a todos los trabajadores de su empresa; un trabajador solo la suya (403, CA-09)."
        ),
        parameters=[
            OpenApiParameter("trabajador_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("desde", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("hasta", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("periodo", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("estado", str, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Asistencia Diaria"],
    ),
    retrieve=extend_schema(summary="Detalle de asistencia diaria", tags=["Asistencia Diaria"]),
)
class AsistenciaDiariaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Consulta y cálculo de asistencia diaria (HU-05). Endpoint: /api/asistencia/asistencia-diaria/."""

    serializer_class = AsistenciaDiariaSerializer
    queryset = AsistenciaDiaria.objects.select_related("turno", "estado").all()
    pagination_class = None
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        perfil = obtener_perfil(self.request)

        if not perfil.es_rrhh:
            if perfil.trabajador_id is None:
                raise PermissionDenied(
                    "No se pudo identificar al trabajador de la sesión; solo RR.HH. puede consultar a otros."
                )
            pedido = _entero_query(self.request.query_params.get("trabajador_id"), "trabajador_id")
            if pedido is not None and pedido != perfil.trabajador_id:
                raise PermissionDenied(
                    "Solo el personal de RR.HH. puede consultar la asistencia diaria de otro trabajador."
                )
            queryset = queryset.filter(trabajador_id=perfil.trabajador_id)
        else:
            empresa_id = perfil.empresa_id or _entero_query(
                self.request.query_params.get("empresa_id"), "empresa_id"
            )
            if empresa_id is not None:
                queryset = queryset.filter(empresa_id=empresa_id)
            pedido = _entero_query(self.request.query_params.get("trabajador_id"), "trabajador_id")
            if pedido is not None:
                trab = Trabajador.objects.filter(pk=pedido).first()
                if trab is not None and perfil.empresa_id is not None and trab.empresa_id != perfil.empresa_id:
                    raise PermissionDenied("El trabajador pertenece a otra empresa.")
                queryset = queryset.filter(trabajador_id=pedido)

        if self.action != "list":
            return queryset

        desde = _fecha_query(self.request.query_params.get("desde"), "desde")
        hasta = _fecha_query(self.request.query_params.get("hasta"), "hasta")
        if desde and hasta and desde > hasta:
            raise ValidationError({"desde": ["«desde» no puede ser posterior a «hasta»."]})
        if desde is not None:
            queryset = queryset.filter(fecha__gte=desde)
        if hasta is not None:
            queryset = queryset.filter(fecha__lte=hasta)

        periodo = (self.request.query_params.get("periodo") or "").strip()
        if periodo:
            servicio_consolidacion.rango_mes_de_periodo(periodo)
            queryset = queryset.filter(periodo=periodo)

        estado = (self.request.query_params.get("estado") or "").strip().upper()
        if estado:
            queryset = queryset.filter(estado_id=estado)

        return queryset.order_by("fecha", "trabajador_id")

    def get_object(self):
        fila = super().get_object()
        perfil = obtener_perfil(self.request)
        if not perfil.es_rrhh and perfil.trabajador_id != fila.trabajador_id:
            raise PermissionDenied(
                "Solo el personal de RR.HH. puede consultar la asistencia diaria de otro trabajador."
            )
        return fila

    def list(self, request, *args, **kwargs):
        filas = list(self.filter_queryset(self.get_queryset()))
        ids = {f.trabajador_id for f in filas}
        nombres = (
            dict(Trabajador.objects.filter(pk__in=ids).values_list("pk", "apellidos_nombres"))
            if ids
            else {}
        )
        contexto = self.get_serializer_context()
        contexto["nombres_trabajadores"] = nombres
        serializer = self.get_serializer(filas, many=True, context=contexto)
        return Response(serializer.data)

    def _ejecutar_calculo(self, request):
        perfil = obtener_perfil(request)
        if not perfil.es_rrhh:
            raise PermissionDenied("Solo el personal de RR.HH. puede calcular o recalcular la asistencia diaria.")

        entrada = CalculoAsistenciaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data

        empresa_id = datos.get("empresa_id") or perfil.empresa_id
        if perfil.empresa_id is not None and empresa_id is not None and empresa_id != perfil.empresa_id:
            raise PermissionDenied("No puede consolidar la asistencia de otra empresa.")

        filas = servicio_consolidacion.calcular_asistencia_rango(
            desde=datos["desde"],
            hasta=datos["hasta"],
            empresa_id=empresa_id,
            trabajador_id=datos.get("trabajador_id"),
            actor=obtener_actor(request),
        )
        ids = {f.trabajador_id for f in filas}
        nombres = (
            dict(Trabajador.objects.filter(pk__in=ids).values_list("pk", "apellidos_nombres"))
            if ids
            else {}
        )
        contexto = self.get_serializer_context()
        contexto["nombres_trabajadores"] = nombres
        salida = AsistenciaDiariaSerializer(filas, many=True, context=contexto).data
        return Response({"count": len(salida), "results": salida}, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Calcular o recalcular asistencia diaria",
        description=(
            "Consolida la asistencia diaria en `[desde, hasta]` o en `periodo` (`AAAAMM`). "
            "Idempotente y sin alterar marcaciones (CA-07); exige periodo abierto (CA-08) y perfil RR.HH. (403)."
        ),
        request=CalculoAsistenciaSerializer,
        tags=["Asistencia Diaria"],
    )
    @action(detail=False, methods=["post"], url_path="calcular")
    def calcular(self, request):
        return self._ejecutar_calculo(request)

    @extend_schema(
        summary="Recalcular asistencia diaria",
        request=CalculoAsistenciaSerializer,
        tags=["Asistencia Diaria"],
    )
    @action(detail=False, methods=["post"], url_path="recalcular")
    def recalcular(self, request):
        return self._ejecutar_calculo(request)
