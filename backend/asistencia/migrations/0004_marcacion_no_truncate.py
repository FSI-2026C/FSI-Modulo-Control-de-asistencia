from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("asistencia", "0003_marcacion")]

    operations = [
        migrations.RunSQL(
            sql="""
            CREATE TRIGGER trg_marcacion_no_truncate
                BEFORE TRUNCATE ON asistencia.marcacion
                FOR EACH STATEMENT EXECUTE FUNCTION asistencia.fn_marcacion_inmutable();
            """,
            reverse_sql="DROP TRIGGER IF EXISTS trg_marcacion_no_truncate ON asistencia.marcacion;",
        )
    ]