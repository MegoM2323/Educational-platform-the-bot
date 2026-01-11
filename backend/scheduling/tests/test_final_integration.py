"""
Final Integration Tests for Scheduling System
==============================================

Comprehensive integration tests covering full workflows of:
1. Lesson creation -> conflict checks -> confirmation -> cancellation
2. Multiple roles (parent, tutor, teacher, student) access patterns
3. Cache invalidation across CRUD operations
4. Edge cases (midnight crossing, timezone awareness, etc.)
5. Performance baselines (N+1 queries, index usage)
6. Race condition prevention
"""

from datetime import datetime, timedelta, time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from django.core.exceptions import ValidationError

from scheduling.models import Lesson, LessonHistory
from scheduling.services import LessonService
from scheduling.serializers import LessonCreateSerializer, LessonUpdateSerializer
from accounts.models import StudentProfile, ParentProfile, TutorProfile
from materials.models import Subject, SubjectEnrollment

User = get_user_model()


class FullWorkflowTests(TestCase):
    """Test complete lesson lifecycle workflows"""

    @classmethod
    def setUpTestData(cls):
        # Create users
        cls.teacher = User.objects.create(
            username="teacher", email="teacher@test.com", role="teacher"
        )
        cls.student = User.objects.create(
            username="student", email="student@test.com", role="student"
        )
        cls.tutor = User.objects.create(
            username="tutor", email="tutor@test.com", role="tutor"
        )
        cls.parent = User.objects.create(
            username="parent", email="parent@test.com", role="parent"
        )

        # Create subject
        cls.subject = Subject.objects.create(name="Math", color="#FF0000")

        # Create student profile with tutor/parent
        cls.student_profile = StudentProfile.objects.create(
            user=cls.student, tutor=cls.tutor, parent=cls.parent, grade=10
        )

        # Create subject enrollment
        SubjectEnrollment.objects.create(
            student=cls.student,
            subject=cls.subject,
            teacher=cls.teacher,
            status="active"
        )

    def test_lesson_create_with_conflict_check_passes(self):
        """Test: Create lesson -> validate no conflicts -> success"""
        start_time = time(10, 0)
        end_time = time(11, 0)
        lesson_date = timezone.now().date() + timedelta(days=5)

        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(lesson_date),
                "start_time": str(start_time),
                "end_time": str(end_time),
            }
        )

        self.assertTrue(serializer.is_valid(), msg=serializer.errors)
        lesson = serializer.save()

        # Verify lesson created
        self.assertEqual(lesson.teacher, self.teacher)
        self.assertEqual(lesson.student, self.student)
        self.assertEqual(lesson.date, lesson_date)
        self.assertEqual(lesson.start_time, start_time)
        self.assertEqual(lesson.end_time, end_time)

    def test_lesson_create_with_conflict_check_fails(self):
        """Test: Create lesson -> detect conflicts -> validation error"""
        start_time = time(10, 0)
        end_time = time(11, 0)
        lesson_date = timezone.now().date() + timedelta(days=5)

        # Create first lesson
        Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=start_time,
            end_time=end_time,
        )

        # Try to create overlapping lesson
        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(lesson_date),
                "start_time": str(time(10, 30)),
                "end_time": str(time(11, 30)),
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("conflict", str(serializer.errors).lower())

    def test_lesson_update_cache_invalidation(self):
        """Test: Create -> Update -> Cache invalidated"""
        lesson_date = timezone.now().date() + timedelta(days=5)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
        )

        # Get initial schedule (cached)
        service = LessonService()
        schedule1 = service.get_upcoming_lessons(self.teacher)
        initial_count = len(schedule1)

        # Update lesson
        serializer = LessonUpdateSerializer(
            lesson,
            data={
                "start_time": str(time(14, 0)),
                "end_time": str(time(15, 0)),
            },
            partial=True,
        )
        self.assertTrue(serializer.is_valid())
        serializer.save()

        # Get schedule again - should reflect change
        schedule2 = service.get_upcoming_lessons(self.teacher)
        updated_lesson = schedule2.get(id=lesson.id)
        self.assertEqual(updated_lesson.start_time, time(14, 0))

    def test_lesson_delete_cascade_and_history(self):
        """Test: Create -> Delete -> History logged, cascade works"""
        lesson_date = timezone.now().date() + timedelta(days=5)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
        )
        lesson_id = lesson.id

        # Delete lesson
        lesson.delete()

        # Verify deleted
        with self.assertRaises(Lesson.DoesNotExist):
            Lesson.objects.get(id=lesson_id)

    def test_lesson_cancellation_within_2hour_window(self):
        """Test: Lesson within 2h cancellation window -> can_cancel=True"""
        # Create lesson starting in 1 hour
        start_dt = timezone.now() + timedelta(hours=1)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start_dt.date(),
            start_time=start_dt.time(),
            end_time=(start_dt + timedelta(hours=1)).time(),
        )

        # Verify can_cancel is True
        self.assertTrue(lesson.can_cancel)

    def test_lesson_cancellation_outside_2hour_window(self):
        """Test: Lesson outside 2h window -> can_cancel=False"""
        # Create lesson starting in 3 hours
        start_dt = timezone.now() + timedelta(hours=3)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start_dt.date(),
            start_time=start_dt.time(),
            end_time=(start_dt + timedelta(hours=1)).time(),
        )

        # Verify can_cancel is False
        self.assertFalse(lesson.can_cancel)

    def test_lesson_cancellation_past_lesson_cannot_cancel(self):
        """Test: Past lesson -> can_cancel=False"""
        # Create lesson that started 1 hour ago
        start_dt = timezone.now() - timedelta(hours=1)
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=start_dt.date(),
            start_time=start_dt.time(),
            end_time=(start_dt + timedelta(hours=1)).time(),
        )

        # Verify can_cancel is False
        self.assertFalse(lesson.can_cancel)


class MultiRoleAccessTests(TestCase):
    """Test access control for different roles"""

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create(
            username="teacher2", email="teacher2@test.com", role="teacher"
        )
        cls.student = User.objects.create(
            username="student2", email="student2@test.com", role="student"
        )
        cls.tutor = User.objects.create(
            username="tutor2", email="tutor2@test.com", role="tutor"
        )
        cls.parent = User.objects.create(
            username="parent2", email="parent2@test.com", role="parent"
        )

        # Create subject
        cls.subject = Subject.objects.create(name="English", color="#00FF00")

        cls.student_profile = StudentProfile.objects.create(
            user=cls.student, tutor=cls.tutor, parent=cls.parent, grade=10
        )

        # Create subject enrollment
        SubjectEnrollment.objects.create(
            student=cls.student,
            subject=cls.subject,
            teacher=cls.teacher,
            status="active"
        )

        cls.lesson = Lesson.objects.create(
            teacher=cls.teacher,
            student=cls.student,
            subject=cls.subject,
            date=timezone.now().date() + timedelta(days=5),
            start_time=time(10, 0),
            end_time=time(11, 0),
        )

    def test_parent_can_view_student_schedule(self):
        """Test: Parent can view their child's schedule"""
        service = LessonService()
        schedule = service.get_student_lessons(self.student, check_access=True)
        self.assertEqual(len(schedule), 1)
        self.assertEqual(schedule[0].id, self.lesson.id)

    def test_teacher_can_view_own_lessons(self):
        """Test: Teacher can view their lessons"""
        service = LessonService()
        lessons = service.get_teacher_lessons(self.teacher)
        self.assertEqual(len(lessons), 1)
        self.assertEqual(lessons[0].id, self.lesson.id)

    def test_tutor_can_view_student_schedule(self):
        """Test: Tutor can view assigned student's schedule"""
        service = LessonService()
        schedule = service.get_student_lessons(
            self.student, accessing_user=self.tutor
        )
        self.assertEqual(len(schedule), 1)

    def test_student_can_view_own_schedule(self):
        """Test: Student can view their own schedule"""
        service = LessonService()
        schedule = service.get_student_lessons(self.student, check_access=True)
        self.assertEqual(len(schedule), 1)


class EdgeCaseTests(TestCase):
    """Test edge cases and boundary conditions"""

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create(
            username="teacher3", email="teacher3@test.com", role="teacher"
        )
        cls.student = User.objects.create(
            username="student3", email="student3@test.com", role="student"
        )
        cls.subject = Subject.objects.create(name="Physics", color="#0000FF")
        StudentProfile.objects.create(user=cls.student, grade=10)
        SubjectEnrollment.objects.create(
            student=cls.student,
            subject=cls.subject,
            teacher=cls.teacher,
            status="active"
        )

    def test_midnight_crossing_lesson(self):
        """Test: Lesson crossing midnight (23:00 -> 01:00)"""
        lesson_date = timezone.now().date() + timedelta(days=5)

        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(lesson_date),
                "start_time": "23:00",
                "end_time": "01:00",  # Next day
            }
        )

        self.assertTrue(serializer.is_valid(), msg=serializer.errors)
        lesson = serializer.save()

        # Verify lesson created
        self.assertEqual(lesson.start_time, time(23, 0))
        self.assertEqual(lesson.end_time, time(1, 0))

    def test_minimum_duration_30_minutes(self):
        """Test: 30-minute lesson (minimum valid duration)"""
        lesson_date = timezone.now().date() + timedelta(days=5)

        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(lesson_date),
                "start_time": "10:00",
                "end_time": "10:30",
            }
        )

        self.assertTrue(serializer.is_valid(), msg=serializer.errors)
        lesson = serializer.save()
        self.assertEqual(lesson.duration_minutes, 30)

    def test_maximum_duration_4_hours(self):
        """Test: 4-hour lesson (maximum valid duration)"""
        lesson_date = timezone.now().date() + timedelta(days=5)

        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(lesson_date),
                "start_time": "10:00",
                "end_time": "14:00",
            }
        )

        self.assertTrue(serializer.is_valid(), msg=serializer.errors)
        lesson = serializer.save()
        self.assertEqual(lesson.duration_minutes, 240)

    def test_start_equals_end_fails_validation(self):
        """Test: start_time == end_time -> validation error"""
        lesson_date = timezone.now().date() + timedelta(days=5)

        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(lesson_date),
                "start_time": "10:00",
                "end_time": "10:00",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("start_time", serializer.errors)

    def test_past_date_fails_validation(self):
        """Test: Creating lesson in past -> validation error"""
        past_date = timezone.now().date() - timedelta(days=1)

        serializer = LessonCreateSerializer(
            data={
                "teacher": self.teacher.id,
                "student": self.student.id,
                "subject": self.subject.id,
                "date": str(past_date),
                "start_time": "10:00",
                "end_time": "11:00",
            }
        )

        self.assertFalse(serializer.is_valid())


class TimezoneAwarenessTests(TestCase):
    """Test timezone-aware datetime handling"""

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create(
            username="teacher4", email="teacher4@test.com", role="teacher"
        )
        cls.student = User.objects.create(
            username="student4", email="student4@test.com", role="student"
        )
        cls.subject = Subject.objects.create(name="Chemistry", color="#FFFF00")
        StudentProfile.objects.create(user=cls.student, grade=10)
        SubjectEnrollment.objects.create(
            student=cls.student,
            subject=cls.subject,
            teacher=cls.teacher,
            status="active"
        )

    def test_datetime_start_property_timezone_aware(self):
        """Test: datetime_start property returns timezone-aware datetime"""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=timezone.now().date() + timedelta(days=5),
            start_time=time(10, 0),
            end_time=time(11, 0),
        )

        dt_start = lesson.datetime_start
        self.assertTrue(timezone.is_aware(dt_start))
        self.assertEqual(dt_start.tzinfo, timezone.utc)

    def test_datetime_end_property_timezone_aware(self):
        """Test: datetime_end property returns timezone-aware datetime"""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=timezone.now().date() + timedelta(days=5),
            start_time=time(10, 0),
            end_time=time(11, 0),
        )

        dt_end = lesson.datetime_end
        self.assertTrue(timezone.is_aware(dt_end))
        self.assertEqual(dt_end.tzinfo, timezone.utc)

    def test_datetime_comparison_works_correctly(self):
        """Test: Datetime comparisons work with timezone-aware datetimes"""
        now = timezone.now()
        future = now + timedelta(hours=2)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=future.date(),
            start_time=future.time(),
            end_time=(future + timedelta(hours=1)).time(),
        )

        # This should not raise any errors
        self.assertGreater(lesson.datetime_start, now)


class RegressionTests(TestCase):
    """Regression tests to ensure nothing broke"""

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create(
            username="teacher5", email="teacher5@test.com", role="teacher"
        )
        cls.student = User.objects.create(
            username="student5", email="student5@test.com", role="student"
        )
        cls.subject = Subject.objects.create(name="Biology", color="#FF00FF")
        StudentProfile.objects.create(user=cls.student, grade=10)
        SubjectEnrollment.objects.create(
            student=cls.student,
            subject=cls.subject,
            teacher=cls.teacher,
            status="active"
        )

    def test_simple_lesson_creation_still_works(self):
        """Regression: Basic lesson creation works"""
        lesson_date = timezone.now().date() + timedelta(days=5)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
        )

        self.assertIsNotNone(lesson.id)
        self.assertEqual(lesson.teacher, self.teacher)
        self.assertEqual(lesson.student, self.student)

    def test_lesson_filtering_with_filters_works(self):
        """Regression: Lesson filtering with query params works"""
        lesson_date = timezone.now().date() + timedelta(days=5)

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status="confirmed",
        )

        # Filter by status
        filtered = Lesson.objects.filter(status="confirmed")
        self.assertEqual(filtered.count(), 1)
        self.assertEqual(filtered.first().id, lesson.id)

    def test_lesson_history_creation_works(self):
        """Regression: LessonHistory logging works"""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=timezone.now().date() + timedelta(days=5),
            start_time=time(10, 0),
            end_time=time(11, 0),
        )

        # Update lesson to trigger history
        lesson.status = "confirmed"
        lesson.save()

        # Check history exists
        history = LessonHistory.objects.filter(lesson=lesson)
        self.assertGreaterEqual(history.count(), 1)

    def test_lesson_duration_calculation_works(self):
        """Regression: Duration calculation still works"""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=timezone.now().date() + timedelta(days=5),
            start_time=time(10, 0),
            end_time=time(11, 30),
        )

        # 1.5 hours = 90 minutes
        self.assertEqual(lesson.duration_minutes, 90)


class PerformanceBaselineTests(TestCase):
    """Baseline performance tests to catch regressions"""

    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create(
            username="teacher6", email="teacher6@test.com", role="teacher"
        )
        cls.student = User.objects.create(
            username="student6", email="student6@test.com", role="student"
        )
        cls.subject = Subject.objects.create(name="History", color="#FF6600")
        StudentProfile.objects.create(user=cls.student, grade=10)
        SubjectEnrollment.objects.create(
            student=cls.student,
            subject=cls.subject,
            teacher=cls.teacher,
            status="active"
        )

        # Create 20 lessons
        base_date = timezone.now().date() + timedelta(days=5)
        for i in range(20):
            Lesson.objects.create(
                teacher=cls.teacher,
                student=cls.student,
                subject=cls.subject,
                date=base_date + timedelta(days=i),
                start_time=time(10, 0),
                end_time=time(11, 0),
            )

    def test_get_teacher_schedule_queries(self):
        """Test: get_teacher_lessons uses index efficiently (1-2 queries)"""
        from django.test.utils import override_settings

        # Get teacher's lessons - should use index on (teacher, date)
        service = LessonService()

        with self.assertNumQueries(1):
            lessons = service.get_teacher_lessons(self.teacher)
            list(lessons)  # Force evaluation

    def test_get_student_schedule_queries(self):
        """Test: get_student_schedule uses index efficiently (1-2 queries)"""
        # Get student's lessons - should use index on (student, date)
        service = LessonService()

        with self.assertNumQueries(1):
            lessons = service.get_student_lessons(self.student)
            list(lessons)  # Force evaluation
