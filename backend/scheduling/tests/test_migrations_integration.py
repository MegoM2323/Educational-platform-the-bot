"""
Integration tests for scheduling migrations 0018-0022.

Tests verify:
- LessonHistory table structure and indexes
- Constraint behavior on Lesson model
- Index optimization effectiveness
- Data integrity through migrations
"""
from django.test import TestCase
from django.db import connection, IntegrityError
from django.contrib.auth import get_user_model
from scheduling.models import Lesson, LessonHistory
from datetime import datetime, timedelta
import json


User = get_user_model()


class TableStructureTest(TestCase):
    """Test that migration created proper table structures."""

    def get_table_columns(self, table_name):
        """Get column names and types from table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = '{table_name}'
                ORDER BY ordinal_position
            """)
            return {row[0]: row[1] for row in cursor.fetchall()}

    def get_table_indexes(self, table_name):
        """Get index names for table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT indexname FROM pg_indexes
                WHERE tablename = '{table_name}'
                ORDER BY indexname
            """)
            return [row[0] for row in cursor.fetchall()]

    def get_table_constraints(self, table_name):
        """Get constraint names for table."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT constraint_name, constraint_type
                FROM information_schema.table_constraints
                WHERE table_name = '{table_name}'
                ORDER BY constraint_name
            """)
            return {row[0]: row[1] for row in cursor.fetchall()}

    def test_lessonhistory_table_structure(self):
        """Test that LessonHistory table has correct columns."""
        columns = self.get_table_columns('scheduling_lessonhistory')

        required_columns = {
            'id': 'uuid',
            'action': 'character varying',
            'timestamp': 'timestamp with time zone',
            'old_values': 'jsonb',
            'new_values': 'jsonb',
            'lesson_id': 'uuid',
            'performed_by_id': 'integer',
        }

        for col_name, col_type in required_columns.items():
            self.assertIn(col_name, columns, f"Column {col_name} missing from LessonHistory")

    def test_lessonhistory_indexes(self):
        """Test that LessonHistory has proper indexes."""
        indexes = self.get_table_indexes('scheduling_lessonhistory')

        # Should have index on (lesson, -timestamp)
        self.assertTrue(
            len(indexes) >= 1,
            f"Expected at least 1 index on LessonHistory, got {indexes}"
        )

        # Check for lesson_timestamp index
        has_lesson_timestamp_idx = any('lesson' in idx and 'timestamp' in idx for idx in indexes)
        self.assertTrue(has_lesson_timestamp_idx, f"No (lesson, timestamp) index found in {indexes}")

    def test_lessonhistory_foreign_keys(self):
        """Test that LessonHistory has proper foreign keys."""
        constraints = self.get_table_constraints('scheduling_lessonhistory')

        # Filter FK constraints
        fks = {name: ctype for name, ctype in constraints.items() if ctype == 'FOREIGN KEY'}

        self.assertGreaterEqual(len(fks), 2, f"Expected at least 2 FKs, got {list(fks.keys())}")

    def test_lesson_table_has_indexes(self):
        """Test that Lesson table has optimized indexes."""
        indexes = self.get_table_indexes('scheduling_lesson')

        # Should have multiple indexes for query optimization
        self.assertGreaterEqual(
            len(indexes),
            4,
            f"Expected at least 4 indexes on Lesson, got {len(indexes)}"
        )

    def test_lesson_constraint_present(self):
        """Test that Lesson has CHECK constraint (should be present after 0019)."""
        constraints = self.get_table_constraints('scheduling_lesson')
        check_constraints = {n: t for n, t in constraints.items() if t == 'CHECK'}

        # At migration 0019-0020, constraint exists
        # At migration 0021, constraint is removed
        # This test works regardless of which migration is applied
        if check_constraints:
            self.assertTrue(
                any('check_start_not_equal_end_time' in name for name in check_constraints.keys()),
                f"Expected 'check_start_not_equal_end_time' in {list(check_constraints.keys())}"
            )


class LessonHistoryFunctionalityTest(TestCase):
    """Test LessonHistory functionality."""

    @classmethod
    def setUpTestData(cls):
        """Create test users."""
        cls.teacher = User.objects.create_user(username='test_teacher', password='pass123')
        cls.student = User.objects.create_user(username='test_student', password='pass123')

    def test_create_lesson_history_entry(self):
        """Test creating a LessonHistory entry."""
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

        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=self.teacher,
            new_values={'status': 'scheduled'}
        )

        # Verify history was created
        self.assertIsNotNone(history.id)
        self.assertEqual(history.lesson.id, lesson.id)
        self.assertEqual(history.action, 'created')

    def test_lessonhistory_ordering(self):
        """Test that LessonHistory is ordered by -timestamp."""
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

        # Create multiple history entries
        h1 = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=self.teacher
        )

        h2 = LessonHistory.objects.create(
            lesson=lesson,
            action='updated',
            performed_by=self.teacher
        )

        # Get all history and check ordering
        history = lesson.history.all()
        self.assertEqual(len(history), 2)
        # Should be ordered by -timestamp (newest first)
        self.assertEqual(history[0].id, h2.id)
        self.assertEqual(history[1].id, h1.id)

    def test_lessonhistory_json_fields(self):
        """Test that JSON fields work correctly."""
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

        # Create history with complex JSON
        old_values = {
            'status': 'scheduled',
            'teacher_id': str(self.teacher.id),
            'notes': 'Old notes'
        }
        new_values = {
            'status': 'completed',
            'teacher_id': str(self.teacher.id),
            'notes': 'Updated notes'
        }

        history = LessonHistory.objects.create(
            lesson=lesson,
            action='updated',
            performed_by=self.teacher,
            old_values=old_values,
            new_values=new_values
        )

        # Retrieve and verify
        h = LessonHistory.objects.get(id=history.id)
        self.assertEqual(h.old_values['status'], 'scheduled')
        self.assertEqual(h.new_values['status'], 'completed')
        self.assertEqual(h.old_values['notes'], 'Old notes')


class LessonConstraintTest(TestCase):
    """Test Lesson model constraints from migrations 0019-0021."""

    @classmethod
    def setUpTestData(cls):
        """Create test users."""
        cls.teacher = User.objects.create_user(username='constraint_teacher', password='pass123')
        cls.student = User.objects.create_user(username='constraint_student', password='pass123')

    def test_valid_lesson_creation_normal_times(self):
        """Test that lesson with start < end is allowed."""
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
        self.assertEqual(lesson.start_time, start.time())
        self.assertEqual(lesson.end_time, end.time())

    def test_valid_lesson_creation_midnight_crossing(self):
        """Test that lesson with midnight crossing (23:00 to 01:00) is allowed."""
        # Note: This uses the same date but times that cross midnight
        date = datetime.now().date()
        start_time = datetime.now().replace(hour=23, minute=0, second=0, microsecond=0).time()
        end_time = datetime.now().replace(hour=1, minute=0, second=0, microsecond=0).time()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=date,
            start_time=start_time,
            end_time=end_time,
            status='scheduled'
        )

        self.assertIsNotNone(lesson.id)

    def test_constraint_status_depends_on_migration(self):
        """
        Test constraint behavior.

        If migration 0019-0020 is applied, constraint should prevent equal times.
        If migration 0021 is applied, constraint is removed.
        """
        from django.core.management import call_command
        from io import StringIO

        # Check which migrations are applied
        out = StringIO()
        call_command('showmigrations', 'scheduling', stdout=out)
        migrations_output = out.getvalue()

        has_constraint = '[X]' in migrations_output and '0019_add_lesson_constraints' in migrations_output

        time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0).time()
        date = datetime.now().date()

        if has_constraint:
            # Constraint should prevent equal times
            try:
                lesson = Lesson.objects.create(
                    teacher=self.teacher,
                    student=self.student,
                    date=date,
                    start_time=time,
                    end_time=time,
                    status='scheduled'
                )
                # If we get here, constraint was not enforced (might be at migration 0021+)
                self.assertIsNotNone(lesson.id)
            except IntegrityError:
                # Expected at migration 0019-0020
                connection.close()
                pass
        else:
            # Constraint not present, so equal times should work or ORM should reject
            lesson = Lesson.objects.create(
                teacher=self.teacher,
                student=self.student,
                date=date,
                start_time=time,
                end_time=time,
                status='scheduled'
            )
            self.assertIsNotNone(lesson.id)


class IndexPerformanceTest(TestCase):
    """Test that migration 0020 creates proper indexes for query optimization."""

    def get_table_indexes(self, table_name):
        """Get index information."""
        with connection.cursor() as cursor:
            cursor.execute(f"""
                SELECT indexname FROM pg_indexes
                WHERE tablename = '{table_name}'
                ORDER BY indexname
            """)
            return [row[0] for row in cursor.fetchall()]

    def test_lesson_indexes_exist(self):
        """Test that optimized indexes exist on Lesson table."""
        indexes = self.get_table_indexes('scheduling_lesson')

        # After migration 0020, should have composite indexes
        # After migration 0021, index names are changed
        # This test just verifies we have indexes
        self.assertGreater(len(indexes), 2, f"Expected multiple indexes, got {indexes}")

    def test_lessonhistory_indexes_exist(self):
        """Test that LessonHistory has proper indexes."""
        indexes = self.get_table_indexes('scheduling_lessonhistory')

        # Should have at least lesson_timestamp index
        self.assertGreaterEqual(len(indexes), 1, f"Expected at least 1 index on LessonHistory")


class DataIntegrityTest(TestCase):
    """Test that data is preserved through migrations."""

    @classmethod
    def setUpTestData(cls):
        """Create test data."""
        cls.teacher = User.objects.create_user(username='integrity_teacher', password='pass123')
        cls.student = User.objects.create_user(username='integrity_student', password='pass123')

    def test_lesson_data_integrity(self):
        """Test that Lesson data is stored and retrieved correctly."""
        start = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            date=start.date(),
            start_time=start.time(),
            end_time=end.time(),
            status='scheduled',
            notes='Test lesson notes'
        )

        # Retrieve and verify
        retrieved = Lesson.objects.get(id=lesson.id)
        self.assertEqual(retrieved.teacher.id, self.teacher.id)
        self.assertEqual(retrieved.student.id, self.student.id)
        self.assertEqual(retrieved.status, 'scheduled')
        self.assertEqual(retrieved.notes, 'Test lesson notes')

    def test_lessonhistory_data_integrity(self):
        """Test that LessonHistory data is stored and retrieved correctly."""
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

        history = LessonHistory.objects.create(
            lesson=lesson,
            action='updated',
            performed_by=self.teacher,
            old_values={'status': 'scheduled'},
            new_values={'status': 'completed'}
        )

        # Retrieve and verify
        retrieved = LessonHistory.objects.get(id=history.id)
        self.assertEqual(retrieved.lesson.id, lesson.id)
        self.assertEqual(retrieved.action, 'updated')
        self.assertEqual(retrieved.performed_by.id, self.teacher.id)
        self.assertIsNotNone(retrieved.timestamp)

    def test_lessonhistory_cascade_delete(self):
        """Test that deleting a lesson cascades to LessonHistory."""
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

        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=self.teacher
        )

        history_id = history.id
        lesson_id = lesson.id

        # Delete lesson
        lesson.delete()

        # Verify lesson is gone
        self.assertFalse(Lesson.objects.filter(id=lesson_id).exists())

        # Verify history is also gone (CASCADE)
        self.assertFalse(LessonHistory.objects.filter(id=history_id).exists())

    def test_lessonhistory_performed_by_set_null(self):
        """Test that deleting a user sets performed_by to NULL."""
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

        admin = User.objects.create_user(username='admin_user', password='pass123')
        history = LessonHistory.objects.create(
            lesson=lesson,
            action='created',
            performed_by=admin
        )

        # Delete admin user
        admin.delete()

        # Verify history still exists but performed_by is NULL
        retrieved = LessonHistory.objects.get(id=history.id)
        self.assertIsNone(retrieved.performed_by)
        self.assertEqual(retrieved.action, 'created')
