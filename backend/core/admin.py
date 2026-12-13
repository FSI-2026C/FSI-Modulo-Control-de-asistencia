from django.contrib import admin

from .models import CentroCosto, Establecimiento, Rol, Trabajador

admin.site.register(Rol)
admin.site.register(Establecimiento)
admin.site.register(CentroCosto)


@admin.register(Trabajador)
class TrabajadorAdmin(admin.ModelAdmin):
    list_display = ("id", "empresa_id", "codigo", "apellidos_nombres", "rol", "jefe_directo", "activo")
    list_filter = ("empresa_id", "rol", "activo")
    search_fields = ("codigo", "apellidos_nombres", "numero_documento")
