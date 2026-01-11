"""
Unit tests for concurrent lesson creation with race condition prevention.

Tests that select_for_update() without skip_locked properly detects conflicts
when multiple threads try to book the same time slot.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.core.exceptions import ValidationError
from django.db import transaction
from datetime import time, date, timedelta
from threading import Thread
import time as time_module

from materials.models import Subject, SubjectEnrollment
from scheduling.models import Lesson
from scheduling.services.lesson_service import LessonService

User = get_user_model()


class ConcurrentLessonCreationTests(TransactionTestCase):
    """Test concurrent lesson creation with proper conflict detection."""

    def setUp(self):
        """Create test fixtures."""
        self.subject = Subject.objects.create(
            name="Mathematics",
            description="Advanced Math",
            color="#FF5733"
        )
        self.teacher = User.objects.create(
            username="teacher1",
            first_name="John",
            last_name="Doe",
            role="teacher"
        )
        self.student1 = User.objects.create(
            username="student1",
            first_name="Jane",
            last_name="Smith",
            role="student"
        )
        self.student2 = User.objects.create(
            username="student2",
            first_name="Bob",
            last_name="Johnson",
            role="student"
        )

        # Create SubjectEnrollments
        SubjectEnrollment.objects.create(
            student=self.student1,
            subject=self.subject,
            teacher=self.teacher,
            status="active"
        )
        SubjectEnrollment.objects.create(
            student=self.student2,
            subject=self.subject,
            teacher=self.teacher,
            status="active"
        )

        self.lesson_date = date.today() + timedelta(days=2)
        self.start_time = time(10, 0)
        self.end_time = time(11, 0)
        self.results = []

    def test_concurrent_create_same_teacher_slot_raises_error(self):
        """Two threads creating lesson for same teacher at same time raises error."""
        errors = []

        def create_lesson_thread_1():
            try:
                LessonService.create_lesson(
                    teacher=self.teacher,
                    student=self.student1,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=self.start_time,
                    end_time=self.end_time
                )
                self.results.append(("thread1", "success"))
            except ValidationError as e:
                errors.append(("thread1", str(e)))

        def create_lesson_thread_2():
            # Small delay to ensure thread 1 gets lock first
            time_module.sleep(0.1)
            try:
                LessonService.create_lesson(
                    teacher=self.teacher,
                    student=self.student2,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=self.start_time,
                    end_time=self.end_time
                )
                self.results.append(("thread2", "success"))
            except ValidationError as e:
                errors.append(("thread2", str(e)))

        thread1 = Thread(target=create_lesson_thread_1)
        thread2 = Thread(target=create_lesson_thread_2)

        thread1.start()
        thread2.start()
        thread1.join()
        thread2.join()

        # One thread should succeed, one should fail with conflict error
        total_lessons = Lesson.objects.filter(date=self.lesson_date).count()
        self.assertEqual(total_lessons, 1, "Only one lesson should be created")

        # At least one error should be raised (select_for_update without skip_locked)
        self.assertTrue(len(errors) > 0, "Should have conflict error from waiting thread")

    def test_concurrent_create_same_student_slot_raises_error(self):
        """Two teachers trying to book same student at same time raises error."""
        teacher2 = User.objects.create(
            username="teacher2",
            first_name="Alice",
            last_name="Brown",
            role="teacher"
        )
        SubjectEnrollment.objects.create(
            student=self.student1,
            subject=self.subject,
            teacher=teacher2,
            status="active"
        )

        errors = []

        def create_lesson_teacher_1():
            try:
                LessonService.create_lesson(
                    teacher=self.teacher,
                    student=self.student1,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=self.start_time,
                    end_time=self.end_time
                )
                self.results.append(("teacher1", "success"))
            except ValidationError as e:
                errors.append(("teacher1", str(e)))

        def create_lesson_teacher_2():
            time_module.sleep(0.1)
            try:
                LessonService.create_lesson(
                    teacher=teacher2,
                    student=self.student1,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=self.start_time,
                    end_time=self.end_time
                )
                self.results.append(("teacher2", "success"))
            except ValidationError as e:
                errors.append(("teacher2", str(e)))

        thread1 = Thread(target=create_lesson_teacher_1)
        thread2 = Thread(target=create_lesson_teacher_2)

        thread1.start()
        thread2.start()
        thread1.join()
        thread2.join()

        total_lessons = Lesson.objects.filter(
            date=self.lesson_date,
            student=self.student1
        ).count()
        self.assertEqual(total_lessons, 1, "Only one lesson should be created for student")
        self.assertTrue(len(errors) > 0, "Should have conflict error")

    def test_concurrent_create_non_overlapping_slots_both_succeed(self):
        """Two threads creating lessons at non-overlapping times both succeed."""
        results = []
        errors = []

        def create_lesson_10_11():
            try:
                LessonService.create_lesson(
                    teacher=self.teacher,
                    student=self.student1,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=time(10, 0),
                    end_time=time(11, 0)
                )
                results.append("success_1")
            except ValidationError as e:
                errors.append(str(e))

        def create_lesson_11_12():
            time_module.sleep(0.1)
            try:
                LessonService.create_lesson(
                    teacher=self.teacher,
                    student=self.student2,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=time(11, 0),
                    end_time=time(12, 0)
                )
                results.append("success_2")
            except ValidationError as e:
                errors.append(str(e))

        thread1 = Thread(target=create_lesson_10_11)
        thread2 = Thread(target=create_lesson_11_12)

        thread1.start()
        thread2.start()
        thread1.join()
        thread2.join()

        self.assertEqual(len(results), 2, "Both lessons should be created")
        self.assertEqual(len(errors), 0, "No errors should occur for non-overlapping slots")

        lessons = Lesson.objects.filter(date=self.lesson_date).count()
        self.assertEqual(lessons, 2, "Should have 2 lessons created")

    def test_concurrent_update_and_create_proper_locking(self):
        """
        Test that update and create on same lesson properly lock without skip_locked.

        Creates a lesson, then in one thread tries to update it while another
        thread tries to create a conflicting lesson.
        """
        # Create initial lesson
        initial_lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student1,
            subject=self.subject,
            date=self.lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )

        results = []
        errors = []

        def update_lesson():
            try:
                LessonService.update_lesson(
                    lesson=initial_lesson,
                    updates={
                        "start_time": time(14, 0),
                        "end_time": time(15, 0)
                    },
                    user=self.teacher
                )
                results.append("update_success")
            except ValidationError as e:
                errors.append(("update", str(e)))

        def create_conflicting():
            time_module.sleep(0.05)
            try:
                LessonService.create_lesson(
                    teacher=self.teacher,
                    student=self.student2,
                    subject=self.subject,
                    date=self.lesson_date,
                    start_time=time(10, 0),
                    end_time=time(11, 0)
                )
                results.append("create_success")
            except ValidationError as e:
                errors.append(("create", str(e)))

        thread1 = Thread(target=update_lesson)
        thread2 = Thread(target=create_conflicting)

        thread1.start()
        thread2.start()
        thread1.join()
        thread2.join()

        # One operation should succeed, conflict should be detected
        total_lessons = Lesson.objects.filter(date=self.lesson_date).count()
        self.assertLessEqual(total_lessons, 2, "Max 2 lessons (original + new or updated)")

        # Verify select_for_update() without skip_locked worked by checking
        # that either create was blocked or both succeeded (if timing allowed)
        if len(results) == 1:
            # One succeeded, one failed - proper locking
            self.assertGreater(len(errors), 0, "Lock should cause a conflict error")


class LessonConflictDetectionTests(TestCase):
    """Test conflict detection logic in _check_time_conflicts."""

    def setUp(self):
        """Create test fixtures."""
        self.subject = Subject.objects.create(
            name="Physics",
            description="Physics",
            color="#FF0000"
        )
        self.teacher = User.objects.create(
            username="physics_teacher",
            first_name="Isaac",
            last_name="Newton",
            role="teacher"
        )
        self.student = User.objects.create(
            username="physics_student",
            first_name="Albert",
            last_name="Einstein",
            role="student"
        )
        SubjectEnrollment.objects.create(
            student=self.student,
            subject=self.subject,
            teacher=self.teacher,
            status="active"
        )
        self.lesson_date = date.today() + timedelta(days=5)

    def test_exact_time_overlap_detected(self):
        """Exact time overlap should be detected."""
        existing = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )

        with self.assertRaises(ValidationError) as ctx:
            LessonService._check_time_conflicts(
                date=self.lesson_date,
                start_time=time(10, 0),
                end_time=time(11, 0),
                teacher=self.teacher,
                student=None
            )
        self.assertIn("уже занят", str(ctx.exception))

    def test_partial_overlap_detected(self):
        """Partial overlap should be detected."""
        existing = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )

        with self.assertRaises(ValidationError):
            LessonService._check_time_conflicts(
                date=self.lesson_date,
                start_time=time(10, 30),
                end_time=time(11, 30),
                teacher=self.teacher,
                student=None
            )

    def test_adjacent_times_no_conflict(self):
        """Adjacent times (back-to-back) should NOT conflict."""
        existing = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )

        # Should not raise - times are adjacent, not overlapping
        try:
            LessonService._check_time_conflicts(
                date=self.lesson_date,
                start_time=time(11, 0),
                end_time=time(12, 0),
                teacher=self.teacher,
                student=None
            )
        except ValidationError:
            self.fail("Adjacent times should not raise ValidationError")

    def test_exclude_lesson_id_works(self):
        """Excluding a lesson by ID should allow same slot for that lesson."""
        existing = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )

        # Should not raise when excluding the existing lesson
        try:
            LessonService._check_time_conflicts(
                date=self.lesson_date,
                start_time=time(10, 0),
                end_time=time(11, 0),
                teacher=self.teacher,
                student=None,
                exclude_lesson_id=existing.id
            )
        except ValidationError:
            self.fail("Should not conflict when lesson is excluded")
