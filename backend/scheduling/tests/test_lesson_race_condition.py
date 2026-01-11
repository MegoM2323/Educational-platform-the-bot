import threading
from datetime import datetime, time, date, timedelta
from uuid import uuid4
from django.test import TransactionTestCase
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.utils import timezone
from scheduling.models import Lesson
from scheduling.services.lesson_service import LessonService
from materials.models import Subject

User = get_user_model()


class LessonRaceConditionTest(TransactionTestCase):
    """Test race condition prevention with SELECT FOR UPDATE."""

    def setUp(self):
        """Create test fixtures."""
        self.subject = Subject.objects.create(
            name="Math",
            color="#000000"
        )
        unique_id = str(uuid4())[:8]
        self.teacher = User.objects.create(
            username=f"teacher_race_{unique_id}",
            email=f"teacher_{unique_id}@test.com",
            role="teacher"
        )
        self.student = User.objects.create(
            username=f"student_race_{unique_id}",
            email=f"student_{unique_id}@test.com",
            role="student"
        )
        self.lesson_service = LessonService()

    def test_concurrent_lesson_creation_no_conflicts(self):
        """
        Two concurrent creates with same time should only allow one.

        10 concurrent requests → 1 succeeds, 9 get conflict errors
        Demonstrates atomic protection via SELECT FOR UPDATE
        """
        lesson_date = timezone.now().date() + timedelta(days=1)
        start_time = time(10, 0)
        end_time = time(11, 0)

        results = {'success': 0, 'errors': 0, 'lessons': []}
        lock = threading.Lock()

        def create_lesson():
            try:
                lesson = self.lesson_service.create_lesson(
                    teacher=self.teacher,
                    student=self.student,
                    subject=self.subject,
                    date=lesson_date,
                    start_time=start_time,
                    end_time=end_time
                )
                with lock:
                    results['success'] += 1
                    results['lessons'].append(lesson.id)
            except ValidationError as e:
                with lock:
                    results['errors'] += 1

        threads = [threading.Thread(target=create_lesson) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(results['success'], 1, "Exactly 1 concurrent create should succeed")
        self.assertEqual(results['errors'], 9, "9 concurrent creates should get conflict errors")

        lessons = Lesson.objects.filter(
            teacher=self.teacher,
            date=lesson_date,
            start_time=start_time
        )
        self.assertEqual(lessons.count(), 1, "Only 1 lesson should exist after concurrent attempts")

    def test_concurrent_lesson_creation_different_times_succeeds(self):
        """
        Concurrent creates with different times should both succeed.
        """
        lesson_date = timezone.now().date() + timedelta(days=1)

        results = {'success': 0, 'errors': 0}
        lock = threading.Lock()

        def create_lesson_1():
            try:
                self.lesson_service.create_lesson(
                    teacher=self.teacher,
                    student=self.student,
                    subject=self.subject,
                    date=lesson_date,
                    start_time=time(10, 0),
                    end_time=time(11, 0)
                )
                with lock:
                    results['success'] += 1
            except ValidationError:
                with lock:
                    results['errors'] += 1

        def create_lesson_2():
            try:
                self.lesson_service.create_lesson(
                    teacher=self.teacher,
                    student=self.student,
                    subject=self.subject,
                    date=lesson_date,
                    start_time=time(11, 0),
                    end_time=time(12, 0)
                )
                with lock:
                    results['success'] += 1
            except ValidationError:
                with lock:
                    results['errors'] += 1

        threads = [
            threading.Thread(target=create_lesson_1),
            threading.Thread(target=create_lesson_2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(results['success'], 2, "Both lessons at different times should succeed")
        self.assertEqual(results['errors'], 0, "No conflicts should occur")

        lessons = Lesson.objects.filter(teacher=self.teacher, date=lesson_date)
        self.assertEqual(lessons.count(), 2, "Both lessons should exist")

    def test_has_time_conflict_detects_overlap(self):
        """_has_time_conflict should detect overlapping lessons."""
        lesson_date = timezone.now().date() + timedelta(days=1)

        # Use raw create to bypass model validation
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )
        lesson.save(force_insert=True, skip_validation=True)

        has_conflict = self.lesson_service._has_time_conflict(
            self.teacher,
            lesson_date,
            time(10, 30),
            time(11, 30)
        )

        self.assertTrue(has_conflict, "Should detect overlapping lesson")

    def test_has_time_conflict_no_conflict_different_time(self):
        """_has_time_conflict should return False for non-overlapping times."""
        lesson_date = timezone.now().date() + timedelta(days=1)

        # Use raw create to bypass model validation
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING
        )
        lesson.save(force_insert=True)

        has_conflict = self.lesson_service._has_time_conflict(
            self.teacher,
            lesson_date,
            time(11, 0),
            time(12, 0)
        )

        self.assertFalse(has_conflict, "Should not detect conflict for non-overlapping time")

    def test_concurrent_student_lesson_creation_atomic(self):
        """
        Concurrent lesson creation should be atomic for student.
        Student cannot have overlapping lessons.
        """
        lesson_date = timezone.now().date() + timedelta(days=1)
        start_time = time(14, 0)
        end_time = time(15, 0)

        results = {'success': 0, 'errors': 0}
        lock = threading.Lock()

        def create_student_lesson():
            try:
                self.lesson_service.create_lesson(
                    teacher=self.teacher,
                    student=self.student,
                    subject=self.subject,
                    date=lesson_date,
                    start_time=start_time,
                    end_time=end_time
                )
                with lock:
                    results['success'] += 1
            except ValidationError:
                with lock:
                    results['errors'] += 1

        threads = [threading.Thread(target=create_student_lesson) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(results['success'], 1, "Only 1 lesson should succeed")
        self.assertEqual(results['errors'], 4, "4 lessons should fail with conflict")

        student_lessons = Lesson.objects.filter(
            student=self.student,
            date=lesson_date,
            start_time=start_time
        )
        self.assertEqual(student_lessons.count(), 1, "Only 1 lesson for student should exist")
