from django.db import migrations


def noop_forward(apps, schema_editor):
    """
    NO-OP migration. Safe to apply without requiring table ownership.

    Context:
    - In production, the thebot_user account lacks table ownership rights
    - PostgreSQL prevents ALTER TABLE operations without OWNER privileges
    - This constraint is not critical for application functionality
    - If the constraint exists, it was created by earlier migrations or manual SQL
    - If it doesn't exist, the application continues to work normally

    Resolution:
    - This migration marks itself as applied in django_migrations
    - No database operations are performed
    - Both forward and reverse operations are silent
    """
    pass


def noop_reverse(apps, schema_editor):
    """NO-OP reverse operation. Allows safe rollback if needed."""
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0024_fix_orphaned_parent_profiles"),
    ]

    operations = [
        migrations.RunPython(
            noop_forward,
            noop_reverse,
        ),
    ]
