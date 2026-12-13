from django.contrib import admin

from .models import (
    AsignacionTurno,
    AsistenciaDiaria,
    Dispositivo,
    EstadoAsistencia,
    Feriado,
    HoraExtra,
    Marcacion,
    PeriodoAsistencia,
    SolicitudPermiso,
    TipoDispositivo,
    TipoMarcacion,
    TipoPermiso,
    Turno,
    TurnoDia,
)


class TurnoDiaInline(admin.TabularInline):
    model = TurnoDia
    extra = 0
    fields = ("dia_semana", "laborable", "estado", "creado_por")


@admin.register(Turno)
class TurnoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "nombre",
        "hora_entrada",
        "hora_salida",
        "tolerancia_min",
        "refrigerio_min",
        "cruza_medianoche",
        "estado",
    )
    list_filter = ("estado", "empresa_id", "cruza_medianoche")
    search_fields = ("nombre",)
    readonly_fields = ("creado_en", "actualizado_en")
    inlines = [TurnoDiaInline]


class CatalogoAdmin(admin.ModelAdmin):
    """Catálogos: se editan y se inactivan, nunca se borran (baja lógica)."""

    list_display = ("codigo", "descripcion", "estado")
    list_filter = ("estado",)
    search_fields = ("codigo", "descripcion")
    readonly_fields = ("creado_en", "actualizado_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TipoMarcacion)
class TipoMarcacionAdmin(CatalogoAdmin):
    pass


@admin.register(TipoDispositivo)
class TipoDispositivoAdmin(CatalogoAdmin):
    list_display = ("codigo", "descripcion", "requiere_ubicacion", "estado")


@admin.register(EstadoAsistencia)
class EstadoAsistenciaAdmin(CatalogoAdmin):
    list_display = ("codigo", "descripcion", "cuenta_trabajado", "cuenta_falta", "estado")


@admin.register(TipoPermiso)
class TipoPermisoAdmin(CatalogoAdmin):
    list_display = (
        "codigo",
        "descripcion",
        "con_goce",
        "requiere_sustento",
        "estado_resultante",
        "estado",
    )


@admin.register(Dispositivo)
class DispositivoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "establecimiento_id",
        "codigo",
        "nombre",
        "tipo_dispositivo",
        "estado",
    )
    list_filter = ("estado", "empresa_id", "tipo_dispositivo")
    search_fields = ("codigo", "nombre")
    readonly_fields = ("creado_en", "actualizado_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Marcacion)
class MarcacionAdmin(admin.ModelAdmin):
    """Solo lectura: la marcación es inmutable y se registra únicamente por la API."""

    list_display = (
        "id",
        "empresa_id",
        "trabajador_id",
        "fecha_hora",
        "tipo_marcacion",
        "dispositivo",
        "es_manual",
        "ip_origen",
        "creado_por",
    )
    list_filter = ("tipo_marcacion", "es_manual", "empresa_id")
    search_fields = ("trabajador_id", "observacion")
    date_hierarchy = "fecha_hora"
    ordering = ("-fecha_hora",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Feriado)
class FeriadoAdmin(admin.ModelAdmin):
    list_display = ("id", "empresa_id", "establecimiento_id", "fecha", "descripcion", "estado")
    list_filter = ("estado", "empresa_id")
    search_fields = ("descripcion",)
    readonly_fields = ("creado_en", "actualizado_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AsignacionTurno)
class AsignacionTurnoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "trabajador_id",
        "turno",
        "fecha_inicio",
        "fecha_fin",
        "estado",
    )
    list_filter = ("estado", "empresa_id", "turno")
    readonly_fields = ("creado_en", "actualizado_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PeriodoAsistencia)
class PeriodoAsistenciaAdmin(admin.ModelAdmin):
    list_display = ("periodo", "empresa_id", "fecha_inicio", "fecha_fin", "estado", "reaperturas")
    list_filter = ("estado", "empresa_id")
    readonly_fields = ("creado_en", "actualizado_en", "cerrado_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AsistenciaDiaria)
class AsistenciaDiariaAdmin(admin.ModelAdmin):
    list_display = (
        "trabajador_id",
        "fecha",
        "empresa_id",
        "turno",
        "estado",
        "minutos_trabajados",
        "minutos_tardanza",
        "minutos_extra",
        "periodo",
    )
    list_filter = ("estado", "empresa_id", "periodo")
    readonly_fields = ("creado_en", "actualizado_en", "recalculado_en")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SolicitudPermiso)
class SolicitudPermisoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "trabajador_id",
        "tipo_permiso",
        "fecha_inicio",
        "fecha_fin",
        "estado",
        "resuelto_por",
    )
    list_filter = ("estado", "tipo_permiso", "empresa_id")
    readonly_fields = ("creado_en", "actualizado_en", "resuelto_en")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HoraExtra)
class HoraExtraAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "empresa_id",
        "trabajador_id",
        "fecha",
        "minutos",
        "estado",
        "resuelto_por",
    )
    list_filter = ("estado", "empresa_id")
    readonly_fields = ("creado_en", "actualizado_en", "resuelto_en")

    def has_delete_permission(self, request, obj=None):
        return False
