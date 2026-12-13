from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('core', '0001_initial')]
    operations = [
        migrations.AddField(model_name='trabajador', name='rol', field=models.CharField(default='TRABAJADOR', max_length=30)),
        migrations.AddField(model_name='trabajador', name='jefe_directo', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='reportes', to='core.trabajador')),
        migrations.CreateModel(name='BitacoraCambio', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('empresa_id', models.BigIntegerField()), ('entidad', models.CharField(max_length=80)), ('entidad_id', models.CharField(max_length=64)), ('accion', models.CharField(max_length=30)), ('detalle', models.JSONField(default=dict)), ('actor', models.CharField(max_length=128)), ('creado_en', models.DateTimeField(auto_now_add=True))], options={'db_table': 'public"."bitacora_cambio', 'ordering': ['-creado_en', '-id']}),
        migrations.CreateModel(name='RegistroDiaSimulado', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('empresa_id', models.BigIntegerField()), ('fecha', models.DateField()), ('estado', models.CharField(max_length=3)), ('turno_nombre', models.CharField(max_length=100)), ('es_feriado', models.BooleanField(default=False)), ('observacion', models.CharField(blank=True, max_length=160)), ('trabajador', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='core.trabajador'))], options={'db_table': 'public"."core_registrodiasimulado', 'ordering': ['fecha', 'trabajador_id'], 'constraints': [models.UniqueConstraint(fields=('trabajador', 'fecha'), name='uq_registro_simulado_trabajador_fecha')]}),
        migrations.RunSQL("CREATE OR REPLACE FUNCTION public.fn_bitacora_cambio_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'bitacora_cambio es append-only'; END; $$;", "DROP FUNCTION IF EXISTS public.fn_bitacora_cambio_inmutable();"),
        migrations.RunSQL("CREATE TRIGGER trg_bitacora_cambio_inmutable BEFORE UPDATE OR DELETE ON public.bitacora_cambio FOR EACH ROW EXECUTE FUNCTION public.fn_bitacora_cambio_inmutable();", "DROP TRIGGER IF EXISTS trg_bitacora_cambio_inmutable ON public.bitacora_cambio;"),
        migrations.RunSQL("CREATE TRIGGER trg_bitacora_cambio_no_truncate BEFORE TRUNCATE ON public.bitacora_cambio FOR EACH STATEMENT EXECUTE FUNCTION public.fn_bitacora_cambio_inmutable();", "DROP TRIGGER IF EXISTS trg_bitacora_cambio_no_truncate ON public.bitacora_cambio;"),
    ]
