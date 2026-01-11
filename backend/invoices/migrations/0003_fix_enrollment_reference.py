# Migration to add enrollment_id field reference in invoices
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('invoices', '0002_fix_partial_indexes'),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                ALTER TABLE invoices_invoice
                ADD COLUMN IF NOT EXISTS enrollment_id BIGINT NULL REFERENCES materials_subjectenrollment(id) ON DELETE SET NULL;
            """,
            reverse_sql="""
                ALTER TABLE invoices_invoice DROP COLUMN IF EXISTS enrollment_id;
            """,
        ),
    ]
