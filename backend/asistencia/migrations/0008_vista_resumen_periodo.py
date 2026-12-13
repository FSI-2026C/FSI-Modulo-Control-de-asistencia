"""Migración 0008 · HU-07 · Vista de solo lectura asistencia.v_resumen_periodo (#59)."""
from django.db import migrations

SQL_CREAR_VISTA = """
CREATE OR REPLACE VIEW asistencia.v_resumen_periodo AS
SELECT
    ad.empresa_id,
    ad.periodo,
    ad.trabajador_id,
    t.centro_costo_id,
    COUNT(*) FILTER (WHERE ad.estado_codigo NOT IN ('DES', 'FER'))::integer AS dias_laborables,
    COUNT(*) FILTER (WHERE ea.cuenta_trabajado = 'S')::integer AS dias_trabajados,
    COUNT(*) FILTER (WHERE ad.estado_codigo = 'TAR')::integer AS num_tardanzas,
    COALESCE(SUM(ad.minutos_tardanza), 0)::integer AS min_tardanza,
    COUNT(*) FILTER (WHERE ea.cuenta_falta = 'S')::integer AS dias_falta,
    COUNT(*) FILTER (WHERE ad.estado_codigo = 'FJU')::integer AS dias_falta_just,
    COUNT(*) FILTER (WHERE ad.estado_codigo = 'PER')::integer AS dias_permiso,
    COUNT(*) FILTER (WHERE ad.estado_codigo = 'VAC')::integer AS dias_vacaciones,
    COUNT(*) FILTER (WHERE ad.estado_codigo = 'DME')::integer AS dias_desc_medico,
    COALESCE(SUM(ad.minutos_trabajados), 0)::integer AS min_trabajados,
    COALESCE(SUM(ad.minutos_extra), 0)::integer AS min_extra,
    p.cerrado_en
FROM asistencia.asistencia_diaria ad
INNER JOIN asistencia.periodo_asistencia p
    ON p.empresa_id = ad.empresa_id
   AND p.periodo = ad.periodo
INNER JOIN asistencia.estado_asistencia ea
    ON ea.codigo = ad.estado_codigo
LEFT JOIN core_trabajador t
    ON t.id = ad.trabajador_id
WHERE p.estado = 'CER'
GROUP BY ad.empresa_id, ad.periodo, ad.trabajador_id, t.centro_costo_id, p.cerrado_en;
"""

SQL_ELIMINAR_VISTA = "DROP VIEW IF EXISTS asistencia.v_resumen_periodo;"


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_registrodiasimulado_db_table"),
        ("asistencia", "0007_solicitud_permiso_hora_extra"),
    ]

    operations = [
        migrations.RunSQL(sql=SQL_CREAR_VISTA, reverse_sql=SQL_ELIMINAR_VISTA),
    ]
