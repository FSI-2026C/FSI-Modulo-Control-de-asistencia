"""Serializers del módulo Control de Asistencia.

- HU-01 · Turnos: contrato de `/api/asistencia/turnos/` (CA-02 a CA-05 y CA-09).
- HU-02/HU-03 · Marcaciones: contrato de `/api/asistencia/marcaciones/`
  (CA-02 a CA-12 de HU-02). La hora NUNCA viene del cliente: la fija el servidor.

Las reglas de persistencia viven en `asistencia.services`.
"""
from collections import Counter

from rest_framework import serializers

from asistencia.models import Dispositivo, Estado, Marcacion, SiNo, TipoDispositivo, Turno, TurnoDia
from asistencia.services import marcaciones as servicio_marcaciones
from asistencia.services import turnos as servicio_turnos
from asistencia.validators import validar_texto_libre
from core.models import Trabajador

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

# HU-04/HU-05: contratos de catálogos externos y puntos de marcación.
from core.models import BitacoraCambio

class TrabajadorCatalogoSerializer(serializers.ModelSerializer):
    nombre_completo = serializers.CharField(source="apellidos_nombres", read_only=True)
    establecimiento_id = serializers.IntegerField(read_only=True)
    centro_costo_id = serializers.IntegerField(read_only=True)
    jefe_directo_id = serializers.IntegerField(read_only=True)
    class Meta:
        model = Trabajador
        fields = ["id", "empresa_id", "codigo", "nombre_completo", "fecha_ingreso", "fecha_cese", "activo", "establecimiento_id", "centro_costo_id", "jefe_directo_id", "rol"]

class DispositivoSerializer(serializers.ModelSerializer):
    tipo_dispositivo = serializers.SlugRelatedField(
        slug_field="codigo", queryset=TipoDispositivo.objects.filter(estado="A")
    )
    class Meta:
        model = Dispositivo
        fields = ["id", "empresa_id", "establecimiento_id", "tipo_dispositivo", "codigo", "nombre", "estado", "creado_en", "creado_por", "actualizado_en", "actualizado_por"]
        read_only_fields = ["id", "creado_en", "creado_por", "actualizado_en", "actualizado_por"]

