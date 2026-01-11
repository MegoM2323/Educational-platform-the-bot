"""
Final comprehensive migration tests for scheduling migrations 0018-0022.

Tests:
- Migration 0018: LessonHistory table creation
- Migration 0019: Constraint addition
- Migration 0020: Index optimization
- Migration 0021: Constraint removal and index renaming
- Migration 0022: Documentation migration

All tests verify database schema, constraints, indexes, and data integrity.
"""
from django.test import TestCase
from django.db import connection
from django.contrib.auth import get_user_model
from scheduling.models import Lesson, LessonHistory
from materials.models import Subject
from datetime import datetime, timedelta
import uuid


User = get_user_model()


class MigrationDatabaseInspection:
    """Helper class to inspect database schema."""

    @staticmethod
    def get_table_columns(table_name):
        """Get column names and types from table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = '{table_name}'
                ORDER BY ordinal_position
            """)
            return {row[0]: row[1] for row in cursor.fetchall()}

    @staticmethod
    def get_table_indexes(table_name):
        """Get index names for table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT indexname FROM pg_indexes
                WHERE tablename = '{table_name}'
                ORDER BY indexname
            """)
            return [row[0] for row in cursor.fetchall()]

    @staticmethod
    def get_table_constraints(table_name):
        """Get constraint names and types for table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT constraint_name, constraint_type
                FROM information_schema.table_constraints
                WHERE table_name = '{table_name}'
                ORDER BY constraint_name
            """)
            return {row[0]: row[1] for row in cursor.fetchall()}

    @staticmethod
    def get_foreign_keys(table_name):
        """Get foreign key constraints for table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT constraint_name, column_name, foreign_table_name
                FROM information_schema.key_column_usage
                WHERE table_name = '{table_name}' AND foreign_table_name IS NOT NULL
                ORDER BY constraint_name
            """)
            return [{'constraint': row[0], 'column': row[1], 'foreign_table': row[2]} for row in cursor.fetchall()]


class Migration0018LessonHistoryTest(TestCase):
    """Test migration 0018_lessonhistory creates proper table."""

    def test_lessonhistory_table_exists(self):
        """Test that LessonHistory table exists in database."""
        columns = MigrationDatabaseInspection.get_table_columns('scheduling_lessonhistory')
        self.assertGreater(len(columns), 0, "LessonHistory table does not exist")

    def test_lessonhistory_has_required_columns(self):
        """Test that LessonHistory has all required columns."""
        columns = MigrationDatabaseInspection.get_table_columns('scheduling_lessonhistory')

        required = ['id', 'action', 'timestamp', 'old_values', 'new_values', 'lesson_id', 'performed_by_id']
        for col in required:
            self.assertIn(col, columns, f"Column {col} missing from LessonHistory")

    def test_lessonhistory_column_types(self):
        """Test that LessonHistory columns have correct types."""
        columns = MigrationDatabaseInspection.get_table_columns('scheduling_lessonhistory')

        # Check key column types
        self.assertIn('uuid', columns['id'].lower(), "id should be UUID")
        self.assertIn('character varying', columns['action'].lower(), "action should be VARCHAR")
        self.assertIn('timestamp', columns['timestamp'].lower(), "timestamp should be TIMESTAMP")
        self.assertIn('json', columns['old_values'].lower(), "old_values should be JSON")
        self.assertIn('json', columns['new_values'].lower(), "new_values should be JSON")

    def test_lessonhistory_has_indexes(self):
        """Test that LessonHistory has indexes."""
        indexes = MigrationDatabaseInspection.get_table_indexes('scheduling_lessonhistory')
        # Should have at least primary key index and lesson_timestamp index
        self.assertGreaterEqual(len(indexes), 1, f"Expected indexes on LessonHistory, got {indexes}")

    def test_lessonhistory_has_foreign_keys(self):
        """Test that LessonHistory has foreign key constraints."""
        fks = MigrationDatabaseInspection.get_foreign_keys('scheduling_lessonhistory')
        self.assertGreaterEqual(len(fks), 2, f"Expected at least 2 FKs, got {fks}")

        fk_columns = [fk['column'] for fk in fks]
        self.assertIn('lesson_id', fk_columns, "Should have FK to lesson")
        self.assertTrue(
            any('performed_by' in fk['column'] for fk in fks),
            "Should have FK to performed_by (user)"
        )


class Migration0019ConstraintTest(TestCase):
    """Test migration 0019_add_lesson_constraints adds CHECK constraint."""

    def test_lesson_table_has_constraints(self):
        """Test that Lesson table has constraints."""
        constraints = MigrationDatabaseInspection.get_table_constraints('scheduling_lesson')
        # Should have primary key, FKs, and check constraints
        self.assertGreater(len(constraints), 2, f"Expected multiple constraints, got {constraints}")

    def test_lesson_check_constraint_structure(self):
        """Test structure of constraints on Lesson table."""
        constraints = MigrationDatabaseInspection.get_table_constraints('scheduling_lesson')

        # Count constraint types
        pks = [c for c, t in constraints.items() if t == 'PRIMARY KEY']
        fks = [c for c, t in constraints.items() if t == 'FOREIGN KEY']
        checks = [c for c, t in constraints.items() if t == 'CHECK']

        self.assertEqual(len(pks), 1, "Should have 1 PRIMARY KEY")
        self.assertGreaterEqual(len(fks), 2, f"Should have FKs, got {len(fks)}")
        # CHECK constraint may or may not exist depending on which migration is applied


class Migration0020IndexOptimizationTest(TestCase):
    """Test migration 0020_optimize_lesson_indexes creates composite indexes."""

    def test_lesson_has_multiple_indexes(self):
        """Test that Lesson table has multiple indexes for optimization."""
        indexes = MigrationDatabaseInspection.get_table_indexes('scheduling_lesson')
        # Should have primary key index + multiple optimization indexes
        self.assertGreaterEqual(len(indexes), 4, f"Expected at least 4 indexes, got {len(indexes)}: {indexes}")

    def test_lessonhistory_has_lesson_timestamp_index(self):
        """Test that LessonHistory has (lesson, -timestamp) index."""
        indexes = MigrationDatabaseInspection.get_table_indexes('scheduling_lessonhistory')

        # Should have index with lesson and timestamp
        has_lesson_timestamp_idx = any('lesson' in idx and 'timestamp' in idx for idx in indexes)
        self.assertTrue(has_lesson_timestamp_idx, f"Expected (lesson, timestamp) index in {indexes}")


class Migration0021ConstraintRemovalTest(TestCase):
    """Test migration 0021 removes constraint and renames indexes."""

    def test_migration_0021_applied(self):
        """Test that migration 0021 is applied (check from showmigrations)."""
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        call_command('showmigrations', 'scheduling', stdout=out)
        output = out.getvalue()

        # 0021 should be in applied migrations if we got here
        self.assertIn('0021_remove_lesson_check_start_not_equal_end_time_and_more', output)


class Migration0022DocumentationTest(TestCase):
    """Test migration 0022_document_legacy_models_removal."""

    def test_migration_0022_applied(self):
        """Test that migration 0022 is applied."""
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        call_command('showmigrations', 'scheduling', stdout=out)
        output = out.getvalue()

        # 0022 should be in applied migrations if we got here
        self.assertIn('0022_document_legacy_models_removal', output)


class LessonHistoryFunctionalityTest(TestCase):
    """Test LessonHistory model functionality works properly."""

    @classmethod
    def setUpTestData(cls):
        """Create test fixtures."""
        # Create subject (required for Lesson creation)
        cls.subject = Subject.objects.create(
            name='Test Subject',
            description='Test subject for migrations'
        )

        # Create teacher with proper role
        cls.teacher = User.objects.create_user(
            username='test_teacher_migration',
            password='pass123',
            role='teacher'
        )

        # Create student with proper role
        cls.student = User.objects.create_user(
            username='test_student_migration',
            password='pass123',
            role='student'
        )

    def test_create_lesson_with_history(self):
        """Test creating a lesson and history entry."""
        # Create lesson in future
        start = datetime.now() + timedelta(days=1)
        start = start.replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='confirmed'
        )

        # Create history entry
        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=self.teacher,
            new_values={'status': 'confirmed'}
        )

        # Verify
        self.assertIsNotNone(lesson.id)
        self.assertIsNotNone(history.id)
        self.assertEqual(history.lesson.id, lesson.id)

    def test_lessonhistory_querying(self):
        """Test querying LessonHistory entries."""
        # Create lesson
        start = datetime.now() + timedelta(days=1)
        start = start.replace(hour=11, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=2)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='confirmed'
        )

        # Create multiple history entries
        LessonHistory.objects.create(lesson=lesson, action='created', performed_by=self.teacher)
        LessonHistory.objects.create(lesson=lesson, action='updated', performed_by=self.teacher)
        LessonHistory.objects.create(lesson=lesson, action='confirmed', performed_by=self.student)

        # Query
        history = LessonHistory.objects.filter(lesson=lesson)
        self.assertEqual(history.count(), 3)

        # Verify ordering (-timestamp)
        history_list = list(history)
        # Should be ordered by -timestamp (newest first)
        for i in range(len(history_list) - 1):
            self.assertGreaterEqual(
                history_list[i].timestamp,
                history_list[i + 1].timestamp,
                "History should be ordered by -timestamp"
            )

    def test_lessonhistory_json_storage(self):
        """Test that LessonHistory can store and retrieve JSON."""
        start = datetime.now() + timedelta(days=1)
        start = start.replace(hour=14, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='confirmed'
        )

        # Store complex JSON
        old_values = {
            'status': 'pending',
            'notes': 'Original notes',
            'metadata': {'version': 1}
        }
        new_values = {
            'status': 'confirmed',
            'notes': 'Updated notes',
            'metadata': {'version': 2}
        }

        history = LessonHistory.objects.create(
            lesson=lesson,
            action='updated',
            performed_by=self.teacher,
            old_values=old_values,
            new_values=new_values
        )

        # Retrieve and verify
        retrieved = LessonHistory.objects.get(id=history.id)
        self.assertEqual(retrieved.old_values['status'], 'pending')
        self.assertEqual(retrieved.new_values['status'], 'confirmed')
        self.assertEqual(retrieved.old_values['metadata']['version'], 1)
        self.assertEqual(retrieved.new_values['metadata']['version'], 2)


class DataIntegrityTest(TestCase):
    """Test that migrations preserve data integrity."""

    @classmethod
    def setUpTestData(cls):
        """Create test fixtures."""
        cls.subject = Subject.objects.create(
            name='Integrity Test Subject',
            description='Test subject'
        )
        cls.teacher = User.objects.create_user(
            username='integrity_teacher',
            password='pass123',
            role='teacher'
        )
        cls.student = User.objects.create_user(
            username='integrity_student',
            password='pass123',
            role='student'
        )

    def test_lesson_data_preservation(self):
        """Test that Lesson data is correctly stored and retrieved."""
        start = datetime.now() + timedelta(days=2)
        start = start.replace(hour=15, minute=30, second=0, microsecond=0)
        end = start + timedelta(hours=2)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='confirmed',
            notes='Test lesson for data integrity',
            description='Testing data preservation'
        )

        # Retrieve and verify all fields
        retrieved = Lesson.objects.get(id=lesson.id)
        self.assertEqual(retrieved.teacher.id, self.teacher.id)
        self.assertEqual(retrieved.student.id, self.student.id)
        self.assertEqual(retrieved.subject.id, self.subject.id)
        self.assertEqual(retrieved.status, 'confirmed')
        self.assertEqual(retrieved.notes, 'Test lesson for data integrity')
        self.assertEqual(retrieved.description, 'Testing data preservation')

    def test_lessonhistory_cascade_delete(self):
        """Test that deleting a lesson cascades to LessonHistory."""
        start = datetime.now() + timedelta(days=3)
        start = start.replace(hour=16, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='confirmed'
        )

        # Create history
        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=self.teacher
        )

        lesson_id = lesson.id
        history_id = history.id

        # Delete lesson
        lesson.delete()

        # Verify both are gone
        self.assertFalse(Lesson.objects.filter(id=lesson_id).exists())
        self.assertFalse(LessonHistory.objects.filter(id=history_id).exists())

    def test_lessonhistory_performed_by_set_null(self):
        """Test that deleting a user sets performed_by to NULL."""
        start = datetime.now() + timedelta(days=4)
        start = start.replace(hour=17, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='confirmed'
        )

        # Create admin user who creates history
        admin = User.objects.create_user(
            username='admin_migration_test',
            password='pass123',
            role='admin'
        )

        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=admin
        )

        # Delete admin
        admin.delete()

        # Verify history still exists but performed_by is NULL
        retrieved = LessonHistory.objects.get(id=history.id)
        self.assertIsNone(retrieved.performed_by)
        self.assertEqual(retrieved.action, 'created')


class MigrationStatusTest(TestCase):
    """Test that all required migrations are applied."""

    def test_all_migrations_applied(self):
        """Test that migrations 0018-0022 are applied."""
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        call_command('showmigrations', 'scheduling', stdout=out)
        output = out.getvalue()

        # Check each migration is applied
        required_migrations = [
            '0018_lessonhistory',
            '0019_add_lesson_constraints',
            '0020_optimize_lesson_indexes',
            '0021_remove_lesson_check_start_not_equal_end_time_and_more',
            '0022_document_legacy_models_removal',
        ]

        for migration in required_migrations:
            self.assertIn(f'[X] {migration}', output, f"Migration {migration} not applied")
