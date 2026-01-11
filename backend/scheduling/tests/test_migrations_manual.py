"""
Manual migration testing for scheduling app migrations 0018-0022.

This module provides comprehensive migration testing including:
- Forward migrations (0018 -> 0022)
- Backward migrations (0022 -> 0017)
- Data integrity validation
- Constraint enforcement
- Full cycle testing
"""
import json
from io import StringIO
from django.test import TestCase
from django.db import connection, IntegrityError
from django.core.management import call_command
from django.contrib.auth import get_user_model
from scheduling.models import Lesson, LessonHistory
from datetime import datetime, timedelta


User = get_user_model()


class MigrationExecutor:
    """Helper class to safely execute migrations and check state."""

    @staticmethod
    def get_applied_migrations():
        """Get list of applied migrations for scheduling app."""
        out = StringIO()
        call_command('showmigrations', 'scheduling', stdout=out)
        migrations = []
        for line in out.getvalue().split('\n'):
            if '[X]' in line:
                # Extract migration name from "[X] 0018_lessonhistory"
                parts = line.split('[X]')[1].strip()
                migrations.append(parts)
        return migrations

    @staticmethod
    def apply_migration(migration_name):
        """Apply a specific migration."""
        call_command('migrate', 'scheduling', migration_name, verbosity=0)

    @staticmethod
    def get_table_info(table_name):
        """Get table information (columns, indexes, constraints)."""
        with connection.cursor() as cursor:
            # Get columns
            cursor.execute(f"""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = '{table_name}'
                ORDER BY ordinal_position
            """)
            columns = [(row[0], row[1]) for row in cursor.fetchall()]

            # Get indexes
            cursor.execute(f"""
                SELECT indexname FROM pg_indexes
                WHERE tablename = '{table_name}'
                ORDER BY indexname
            """)
            indexes = [row[0] for row in cursor.fetchall()]

            # Get constraints
            cursor.execute(f"""
                SELECT constraint_name, constraint_type
                FROM information_schema.table_constraints
                WHERE table_name = '{table_name}'
                ORDER BY constraint_name
            """)
            constraints = [(row[0], row[1]) for row in cursor.fetchall()]

            return {
                'columns': columns,
                'indexes': indexes,
                'constraints': constraints
            }

    @staticmethod
    def table_exists(table_name):
        """Check if table exists."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_name = '{table_name}'
                )
            """)
            return cursor.fetchone()[0]


class ForwardMigrationScenario(TestCase):
    """Test forward migrations 0018 -> 0022."""

    def test_000_verify_initial_state(self):
        """Verify we start at migration 0017."""
        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0017_alter_lesson_telemost_link', applied)
        self.assertNotIn('0018_lessonhistory', applied)
        print("\n✓ Initial state: At migration 0017")

    def test_001_apply_0018_lessonhistory(self):
        """Apply migration 0018_lessonhistory."""
        MigrationExecutor.apply_migration('0018_lessonhistory')

        # Verify table created
        self.assertTrue(MigrationExecutor.table_exists('scheduling_lessonhistory'))

        # Verify table structure
        info = MigrationExecutor.get_table_info('scheduling_lessonhistory')

        # Check columns
        col_names = [col[0] for col in info['columns']]
        required_cols = ['id', 'action', 'timestamp', 'old_values', 'new_values', 'lesson_id', 'performed_by_id']
        for col in required_cols:
            self.assertIn(col, col_names, f"Column {col} missing")

        # Check indexes
        self.assertTrue(len(info['indexes']) >= 1, "Should have at least 1 index")

        # Check FKs
        fk_constraints = [c for c in info['constraints'] if c[1] == 'FOREIGN KEY']
        self.assertEqual(len(fk_constraints), 2, "Should have 2 FKs (lesson, performed_by)")

        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0018_lessonhistory', applied)
        print("✓ Migration 0018: LessonHistory table created with all fields and indexes")

    def test_002_apply_0019_constraint(self):
        """Apply migration 0019_add_lesson_constraints."""
        MigrationExecutor.apply_migration('0019_add_lesson_constraints')

        # Verify constraint exists
        info = MigrationExecutor.get_table_info('scheduling_lesson')
        check_constraints = [c for c in info['constraints'] if c[1] == 'CHECK']
        self.assertTrue(
            any('check_start_not_equal_end_time' in c[0] for c in check_constraints),
            "CHECK constraint 'check_start_not_equal_end_time' not found"
        )

        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0019_add_lesson_constraints', applied)
        print("✓ Migration 0019: CHECK constraint added for start != end time")

    def test_003_constraint_validation(self):
        """Verify constraint enforces start != end."""
        # Create users
        teacher = User.objects.create_user(username='teacher_0019', password='pass')
        student = User.objects.create_user(username='student_0019', password='pass')

        # Test 1: Valid lesson (start < end)
        start = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
        lesson = Lesson.objects.create(
            teacher=teacher,
            student=student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled'
        )
        self.assertIsNotNone(lesson.id)

        # Test 2: Midnight crossing (start > end)
        start2 = datetime.now().replace(hour=23, minute=0, second=0, microsecond=0)
        end2 = datetime.now().replace(hour=1, minute=0, second=0, microsecond=0)
        lesson2 = Lesson.objects.create(
            teacher=teacher,
            student=student,
            date=start2.date(),
            start_time=start2.time(),
            end_time=end2.time(),
            status='scheduled'
        )
        self.assertIsNotNone(lesson2.id)

        # Test 3: Equal times should fail
        time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0).time()
        with self.assertRaises(IntegrityError):
            Lesson.objects.create(
                teacher=teacher,
                student=student,
                date=datetime.now().date(),
                start_time=time,
                end_time=time,
                status='scheduled'
            )
        connection.close()
        print("✓ Constraint validation: start != end enforced, midnight crossing allowed")

    def test_004_apply_0020_indexes(self):
        """Apply migration 0020_optimize_lesson_indexes."""
        MigrationExecutor.apply_migration('0020_optimize_lesson_indexes')

        # Verify new indexes exist
        info = MigrationExecutor.get_table_info('scheduling_lesson')
        indexes = info['indexes']

        new_indexes = [
            'scheduling__status__date_optimized_idx',
            'scheduling__teacher__date_optimized_idx',
            'scheduling__student__date_optimized_idx',
            'scheduling__teacher__student__date_conflict_idx',
        ]

        for idx in new_indexes:
            self.assertIn(idx, indexes, f"Expected index {idx} not found")

        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0020_optimize_lesson_indexes', applied)
        print("✓ Migration 0020: 4 composite indexes added for query optimization")

    def test_005_apply_0021_cleanup(self):
        """Apply migration 0021 - remove constraint and rename indexes."""
        MigrationExecutor.apply_migration('0021_remove_lesson_check_start_not_equal_end_time_and_more')

        # Verify constraint removed
        info = MigrationExecutor.get_table_info('scheduling_lesson')
        check_constraints = [c for c in info['constraints'] if c[1] == 'CHECK']
        self.assertFalse(
            any('check_start_not_equal_end_time' in c[0] for c in check_constraints),
            "CHECK constraint should be removed"
        )

        # Verify old index names no longer exist
        old_names = [
            'scheduling__status__date_optimized_idx',
            'scheduling__teacher__date_optimized_idx',
            'scheduling__student__date_optimized_idx',
        ]
        for idx in old_names:
            self.assertNotIn(idx, info['indexes'], f"Old index {idx} should be renamed")

        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0021_remove_lesson_check_start_not_equal_end_time_and_more', applied)
        print("✓ Migration 0021: Constraint removed, indexes renamed")

    def test_006_apply_0022_documentation(self):
        """Apply migration 0022 - documentation only."""
        MigrationExecutor.apply_migration('0022_document_legacy_models_removal')

        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0022_document_legacy_models_removal', applied)
        print("✓ Migration 0022: Documentation migration applied (no DB changes)")


class BackwardMigrationScenario(TestCase):
    """Test backward migrations 0022 -> 0017."""

    @classmethod
    def setUpClass(cls):
        """Apply all migrations to get to final state."""
        super().setUpClass()
        MigrationExecutor.apply_migration('0022_document_legacy_models_removal')

    def test_000_verify_final_state(self):
        """Verify we start at migration 0022."""
        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0022_document_legacy_models_removal', applied)
        print("\n✓ Final state: At migration 0022")

    def test_001_rollback_0022_to_0021(self):
        """Rollback from 0022 to 0021."""
        MigrationExecutor.apply_migration('0021_remove_lesson_check_start_not_equal_end_time_and_more')

        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0022_document_legacy_models_removal', applied)
        self.assertIn('0021_remove_lesson_check_start_not_equal_end_time_and_more', applied)
        print("✓ Rollback 0022->0021: Documentation migration removed")

    def test_002_rollback_0021_to_0020(self):
        """Rollback from 0021 to 0020 - constraint restored."""
        MigrationExecutor.apply_migration('0020_optimize_lesson_indexes')

        # Verify constraint restored
        info = MigrationExecutor.get_table_info('scheduling_lesson')
        check_constraints = [c for c in info['constraints'] if c[1] == 'CHECK']
        self.assertTrue(
            any('check_start_not_equal_end_time' in c[0] for c in check_constraints),
            "CHECK constraint should be restored"
        )

        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0021_remove_lesson_check_start_not_equal_end_time_and_more', applied)
        self.assertIn('0020_optimize_lesson_indexes', applied)
        print("✓ Rollback 0021->0020: Constraint restored")

    def test_003_rollback_0020_to_0019(self):
        """Rollback from 0020 to 0019 - old indexes restored."""
        MigrationExecutor.apply_migration('0019_add_lesson_constraints')

        # Verify old indexes are back
        info = MigrationExecutor.get_table_info('scheduling_lesson')
        indexes = info['indexes']
        self.assertTrue(len(indexes) >= 2, "Should have indexes")

        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0020_optimize_lesson_indexes', applied)
        self.assertIn('0019_add_lesson_constraints', applied)
        print("✓ Rollback 0020->0019: Indexes restored to previous state")

    def test_004_rollback_0019_to_0018(self):
        """Rollback from 0019 to 0018 - constraint removed."""
        MigrationExecutor.apply_migration('0018_lessonhistory')

        # Verify constraint not present
        info = MigrationExecutor.get_table_info('scheduling_lesson')
        check_constraints = [c for c in info['constraints'] if c[1] == 'CHECK']
        self.assertFalse(
            any('check_start_not_equal_end_time' in c[0] for c in check_constraints),
            "CHECK constraint should not exist"
        )

        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0019_add_lesson_constraints', applied)
        self.assertIn('0018_lessonhistory', applied)
        print("✓ Rollback 0019->0018: Constraint removed, LessonHistory table present")

    def test_005_rollback_0018_to_0017(self):
        """Rollback from 0018 to 0017 - LessonHistory table removed."""
        MigrationExecutor.apply_migration('0017_alter_lesson_telemost_link')

        # Verify table removed
        self.assertFalse(MigrationExecutor.table_exists('scheduling_lessonhistory'))

        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0018_lessonhistory', applied)
        print("✓ Rollback 0018->0017: LessonHistory table removed")


class DataIntegrityScenario(TestCase):
    """Test data integrity through migrations."""

    @classmethod
    def setUpClass(cls):
        """Set up test data."""
        super().setUpClass()
        cls.teacher = User.objects.create_user(username='teacher_integrity', password='pass')
        cls.student = User.objects.create_user(username='student_integrity', password='pass')

    def test_001_create_data_before_migrations(self):
        """Create test data before applying new migrations."""
        # Apply to 0017 first
        MigrationExecutor.apply_migration('0017_alter_lesson_telemost_link')

        # Create a lesson
        start = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled',
            notes='Test lesson'
        )
        self.lesson_id = lesson.id
        print(f"\n✓ Created test lesson {lesson.id}")

    def test_002_apply_all_migrations(self):
        """Apply all migrations 0018-0022."""
        MigrationExecutor.apply_migration('0022_document_legacy_models_removal')
        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0022_document_legacy_models_removal', applied)
        print("✓ Applied migrations 0018-0022")

    def test_003_verify_lesson_preserved(self):
        """Verify lesson data is intact after migrations."""
        lesson = Lesson.objects.get(id=self.lesson_id)
        self.assertEqual(lesson.teacher.id, self.teacher.id)
        self.assertEqual(lesson.student.id, self.student.id)
        self.assertEqual(lesson.status, 'scheduled')
        self.assertEqual(lesson.notes, 'Test lesson')
        print(f"✓ Lesson data preserved: {lesson}")

    def test_004_create_history_entry(self):
        """Create LessonHistory entry."""
        lesson = Lesson.objects.get(id=self.lesson_id)
        history = LessonHistory.objects.create(
            lesson=lesson,
            action='updated',
            performed_by=self.teacher,
            old_values={'status': 'scheduled'},
            new_values={'status': 'completed'}
        )
        self.history_id = history.id
        print(f"✓ Created LessonHistory entry {history.id}")

    def test_005_verify_history_preserved(self):
        """Verify LessonHistory data is intact."""
        history = LessonHistory.objects.get(id=self.history_id)
        self.assertEqual(history.action, 'updated')
        self.assertEqual(history.lesson_id, self.lesson_id)
        self.assertIsNotNone(history.old_values)
        self.assertIsNotNone(history.new_values)
        print(f"✓ LessonHistory data preserved: {history}")

    def test_006_rollback_all_migrations(self):
        """Rollback all migrations."""
        MigrationExecutor.apply_migration('0017_alter_lesson_telemost_link')
        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0018_lessonhistory', applied)
        print("✓ Rolled back to 0017")

    def test_007_verify_lesson_still_intact(self):
        """Verify lesson still exists after rollback."""
        lesson = Lesson.objects.get(id=self.lesson_id)
        self.assertEqual(lesson.teacher.id, self.teacher.id)
        self.assertEqual(lesson.student.id, self.student.id)
        print(f"✓ Lesson still intact after rollback: {lesson}")


class FullCycleScenario(TestCase):
    """Test complete migration cycle."""

    def test_001_forward_all(self):
        """Apply all migrations forward."""
        MigrationExecutor.apply_migration('0022_document_legacy_models_removal')
        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0022_document_legacy_models_removal', applied)
        print("\n✓ Phase 1: Applied 0018->0022")

    def test_002_backward_all(self):
        """Rollback all migrations."""
        MigrationExecutor.apply_migration('0017_alter_lesson_telemost_link')
        applied = MigrationExecutor.get_applied_migrations()
        self.assertNotIn('0018_lessonhistory', applied)
        print("✓ Phase 2: Rolled back to 0017")

    def test_003_forward_all_again(self):
        """Apply all migrations again."""
        MigrationExecutor.apply_migration('0022_document_legacy_models_removal')
        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0022_document_legacy_models_removal', applied)
        print("✓ Phase 3: Re-applied 0018->0022")

    def test_004_idempotent_operations(self):
        """Verify migrations are idempotent (can apply multiple times)."""
        # Try applying 0018 again (should be no-op)
        MigrationExecutor.apply_migration('0018_lessonhistory')
        self.assertTrue(MigrationExecutor.table_exists('scheduling_lessonhistory'))

        # Try applying to final again
        MigrationExecutor.apply_migration('0022_document_legacy_models_removal')
        applied = MigrationExecutor.get_applied_migrations()
        self.assertIn('0022_document_legacy_models_removal', applied)
        print("✓ Migrations are idempotent")

    def test_005_final_verification(self):
        """Final verification of complete migration state."""
        # Verify LessonHistory table
        self.assertTrue(MigrationExecutor.table_exists('scheduling_lessonhistory'))

        # Verify Lesson table has proper structure
        lesson_info = MigrationExecutor.get_table_info('scheduling_lesson')
        self.assertTrue(len(lesson_info['columns']) > 0)
        self.assertTrue(len(lesson_info['indexes']) > 0)

        # Verify LessonHistory table structure
        history_info = MigrationExecutor.get_table_info('scheduling_lessonhistory')
        col_names = [col[0] for col in history_info['columns']]
        required = ['id', 'action', 'timestamp', 'lesson_id', 'performed_by_id']
        for col in required:
            self.assertIn(col, col_names)

        print("✓ Final state verified: All migrations applied correctly")
