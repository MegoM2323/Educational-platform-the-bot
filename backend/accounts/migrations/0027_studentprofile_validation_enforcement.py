"""
StudentProfile validation enforcement - migrate to application-level validation.

This empty migration documents the migration to:
1. Hard validation in StudentProfile.clean() method
2. Enhanced validation in StudentProfileUpdateSerializer
3. Defense-in-depth validation across queryset + model + serializer

Note: Database CheckConstraints are NOT used because Django CheckConstraint
does not support joined field lookups (e.g., tutor__role='tutor').
Validation is enforced purely at application level, providing:
- Better error messages in Russian
- Easier to update without database schema changes
- Comprehensive NULL handling to prevent AttributeError
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        (
            "accounts",
            "0026_remove_telegramlinktoken_accounts_te_token_e7659f_idx_and_more",
        ),
    ]

    operations = [
        # This migration serves as a documentation checkpoint for the validation
        # enhancement. No database schema changes are required because constraints
        # are enforced at the application level.
    ]
