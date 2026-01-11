from django.db import migrations
import logging

logger = logging.getLogger(__name__)


def fix_orphaned_states(apps, schema_editor):
    """
    Fix orphaned states in user profiles:
    1. Create missing ParentProfile for users with role=PARENT
    2. Clear tutor references pointing to non-tutors
    3. Clear parent references pointing to non-parents

    All operations are logged for audit trail.
    """
    User = apps.get_model('accounts', 'User')
    StudentProfile = apps.get_model('accounts', 'StudentProfile')
    ParentProfile = apps.get_model('accounts', 'ParentProfile')

    audit_log = {
        'orphaned_parent_users': [],
        'created_parent_profiles': [],
        'broken_tutor_refs': [],
        'broken_parent_refs': [],
    }

    # FIX #1: Create missing ParentProfile for PARENT role users
    parent_users_without_profile = User.objects.filter(
        role='parent'
    ).exclude(
        parent_profile__isnull=False
    )

    for user in parent_users_without_profile:
        audit_log['orphaned_parent_users'].append(user.id)
        try:
            profile, created = ParentProfile.objects.get_or_create(user=user)
            if created:
                audit_log['created_parent_profiles'].append({
                    'user_id': user.id,
                    'email': user.email,
                })
                logger.warning(
                    f"[OrphanedState Fix] Created missing ParentProfile for "
                    f"PARENT user_id={user.id}, email={user.email}"
                )
        except Exception as e:
            logger.error(
                f"[OrphanedState Fix] Failed to create ParentProfile for "
                f"user_id={user.id}: {str(e)}"
            )

    # FIX #2: Clear tutor references pointing to non-TUTOR users
    broken_tutors = StudentProfile.objects.filter(
        tutor__isnull=False
    ).exclude(
        tutor__role='tutor'
    )

    tutor_count = broken_tutors.count()
    if tutor_count > 0:
        broken_tutor_data = list(broken_tutors.values_list('id', 'user_id', 'tutor__id', 'tutor__role'))
        for sp_id, student_id, tutor_id, tutor_role in broken_tutor_data:
            audit_log['broken_tutor_refs'].append({
                'student_profile_id': sp_id,
                'student_id': student_id,
                'broken_tutor_id': tutor_id,
                'broken_tutor_role': tutor_role,
            })

        broken_tutors.update(tutor=None)
        logger.warning(
            f"[OrphanedState Fix] Cleared {tutor_count} broken tutor references: "
            f"student_profile_ids={[d[0] for d in broken_tutor_data]}"
        )

    # FIX #3: Clear parent references pointing to non-PARENT users
    broken_parents = StudentProfile.objects.filter(
        parent__isnull=False
    ).exclude(
        parent__role='parent'
    )

    parent_count = broken_parents.count()
    if parent_count > 0:
        broken_parent_data = list(broken_parents.values_list('id', 'user_id', 'parent__id', 'parent__role'))
        for sp_id, student_id, parent_id, parent_role in broken_parent_data:
            audit_log['broken_parent_refs'].append({
                'student_profile_id': sp_id,
                'student_id': student_id,
                'broken_parent_id': parent_id,
                'broken_parent_role': parent_role,
            })

        broken_parents.update(parent=None)
        logger.warning(
            f"[OrphanedState Fix] Cleared {parent_count} broken parent references: "
            f"student_profile_ids={[d[0] for d in broken_parent_data]}"
        )

    # Summary logging
    total_created = len(audit_log['created_parent_profiles'])
    total_fixed_tutors = len(audit_log['broken_tutor_refs'])
    total_fixed_parents = len(audit_log['broken_parent_refs'])

    logger.info(
        f"[OrphanedState Fix Summary] "
        f"Orphaned PARENT users: {len(audit_log['orphaned_parent_users'])}, "
        f"Created profiles: {total_created}, "
        f"Fixed tutor refs: {total_fixed_tutors}, "
        f"Fixed parent refs: {total_fixed_parents}"
    )

    if audit_log['orphaned_parent_users']:
        logger.info(
            f"[OrphanedState Fix] Orphaned PARENT user IDs: {audit_log['orphaned_parent_users']}"
        )


def reverse_fix_orphaned_states(apps, schema_editor):
    """
    Reverse operation: noop.

    We do NOT delete created ParentProfile records, as they may have been
    populated with data since creation. Manual intervention is recommended
    if rollback is truly needed.

    Tutor and parent reference clearing is non-destructive and cannot be safely
    reversed without additional audit information.
    """
    logger.info(
        "[OrphanedState Fix Reverse] Skipping reverse - manual intervention "
        "may be needed to restore relationships"
    )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0027_studentprofile_validation_enforcement'),
    ]

    operations = [
        migrations.RunPython(fix_orphaned_states, reverse_fix_orphaned_states),
    ]
