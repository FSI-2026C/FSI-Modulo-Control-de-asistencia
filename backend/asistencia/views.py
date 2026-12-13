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
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from asistencia.models import Estado, Marcacion, Turno
from asistencia.paginacion import PaginacionMarcaciones
from asistencia.serializers import MarcacionSerializer, TurnoSerializer
from asistencia.services import consulta as servicio_consulta
from asistencia.services import turnos as servicio_turnos
from asistencia.services.auditoria import obtener_actor, obtener_ip_origen
from asistencia.services.perfil import obtener_perfil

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
            "Lista los turnos de la empresa. Por defecto solo devuelve los **activos** "
            "(estado A); los dados de baja se consultan con `?estado=I` o `?estado=todos` (CA-07, CA-08)."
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
    # Consulta
    # ------------------------------------------------------------------
    def get_queryset(self):
        queryset = super().get_queryset()
        empresa = getattr(getattr(self.request, "user", None), "empresa_id", None)
        if empresa is None:
            empresa = self.request.headers.get("X-Empresa-ID")
        filtro_empresa = self.request.query_params.get("empresa_id")
        if filtro_empresa not in (None, "") and not str(filtro_empresa).isdigit():
            raise ValidationError({"empresa_id": ["Debe ser un número entero positivo."]})
        if empresa in (None, ""):
            filtro_empresa = self.request.query_params.get("empresa_id")
            if filtro_empresa not in (None, "") and not str(filtro_empresa).isdigit():
                raise ValidationError({"empresa_id": ["Debe ser un número entero positivo."]})
            return queryset.none()
        if not str(empresa).isdigit():
            raise ValidationError({"empresa_id": ["La empresa de la sesión no es válida."]})
        queryset = queryset.filter(empresa_id=int(empresa))
        if self.action != "list":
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

        return queryset.order_by("nombre")

    # ------------------------------------------------------------------
    # Escritura (el actor de auditoría viaja al serializer)
    # ------------------------------------------------------------------
    def perform_create(self, serializer):
        empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        solicitada = serializer.validated_data.get("empresa_id")
        if not empresa:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("La sesión no tiene una empresa asignada.")
        if int(empresa) != int(solicitada):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No puedes crear turnos para otra empresa.")
        turno = serializer.save(actor=obtener_actor(self.request))
        from asistencia.services.auditoria import registrar_cambio
        registrar_cambio(empresa_id=turno.empresa_id, entidad="turno", entidad_id=turno.id, accion="CREAR", actor=obtener_actor(self.request), detalle={"nombre": turno.nombre})

    def perform_update(self, serializer):
        empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        if not empresa:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("La sesión no tiene una empresa asignada.")
        if int(empresa) != int(serializer.instance.empresa_id):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No puedes modificar turnos de otra empresa.")
        if "empresa_id" in serializer.validated_data and empresa and int(serializer.validated_data["empresa_id"]) != int(empresa):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No puedes trasladar turnos a otra empresa.")
        turno = serializer.save(actor=obtener_actor(self.request))
        from asistencia.services.auditoria import registrar_cambio
        registrar_cambio(empresa_id=turno.empresa_id, entidad="turno", entidad_id=turno.id, accion="EDITAR", actor=obtener_actor(self.request), detalle={"nombre": turno.nombre})

    def destroy(self, request, *args, **kwargs):
        turno = self.get_object()
        servicio_turnos.dar_de_baja_turno(turno, obtener_actor(request))
        from asistencia.services.auditoria import registrar_cambio
        registrar_cambio(empresa_id=turno.empresa_id, entidad="turno", entidad_id=turno.id, accion="BAJA", actor=obtener_actor(request), detalle={"nombre": turno.nombre})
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

    @extend_schema(
        summary="Registrar marcación manual por contingencia (RR.HH.)",
        description=(
            "Inserta una nueva marcación con `es_manual = S` y motivo obligatorio, sin editar ni "
            "borrar las marcaciones originales (CA-01 de HU-06). Registra el evento `MAN` en la "
            "bitácora inmutable (CA-02) y actualiza la asistencia diaria del día afectado (CA-09). "
            "Solo personal de RR.HH. (403)."
        ),
        tags=["Marcaciones"],
    )
    @action(detail=False, methods=["post"], url_path="manual")
    def manual(self, request):
        from rest_framework.exceptions import PermissionDenied as _PermissionDenied
        from asistencia.serializers import MarcacionManualSerializer
        from asistencia.services import correcciones as _correcciones

        perfil = obtener_perfil(request)
        if not perfil.es_rrhh:
            raise _PermissionDenied(
                "Solo el personal de RR.HH. puede registrar marcaciones manuales."
            )
        entrada = MarcacionManualSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        marcacion = _correcciones.registrar_marcacion_manual(
            trabajador_id=datos["trabajador"],
            tipo_codigo=datos["tipo_marcacion"],
            fecha_hora=datos["fecha_hora"],
            motivo=datos["motivo"],
            actor=obtener_actor(request),
            codigo_dispositivo=datos.get("dispositivo") or None,
            ip_origen=obtener_ip_origen(request),
            empresa_sesion=perfil.empresa_id,
        )
        return Response(MarcacionSerializer(marcacion).data, status=status.HTTP_201_CREATED)

# HU-04 · Catálogo provisional de trabajadores (sustituible por Personal).
from asistencia.models import Dispositivo
from asistencia.serializers import DispositivoSerializer, TrabajadorCatalogoSerializer
from core.models import Trabajador, BitacoraCambio

class TrabajadorViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = TrabajadorCatalogoSerializer
    queryset = Trabajador.objects.select_related("establecimiento", "centro_costo", "jefe_directo").all()
    pagination_class = None
    def get_queryset(self):
        qs = super().get_queryset()
        empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        if not empresa:
            return qs.none()
        return qs.filter(empresa_id=empresa, activo=True).order_by("apellidos_nombres")

class DispositivoViewSet(viewsets.ModelViewSet):
    serializer_class = DispositivoSerializer
    queryset = Dispositivo.objects.select_related("tipo_dispositivo").all()
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        es_rrhh = bool(getattr(request.user, "is_staff", False)) or request.headers.get("X-Perfil", "").upper() == "RRHH"
        if not es_rrhh:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Solo RR. HH. puede administrar puntos de marcación.")
    def get_queryset(self):
        qs = super().get_queryset()
        empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        if not empresa:
            return qs.none()
        return qs.filter(empresa_id=empresa)
    def perform_create(self, serializer):
        empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        if not empresa:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("La sesión no tiene una empresa asignada.")
        if int(empresa) != int(serializer.validated_data.get("empresa_id")):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No puedes crear dispositivos para otra empresa.")
        obj = serializer.save(creado_por=obtener_actor(self.request))
        from asistencia.services.auditoria import registrar_cambio
        registrar_cambio(empresa_id=obj.empresa_id, entidad="dispositivo", entidad_id=obj.id, accion="CREAR", actor=obtener_actor(self.request), detalle={"codigo": obj.codigo})
    def perform_update(self, serializer):
        from django.utils import timezone
        empresa = self.request.headers.get("X-Empresa-ID") or getattr(self.request.user, "empresa_id", None)
        if not empresa or int(empresa) != int(serializer.instance.empresa_id):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No puedes modificar puntos de marcación de otra empresa.")
        if "empresa_id" in serializer.validated_data and int(serializer.validated_data["empresa_id"]) != int(empresa):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("No puedes trasladar puntos de marcación a otra empresa.")
        obj = serializer.save(actualizado_por=obtener_actor(self.request), actualizado_en=timezone.now())
        from asistencia.services.auditoria import registrar_cambio
        registrar_cambio(empresa_id=obj.empresa_id, entidad="dispositivo", entidad_id=obj.id, accion="EDITAR", actor=obtener_actor(self.request), detalle={"codigo": obj.codigo})
    def destroy(self, request, *args, **kwargs):
        from django.utils import timezone
        obj = self.get_object(); obj.estado = Estado.INACTIVO
        obj.actualizado_por = obtener_actor(request); obj.actualizado_en = timezone.now()
        obj.save(update_fields=["estado", "actualizado_por", "actualizado_en"])
        from asistencia.services.auditoria import registrar_cambio
        registrar_cambio(empresa_id=obj.empresa_id, entidad="dispositivo", entidad_id=obj.id, accion="BAJA", actor=obtener_actor(request), detalle={"codigo": obj.codigo})
        return Response(status=status.HTTP_204_NO_CONTENT)

class BitacoraViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """La bitácora solo se expone en lectura; la escritura se realiza por servicio."""
    from rest_framework import serializers as _serializers
    class Serializer(_serializers.ModelSerializer):
        class Meta:
            model = BitacoraCambio
            fields = "__all__"
    serializer_class = Serializer
    queryset = BitacoraCambio.objects.all()
    pagination_class = None
    def get_queryset(self):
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

    @extend_schema(
        summary="Cerrar periodo mensual de asistencia (por ID)",
        description="Cierra el periodo (`ABI` → `CER`), bloquea modificaciones y registra `CIE` en bitácora. Solo RR.HH. (403, CA-01).",
        request=None,
        tags=["Periodos"],
    )
    @action(detail=True, methods=["post"], url_path="cerrar")
    def cerrar_detalle(self, request, pk=None):
        from asistencia.serializers import CerrarPeriodoSerializer
        from asistencia.services import cierre as _cierre

        periodo_obj = self.get_object()
        entrada = CerrarPeriodoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        cerrado = _cierre.cerrar_periodo(
            empresa_id=periodo_obj.empresa_id,
            periodo=periodo_obj.periodo,
            actor=obtener_actor(request),
            consolidar_antes=entrada.validated_data.get("consolidar", False),
        )
        return Response(self.get_serializer(cerrado).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Cerrar periodo mensual de asistencia (por código AAAAMM)",
        tags=["Periodos"],
    )
    @action(detail=False, methods=["post"], url_path="cerrar")
    def cerrar_por_codigo(self, request):
        from asistencia.serializers import CerrarPeriodoSerializer
        from asistencia.services import cierre as _cierre

        entrada = CerrarPeriodoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        codigo = (datos.get("periodo") or "").strip()
        if not codigo:
            raise ValidationError({"periodo": ["Indique el periodo a cerrar (AAAAMM)."]})
        perfil = obtener_perfil(request)
        empresa_id = datos.get("empresa_id") or perfil.empresa_id
        if empresa_id is None:
            raise ValidationError({"empresa_id": ["Indique la empresa del periodo."]})
        if perfil.empresa_id is not None and empresa_id != perfil.empresa_id:
            raise PermissionDenied("No puede cerrar periodos de otra empresa.")
        cerrado = _cierre.cerrar_periodo(
            empresa_id=empresa_id,
            periodo=codigo,
            actor=obtener_actor(request),
            consolidar_antes=datos.get("consolidar", False),
        )
        return Response(self.get_serializer(cerrado).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Reabrir periodo cerrado (exige motivo y registra en bitácora)",
        tags=["Periodos"],
    )
    @action(detail=True, methods=["post"], url_path="reabrir")
    def reabrir_detalle(self, request, pk=None):
        from asistencia.services import cierre as _cierre

        periodo_obj = self.get_object()
        motivo = request.data.get("motivo") if isinstance(request.data, dict) else None
        reabierto = _cierre.reabrir_periodo(
            periodo_obj=periodo_obj,
            motivo=motivo,
            actor=obtener_actor(request),
        )
        return Response(self.get_serializer(reabierto).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Reabrir periodo cerrado (por código AAAAMM)",
        tags=["Periodos"],
    )
    @action(detail=False, methods=["post"], url_path="reabrir")
    def reabrir_por_codigo(self, request):
        from rest_framework.exceptions import NotFound
        from asistencia.services import cierre as _cierre

        datos = request.data if isinstance(request.data, dict) else {}
        codigo = (datos.get("periodo") or "").strip()
        if not codigo:
            raise ValidationError({"periodo": ["Indique el periodo a reabrir (AAAAMM)."]})
        perfil = obtener_perfil(request)
        empresa_id = datos.get("empresa_id") or perfil.empresa_id
        if empresa_id is None:
            raise ValidationError({"empresa_id": ["Indique la empresa del periodo."]})
        if perfil.empresa_id is not None and empresa_id != perfil.empresa_id:
            raise PermissionDenied("No puede reabrir periodos de otra empresa.")
        periodo_obj = PeriodoAsistencia.objects.filter(
            empresa_id=empresa_id, periodo=codigo
        ).first()
        if periodo_obj is None:
            raise NotFound(f"El periodo {codigo} no existe en la empresa {empresa_id}.")
        reabierto = _cierre.reabrir_periodo(
            periodo_obj=periodo_obj,
            motivo=datos.get("motivo"),
            actor=obtener_actor(request),
        )
        return Response(self.get_serializer(reabierto).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Descargar Excel del periodo (hojas Detalle y Resumen)",
        tags=["Periodos"],
    )
    @action(detail=True, methods=["get"], url_path="exportar-excel")
    def exportar_excel(self, request, pk=None):
        from django.http import HttpResponse
        from asistencia.services import cierre as _cierre

        if not obtener_perfil(request).es_rrhh:
            raise PermissionDenied("Solo el personal de RR.HH. puede exportar el Excel de asistencia.")
        periodo_obj = self.get_object()
        contenido, nombre = _cierre.generar_excel_asistencia(
            empresa_id=periodo_obj.empresa_id,
            periodo=periodo_obj.periodo,
        )
        respuesta = HttpResponse(
            contenido,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        return respuesta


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


# ======================================================================
# HU-06 · Tipos de permiso, Solicitudes de permiso y Horas extra
# ======================================================================
from asistencia.models import HoraExtra, SolicitudPermiso, TipoPermiso
from asistencia.serializers import (
    HoraExtraSerializer,
    ResolucionFlujoSerializer,
    SolicitudPermisoSerializer,
    TipoPermisoSerializer,
)
from asistencia.services import correcciones as servicio_correcciones


@extend_schema_view(
    list=extend_schema(summary="Listar catálogo de tipos de permiso activos", tags=["Permisos"]),
    retrieve=extend_schema(summary="Detalle de un tipo de permiso", tags=["Permisos"]),
)
class TipoPermisoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Catálogo de tipos de permiso (`E5Z_TIPO_PERMISO`). Endpoint: /api/asistencia/tipos-permiso/."""

    serializer_class = TipoPermisoSerializer
    queryset = TipoPermiso.objects.filter(estado=Estado.ACTIVO).order_by("codigo")
    pagination_class = None


def _filtrar_por_visibilidad_jerarquica(queryset, perfil, params):
    """RR.HH. ve toda su empresa; un jefe directo ve las suyas y las de sus subordinados; un trabajador solo las suyas."""
    if perfil.es_rrhh:
        empresa_id = perfil.empresa_id or _entero_query(params.get("empresa_id"), "empresa_id")
        if empresa_id is not None:
            queryset = queryset.filter(empresa_id=empresa_id)
        trabajador_id = _entero_query(params.get("trabajador_id"), "trabajador_id")
        if trabajador_id is not None:
            queryset = queryset.filter(trabajador_id=trabajador_id)
        return queryset

    if perfil.trabajador_id is None:
        raise PermissionDenied("Debe identificarse para consultar o registrar solicitudes.")

    subordinados = set(
        Trabajador.objects.filter(jefe_directo_id=perfil.trabajador_id).values_list("pk", flat=True)
    )
    permitidos = {perfil.trabajador_id} | subordinados
    pedido = _entero_query(params.get("trabajador_id"), "trabajador_id")
    if pedido is not None:
        if pedido not in permitidos:
            raise PermissionDenied(
                "Solo RR.HH. o el jefe directo pueden consultar solicitudes de otro trabajador."
            )
        return queryset.filter(trabajador_id=pedido)
    return queryset.filter(trabajador_id__in=permitidos)


@extend_schema_view(
    list=extend_schema(
        summary="Listar solicitudes de permiso, vacaciones o licencias",
        parameters=[
            OpenApiParameter("trabajador_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("estado", str, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Permisos"],
    ),
    retrieve=extend_schema(summary="Detalle de una solicitud de permiso", tags=["Permisos"]),
    create=extend_schema(
        summary="Registrar solicitud de permiso (inicia pendiente)",
        description=(
            "Crea una solicitud en estado `PEN` (CA-03). Exige `sustento_ref` cuando el tipo de "
            "permiso lo requiere (`400`, CA-05)."
        ),
        tags=["Permisos"],
    ),
)
class SolicitudPermisoViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Solicitudes de permiso y flujo de aprobación (HU-06). Endpoint: /api/asistencia/solicitudes-permiso/."""

    serializer_class = SolicitudPermisoSerializer
    queryset = SolicitudPermiso.objects.select_related("tipo_permiso").all()
    pagination_class = None
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        perfil = obtener_perfil(self.request)
        if self.action == "list":
            queryset = _filtrar_por_visibilidad_jerarquica(
                queryset, perfil, self.request.query_params
            )
            estado = (self.request.query_params.get("estado") or "").strip().upper()
            if estado:
                if estado not in ("PEN", "APR", "REC", "ANU"):
                    raise ValidationError({"estado": ["Valor inválido. Use PEN, APR, REC o ANU."]})
                queryset = queryset.filter(estado=estado)
        return queryset

    def get_object(self):
        obj = super().get_object()
        if self.action == "retrieve":
            perfil = obtener_perfil(self.request)
            if not perfil.es_rrhh:
                if perfil.trabajador_id is None:
                    raise PermissionDenied("Debe identificarse para consultar esta solicitud.")
                trab = Trabajador.objects.filter(pk=obj.trabajador_id).first()
                es_jefe = trab is not None and trab.jefe_directo_id == perfil.trabajador_id
                if perfil.trabajador_id != obj.trabajador_id and not es_jefe:
                    raise PermissionDenied("No tiene permiso para ver la solicitud de otro trabajador.")
        return obj

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        perfil = obtener_perfil(self.request)
        if perfil.empresa_id is not None:
            contexto["empresa_id"] = perfil.empresa_id
        return contexto

    def perform_create(self, serializer):
        perfil = obtener_perfil(self.request)
        if not perfil.identificado:
            raise PermissionDenied("Debe identificarse para registrar una solicitud de permiso.")
        trabajador_solicitado = serializer.validated_data.get("trabajador_id")
        if not perfil.es_rrhh and perfil.trabajador_id != trabajador_solicitado:
            raise PermissionDenied(
                "Un trabajador solo puede registrar solicitudes para sí mismo."
            )
        serializer.save(actor=obtener_actor(self.request))

    @extend_schema(
        summary="Aprobar solicitud de permiso (RR.HH. o jefe directo)",
        request=ResolucionFlujoSerializer,
        tags=["Permisos"],
    )
    @action(detail=True, methods=["post"], url_path="aprobar")
    def aprobar(self, request, pk=None):
        solicitud = self.get_object()
        entrada = ResolucionFlujoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        actualizada = servicio_correcciones.aprobar_solicitud_permiso(
            solicitud,
            perfil=obtener_perfil(request),
            actor=obtener_actor(request),
            observacion=entrada.validated_data.get("observacion"),
        )
        return Response(self.get_serializer(actualizada).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Rechazar solicitud de permiso (RR.HH. o jefe directo)",
        request=ResolucionFlujoSerializer,
        tags=["Permisos"],
    )
    @action(detail=True, methods=["post"], url_path="rechazar")
    def rechazar(self, request, pk=None):
        solicitud = self.get_object()
        entrada = ResolucionFlujoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        actualizada = servicio_correcciones.rechazar_solicitud_permiso(
            solicitud,
            perfil=obtener_perfil(request),
            actor=obtener_actor(request),
            observacion=entrada.validated_data.get("observacion"),
        )
        return Response(self.get_serializer(actualizada).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Anular solicitud de permiso pendiente",
        request=ResolucionFlujoSerializer,
        tags=["Permisos"],
    )
    @action(detail=True, methods=["post"], url_path="anular")
    def anular(self, request, pk=None):
        solicitud = self.get_object()
        entrada = ResolucionFlujoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        actualizada = servicio_correcciones.anular_solicitud_permiso(
            solicitud,
            perfil=obtener_perfil(request),
            actor=obtener_actor(request),
            observacion=entrada.validated_data.get("observacion"),
        )
        return Response(self.get_serializer(actualizada).data, status=status.HTTP_200_OK)


@extend_schema_view(
    list=extend_schema(
        summary="Listar registros de horas extra",
        parameters=[
            OpenApiParameter("trabajador_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("estado", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("desde", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("hasta", str, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Horas Extra"],
    ),
    retrieve=extend_schema(summary="Detalle de un registro de horas extra", tags=["Horas Extra"]),
    create=extend_schema(
        summary="Registrar solicitud de horas extra (1 a 1440 minutos)",
        description="Inicia en `PEN`; solo cuando pasa a `APR` se suma a `asistencia_diaria.minutos_extra` (CA-08, CA-09).",
        tags=["Horas Extra"],
    ),
)
class HoraExtraViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Solicitudes y aprobación de horas extra (HU-06). Endpoint: /api/asistencia/horas-extra/."""

    serializer_class = HoraExtraSerializer
    queryset = HoraExtra.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        perfil = obtener_perfil(self.request)
        if self.action == "list":
            queryset = _filtrar_por_visibilidad_jerarquica(
                queryset, perfil, self.request.query_params
            )
            estado = (self.request.query_params.get("estado") or "").strip().upper()
            if estado:
                if estado not in ("PEN", "APR", "REC", "ANU"):
                    raise ValidationError({"estado": ["Valor inválido. Use PEN, APR, REC o ANU."]})
                queryset = queryset.filter(estado=estado)
            desde = _fecha_query(self.request.query_params.get("desde"), "desde")
            hasta = _fecha_query(self.request.query_params.get("hasta"), "hasta")
            if desde is not None:
                queryset = queryset.filter(fecha__gte=desde)
            if hasta is not None:
                queryset = queryset.filter(fecha__lte=hasta)
        return queryset

    def get_object(self):
        obj = super().get_object()
        if self.action == "retrieve":
            perfil = obtener_perfil(self.request)
            if not perfil.es_rrhh:
                if perfil.trabajador_id is None:
                    raise PermissionDenied("Debe identificarse para consultar horas extra.")
                trab = Trabajador.objects.filter(pk=obj.trabajador_id).first()
                es_jefe = trab is not None and trab.jefe_directo_id == perfil.trabajador_id
                if perfil.trabajador_id != obj.trabajador_id and not es_jefe:
                    raise PermissionDenied("No tiene permiso para ver horas extra de otro trabajador.")
        return obj

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        perfil = obtener_perfil(self.request)
        if perfil.empresa_id is not None:
            contexto["empresa_id"] = perfil.empresa_id
        return contexto

    def perform_create(self, serializer):
        perfil = obtener_perfil(self.request)
        if not perfil.identificado:
            raise PermissionDenied("Debe identificarse para registrar horas extra.")
        trabajador_solicitado = serializer.validated_data.get("trabajador_id")
        if not perfil.es_rrhh:
            trab = Trabajador.objects.filter(pk=trabajador_solicitado).first()
            es_jefe = trab is not None and trab.jefe_directo_id == perfil.trabajador_id
            if perfil.trabajador_id != trabajador_solicitado and not es_jefe:
                raise PermissionDenied("Solo puede registrar horas extra propias o de su equipo.")
        serializer.save(actor=obtener_actor(self.request))

    @extend_schema(summary="Aprobar horas extra (RR.HH. o jefe directo)", tags=["Horas Extra"])
    @action(detail=True, methods=["post"], url_path="aprobar")
    def aprobar(self, request, pk=None):
        registro = self.get_object()
        actualizado = servicio_correcciones.aprobar_hora_extra(
            registro,
            perfil=obtener_perfil(request),
            actor=obtener_actor(request),
        )
        return Response(self.get_serializer(actualizado).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Rechazar horas extra (RR.HH. o jefe directo)", tags=["Horas Extra"])
    @action(detail=True, methods=["post"], url_path="rechazar")
    def rechazar(self, request, pk=None):
        registro = self.get_object()
        actualizado = servicio_correcciones.rechazar_hora_extra(
            registro,
            perfil=obtener_perfil(request),
            actor=obtener_actor(request),
        )
        return Response(self.get_serializer(actualizado).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Anular horas extra pendientes", tags=["Horas Extra"])
    @action(detail=True, methods=["post"], url_path="anular")
    def anular(self, request, pk=None):
        registro = self.get_object()
        actualizado = servicio_correcciones.anular_hora_extra(
            registro,
            perfil=obtener_perfil(request),
            actor=obtener_actor(request),
        )
        return Response(self.get_serializer(actualizado).data, status=status.HTTP_200_OK)


# ======================================================================
# HU-07 · Vista resumen de periodo, horas por centro de costo y Excel
# ======================================================================
from django.http import HttpResponse
from asistencia.serializers import ResumenCentroCostoSerializer, ResumenPeriodoSerializer
from asistencia.services import cierre as servicio_cierre

PERFILES_CONSUMIDORES_RESUMEN = ("RRHH", "CONTABILIDAD", "PLANILLAS")


def _tiene_acceso_consumidor_resumen(request, perfil) -> bool:
    if perfil.es_rrhh:
        return True
    cabecera = (request.headers.get("X-Perfil") or "").strip().upper()
    return cabecera in PERFILES_CONSUMIDORES_RESUMEN


@extend_schema_view(
    list=extend_schema(
        summary="Consultar resumen consolidado de periodos cerrados (v_resumen_periodo)",
        description=(
            "Consulta la vista `asistencia.v_resumen_periodo` (solo periodos con estado `CER`, CA-04): "
            "días trabajados, faltas, tardanzas, permisos, vacaciones, descansos médicos, horas extra y "
            "centro de costo."
        ),
        parameters=[
            OpenApiParameter("periodo", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("trabajador_id", int, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("centro_costo_id", int, OpenApiParameter.QUERY, required=False),
        ],
        responses={200: ResumenPeriodoSerializer(many=True)},
        tags=["Cierre y Reportes"],
    ),
)
class ResumenPeriodoViewSet(viewsets.ViewSet):
    """Interfaz de solo lectura hacia Planillas, Contabilidad y RR.HH. (`asistencia.v_resumen_periodo`)."""

    def list(self, request):
        perfil = obtener_perfil(request)
        es_consumidor = _tiene_acceso_consumidor_resumen(request, perfil)
        empresa_id = perfil.empresa_id or _entero_query(
            request.query_params.get("empresa_id"), "empresa_id"
        )
        trabajador_id = _entero_query(
            request.query_params.get("trabajador_id"), "trabajador_id"
        )

        if not es_consumidor:
            if perfil.trabajador_id is None:
                raise PermissionDenied("Solo RR.HH., Planillas, Contabilidad o el propio trabajador pueden consultar el resumen.")
            if trabajador_id is not None and trabajador_id != perfil.trabajador_id:
                raise PermissionDenied("No puede consultar el resumen de otro trabajador.")
            trabajador_id = perfil.trabajador_id

        filas = servicio_cierre.consultar_resumen_periodo(
            empresa_id=empresa_id,
            periodo=(request.query_params.get("periodo") or "").strip() or None,
            trabajador_id=trabajador_id,
            centro_costo_id=_entero_query(
                request.query_params.get("centro_costo_id"), "centro_costo_id"
            ),
        )
        return Response(ResumenPeriodoSerializer(filas, many=True).data)

    @extend_schema(
        summary="Obtener horas trabajadas y horas extra por centro de costo (Contabilidad)",
        description="Agrega `asistencia.v_resumen_periodo` por centro de costo (cuenta 62, CA-08).",
        parameters=[OpenApiParameter("periodo", str, OpenApiParameter.QUERY, required=False)],
        responses={200: ResumenCentroCostoSerializer(many=True)},
        tags=["Cierre y Reportes"],
    )
    @action(detail=False, methods=["get"], url_path="por-centro-costo")
    def por_centro_costo(self, request):
        perfil = obtener_perfil(request)
        if not _tiene_acceso_consumidor_resumen(request, perfil):
            raise PermissionDenied(
                "Solo Contabilidad, Planillas o RR.HH. pueden consultar las horas por centro de costo."
            )
        empresa_id = perfil.empresa_id or _entero_query(
            request.query_params.get("empresa_id"), "empresa_id"
        )
        filas = servicio_cierre.consultar_horas_por_centro_costo(
            empresa_id=empresa_id,
            periodo=(request.query_params.get("periodo") or "").strip() or None,
        )
        return Response(ResumenCentroCostoSerializer(filas, many=True).data)

    @extend_schema(
        summary="Exportar asistencia en Excel (.xlsx) con hojas Detalle y Resumen",
        description=(
            "Descarga un libro `.xlsx` con las hojas `Detalle` (CA-05) y `Resumen` (CA-06). "
            "Acepta `?periodo=AAAAMM` o `?desde=AAAA-MM-DD&hasta=AAAA-MM-DD`; la hoja `Detalle` "
            "se puede exportar por fechas aunque el mes aún no esté cerrado (CA-07). Solo RR.HH. (403)."
        ),
        parameters=[
            OpenApiParameter("periodo", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("desde", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("hasta", str, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("trabajador_id", int, OpenApiParameter.QUERY, required=False),
        ],
        tags=["Cierre y Reportes"],
    )
    @action(detail=False, methods=["get"], url_path="exportar-excel")
    def exportar_excel(self, request):
        perfil = obtener_perfil(request)
        if not perfil.es_rrhh:
            raise PermissionDenied("Solo el personal de RR.HH. puede exportar el archivo Excel.")
        empresa_id = perfil.empresa_id or _entero_query(
            request.query_params.get("empresa_id"), "empresa_id"
        )
        periodo = (request.query_params.get("periodo") or "").strip() or None
        desde = _fecha_query(request.query_params.get("desde"), "desde")
        hasta = _fecha_query(request.query_params.get("hasta"), "hasta")
        trabajador_id = _entero_query(
            request.query_params.get("trabajador_id"), "trabajador_id"
        )
        contenido, nombre = servicio_cierre.generar_excel_asistencia(
            empresa_id=empresa_id,
            periodo=periodo,
            desde=desde,
            hasta=hasta,
            trabajador_id=trabajador_id,
        )
        respuesta = HttpResponse(
            contenido,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        return respuesta


@extend_schema_view(
    list=extend_schema(
        summary="Horas por centro de costo para Contabilidad",
        parameters=[OpenApiParameter("periodo", str, OpenApiParameter.QUERY, required=False)],
        responses={200: ResumenCentroCostoSerializer(many=True)},
        tags=["Cierre y Reportes"],
    ),
)
class HorasCentroCostoViewSet(viewsets.ViewSet):
    """Endpoint directo `/api/asistencia/horas-centro-costo/` para el módulo de Contabilidad (CA-08)."""

    def list(self, request):
        return ResumenPeriodoViewSet().por_centro_costo(request)
