from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("scheduling", "0022_document_legacy_models_removal"),
    ]

    operations = [
        migrations.RunPython(
            code=lambda apps, schema_editor: None,
            reverse_code=lambda apps, schema_editor: None,
        )
    ]
