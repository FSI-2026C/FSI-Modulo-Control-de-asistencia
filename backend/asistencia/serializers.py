"""Serializers del módulo Control de Asistencia.

- HU-01 · Turnos: contrato de `/api/asistencia/turnos/` (CA-02 a CA-05 y CA-09).
- HU-02/HU-03 · Marcaciones: contrato de `/api/asistencia/marcaciones/`
  (CA-02 a CA-12 de HU-02). La hora NUNCA viene del cliente: la fija el servidor.

Las reglas de persistencia viven en `asistencia.services`.
"""
from collections import Counter

import re

from asistencia.models import BitacoraCambio, Dispositivo, Estado, Marcacion, SiNo, Turno, TurnoDia
from asistencia.services import dispositivos as servicio_dispositivos
from asistencia.models import (
    AsignacionTurno,
    AsistenciaDiaria,
    Dispositivo,
    Estado,
    Feriado,
    Marcacion,
    PeriodoAsistencia,
    SiNo,
    TipoDispositivo,
    Turno,
    TurnoDia,
)
from asistencia.services import consolidacion as servicio_consolidacion
from asistencia.services import horarios as servicio_horarios
from asistencia.services import marcaciones as servicio_marcaciones
from asistencia.services import personal as servicio_personal
from asistencia.services import turnos as servicio_turnos
from asistencia.validators import validar_texto_libre
from core.models import Establecimiento, Trabajador

from rest_framework import serializers

from asistencia.models import BitacoraCambio, Dispositivo, Estado, Marcacion, SiNo, Turno, TurnoDia
from asistencia.services import dispositivos as servicio_dispositivos
from asistencia.models import Dispositivo, Estado, Marcacion, SiNo, TipoDispositivo, Turno, TurnoDia
from asistencia.services import marcaciones as servicio_marcaciones
from asistencia.services import personal as servicio_personal
from asistencia.services import turnos as servicio_turnos
from asistencia.validators import validar_texto_libre
from core.models import Establecimiento, Trabajador

NOMBRES_DIA = {
    1: "lunes",
    2: "martes",
    3: "miércoles",
    4: "jueves",
    5: "viernes",
    6: "sábado",
    7: "domingo",
}


class TurnoDiaSerializer(serializers.ModelSerializer):
    """Un día de la semana del turno: 1 = lunes … 7 = domingo."""

    dia_semana = serializers.IntegerField(
        min_value=TurnoDia.DIA_MIN,
        max_value=TurnoDia.DIA_MAX,
        help_text="1 = lunes … 7 = domingo (ISO 8601).",
    )
    laborable = serializers.ChoiceField(
        choices=SiNo.choices,
        default=SiNo.SI,
        help_text="S = laborable; N = descanso (genera estado DES al consolidar).",
    )

    class Meta:
        model = TurnoDia
        fields = ["id", "dia_semana", "laborable"]
        read_only_fields = ["id"]


class TurnoSerializer(serializers.ModelSerializer):
    """Turno con sus días anidados (lectura y escritura)."""

    nombre = serializers.CharField(
        max_length=100,
        validators=[validar_texto_libre],
        help_text="Único por empresa. No admite los caracteres | / \\",
    )
    hora_entrada = serializers.TimeField(
        format="%H:%M", input_formats=["%H:%M", "%H:%M:%S"]
    )
    hora_salida = serializers.TimeField(
        format="%H:%M", input_formats=["%H:%M", "%H:%M:%S"]
    )
    tolerancia_min = serializers.IntegerField(
        min_value=Turno.TOLERANCIA_MIN,
        max_value=Turno.TOLERANCIA_MAX,
        default=10,
        help_text="Minutos de tolerancia tras la hora de entrada (0 a 120).",
    )
    refrigerio_min = serializers.IntegerField(
        min_value=Turno.REFRIGERIO_MIN,
        max_value=Turno.REFRIGERIO_MAX,
        default=0,
        help_text="Minutos de refrigerio que se restan del tiempo trabajado (0 a 180).",
    )
    cruza_medianoche = serializers.ChoiceField(
        choices=SiNo.choices,
        default=SiNo.NO,
        help_text="S si la jornada termina al día siguiente de iniciar.",
    )
    dias = TurnoDiaSerializer(
        many=True,
        required=False,
        help_text="Días de la semana del turno. Un día no puede repetirse.",
    )

    class Meta:
        model = Turno
        fields = [
            "id",
            "empresa_id",
            "nombre",
            "hora_entrada",
            "hora_salida",
            "tolerancia_min",
            "refrigerio_min",
            "cruza_medianoche",
            "estado",
            "dias",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        read_only_fields = [
            "id",
            "estado",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        extra_kwargs = {
            "empresa_id": {
                "min_value": 1,
                "help_text": "Empresa a la que pertenece el turno (multiempresa).",
            },
        }
        # La unicidad (empresa_id, nombre) se valida en validate() con un
        # mensaje legible sobre el campo `nombre` (CA-02), no con el validador
        # genérico de DRF.
        validators = []

    # ------------------------------------------------------------------
    # Validaciones por campo
    # ------------------------------------------------------------------
    def validate_nombre(self, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre del turno no puede estar vacío.")
        return valor

    def validate_dias(self, dias: list[dict]) -> list[dict]:
        """CA-05 / Issue #62: sin días repetidos y con al menos un día laborable."""
        conteo = Counter(d["dia_semana"] for d in dias)
        repetidos = sorted(dia for dia, veces in conteo.items() if veces > 1)
        if repetidos:
            nombres = ", ".join(f"{d} ({NOMBRES_DIA[d]})" for d in repetidos)
            raise serializers.ValidationError(
                f"El día de la semana no puede repetirse en el mismo turno: {nombres}."
            )
        if not any(d.get("laborable", SiNo.SI) == SiNo.SI for d in dias):
            raise serializers.ValidationError(servicio_turnos.MENSAJE_DIA_LABORABLE)
        return dias

    # ------------------------------------------------------------------
    # Validaciones cruzadas
    # ------------------------------------------------------------------
    def _valor(self, datos: dict, campo: str):
        """Valor enviado o, en una edición parcial, el valor actual del turno."""
        if campo in datos:
            return datos[campo]
        if self.instance is not None:
            return getattr(self.instance, campo)
        return None

    def validate(self, datos: dict) -> dict:
        errores = {}

        # Issue #62: un turno dado de baja (estado I) no puede editarse.
        if self.instance is not None and self.instance.estado == Estado.INACTIVO:
            errores["estado"] = [
                f"El turno «{self.instance.nombre}» está dado de baja (estado I) y no puede editarse."
            ]

        # Issue #62: al crear (o reemplazar con PUT) es obligatorio definir al menos un día laborable.
        if "dias" not in datos and (self.instance is None or not self.partial):
            errores["dias"] = [servicio_turnos.MENSAJE_DIA_LABORABLE]

        # CA-02: nombre único por empresa (sin distinguir mayúsculas).
        empresa_id = self._valor(datos, "empresa_id")
        nombre = self._valor(datos, "nombre")
        if empresa_id is not None and nombre:
            repetido = Turno.objects.filter(empresa_id=empresa_id, nombre__iexact=nombre)
            if self.instance is not None:
                repetido = repetido.exclude(pk=self.instance.pk)
            if repetido.exists():
                errores["nombre"] = [
                    f"Ya existe un turno con el nombre «{nombre}» en la empresa {empresa_id}."
                ]

        # CA-03: salida anterior (o igual) a la entrada solo si cruza la medianoche.
        hora_entrada = self._valor(datos, "hora_entrada")
        hora_salida = self._valor(datos, "hora_salida")
        cruza = self._valor(datos, "cruza_medianoche") or SiNo.NO
        if hora_entrada is not None and hora_salida is not None and cruza == SiNo.NO:
            if hora_salida <= hora_entrada:
                errores["hora_salida"] = [
                    "La hora de salida debe ser posterior a la hora de entrada. "
                    "Si el turno termina al día siguiente, envíe cruza_medianoche = S."
                ]

        if errores:
            raise serializers.ValidationError(errores)
        return datos

    # ------------------------------------------------------------------
    # Persistencia (delegada a la capa de servicios)
    # ------------------------------------------------------------------
    def create(self, validated_data: dict) -> Turno:
        actor = validated_data.pop("actor", "sistema")
        dias = validated_data.pop("dias", None)
        return servicio_turnos.crear_turno(validated_data, dias, actor)

    def update(self, instance: Turno, validated_data: dict) -> Turno:
        actor = validated_data.pop("actor", "sistema")
        dias = validated_data.pop("dias", None)
        return servicio_turnos.actualizar_turno(instance, validated_data, dias, actor)

    def to_representation(self, instance: Turno) -> dict:
        datos = super().to_representation(instance)
        # CA-08: el detalle incluye sus días (solo los vigentes, de lunes a domingo).
        datos["dias"] = TurnoDiaSerializer(instance.dias_activos(), many=True).data
        return datos


# ======================================================================
# HU-02 · Marcaciones
# ======================================================================

class MarcacionSerializer(serializers.ModelSerializer):
    """Marcación: entrada (contrato mínimo) y salida (con datos legibles)."""

    trabajador = serializers.IntegerField(
        source="trabajador_id",
        min_value=1,
        help_text="Identificador del trabajador que marca.",
    )
    trabajador_nombre = serializers.SerializerMethodField(
        help_text="Apellidos y nombres del trabajador (solo lectura)."
    )
    tipo_marcacion = serializers.CharField(
        max_length=3,
        help_text="ENT = entrada, SAL = salida, IRF = inicio refrigerio, FRF = fin refrigerio.",
    )
    dispositivo = serializers.CharField(
        max_length=64,
        help_text="Código del dispositivo (identificador único por empresa) desde el que se marca.",
    )
    dispositivo_nombre = serializers.CharField(
        source="dispositivo.nombre", read_only=True
    )
    tipo_dispositivo = serializers.CharField(
        source="dispositivo.tipo_dispositivo_id",
        read_only=True,
        help_text="Método de marcación del dispositivo: WEB, MOV, QRC o MAN.",
    )
    es_manual = serializers.ChoiceField(
        choices=SiNo.choices,
        default=SiNo.NO,
        help_text="En el Sprint 1 solo se acepta N (la marcación manual de RR.HH. es una historia posterior).",
    )
    observacion = serializers.CharField(
        max_length=Marcacion.OBSERVACION_MAX,
        required=False,
        allow_null=True,
        allow_blank=True,
        validators=[validar_texto_libre],
        help_text="Texto libre opcional (máx. 200). No admite los caracteres | / \\",
    )
    latitud = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        required=False,
        allow_null=True,
        min_value=Marcacion.LATITUD_MIN,
        max_value=Marcacion.LATITUD_MAX,
        help_text="Solo método móvil (MOV). Entre -90 y 90.",
    )
    longitud = serializers.DecimalField(
        max_digits=10,
        decimal_places=6,
        required=False,
        allow_null=True,
        min_value=Marcacion.LONGITUD_MIN,
        max_value=Marcacion.LONGITUD_MAX,
        help_text="Solo método móvil (MOV). Entre -180 y 180. Obligatoria si se envía latitud.",
    )

    class Meta:
        model = Marcacion
        fields = [
            "id",
            "empresa_id",
            "trabajador",
            "trabajador_nombre",
            "tipo_marcacion",
            "fecha_hora",
            "dispositivo",
            "dispositivo_nombre",
            "tipo_dispositivo",
            "es_manual",
            "observacion",
            "latitud",
            "longitud",
            "ip_origen",
            "creado_en",
            "creado_por",
        ]
        # CA-02: fecha_hora es de solo lectura; si el cliente la envía se ignora.
        read_only_fields = ["id", "empresa_id", "fecha_hora", "ip_origen", "creado_en", "creado_por"]

    # ------------------------------------------------------------------
    # Validaciones por campo
    # ------------------------------------------------------------------
    def validate_tipo_marcacion(self, valor: str):
        return servicio_marcaciones.resolver_tipo_marcacion(valor.strip().upper())

    def validate_dispositivo(self, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El código del dispositivo es obligatorio.")
        return valor

    def validate_es_manual(self, valor: str) -> str:
        """CA-11: en el Sprint 1 solo se aceptan marcaciones con es_manual = N."""
        if valor == SiNo.SI:
            raise serializers.ValidationError(
                "En este sprint solo se aceptan marcaciones automáticas (es_manual = N). "
                "La marcación manual de RR.HH. llegará en una historia posterior."
            )
        return valor

    def validate_observacion(self, valor):
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    # ------------------------------------------------------------------
    # Validaciones cruzadas
    # ------------------------------------------------------------------
    def validate(self, datos: dict) -> dict:
        try:
            trabajador = servicio_marcaciones.resolver_trabajador(datos["trabajador_id"])
        except serializers.ValidationError as error:
            raise serializers.ValidationError({"trabajador": error.detail})
        try:
            dispositivo = servicio_marcaciones.resolver_dispositivo(
                trabajador.empresa_id, datos["dispositivo"]
            )
        except serializers.ValidationError as error:
            raise serializers.ValidationError({"dispositivo": error.detail})

        # CA-08: latitud sin longitud (o al revés) responde 400; solo el método móvil guarda coordenadas.
        latitud = datos.get("latitud")
        longitud = datos.get("longitud")
        errores = {}
        if latitud is not None and longitud is None:
            errores["longitud"] = ["La longitud es obligatoria cuando se envía latitud."]
        if longitud is not None and latitud is None:
            errores["latitud"] = ["La latitud es obligatoria cuando se envía longitud."]
        if (latitud is not None or longitud is not None) and not dispositivo.requiere_ubicacion:
            errores["latitud"] = [
                f"Las coordenadas solo se aceptan en dispositivos móviles (MOV); "
                f"«{dispositivo.codigo}» es de tipo {dispositivo.tipo_dispositivo_id}."
            ]
        if errores:
            raise serializers.ValidationError(errores)

        datos["trabajador"] = trabajador
        datos["dispositivo"] = dispositivo
        return datos

    # ------------------------------------------------------------------
    # Persistencia (delegada a la capa de servicios)
    # ------------------------------------------------------------------
    def create(self, validated_data: dict) -> Marcacion:
        return servicio_marcaciones.registrar_marcacion(
            trabajador=validated_data["trabajador"],
            tipo_marcacion=validated_data["tipo_marcacion"],
            dispositivo=validated_data["dispositivo"],
            actor=validated_data.get("actor", "sistema"),
            observacion=validated_data.get("observacion"),
            latitud=validated_data.get("latitud"),
            longitud=validated_data.get("longitud"),
            ip_origen=validated_data.get("ip_origen"),
        )

    def update(self, instance, validated_data):  # pragma: no cover - CA-09
        raise serializers.ValidationError("La marcación es inmutable: no se puede modificar.")

    # ------------------------------------------------------------------
    # Representación
    # ------------------------------------------------------------------
    def get_trabajador_nombre(self, marcacion: Marcacion) -> str | None:
        nombres = self.context.get("nombres_trabajadores")
        if nombres is not None:
            return nombres.get(marcacion.trabajador_id)
        trabajador = Trabajador.objects.filter(pk=marcacion.trabajador_id).only("apellidos_nombres").first()
        return trabajador.apellidos_nombres if trabajador else None

    def to_representation(self, marcacion: Marcacion) -> dict:
        datos = super().to_representation(marcacion)
        datos["tipo_marcacion"] = marcacion.tipo_marcacion_id
        datos["dispositivo"] = marcacion.dispositivo.codigo
        return datos


# ======================================================================
# HU-04 · Trabajadores (datos de Personal: hoy SIMULADOS)
# ======================================================================
class TrabajadorSerializer(serializers.ModelSerializer):
    """Trabajador con su sede, centro de costo, rol y jefe directo (solo lectura)."""

    nombre_completo = serializers.CharField(source="apellidos_nombres", read_only=True)
    establecimiento_nombre = serializers.SerializerMethodField()
    centro_costo_codigo = serializers.SerializerMethodField()
    centro_costo_descripcion = serializers.SerializerMethodField()
    rol = serializers.SerializerMethodField(help_text="Código del rol: TRB, JEF o RRH.")
    rol_nombre = serializers.SerializerMethodField()
    jefe_directo_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Trabajador
        fields = [
            "id",
            "empresa_id",
            "codigo",
            "tipo_documento",
            "numero_documento",
            "nombre_completo",
            "fecha_ingreso",
            "fecha_cese",
            "activo",
            "establecimiento_id",
            "establecimiento_nombre",
            "centro_costo_id",
            "centro_costo_codigo",
            "centro_costo_descripcion",
            "rol",
            "rol_nombre",
            "jefe_directo_id",
            "jefe_directo_nombre",
        ]
        read_only_fields = fields

    def get_establecimiento_nombre(self, t) -> str | None:
        return t.establecimiento.nombre if t.establecimiento_id else None

    def get_centro_costo_codigo(self, t) -> str | None:
        return t.centro_costo.codigo if t.centro_costo_id else None

    def get_centro_costo_descripcion(self, t) -> str | None:
        return t.centro_costo.descripcion if t.centro_costo_id else None

    def get_rol(self, t) -> str | None:
        return t.rol.codigo if t.rol_id else None

    def get_rol_nombre(self, t) -> str | None:
        return t.rol.nombre if t.rol_id else None

    def get_jefe_directo_nombre(self, t) -> str | None:
        return t.jefe_directo.apellidos_nombres if t.jefe_directo_id else None


# ======================================================================
# Issue #65 · Dispositivos (puntos de marcación)
# ======================================================================
PATRON_CODIGO_DISPOSITIVO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class DispositivoSerializer(serializers.ModelSerializer):
    """Dispositivo de marcación. La empresa sale de la sesión, no del cuerpo."""

    codigo = serializers.CharField(
        max_length=64,
        validators=[validar_texto_libre],
        help_text="Identificador que el dispositivo envía en cada marcación. Único por empresa; "
        "letras, números, punto, guion y guion bajo.",
    )
    nombre = serializers.CharField(max_length=100, validators=[validar_texto_libre])
    tipo_dispositivo = serializers.CharField(
        source="tipo_dispositivo_id",
        max_length=3,
        help_text="Método de marcación: WEB, MOV (con ubicación), QRC o MAN.",
    )
    tipo_dispositivo_nombre = serializers.CharField(
        source="tipo_dispositivo.descripcion", read_only=True
    )
    requiere_ubicacion = serializers.SerializerMethodField(
        help_text="S si el método exige coordenadas al marcar (móvil)."
    )
    establecimiento_id = serializers.IntegerField(min_value=1, help_text="Sede donde está el dispositivo.")
    establecimiento_nombre = serializers.SerializerMethodField()
    estado = serializers.ChoiceField(
        choices=Estado.choices,
        required=False,
        help_text="A = activo, I = dado de baja. La baja también se hace con DELETE.",
    )
    tiene_marcaciones = serializers.SerializerMethodField(
        help_text="Si ya registró marcaciones, su código y su tipo no pueden cambiar."
    )

    class Meta:
        model = Dispositivo
        fields = [
            "id",
            "empresa_id",
            "establecimiento_id",
            "establecimiento_nombre",
            "tipo_dispositivo",
            "tipo_dispositivo_nombre",
            "requiere_ubicacion",
            "codigo",
            "nombre",
            "estado",
            "tiene_marcaciones",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        read_only_fields = ["id", "empresa_id", "creado_en", "creado_por", "actualizado_en", "actualizado_por"]
        validators = []

    # ------------------------------------------------------------------
    # Validaciones por campo
    # ------------------------------------------------------------------
    def validate_codigo(self, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El código del dispositivo no puede estar vacío.")
        if not PATRON_CODIGO_DISPOSITIVO.match(valor):
            raise serializers.ValidationError(
                "El código solo admite letras, números, punto, guion y guion bajo, y debe empezar con letra o número."
            )
        excluir = self.instance.pk if self.instance is not None else None
        servicio_dispositivos.verificar_codigo_unico(self.context["empresa_id"], valor, excluir)
        return valor

    def validate_nombre(self, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre del dispositivo no puede estar vacío.")
        return valor

    def validate_tipo_dispositivo(self, valor: str) -> str:
        return servicio_dispositivos.resolver_tipo(valor.strip().upper()).codigo

    def validate_establecimiento_id(self, valor: int) -> int:
        actual = self.instance.establecimiento_id if self.instance is not None else None
        if valor != actual:
            servicio_personal.resolver_establecimiento(valor)
        return valor

    # ------------------------------------------------------------------
    # Validaciones cruzadas
    # ------------------------------------------------------------------
    def validate(self, datos: dict) -> dict:
        if self.instance is not None and servicio_dispositivos.tiene_marcaciones(self.instance):
            errores = {}
            if "codigo" in datos and datos["codigo"] != self.instance.codigo:
                errores["codigo"] = [
                    "No se puede cambiar el código de un dispositivo que ya registró marcaciones. "
                    "Cree otro dispositivo y dé de baja este."
                ]
            if "tipo_dispositivo_id" in datos and datos["tipo_dispositivo_id"] != self.instance.tipo_dispositivo_id:
                errores["tipo_dispositivo"] = [
                    "No se puede cambiar el tipo de un dispositivo que ya registró marcaciones."
                ]
            if errores:
                raise serializers.ValidationError(errores)
        return datos

    # ------------------------------------------------------------------
    # Persistencia (delegada a la capa de servicios)
    # ------------------------------------------------------------------
    def create(self, validated_data: dict) -> Dispositivo:
        actor = validated_data.pop("actor", "sistema")
        return servicio_dispositivos.crear(validated_data, self.context["empresa_id"], actor)

    def update(self, instance: Dispositivo, validated_data: dict) -> Dispositivo:
        actor = validated_data.pop("actor", "sistema")
        return servicio_dispositivos.actualizar(instance, validated_data, actor)

    # ------------------------------------------------------------------
    # Representación
    # ------------------------------------------------------------------
    def get_requiere_ubicacion(self, dispositivo: Dispositivo) -> str:
        return dispositivo.tipo_dispositivo.requiere_ubicacion

    def get_establecimiento_nombre(self, dispositivo: Dispositivo) -> str | None:
        cache = self.context.setdefault("_nombres_sedes", {})
        if dispositivo.establecimiento_id not in cache:
            cache.update(servicio_personal.nombres_sedes([dispositivo.establecimiento_id]))
            cache.setdefault(dispositivo.establecimiento_id, None)
        return cache[dispositivo.establecimiento_id]

    def get_tiene_marcaciones(self, dispositivo: Dispositivo) -> bool:
        anotado = getattr(dispositivo, "tiene_marcaciones", None)
        if anotado is not None:
            return bool(anotado)
        return servicio_dispositivos.tiene_marcaciones(dispositivo)


# ======================================================================
# HU-06 · Bitácora de cambios (solo lectura)
# ======================================================================
class BitacoraCambioSerializer(serializers.ModelSerializer):
    class Meta:
        model = BitacoraCambio
        fields = ["id", "empresa_id", "entidad", "entidad_id", "accion", "detalle", "creado_en", "creado_por"]
        read_only_fields = fields


class SedeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Establecimiento
        fields = ["id", "codigo_anexo", "nombre", "direccion"]
        read_only_fields = fields

# ======================================================================
# HU-04 · Asignación de turnos y feriados
# ======================================================================
class AsignacionTurnoSerializer(serializers.ModelSerializer):
    """Contrato de `/api/asistencia/asignaciones-turno/` (CA-01 a CA-06 de HU-04)."""

    empresa_id = serializers.IntegerField(required=False, min_value=1)
    trabajador = serializers.IntegerField(
        source="trabajador_id",
        min_value=1,
        help_text="Identificador del trabajador al que se asigna el turno.",
    )
    trabajador_nombre = serializers.SerializerMethodField(read_only=True)
    turno = serializers.IntegerField(
        source="turno_id",
        min_value=1,
        help_text="Identificador del turno activo a asignar.",
    )
    turno_nombre = serializers.CharField(source="turno.nombre", read_only=True)
    hora_entrada = serializers.TimeField(
        source="turno.hora_entrada", format="%H:%M", read_only=True
    )
    hora_salida = serializers.TimeField(
        source="turno.hora_salida", format="%H:%M", read_only=True
    )
    fecha_inicio = serializers.DateField(help_text="Primer día de vigencia (AAAA-MM-DD).")
    fecha_fin = serializers.DateField(
        required=False,
        allow_null=True,
        default=None,
        help_text="Último día de vigencia (AAAA-MM-DD). Nulo = vigente sin fecha de término.",
    )

    class Meta:
        model = AsignacionTurno
        fields = [
            "id",
            "empresa_id",
            "trabajador",
            "trabajador_nombre",
            "turno",
            "turno_nombre",
            "hora_entrada",
            "hora_salida",
            "fecha_inicio",
            "fecha_fin",
            "estado",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        read_only_fields = [
            "id",
            "trabajador_nombre",
            "turno_nombre",
            "hora_entrada",
            "hora_salida",
            "estado",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]

    def to_internal_value(self, data):
        if isinstance(data, dict):
            copia = dict(data)
            if "trabajador" not in copia and "trabajador_id" in copia:
                copia["trabajador"] = copia["trabajador_id"]
            if "turno" not in copia and "turno_id" in copia:
                copia["turno"] = copia["turno_id"]
            data = copia
        return super().to_internal_value(data)

    def validate(self, datos: dict) -> dict:
        if self.instance is not None:
            if datos.get("fecha_fin") is None:
                raise serializers.ValidationError(
                    {"fecha_fin": ["Indique la fecha de fin para cerrar la vigencia de la asignación."]}
                )
            return datos

        empresa_sesion = self.context.get("empresa_id")
        trabajador = servicio_horarios.resolver_trabajador_asignacion(
            datos["trabajador_id"], empresa_id=empresa_sesion
        )
        if "empresa_id" in datos and datos["empresa_id"] != trabajador.empresa_id:
            raise serializers.ValidationError(
                {"empresa_id": ["La empresa no coincide con la del trabajador."]}
            )
        turno = servicio_horarios.resolver_turno_activo(
            datos["turno_id"], trabajador.empresa_id
        )
        servicio_horarios.validar_rango_en_vinculo_laboral(
            trabajador, datos["fecha_inicio"], datos.get("fecha_fin")
        )
        datos["trabajador_obj"] = trabajador
        datos["turno_obj"] = turno
        return datos

    def create(self, validated_data: dict) -> AsignacionTurno:
        return servicio_horarios.asignar_turno(
            trabajador=validated_data["trabajador_obj"],
            turno=validated_data["turno_obj"],
            fecha_inicio=validated_data["fecha_inicio"],
            fecha_fin=validated_data.get("fecha_fin"),
            actor=validated_data.get("actor", "sistema"),
        )

    def update(self, instance: AsignacionTurno, validated_data: dict) -> AsignacionTurno:
        return servicio_horarios.cerrar_vigencia_asignacion(
            instance,
            fecha_fin=validated_data["fecha_fin"],
            actor=validated_data.get("actor", "sistema"),
        )

    def get_trabajador_nombre(self, obj: AsignacionTurno) -> str | None:
        nombres = self.context.get("nombres_trabajadores")
        if nombres is not None:
            return nombres.get(obj.trabajador_id)
        trab = Trabajador.objects.filter(pk=obj.trabajador_id).only("apellidos_nombres").first()
        return trab.apellidos_nombres if trab else None


class FeriadoSerializer(serializers.ModelSerializer):
    """Contrato de `/api/asistencia/feriados/` (CA-07 y CA-08 de HU-04)."""

    empresa_id = serializers.IntegerField(required=False, min_value=1)
    establecimiento_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
        min_value=1,
        help_text="Sede a la que aplica el feriado. Nulo = feriado general para toda la empresa.",
    )
    establecimiento_nombre = serializers.SerializerMethodField(read_only=True)
    es_general = serializers.SerializerMethodField(read_only=True)
    descripcion = serializers.CharField(
        max_length=Feriado.DESCRIPCION_MAX,
        validators=[validar_texto_libre],
        help_text="Nombre o motivo del feriado (máx. 150, sin | / \\).",
    )

    class Meta:
        model = Feriado
        fields = [
            "id",
            "empresa_id",
            "establecimiento_id",
            "establecimiento_nombre",
            "es_general",
            "fecha",
            "descripcion",
            "estado",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        read_only_fields = [
            "id",
            "establecimiento_nombre",
            "es_general",
            "estado",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        validators = []

    def to_internal_value(self, data):
        if isinstance(data, dict) and "establecimiento_id" not in data and "establecimiento" in data:
            copia = dict(data)
            copia["establecimiento_id"] = copia["establecimiento"]
            data = copia
        return super().to_internal_value(data)

    def validate_descripcion(self, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("La descripción del feriado no puede estar vacía.")
        return valor

    def validate(self, datos: dict) -> dict:
        empresa_sesion = self.context.get("empresa_id")
        if self.instance is None:
            empresa_id = datos.get("empresa_id") or empresa_sesion
            if empresa_id is None:
                raise serializers.ValidationError(
                    {"empresa_id": ["Indique la empresa del feriado."]}
                )
            if empresa_sesion is not None and empresa_id != empresa_sesion:
                raise serializers.ValidationError(
                    {"empresa_id": ["No puede registrar feriados para otra empresa."]}
                )
            datos["empresa_id"] = empresa_id
        elif "empresa_id" in datos and datos["empresa_id"] != self.instance.empresa_id:
            raise serializers.ValidationError(
                {"empresa_id": ["No puede trasladar un feriado a otra empresa."]}
            )
        return datos

    def create(self, validated_data: dict) -> Feriado:
        actor = validated_data.pop("actor", "sistema")
        return servicio_horarios.crear_feriado(
            empresa_id=validated_data["empresa_id"],
            fecha=validated_data["fecha"],
            descripcion=validated_data["descripcion"],
            establecimiento_id=validated_data.get("establecimiento_id"),
            actor=actor,
        )

    def update(self, instance: Feriado, validated_data: dict) -> Feriado:
        actor = validated_data.pop("actor", "sistema")
        return servicio_horarios.actualizar_feriado(instance, validated_data, actor=actor)

    def get_establecimiento_nombre(self, obj: Feriado) -> str | None:
        if obj.establecimiento_id is None:
            return None
        sedes = self.context.get("nombres_sedes")
        if sedes is not None:
            return sedes.get(obj.establecimiento_id)
        sede = Establecimiento.objects.filter(pk=obj.establecimiento_id).only("nombre").first()
        return sede.nombre if sede else None

    def get_es_general(self, obj: Feriado) -> bool:
        return obj.establecimiento_id is None


# ======================================================================
# HU-05 · Periodos y Asistencia Diaria
# ======================================================================
class PeriodoAsistenciaSerializer(serializers.ModelSerializer):
    """Contrato de `/api/asistencia/periodos/`."""

    empresa_id = serializers.IntegerField(required=False, min_value=1)

    class Meta:
        model = PeriodoAsistencia
        fields = [
            "id",
            "empresa_id",
            "periodo",
            "fecha_inicio",
            "fecha_fin",
            "estado",
            "cerrado_en",
            "cerrado_por",
            "reaperturas",
            "motivo_reapertura",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        read_only_fields = [
            "id",
            "fecha_inicio",
            "fecha_fin",
            "estado",
            "cerrado_en",
            "cerrado_por",
            "reaperturas",
            "motivo_reapertura",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        validators = []

    def validate_periodo(self, valor: str) -> str:
        valor = (valor or "").strip()
        servicio_consolidacion.rango_mes_de_periodo(valor)
        return valor

    def validate(self, datos: dict) -> dict:
        empresa_sesion = self.context.get("empresa_id")
        empresa_id = datos.get("empresa_id") or empresa_sesion
        if empresa_id is None:
            raise serializers.ValidationError({"empresa_id": ["Indique la empresa del periodo."]})
        if empresa_sesion is not None and empresa_id != empresa_sesion:
            raise serializers.ValidationError(
                {"empresa_id": ["No puede abrir periodos para otra empresa."]}
            )
        if PeriodoAsistencia.objects.filter(
            empresa_id=empresa_id, periodo=datos["periodo"]
        ).exists():
            raise serializers.ValidationError(
                {"periodo": [f"El periodo {datos['periodo']} ya existe en la empresa {empresa_id}."]}
            )
        datos["empresa_id"] = empresa_id
        return datos

    def create(self, validated_data: dict) -> PeriodoAsistencia:
        actor = validated_data.pop("actor", "sistema")
        inicio, fin = servicio_consolidacion.rango_mes_de_periodo(validated_data["periodo"])
        return PeriodoAsistencia.objects.create(
            empresa_id=validated_data["empresa_id"],
            periodo=validated_data["periodo"],
            fecha_inicio=inicio,
            fecha_fin=fin,
            creado_por=actor,
        )


class AsistenciaDiariaSerializer(serializers.ModelSerializer):
    """Contrato de lectura de `/api/asistencia/asistencia-diaria/` (CA-01 a CA-09 de HU-05)."""

    trabajador = serializers.IntegerField(source="trabajador_id", read_only=True)
    trabajador_nombre = serializers.SerializerMethodField(read_only=True)
    turno = serializers.IntegerField(source="turno_id", read_only=True, allow_null=True)
    turno_nombre = serializers.SerializerMethodField(read_only=True)
    estado = serializers.CharField(source="estado_id", read_only=True)
    estado_descripcion = serializers.CharField(source="estado.descripcion", read_only=True)
    horas_trabajadas = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = AsistenciaDiaria
        fields = [
            "id",
            "empresa_id",
            "trabajador",
            "trabajador_nombre",
            "fecha",
            "periodo",
            "turno",
            "turno_nombre",
            "primera_entrada",
            "ultima_salida",
            "minutos_trabajados",
            "horas_trabajadas",
            "minutos_tardanza",
            "minutos_extra",
            "estado",
            "estado_descripcion",
            "solicitud_id",
            "recalculado_en",
            "creado_en",
            "creado_por",
            "actualizado_en",
            "actualizado_por",
        ]
        read_only_fields = fields

    def get_trabajador_nombre(self, obj: AsistenciaDiaria) -> str | None:
        nombres = self.context.get("nombres_trabajadores")
        if nombres is not None:
            return nombres.get(obj.trabajador_id)
        trab = Trabajador.objects.filter(pk=obj.trabajador_id).only("apellidos_nombres").first()
        return trab.apellidos_nombres if trab else None

    def get_turno_nombre(self, obj: AsistenciaDiaria) -> str | None:
        return obj.turno.nombre if obj.turno_id and obj.turno else None

    def get_horas_trabajadas(self, obj: AsistenciaDiaria) -> float:
        return round(obj.minutos_trabajados / 60.0, 2)


class CalculoAsistenciaSerializer(serializers.Serializer):
    """Parámetros de `POST /api/asistencia/asistencia-diaria/calcular/` (o `/recalcular/`)."""

    empresa_id = serializers.IntegerField(required=False, min_value=1)
    trabajador_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    periodo = serializers.CharField(required=False, allow_blank=False, max_length=6)
    desde = serializers.DateField(required=False)
    hasta = serializers.DateField(required=False)

    def to_internal_value(self, data):
        if isinstance(data, dict) and "trabajador_id" not in data and "trabajador" in data:
            copia = dict(data)
            copia["trabajador_id"] = copia["trabajador"]
            data = copia
        return super().to_internal_value(data)

    def validate(self, datos: dict) -> dict:
        periodo = datos.get("periodo")
        desde = datos.get("desde")
        hasta = datos.get("hasta")
        if periodo and (desde is None and hasta is None):
            desde, hasta = servicio_consolidacion.rango_mes_de_periodo(periodo)
            datos["desde"] = desde
            datos["hasta"] = hasta
        elif desde is None or hasta is None:
            errores = {}
            if desde is None:
                errores["desde"] = ["Indique «desde» y «hasta» (AAAA-MM-DD), o «periodo» (AAAAMM)."]
            if hasta is None:
                errores["hasta"] = ["Indique «desde» y «hasta» (AAAA-MM-DD), o «periodo» (AAAAMM)."]
            raise serializers.ValidationError(errores)
        if datos["desde"] > datos["hasta"]:
            raise serializers.ValidationError(
                {"desde": ["«desde» no puede ser posterior a «hasta»."]}
            )
        return datos

