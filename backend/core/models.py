from django.db import models


class Establecimiento(models.Model):
    codigo_anexo = models.CharField(max_length=4)
    nombre = models.CharField(max_length=100)
    direccion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class CentroCosto(models.Model):
    codigo = models.CharField(max_length=24, unique=True)
    descripcion = models.CharField(max_length=100)
    activo = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.codigo} - {self.descripcion}"


class Trabajador(models.Model):
    empresa_id = models.BigIntegerField()
    codigo = models.CharField(max_length=11)
    tipo_documento = models.CharField(max_length=1)  # Tabla 2 SUNAT
    numero_documento = models.CharField(max_length=15)
    apellidos_nombres = models.CharField(max_length=100)
    fecha_ingreso = models.DateField()
    fecha_cese = models.DateField(null=True, blank=True)
    establecimiento = models.ForeignKey(
        Establecimiento, null=True, blank=True, on_delete=models.PROTECT
    )
    centro_costo = models.ForeignKey(
        CentroCosto, null=True, blank=True, on_delete=models.PROTECT
    )
    activo = models.BooleanField(default=True)
    jefe_directo = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reportes")
    rol = models.CharField(max_length=30, default="TRABAJADOR")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["empresa_id", "tipo_documento", "numero_documento"],
                name="uq_trabajador_documento",
            )
        ]

    def __str__(self):
        return self.apellidos_nombres

class BitacoraCambio(models.Model):
    """Registro de auditoría append-only; no se actualiza ni elimina."""
    empresa_id = models.BigIntegerField()
    entidad = models.CharField(max_length=80)
    entidad_id = models.CharField(max_length=64)
    accion = models.CharField(max_length=30)
    detalle = models.JSONField(default=dict)
    actor = models.CharField(max_length=128)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'public"."bitacora_cambio'
        ordering = ["-creado_en", "-id"]

class RegistroDiaSimulado(models.Model):
    """Consolidado de ejemplo para validar el mes antes de integrar Planillas."""
    empresa_id = models.BigIntegerField()
    trabajador = models.ForeignKey(Trabajador, on_delete=models.CASCADE)
    fecha = models.DateField()
    estado = models.CharField(max_length=3)
    turno_nombre = models.CharField(max_length=100)
    es_feriado = models.BooleanField(default=False)
    observacion = models.CharField(max_length=160, blank=True)
    class Meta:
        db_table = 'public"."core_registrodiasimulado'
        constraints = [models.UniqueConstraint(fields=["trabajador", "fecha"], name="uq_registro_simulado_trabajador_fecha")]
        ordering = ["fecha", "trabajador_id"]
