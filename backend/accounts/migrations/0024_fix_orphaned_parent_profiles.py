"""
Data migration to fix orphaned PARENT users without ParentProfile.

This migration ensures all User instances with role=PARENT have a corresponding
ParentProfile instance. If orphaned states exist, they are automatically created.

The validation and auto-creation is now enforced at model level via:
1. Signal handler: auto_create_user_profile() creates ParentProfile on user creation
2. Model validation: User.clean() raises error if PARENT without ParentProfile
3. Data migration: This migration fixes any existing orphaned states
"""
from django.db import migrations


def fix_orphaned_parent_profiles(apps, schema_editor):
    """Find all PARENT users without ParentProfile and create missing profiles."""
    User = apps.get_model('accounts', 'User')
    ParentProfile = apps.get_model('accounts', 'ParentProfile')

    orphaned = User.objects.filter(
        role='parent'
    ).exclude(parent_profile__isnull=False)

    created_count = 0
    for user in orphaned:
        _, was_created = ParentProfile.objects.get_or_create(user=user)
        if was_created:
            created_count += 1

    if created_count > 0:
        print(f"[Migration] Fixed {created_count} orphaned PARENT users by creating missing ParentProfiles")


def noop_reverse(apps, schema_editor):
    """Reversing this migration is not supported - orphaned states should not be recreated."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0023_alter_studentprofile_grade_and_more'),
    ]

    operations = [
        migrations.RunPython(fix_orphaned_parent_profiles, noop_reverse),
    ]
