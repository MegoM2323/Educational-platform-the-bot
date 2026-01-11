"""
Comprehensive migration testing for scheduling app.

Tests forward and backward migrations, constraint validation, data integrity,
and full migration cycle.
"""
import json
from django.test import TestCase
from django.db import connection, IntegrityError
from django.core.management import call_command
from io import StringIO
from django.contrib.auth import get_user_model
from scheduling.models import Lesson, LessonHistory
from datetime import datetime, timedelta
import uuid


User = get_user_model()


class MigrationTestBase(TestCase):
    """Base class for migration tests with utility methods."""

    def get_table_columns(self, table_name):
        """Get columns of a table."""
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT column_name FROM information_schema.columns WHERE table_name = '{table_name}'")
            return [row[0] for row in cursor.fetchall()]

    def get_table_indexes(self, table_name):
        """Get indexes for a table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT indexname FROM pg_indexes
                WHERE tablename = '{table_name}'
                ORDER BY indexname
            """)
            return [row[0] for row in cursor.fetchall()]

    def get_table_constraints(self, table_name):
        """Get constraints for a table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT constraint_name FROM information_schema.table_constraints
                WHERE table_name = '{table_name}'
                ORDER BY constraint_name
            """)
            return [row[0] for row in cursor.fetchall()]

    def table_exists(self, table_name):
        """Check if table exists in database."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_name = '{table_name}'
                )
            """)
            return cursor.fetchone()[0]


class Migration0018LessonHistoryTest(MigrationTestBase):
    """Test migration 0018_lessonhistory - creates LessonHistory table."""

    def test_lessonhistory_table_created(self):
        """Test that LessonHistory table is created."""
        self.assertTrue(self.table_exists('scheduling_lessonhistory'))

    def test_lessonhistory_columns_exist(self):
        """Test that LessonHistory table has all required columns."""
        columns = self.get_table_columns('scheduling_lessonhistory')
        required = ['id', 'action', 'timestamp', 'old_values', 'new_values', 'lesson_id', 'performed_by_id']
        for col in required:
            self.assertIn(col, columns, f"Column {col} missing from LessonHistory")

    def test_lessonhistory_index_created(self):
        """Test that index (lesson, -timestamp) is created."""
        indexes = self.get_table_indexes('scheduling_lessonhistory')
        # Should have index with lesson and timestamp
        self.assertTrue(
            any('lesson' in idx and 'timestamp' in idx for idx in indexes),
            f"Expected (lesson, -timestamp) index, got {indexes}"
        )

    def test_lessonhistory_foreign_keys(self):
        """Test that foreign keys are properly set."""
        constraints = self.get_table_constraints('scheduling_lessonhistory')
        # Should have FK to lesson and user
        self.assertTrue(
            any('lesson' in c for c in constraints),
            "FK to Lesson not found"
        )
        self.assertTrue(
            any('performed_by' in c or 'user' in c for c in constraints),
            "FK to User not found"
        )


class Migration0019ConstraintTest(MigrationTestBase):
    """Test migration 0019_add_lesson_constraints - adds CHECK constraint."""

    @classmethod
    def setUpTestData(cls):
        """Create test users for constraint tests."""
        cls.teacher = User.objects.create_user(username='teacher1', password='pass123')
        cls.student = User.objects.create_user(username='student1', password='pass123')

    def test_constraint_exists(self):
        """Test that CHECK constraint exists on Lesson."""
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertTrue(
            any('check_start_not_equal_end_time' in c for c in constraints),
            f"CHECK constraint not found in {constraints}"
        )

    def test_constraint_allows_normal_times(self):
        """Test that constraint allows start_time < end_time."""
        start = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled'
        )
        self.assertIsNotNone(lesson.id)

    def test_constraint_allows_midnight_crossing(self):
        """Test that constraint allows midnight crossing (23:00 to 01:00)."""
        start = datetime.now().replace(hour=23, minute=0, second=0, microsecond=0)
        end = datetime.now().replace(hour=1, minute=0, second=0, microsecond=0)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled'
        )
        self.assertIsNotNone(lesson.id)

    def test_constraint_rejects_equal_times(self):
        """Test that constraint rejects start_time == end_time."""
        time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0).time()

        with self.assertRaises(IntegrityError):
            Lesson.objects.create(
                teacher=self.teacher,
                student=self.student,
                date=datetime.now().date(),
                start_time=time,
                end_time=time,
                status='scheduled'
            )
        connection.close()  # Reset connection after IntegrityError


class Migration0020IndexOptimizationTest(MigrationTestBase):
    """Test migration 0020_optimize_lesson_indexes - optimizes indexes."""

    def test_old_indexes_removed(self):
        """Test that old single-column indexes are removed."""
        indexes = self.get_table_indexes('scheduling_lesson')
        old_index_names = [
            'scheduling__date_555ba9_idx',
            'scheduling__teacher_69847a_idx',
            'scheduling__student_8aac8c_idx',
            'scheduling__subject_acb90c_idx',
            'scheduling__status_a674e5_idx',
        ]
        for idx in old_index_names:
            self.assertNotIn(idx, indexes, f"Old index {idx} should be removed")

    def test_new_indexes_added(self):
        """Test that new optimized indexes are added."""
        indexes = self.get_table_indexes('scheduling_lesson')
        new_index_names = [
            'scheduling__status__date_optimized_idx',
            'scheduling__teacher__date_optimized_idx',
            'scheduling__student__date_optimized_idx',
            'scheduling__teacher__student__date_conflict_idx',
        ]
        for idx in new_index_names:
            self.assertIn(idx, indexes, f"New index {idx} not found in {indexes}")

    def test_composite_indexes_structure(self):
        """Test that composite indexes are properly structured."""
        # This is a basic test - we just verify the indexes exist
        indexes = self.get_table_indexes('scheduling_lesson')
        self.assertGreaterEqual(len(indexes), 4, "Should have at least 4 composite indexes")


class Migration0021ConstraintRemovalTest(MigrationTestBase):
    """Test migration 0021 - removes constraint and renames indexes."""

    def test_constraint_removed(self):
        """Test that CHECK constraint is removed."""
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertFalse(
            any('check_start_not_equal_end_time' in c for c in constraints),
            f"CHECK constraint should be removed, but found in {constraints}"
        )

    def test_lesson_indexes_renamed(self):
        """Test that Lesson indexes are renamed."""
        indexes = self.get_table_indexes('scheduling_lesson')
        # Old names should not exist
        self.assertNotIn('scheduling__status__date_optimized_idx', indexes)
        self.assertNotIn('scheduling__teacher__date_optimized_idx', indexes)
        # New names should exist
        self.assertTrue(any('scheduling__status_' in idx for idx in indexes))
        self.assertTrue(any('scheduling__teacher_' in idx for idx in indexes))

    def test_lessonhistory_indexes_renamed(self):
        """Test that LessonHistory indexes are renamed."""
        indexes = self.get_table_indexes('scheduling_lessonhistory')
        # Old name should not exist
        self.assertNotIn('scheduling__lesson__timestamp_idx', indexes)
        # New name should exist
        self.assertTrue(any('scheduling__lesson__' in idx for idx in indexes))


class Migration0022DocumentationTest(MigrationTestBase):
    """Test migration 0022 - documentation only migration."""

    def test_migration_0022_is_empty(self):
        """Test that migration 0022 has no database operations."""
        # This migration should only have documentation, no operations
        from scheduling.migrations import _0022_document_legacy_models_removal
        migration = _0022_document_legacy_models_removal.Migration
        # Should have dependencies but operations list should be empty or only contain documentation
        self.assertEqual(len(migration.operations), 0)


class ForwardMigrationTest(MigrationTestBase):
    """Test applying migrations forward."""

    def test_apply_0018_lessonhistory(self):
        """Apply migration 0018 and verify."""
        call_command('migrate', 'scheduling', '0018_lessonhistory', verbosity=0)
        self.assertTrue(self.table_exists('scheduling_lessonhistory'))

    def test_apply_0019_constraint(self):
        """Apply migration 0019 and verify."""
        call_command('migrate', 'scheduling', '0019_add_lesson_constraints', verbosity=0)
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertTrue(any('check_start_not_equal_end_time' in c for c in constraints))

    def test_apply_0020_indexes(self):
        """Apply migration 0020 and verify."""
        call_command('migrate', 'scheduling', '0020_optimize_lesson_indexes', verbosity=0)
        indexes = self.get_table_indexes('scheduling_lesson')
        self.assertTrue(any('optimized' in idx for idx in indexes))

    def test_apply_0021_remove_constraint(self):
        """Apply migration 0021 and verify."""
        call_command('migrate', 'scheduling', '0021_remove_lesson_check_start_not_equal_end_time_and_more', verbosity=0)
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertFalse(any('check_start_not_equal_end_time' in c for c in constraints))

    def test_apply_0022_documentation(self):
        """Apply migration 0022 and verify."""
        call_command('migrate', 'scheduling', '0022_document_legacy_models_removal', verbosity=0)
        # Just verify no errors occurred
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertIsInstance(constraints, list)


class BackwardMigrationTest(MigrationTestBase):
    """Test rolling back migrations."""

    def test_rollback_0022_to_0021(self):
        """Rollback from 0022 to 0021."""
        # First apply all
        call_command('migrate', 'scheduling', '0022_document_legacy_models_removal', verbosity=0)
        # Then rollback
        call_command('migrate', 'scheduling', '0021_remove_lesson_check_start_not_equal_end_time_and_more', verbosity=0)
        # Verify we're at 0021
        from django.db.migrations.executor import MigrationExecutor
        executor = MigrationExecutor(connection)
        applied = executor.loader.graph.leaf_nodes()
        self.assertTrue(any('0021' in str(n) for n in applied))

    def test_rollback_0021_to_0020(self):
        """Rollback from 0021 to 0020 - constraint should be restored."""
        call_command('migrate', 'scheduling', '0020_optimize_lesson_indexes', verbosity=0)
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertTrue(any('check_start_not_equal_end_time' in c for c in constraints))

    def test_rollback_0020_to_0019(self):
        """Rollback from 0020 to 0019 - old indexes should be restored."""
        call_command('migrate', 'scheduling', '0019_add_lesson_constraints', verbosity=0)
        indexes = self.get_table_indexes('scheduling_lesson')
        # Old index names should be back
        self.assertTrue(any('scheduling__teacher' in idx for idx in indexes))

    def test_rollback_0019_to_0018(self):
        """Rollback from 0019 to 0018 - constraint should be removed."""
        call_command('migrate', 'scheduling', '0018_lessonhistory', verbosity=0)
        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertFalse(any('check_start_not_equal_end_time' in c for c in constraints))

    def test_rollback_0018_to_0017(self):
        """Rollback from 0018 to 0017 - LessonHistory table should be removed."""
        call_command('migrate', 'scheduling', '0017_alter_lesson_telemost_link', verbosity=0)
        self.assertFalse(self.table_exists('scheduling_lessonhistory'))


class DataIntegrityTest(MigrationTestBase):
    """Test that data integrity is preserved during migrations."""

    @classmethod
    def setUpTestData(cls):
        """Create test data before migrations."""
        cls.teacher = User.objects.create_user(username='teacher2', password='pass123')
        cls.student = User.objects.create_user(username='student2', password='pass123')

    def test_lesson_data_preserved(self):
        """Test that Lesson data is preserved after migrations."""
        # Create a lesson
        start = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled'
        )
        lesson_id = lesson.id

        # Apply all migrations
        call_command('migrate', 'scheduling', '0022_document_legacy_models_removal', verbosity=0)

        # Verify lesson still exists with same data
        lesson = Lesson.objects.get(id=lesson_id)
        self.assertEqual(lesson.teacher.id, self.teacher.id)
        self.assertEqual(lesson.student.id, self.student.id)
        self.assertEqual(lesson.status, 'scheduled')

    def test_lessonhistory_data_preserved(self):
        """Test that LessonHistory data is preserved after migrations."""
        start = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled'
        )

        # Create history
        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=self.teacher,
            new_values={'status': 'scheduled'}
        )
        history_id = history.id

        # Apply all migrations
        call_command('migrate', 'scheduling', '0022_document_legacy_models_removal', verbosity=0)

        # Verify history still exists
        history = LessonHistory.objects.get(id=history_id)
        self.assertEqual(history.action, 'created')
        self.assertEqual(history.lesson_id, lesson.id)


class FullCycleMigrationTest(MigrationTestBase):
    """Test complete migration cycle: forward -> backward -> forward."""

    @classmethod
    def setUpTestData(cls):
        """Create test data."""
        cls.teacher = User.objects.create_user(username='teacher3', password='pass123')
        cls.student = User.objects.create_user(username='student3', password='pass123')

    def test_full_cycle_apply_forward_all(self):
        """Apply all migrations 0018-0022."""
        call_command('migrate', 'scheduling', '0022_document_legacy_models_removal', verbosity=0)

        # Verify final state
        self.assertTrue(self.table_exists('scheduling_lessonhistory'))
        constraints = self.get_table_constraints('scheduling_lesson')
        # After 0021, constraint should be removed
        self.assertFalse(any('check_start_not_equal_end_time' in c for c in constraints))

    def test_full_cycle_rollback_to_start(self):
        """Rollback to state before 0018."""
        call_command('migrate', 'scheduling', '0017_alter_lesson_telemost_link', verbosity=0)
        self.assertFalse(self.table_exists('scheduling_lessonhistory'))

    def test_full_cycle_reapply_forward(self):
        """Reapply all migrations again."""
        call_command('migrate', 'scheduling', '0022_document_legacy_models_removal', verbosity=0)
        self.assertTrue(self.table_exists('scheduling_lessonhistory'))

    def test_idempotent_migrations(self):
        """Test that migrations can be applied multiple times without errors."""
        # Apply 0018
        call_command('migrate', 'scheduling', '0018_lessonhistory', verbosity=0)
        self.assertTrue(self.table_exists('scheduling_lessonhistory'))

        # Rollback and reapply 0018
        call_command('migrate', 'scheduling', '0017_alter_lesson_telemost_link', verbosity=0)
        self.assertFalse(self.table_exists('scheduling_lessonhistory'))

        call_command('migrate', 'scheduling', '0018_lessonhistory', verbosity=0)
        self.assertTrue(self.table_exists('scheduling_lessonhistory'))


class ConstraintBehaviorTest(MigrationTestBase):
    """Test constraint behavior before and after migrations."""

    @classmethod
    def setUpTestData(cls):
        """Create test users."""
        cls.teacher = User.objects.create_user(username='teacher4', password='pass123')
        cls.student = User.objects.create_user(username='student4', password='pass123')

    def test_constraint_active_at_0019(self):
        """Test that constraint is active at migration 0019."""
        call_command('migrate', 'scheduling', '0019_add_lesson_constraints', verbosity=0)

        time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0).time()
        with self.assertRaises(IntegrityError):
            Lesson.objects.create(
                teacher=self.teacher,
                student=self.student,
                date=datetime.now().date(),
                start_time=time,
                end_time=time,
                status='scheduled'
            )
        connection.close()

    def test_constraint_removed_at_0021(self):
        """Test that constraint is removed at migration 0021."""
        call_command('migrate', 'scheduling', '0021_remove_lesson_check_start_not_equal_end_time_and_more', verbosity=0)

        # Reset DB connection to pick up constraint removal
        connection.close()

        time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0).time()
        # This should NOT raise IntegrityError (constraint removed)
        # But ORM validation might still prevent equal times
        try:
            lesson = Lesson.objects.create(
                teacher=self.teacher,
                student=self.student,
                date=datetime.now().date(),
                start_time=time,
                end_time=time,
                status='scheduled'
            )
            # If we get here, constraint was truly removed
            self.assertIsNotNone(lesson.id)
        except IntegrityError:
            # If constraint still exists, this test documents that
            connection.close()
            self.fail("Constraint was not properly removed in migration 0021")

    def test_constraint_restored_when_rolling_back_to_0020(self):
        """Test that constraint is restored when rolling back from 0021 to 0020."""
        call_command('migrate', 'scheduling', '0020_optimize_lesson_indexes', verbosity=0)
        connection.close()

        constraints = self.get_table_constraints('scheduling_lesson')
        self.assertTrue(any('check_start_not_equal_end_time' in c for c in constraints))

        time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0).time()
        with self.assertRaises(IntegrityError):
            Lesson.objects.create(
                teacher=self.teacher,
                student=self.student,
                date=datetime.now().date(),
                start_time=time,
                end_time=time,
                status='scheduled'
            )
        connection.close()


class IndexPerformanceTest(MigrationTestBase):
    """Test that indexes are properly optimized."""

    def test_composite_indexes_exist_after_0020(self):
        """Test that composite indexes exist after migration 0020."""
        call_command('migrate', 'scheduling', '0020_optimize_lesson_indexes', verbosity=0)
        indexes = self.get_table_indexes('scheduling_lesson')

        # Verify we have composite indexes
        composite_indexes = [
            'scheduling__status__date_optimized_idx',
            'scheduling__teacher__date_optimized_idx',
            'scheduling__student__date_optimized_idx',
            'scheduling__teacher__student__date_conflict_idx',
        ]

        for idx in composite_indexes:
            self.assertIn(idx, indexes, f"Expected {idx} not found in {indexes}")

    def test_lessonhistory_index_exists_after_0018(self):
        """Test that LessonHistory index exists after migration 0018."""
        call_command('migrate', 'scheduling', '0018_lessonhistory', verbosity=0)
        indexes = self.get_table_indexes('scheduling_lessonhistory')

        # Should have index with lesson and timestamp
        self.assertTrue(
            any('lesson' in idx and 'timestamp' in idx for idx in indexes),
            f"Expected (lesson, -timestamp) index in {indexes}"
        )
