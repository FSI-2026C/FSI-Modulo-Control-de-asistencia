"""Modelos del esquema `asistencia` (ver Diccionario de Datos del módulo).

Todas las tablas llevan `empresa_id` (diseño multiempresa) y los campos de
auditoría `creado_en`, `creado_por`, `actualizado_en` y `actualizado_por`.
No hay borrado físico en catálogos ni configuración: se usa `estado = I`.
"""
from django.db import models
from django.db.models import F, Q


class Estado(models.TextChoices):
    """Estado de habilitación del registro (baja lógica)."""

    ACTIVO = "A", "Activo"
    INACTIVO = "I", "Inactivo"


class SiNo(models.TextChoices):
    SI = "S", "Sí"
    NO = "N", "No"


class AuditoriaModel(models.Model):
    """Campos de auditoría comunes a toda tabla del módulo.

    `actualizado_en` y `actualizado_por` quedan nulos hasta la primera
    modificación (los completa la capa de servicios, no el ORM).
    """

    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.CharField(max_length=128)
    actualizado_en = models.DateTimeField(null=True, blank=True)
    actualizado_por = models.CharField(max_length=128, null=True, blank=True)

    class Meta:
        abstract = True


class Turno(AuditoriaModel):
    """E5M_TURNO · Horario base de trabajo (tabla asistencia.turno)."""

    TOLERANCIA_MIN = 0
    TOLERANCIA_MAX = 120
    REFRIGERIO_MIN = 0
    REFRIGERIO_MAX = 180

    id = models.AutoField(primary_key=True, db_column="turno_id")
    empresa_id = models.BigIntegerField()
    nombre = models.CharField(max_length=100)
    hora_entrada = models.TimeField()
    hora_salida = models.TimeField()
    tolerancia_min = models.PositiveSmallIntegerField(default=10)
    refrigerio_min = models.PositiveSmallIntegerField(default=0)
    cruza_medianoche = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."turno'
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "nombre"], name="uq_turno_empresa_nombre"
            ),
            models.CheckConstraint(
                condition=Q(tolerancia_min__gte=0) & Q(tolerancia_min__lte=120),
                name="ck_turno_tolerancia_0_120",
            ),
            models.CheckConstraint(
                condition=Q(refrigerio_min__gte=0) & Q(refrigerio_min__lte=180),
                name="ck_turno_refrigerio_0_180",
            ),
            models.CheckConstraint(
                condition=Q(cruza_medianoche__in=["S", "N"]),
                name="ck_turno_cruza_medianoche_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]),
                name="ck_turno_estado_ai",
            ),
            # Si no cruza la medianoche, la salida debe ser posterior a la entrada.
            models.CheckConstraint(
                condition=Q(cruza_medianoche="S")
                | Q(hora_salida__gt=F("hora_entrada")),
                name="ck_turno_salida_mayor_entrada_o_cruza",
            ),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.hora_entrada:%H:%M}-{self.hora_salida:%H:%M})"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO

    def dias_activos(self):
        """Días del turno vigentes (estado A) ordenados de lunes (1) a domingo (7)."""
        return self.dias.filter(estado=Estado.ACTIVO).order_by("dia_semana")


class TurnoDia(AuditoriaModel):
    """E5M_TURNO_DIA · Días de la semana de cada turno (tabla asistencia.turno_dia).

    `dia_semana`: 1 = lunes … 7 = domingo (ISO 8601). Un día aparece una sola
    vez por turno. Un día no laborable (N) genera estado DES en la consolidación.
    """

    DIA_MIN = 1
    DIA_MAX = 7

    id = models.AutoField(primary_key=True, db_column="turno_dia_id")
    turno = models.ForeignKey(
        Turno, on_delete=models.PROTECT, related_name="dias", db_column="turno_id"
    )
    dia_semana = models.PositiveSmallIntegerField()
    laborable = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.SI
    )
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."turno_dia'
        ordering = ["turno_id", "dia_semana"]
        constraints = [
            models.UniqueConstraint(
                fields=["turno", "dia_semana"], name="uq_turno_dia_turno_dia"
            ),
            models.CheckConstraint(
                condition=Q(dia_semana__gte=1) & Q(dia_semana__lte=7),
                name="ck_turno_dia_dia_semana_1_7",
            ),
            models.CheckConstraint(
                condition=Q(laborable__in=["S", "N"]),
                name="ck_turno_dia_laborable_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]),
                name="ck_turno_dia_estado_ai",
            ),
        ]

    def __str__(self):
        return f"{self.turno_id} · día {self.dia_semana} ({self.laborable})"


# ----------------------------------------------------------------------
# Catálogos (E5Z_*) · carga inicial por seed en la migración 0002.
# PK = código legible de 3 letras; nunca se borran, se inactivan.
# ----------------------------------------------------------------------
class CatalogoModel(AuditoriaModel):
    """Base de los catálogos referenciales del módulo."""

    codigo = models.CharField(max_length=3, primary_key=True)
    descripcion = models.CharField(max_length=100)
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        abstract = True
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} · {self.descripcion}"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO


class TipoMarcacion(CatalogoModel):
    """E5Z_TIPO_MARCACION · ENT, SAL, IRF, FRF (tabla asistencia.tipo_marcacion)."""

    ENTRADA = "ENT"
    SALIDA = "SAL"
    INICIO_REFRIGERIO = "IRF"
    FIN_REFRIGERIO = "FRF"

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."tipo_marcacion'
        constraints = [
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_tipo_marcacion_estado_ai"
            ),
        ]


class TipoDispositivo(CatalogoModel):
    """E5Z_TIPO_DISPOSITIVO · WEB, MOV, QRC, MAN, BIO (tabla asistencia.tipo_dispositivo).

    `requiere_ubicacion` = S solo para MOV. BIO se documenta pero queda inactivo en la v1.
    """

    WEB = "WEB"
    MOVIL = "MOV"
    QR = "QRC"
    MANUAL = "MAN"
    BIOMETRICO = "BIO"

    requiere_ubicacion = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."tipo_dispositivo'
        constraints = [
            models.CheckConstraint(
                condition=Q(requiere_ubicacion__in=["S", "N"]),
                name="ck_tipo_dispositivo_requiere_ubicacion_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_tipo_dispositivo_estado_ai"
            ),
        ]


class EstadoAsistencia(CatalogoModel):
    """E5Z_ESTADO_ASISTENCIA · PRE, TAR, FAL, FJU, PER, VAC, DME, FER, DES."""

    cuenta_trabajado = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )
    cuenta_falta = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."estado_asistencia'
        constraints = [
            models.CheckConstraint(
                condition=Q(cuenta_trabajado__in=["S", "N"]),
                name="ck_estado_asistencia_cuenta_trabajado_sn",
            ),
            models.CheckConstraint(
                condition=Q(cuenta_falta__in=["S", "N"]),
                name="ck_estado_asistencia_cuenta_falta_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_estado_asistencia_estado_ai"
            ),
        ]


class TipoPermiso(CatalogoModel):
    """E5Z_TIPO_PERMISO · PCG, PSG, VAC, DME, JUS, LIC (tabla asistencia.tipo_permiso)."""

    con_goce = models.CharField(max_length=1, choices=SiNo.choices, default=SiNo.NO)
    requiere_sustento = models.CharField(
        max_length=1, choices=SiNo.choices, default=SiNo.NO
    )
    estado_resultante = models.ForeignKey(
        EstadoAsistencia,
        on_delete=models.PROTECT,
        related_name="tipos_permiso",
        db_column="estado_resultante",
    )

    class Meta(CatalogoModel.Meta):
        db_table = 'asistencia"."tipo_permiso'
        constraints = [
            models.CheckConstraint(
                condition=Q(con_goce__in=["S", "N"]), name="ck_tipo_permiso_con_goce_sn"
            ),
            models.CheckConstraint(
                condition=Q(requiere_sustento__in=["S", "N"]),
                name="ck_tipo_permiso_requiere_sustento_sn",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_tipo_permiso_estado_ai"
            ),
        ]


# ----------------------------------------------------------------------
# Configuración · Dispositivo (E5M_DISPOSITIVO)
# ----------------------------------------------------------------------
class Dispositivo(AuditoriaModel):
    """E5M_DISPOSITIVO · Punto de marcación por sede (tabla asistencia.dispositivo).

    `codigo` es el identificador que el dispositivo envía en cada marcación;
    es único por empresa. `establecimiento_id` va sin FK en la primera
    migración (core.establecimiento la publica Chapter Back).
    """

    id = models.AutoField(primary_key=True, db_column="dispositivo_id")
    empresa_id = models.BigIntegerField()
    establecimiento_id = models.BigIntegerField()
    tipo_dispositivo = models.ForeignKey(
        TipoDispositivo,
        on_delete=models.PROTECT,
        related_name="dispositivos",
        db_column="tipo_dispositivo",
    )
    codigo = models.CharField(max_length=64)
    nombre = models.CharField(max_length=100)
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."dispositivo'
        ordering = ["empresa_id", "codigo"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "codigo"], name="uq_dispositivo_empresa_codigo"
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]), name="ck_dispositivo_estado_ai"
            ),
        ]

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO

    @property
    def requiere_ubicacion(self) -> bool:
        return self.tipo_dispositivo.requiere_ubicacion == SiNo.SI


# ----------------------------------------------------------------------
# Operación · Marcación (E5T_MARCACION) · SOLO INSERT y SELECT
# ----------------------------------------------------------------------
class Marcacion(models.Model):
    """E5T_MARCACION · Evento crudo e inmutable (tabla asistencia.marcacion).

    No se edita ni se borra: la corrección es una nueva marcación manual con
    bitácora (historia posterior). Solo registra creación (sin actualizado_*).
    `fecha_hora` la fija el servidor en UTC. `trabajador_id` va sin FK hasta
    que Personal publique core.trabajador (Arquitectura, punto 6).
    La inmutabilidad se refuerza en la BD con un trigger (migración 0003).
    """

    LATITUD_MIN, LATITUD_MAX = -90, 90
    LONGITUD_MIN, LONGITUD_MAX = -180, 180
    OBSERVACION_MAX = 200

    id = models.BigAutoField(primary_key=True, db_column="marcacion_id")
    empresa_id = models.BigIntegerField()
    trabajador_id = models.BigIntegerField()
    fecha_hora = models.DateTimeField()
    tipo_marcacion = models.ForeignKey(
        TipoMarcacion,
        on_delete=models.PROTECT,
        related_name="marcaciones",
        db_column="tipo_marcacion",
    )
    dispositivo = models.ForeignKey(
        Dispositivo,
        on_delete=models.PROTECT,
        related_name="marcaciones",
        db_column="dispositivo_id",
    )
    es_manual = models.CharField(max_length=1, choices=SiNo.choices, default=SiNo.NO)
    observacion = models.CharField(max_length=200, null=True, blank=True)
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=10, decimal_places=6, null=True, blank=True)
    ip_origen = models.CharField(max_length=45, null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.CharField(max_length=128)

    class Meta:
        db_table = 'asistencia"."marcacion'
        ordering = ["fecha_hora", "id"]
        indexes = [
            models.Index(
                fields=["trabajador_id", "fecha_hora"], name="ix_marcacion_trabajador_fecha"
            ),
            models.Index(fields=["empresa_id", "fecha_hora"], name="ix_marcacion_empresa_fecha"),
        ]
        constraints = [
            # CA-03: duplicado exacto rechazado también en la BD.
            models.UniqueConstraint(
                fields=["trabajador_id", "fecha_hora", "tipo_marcacion"],
                name="uq_marcacion_trabajador_fecha_tipo",
            ),
            models.CheckConstraint(
                condition=Q(es_manual__in=["S", "N"]), name="ck_marcacion_es_manual_sn"
            ),
            # CA-08: coordenadas dentro de rango y latitud siempre con longitud.
            models.CheckConstraint(
                condition=Q(latitud__isnull=True)
                | (Q(latitud__gte=-90) & Q(latitud__lte=90)),
                name="ck_marcacion_latitud_rango",
            ),
            models.CheckConstraint(
                condition=Q(longitud__isnull=True)
                | (Q(longitud__gte=-180) & Q(longitud__lte=180)),
                name="ck_marcacion_longitud_rango",
            ),
            models.CheckConstraint(
                condition=(Q(latitud__isnull=True) & Q(longitud__isnull=True))
                | (Q(latitud__isnull=False) & Q(longitud__isnull=False)),
                name="ck_marcacion_latitud_con_longitud",
            ),
        ]

    def __str__(self):
        return f"{self.trabajador_id} · {self.tipo_marcacion_id} · {self.fecha_hora:%Y-%m-%d %H:%M:%S}"


# ----------------------------------------------------------------------
# HU-04 · Configuración y operación de horarios: Feriado y AsignacionTurno
# ----------------------------------------------------------------------
class Feriado(AuditoriaModel):
    """E5M_FERIADO · Calendario de feriados generales o por sede (tabla asistencia.feriado).

    `establecimiento_id` nulo indica que el feriado aplica a toda la empresa;
    con valor aplica únicamente a esa sede. Baja lógica (`estado = I`).
    """

    DESCRIPCION_MAX = 150

    id = models.AutoField(primary_key=True, db_column="feriado_id")
    empresa_id = models.BigIntegerField()
    establecimiento_id = models.BigIntegerField(null=True, blank=True)
    fecha = models.DateField()
    descripcion = models.CharField(max_length=150)
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."feriado'
        ordering = ["fecha", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "fecha"],
                condition=Q(estado="A", establecimiento_id__isnull=True),
                name="uq_feriado_emp_fecha_general_act",
            ),
            models.UniqueConstraint(
                fields=["empresa_id", "establecimiento_id", "fecha"],
                condition=Q(estado="A", establecimiento_id__isnull=False),
                name="uq_feriado_emp_sede_fecha_act",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]),
                name="ck_feriado_estado_ai",
            ),
        ]

    def __str__(self):
        alcance = f"sede {self.establecimiento_id}" if self.establecimiento_id else "general"
        return f"{self.fecha:%Y-%m-%d} · {self.descripcion} ({alcance})"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO


class AsignacionTurno(AuditoriaModel):
    """E5T_ASIGNACION_TURNO · Vigencia e historial de turnos por trabajador (tabla asistencia.asignacion_turno).

    No se sobreescribe ni se borra físicamente: al cambiar de turno se cierra la
    vigencia anterior (`fecha_fin = nueva.fecha_inicio - 1 día`, `estado = I`) y
    se inserta una nueva fila activa conservando el historial (CA-05 de HU-04).
    """

    id = models.BigAutoField(primary_key=True, db_column="asignacion_id")
    empresa_id = models.BigIntegerField()
    trabajador_id = models.BigIntegerField()
    turno = models.ForeignKey(
        Turno,
        on_delete=models.PROTECT,
        related_name="asignaciones",
        db_column="turno_id",
    )
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True)
    estado = models.CharField(
        max_length=1, choices=Estado.choices, default=Estado.ACTIVO
    )

    class Meta:
        db_table = 'asistencia"."asignacion_turno'
        ordering = ["-fecha_inicio", "-id"]
        indexes = [
            models.Index(
                fields=["trabajador_id", "fecha_inicio"],
                name="ix_asig_turno_trab_fec_ini",
            ),
            models.Index(
                fields=["empresa_id", "trabajador_id"],
                name="ix_asig_turno_emp_trab",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=F("fecha_inicio")),
                name="ck_asignacion_turno_rango_fechas",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["A", "I"]),
                name="ck_asignacion_turno_estado_ai",
            ),
        ]

    def __str__(self):
        fin = f"{self.fecha_fin:%Y-%m-%d}" if self.fecha_fin else "vigente"
        return f"Trabajador {self.trabajador_id} → Turno {self.turno_id} ({self.fecha_inicio:%Y-%m-%d}..{fin})"

    @property
    def activo(self) -> bool:
        return self.estado == Estado.ACTIVO


# ----------------------------------------------------------------------
# HU-05 · Consolidación: PeriodoAsistencia y AsistenciaDiaria
# ----------------------------------------------------------------------
class EstadoPeriodo(models.TextChoices):
    """Estado del periodo mensual de asistencia (E5T_PERIODO_ASISTENCIA)."""

    ABIERTO = "ABI", "Abierto"
    CERRADO = "CER", "Cerrado"


class PeriodoAsistencia(AuditoriaModel):
    """E5T_PERIODO_ASISTENCIA · Periodo mensual por empresa (tabla asistencia.periodo_asistencia).

    `periodo` tiene formato `AAAAMM`. Un periodo cerrado (`CER`) bloquea recálculos,
    marcaciones manuales, permisos, horas extra y cambios en feriados de ese mes.
    """

    id = models.BigAutoField(primary_key=True, db_column="periodo_id")
    periodo = models.CharField(max_length=6)
    empresa_id = models.BigIntegerField()
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    estado = models.CharField(
        max_length=3, choices=EstadoPeriodo.choices, default=EstadoPeriodo.ABIERTO
    )
    cerrado_en = models.DateTimeField(null=True, blank=True)
    cerrado_por = models.CharField(max_length=128, null=True, blank=True)
    reaperturas = models.PositiveSmallIntegerField(default=0)
    motivo_reapertura = models.CharField(max_length=300, null=True, blank=True)

    class Meta:
        db_table = 'asistencia"."periodo_asistencia'
        ordering = ["-periodo", "empresa_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "periodo"],
                name="uq_periodo_asistencia_emp_per",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["ABI", "CER"]),
                name="ck_periodo_asistencia_estado",
            ),
            models.CheckConstraint(
                condition=Q(fecha_fin__gte=F("fecha_inicio")),
                name="ck_periodo_asistencia_fechas",
            ),
            models.CheckConstraint(
                condition=Q(reaperturas__gte=0) & Q(reaperturas__lte=99),
                name="ck_periodo_asistencia_reaperturas",
            ),
        ]

    def __str__(self):
        return f"Empresa {self.empresa_id} · {self.periodo} ({self.estado})"

    @property
    def abierto(self) -> bool:
        return self.estado == EstadoPeriodo.ABIERTO


class AsistenciaDiaria(AuditoriaModel):
    """E5T_ASISTENCIA_DIARIA · Consolidado diario por trabajador (tabla asistencia.asistencia_diaria).

    Se genera mediante el servicio de consolidación a partir de marcaciones,
    turno vigente, feriados, solicitudes aprobadas y horas extra aprobadas.
    """

    id = models.BigAutoField(primary_key=True, db_column="asistencia_diaria_id")
    trabajador_id = models.BigIntegerField()
    fecha = models.DateField()
    empresa_id = models.BigIntegerField()
    turno = models.ForeignKey(
        Turno,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="asistencias_diarias",
        db_column="turno_id",
    )
    primera_entrada = models.DateTimeField(null=True, blank=True)
    ultima_salida = models.DateTimeField(null=True, blank=True)
    minutos_trabajados = models.PositiveSmallIntegerField(default=0)
    minutos_tardanza = models.PositiveSmallIntegerField(default=0)
    minutos_extra = models.PositiveSmallIntegerField(default=0)
    estado = models.ForeignKey(
        EstadoAsistencia,
        on_delete=models.PROTECT,
        related_name="asistencias_diarias",
        db_column="estado_codigo",
    )
    periodo = models.CharField(max_length=6)
    solicitud_id = models.BigIntegerField(null=True, blank=True)
    recalculado_en = models.DateTimeField()

    class Meta:
        db_table = 'asistencia"."asistencia_diaria'
        ordering = ["fecha", "trabajador_id"]
        indexes = [
            models.Index(
                fields=["empresa_id", "periodo"],
                name="ix_asd_empresa_periodo",
            ),
            models.Index(
                fields=["empresa_id", "fecha"],
                name="ix_asd_empresa_fecha",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["trabajador_id", "fecha"],
                name="uq_asistencia_diaria_trab_fecha",
            ),
            models.CheckConstraint(
                condition=Q(minutos_trabajados__gte=0) & Q(minutos_trabajados__lte=1440),
                name="ck_asd_min_trabajados",
            ),
            models.CheckConstraint(
                condition=Q(minutos_tardanza__gte=0) & Q(minutos_tardanza__lte=1440),
                name="ck_asd_min_tardanza",
            ),
            models.CheckConstraint(
                condition=Q(minutos_extra__gte=0) & Q(minutos_extra__lte=1440),
                name="ck_asd_min_extra",
            ),
            models.CheckConstraint(
                condition=Q(primera_entrada__isnull=True)
                | Q(ultima_salida__isnull=True)
                | Q(ultima_salida__gte=F("primera_entrada")),
                name="ck_asd_salida_gte_entrada",
            ),
        ]

    def __str__(self):
        return f"Trabajador {self.trabajador_id} · {self.fecha:%Y-%m-%d} ({self.estado_id})"


# ----------------------------------------------------------------------
# HU-06 · SolicitudPermiso y HoraExtra
# ----------------------------------------------------------------------
class EstadoFlujo(models.TextChoices):
    """Estados de flujo de aprobación (E5T_SOLICITUD_PERMISO y E5T_HORA_EXTRA)."""

    PENDIENTE = "PEN", "Pendiente"
    APROBADA = "APR", "Aprobada"
    RECHAZADA = "REC", "Rechazada"
    ANULADA = "ANU", "Anulada"


class SolicitudPermiso(AuditoriaModel):
    """E5T_SOLICITUD_PERMISO · Permisos, vacaciones, licencias y justificaciones (tabla asistencia.solicitud_permiso).

    Inicia en `PEN`; solo puede transicionar una vez a un estado final (`APR`, `REC` o `ANU`).
    """

    MOTIVO_MAX = 500
    SUSTENTO_MAX = 200
    OBSERVACION_RES_MAX = 300

    id = models.BigAutoField(primary_key=True, db_column="solicitud_id")
    empresa_id = models.BigIntegerField()
    trabajador_id = models.BigIntegerField()
    tipo_permiso = models.ForeignKey(
        TipoPermiso,
        on_delete=models.PROTECT,
        related_name="solicitudes",
        db_column="tipo_permiso",
    )
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    motivo = models.CharField(max_length=500)
    sustento_ref = models.CharField(max_length=200, null=True, blank=True)
    estado = models.CharField(
        max_length=3, choices=EstadoFlujo.choices, default=EstadoFlujo.PENDIENTE
    )
    resuelto_por = models.CharField(max_length=128, null=True, blank=True)
    resuelto_en = models.DateTimeField(null=True, blank=True)
    observacion_resolucion = models.CharField(max_length=300, null=True, blank=True)

    class Meta:
        db_table = 'asistencia"."solicitud_permiso'
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(
                fields=["trabajador_id", "estado", "fecha_inicio"],
                name="ix_sol_perm_trab_est_fec",
            ),
            models.Index(
                fields=["empresa_id", "estado"],
                name="ix_sol_perm_emp_est",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_fin__gte=F("fecha_inicio")),
                name="ck_sol_permiso_fechas",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["PEN", "APR", "REC", "ANU"]),
                name="ck_sol_permiso_estado",
            ),
        ]

    def __str__(self):
        return f"Solicitud {self.pk} · Trabajador {self.trabajador_id} · {self.tipo_permiso_id} ({self.estado})"


class HoraExtra(AuditoriaModel):
    """E5T_HORA_EXTRA · Trabajo adicional sujeto a aprobación (tabla asistencia.hora_extra).

    Solo los registros en estado `APR` se suman a `minutos_extra` en `asistencia_diaria`.
    """

    MINUTOS_MIN = 1
    MINUTOS_MAX = 1440
    MOTIVO_MAX = 300

    id = models.BigAutoField(primary_key=True, db_column="hora_extra_id")
    empresa_id = models.BigIntegerField()
    trabajador_id = models.BigIntegerField()
    fecha = models.DateField()
    minutos = models.PositiveSmallIntegerField()
    motivo = models.CharField(max_length=300)
    estado = models.CharField(
        max_length=3, choices=EstadoFlujo.choices, default=EstadoFlujo.PENDIENTE
    )
    resuelto_por = models.CharField(max_length=128, null=True, blank=True)
    resuelto_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'asistencia"."hora_extra'
        ordering = ["-fecha", "-id"]
        indexes = [
            models.Index(
                fields=["trabajador_id", "fecha", "estado"],
                name="ix_hora_extra_trab_fec_est",
            ),
            models.Index(
                fields=["empresa_id", "estado"],
                name="ix_hora_extra_emp_est",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(minutos__gte=1) & Q(minutos__lte=1440),
                name="ck_hora_extra_minutos_1_1440",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["PEN", "APR", "REC", "ANU"]),
                name="ck_hora_extra_estado",
            ),
        ]

    def __str__(self):
        return f"HoraExtra {self.pk} · Trabajador {self.trabajador_id} · {self.fecha:%Y-%m-%d} ({self.minutos} min, {self.estado})"
