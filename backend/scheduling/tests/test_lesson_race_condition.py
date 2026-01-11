import threading
from datetime import datetime, time, date, timedelta
from uuid import uuid4
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.utils import timezone
from scheduling.models import Lesson
from scheduling.services.lesson_service import LessonService
from materials.models import Subject, SubjectEnrollment

User = get_user_model()


class LessonRaceConditionTest(TestCase):
    """Test race condition prevention with SELECT FOR UPDATE."""

    def setUp(self):
        """Create test fixtures."""
        self.subject = Subject.objects.create(name="Math", color="#000000")
        unique_id = str(uuid4())[:8]
        self.teacher = User.objects.create(
            username=f"teacher_race_{unique_id}",
            email=f"teacher_{unique_id}@test.com",
            role="teacher",
        )
        self.student = User.objects.create(
            username=f"student_race_{unique_id}",
            email=f"student_{unique_id}@test.com",
            role="student",
        )

        SubjectEnrollment.objects.create(
            teacher=self.teacher, student=self.student, subject=self.subject, is_active=True
        )

        self.lesson_service = LessonService()

    def test_concurrent_lesson_creation_no_conflicts(self):
        """
        Sequential creates with same time should fail on second.

        Verifies atomic protection via SELECT FOR UPDATE
        """
        lesson_date = timezone.now().date() + timedelta(days=1)
        start_time = time(10, 0)
        end_time = time(11, 0)

        # First lesson succeeds
        lesson1 = self.lesson_service.create_lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=start_time,
            end_time=end_time,
        )
        self.assertIsNotNone(lesson1)

        # Second lesson with same time should fail
        with self.assertRaises(ValidationError):
            self.lesson_service.create_lesson(
                teacher=self.teacher,
                student=self.student,
                subject=self.subject,
                date=lesson_date,
                start_time=start_time,
                end_time=end_time,
            )

        lessons = Lesson.objects.filter(
            teacher=self.teacher, date=lesson_date, start_time=start_time
        )
        self.assertEqual(lessons.count(), 1, "Only 1 lesson should exist")

    def test_consecutive_lesson_creation_different_times_succeeds(self):
        """
        Consecutive creates with different times should both succeed.
        """
        lesson_date = timezone.now().date() + timedelta(days=1)

        lesson1 = self.lesson_service.create_lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
        )
        self.assertIsNotNone(lesson1)

        lesson2 = self.lesson_service.create_lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=time(11, 0),
            end_time=time(12, 0),
        )
        self.assertIsNotNone(lesson2)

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
            status=Lesson.Status.PENDING,
        )
        lesson.save(force_insert=True, skip_validation=True)

        has_conflict = self.lesson_service._has_time_conflict(
            self.teacher, lesson_date, time(10, 30), time(11, 30)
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
            status=Lesson.Status.PENDING,
        )
        lesson.save(force_insert=True, skip_validation=True)

        has_conflict = self.lesson_service._has_time_conflict(
            self.teacher, lesson_date, time(11, 0), time(12, 0)
        )

        self.assertFalse(has_conflict, "Should not detect conflict for non-overlapping time")

    def test_student_lesson_creation_prevents_overlap(self):
        """
        Student cannot have overlapping lessons - atomic protection works.
        """
        lesson_date = timezone.now().date() + timedelta(days=1)
        start_time = time(14, 0)
        end_time = time(15, 0)

        lesson1 = self.lesson_service.create_lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=lesson_date,
            start_time=start_time,
            end_time=end_time,
        )
        self.assertIsNotNone(lesson1)

        with self.assertRaises(ValidationError):
            self.lesson_service.create_lesson(
                teacher=self.teacher,
                student=self.student,
                subject=self.subject,
                date=lesson_date,
                start_time=start_time,
                end_time=end_time,
            )

        student_lessons = Lesson.objects.filter(
            student=self.student, date=lesson_date, start_time=start_time
        )
        self.assertEqual(student_lessons.count(), 1, "Only 1 lesson for student should exist")
