from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0002_hu04_hu06_hu05"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.AlterModelTable(
                    name="registrodiasimulado",
                    table="core_registrodiasimulado",
                ),
            ],
        ),
    ]
