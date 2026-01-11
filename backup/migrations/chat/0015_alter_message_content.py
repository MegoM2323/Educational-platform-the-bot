# Generated migration - message content schema alignment

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("chat", "0014_add_content_index"),
    ]

    operations = [
        migrations.AlterField(
            model_name="message",
            name="content",
            field=models.TextField(
                max_length=5000,
                help_text="Message content (max 5000 characters, required)",
                db_index=True,
            ),
        ),
    ]
