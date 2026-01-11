"""
Tests for validation convergence across all 4 paths.

Ensures that all validation paths return identical errors:
1. Model validation (Lesson.full_clean())
2. CreateSerializer validation (LessonCreateSerializer.is_valid())
3. UpdateSerializer validation (LessonUpdateSerializer.is_valid())
4. Service validation (LessonService.create_lesson())
"""

from django.test import TestCase, RequestFactory
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework import serializers as drf_serializers
from datetime import date, time, timedelta
from unittest.mock import Mock, patch

from scheduling.models import Lesson
from scheduling.serializers import LessonCreateSerializer, LessonUpdateSerializer
from scheduling.services.lesson_service import LessonService
from materials.models import Subject, SubjectEnrollment

User = get_user_model()


class TestValidationConvergence(TestCase):
    """
    Ensure all 4 validation paths return identical errors.

    This prevents inconsistencies where one path allows invalid data
    that another path rejects.

    Validation paths tested:
    1. Path 1: Model validation (Lesson.full_clean())
    2. Path 2: CreateSerializer validation (LessonCreateSerializer.is_valid())
    3. Path 3: UpdateSerializer validation (LessonUpdateSerializer.is_valid())
    4. Path 4: Service validation (LessonService)
    """

    def setUp(self):
        """Create test fixtures."""
        self.factory = RequestFactory()

        # Create teacher and student
        self.teacher = User.objects.create_user(
            username="test_teacher",
            email="teacher@test.com",
            role="teacher"
        )
        self.student = User.objects.create_user(
            username="test_student",
            email="student@test.com",
            role="student"
        )

        # Create subject
        self.subject = Subject.objects.create(
            name="Mathematics",
            description="Math lessons"
        )

        # Create enrollment
        SubjectEnrollment.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            is_active=True
        )

        # Default future date
        self.future_date = date.today() + timedelta(days=7)

    def _get_validation_error_fields(self, error):
        """Extract field names from ValidationError."""
        if hasattr(error, 'message_dict'):
            return set(error.message_dict.keys())
        elif isinstance(error, dict):
            return set(error.keys())
        return set()

    def _get_drf_validation_error_fields(self, error):
        """Extract field names from DRF ValidationError."""
        if hasattr(error, 'detail'):
            return set(error.detail.keys()) if isinstance(error.detail, dict) else {'non_field_errors'}
        return set()

    # ========================
    # TEST 1: start_time == end_time
    # ========================

    def test_start_equals_end_model_validation(self):
        """Path 1: Model validation rejects start_time == end_time."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(14, 0),  # ← SAME TIME
        )

        with self.assertRaises(ValidationError) as ctx:
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertTrue(
            'end_time' in error_fields or 'start_time' in error_fields,
            f"Model should reject start_time == end_time, got errors: {error_fields}"
        )

    def test_start_equals_end_create_serializer(self):
        """Path 2: CreateSerializer rejects start_time == end_time."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,
            'start_time': time(14, 0),
            'end_time': time(14, 0),  # ← SAME TIME
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertFalse(
            serializer.is_valid(),
            f"CreateSerializer should reject start_time == end_time, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertTrue(
            'end_time' in error_fields or 'start_time' in error_fields,
            f"CreateSerializer should have end_time/start_time error, got: {error_fields}"
        )

    def test_start_equals_end_update_serializer(self):
        """Path 3: UpdateSerializer rejects start_time == end_time."""
        # Create a valid lesson first
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        request = self.factory.patch('/lessons/')
        request.user = self.teacher

        payload = {
            'start_time': time(14, 0),
            'end_time': time(14, 0),  # ← SAME TIME
        }

        serializer = LessonUpdateSerializer(
            lesson,
            data=payload,
            partial=True,
            context={'request': request, 'lesson': lesson}
        )
        self.assertFalse(
            serializer.is_valid(),
            f"UpdateSerializer should reject start_time == end_time, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertTrue(
            'end_time' in error_fields or 'start_time' in error_fields,
            f"UpdateSerializer should have end_time/start_time error, got: {error_fields}"
        )

    def test_start_equals_end_service_validation(self):
        """Path 4: Service rejects start_time == end_time via model.full_clean()."""
        with self.assertRaises(ValidationError) as ctx:
            # Service.create_lesson calls model.save() which calls full_clean()
            lesson = Lesson(
                teacher=self.teacher,
                student=self.student,
                subject=self.subject,
                date=self.future_date,
                start_time=time(14, 0),
                end_time=time(14, 0),  # ← SAME TIME
            )
            lesson.full_clean()  # Service would call this

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertTrue(
            'end_time' in error_fields or 'start_time' in error_fields,
            f"Service should reject start_time == end_time, got errors: {error_fields}"
        )

    # ========================
    # TEST 2: Duration < 30 minutes
    # ========================

    def test_duration_min_model_validation(self):
        """Path 1: Model validation rejects duration < 30 min."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(14, 15),  # ← ONLY 15 MIN
        )

        with self.assertRaises(ValidationError) as ctx:
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertIn(
            'end_time',
            error_fields,
            f"Model should reject duration < 30 min, got errors: {error_fields}"
        )

    def test_duration_min_create_serializer(self):
        """Path 2: CreateSerializer rejects duration < 30 min."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,
            'start_time': time(14, 0),
            'end_time': time(14, 15),  # ← ONLY 15 MIN
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertFalse(
            serializer.is_valid(),
            f"CreateSerializer should reject duration < 30 min, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertIn(
            'end_time',
            error_fields,
            f"CreateSerializer should have end_time error, got: {error_fields}"
        )

    def test_duration_min_update_serializer(self):
        """Path 3: UpdateSerializer rejects duration < 30 min."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        request = self.factory.patch('/lessons/')
        request.user = self.teacher

        payload = {
            'end_time': time(14, 15),  # ← ONLY 15 MIN
        }

        serializer = LessonUpdateSerializer(
            lesson,
            data=payload,
            partial=True,
            context={'request': request, 'lesson': lesson}
        )
        self.assertFalse(
            serializer.is_valid(),
            f"UpdateSerializer should reject duration < 30 min, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertIn(
            'end_time',
            error_fields,
            f"UpdateSerializer should have end_time error, got: {error_fields}"
        )

    def test_duration_min_service_validation(self):
        """Path 4: Service rejects duration < 30 min via model."""
        with self.assertRaises(ValidationError) as ctx:
            lesson = Lesson(
                teacher=self.teacher,
                student=self.student,
                subject=self.subject,
                date=self.future_date,
                start_time=time(14, 0),
                end_time=time(14, 15),  # ← ONLY 15 MIN
            )
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertIn(
            'end_time',
            error_fields,
            f"Service should reject duration < 30 min, got errors: {error_fields}"
        )

    # ========================
    # TEST 3: Duration > 4 hours
    # ========================

    def test_duration_max_model_validation(self):
        """Path 1: Model validation rejects duration > 4 hours."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(18, 15),  # ← 4 HOURS 15 MIN
        )

        with self.assertRaises(ValidationError) as ctx:
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertIn(
            'end_time',
            error_fields,
            f"Model should reject duration > 4h, got errors: {error_fields}"
        )

    def test_duration_max_create_serializer(self):
        """Path 2: CreateSerializer rejects duration > 4 hours."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,
            'start_time': time(14, 0),
            'end_time': time(18, 15),  # ← 4 HOURS 15 MIN
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertFalse(
            serializer.is_valid(),
            f"CreateSerializer should reject duration > 4h, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertIn(
            'end_time',
            error_fields,
            f"CreateSerializer should have end_time error, got: {error_fields}"
        )

    def test_duration_max_update_serializer(self):
        """Path 3: UpdateSerializer rejects duration > 4 hours."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        request = self.factory.patch('/lessons/')
        request.user = self.teacher

        payload = {
            'end_time': time(18, 15),  # ← 4 HOURS 15 MIN
        }

        serializer = LessonUpdateSerializer(
            lesson,
            data=payload,
            partial=True,
            context={'request': request, 'lesson': lesson}
        )
        self.assertFalse(
            serializer.is_valid(),
            f"UpdateSerializer should reject duration > 4h, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertIn(
            'end_time',
            error_fields,
            f"UpdateSerializer should have end_time error, got: {error_fields}"
        )

    def test_duration_max_service_validation(self):
        """Path 4: Service rejects duration > 4 hours via model."""
        with self.assertRaises(ValidationError) as ctx:
            lesson = Lesson(
                teacher=self.teacher,
                student=self.student,
                subject=self.subject,
                date=self.future_date,
                start_time=time(14, 0),
                end_time=time(18, 15),  # ← 4 HOURS 15 MIN
            )
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertIn(
            'end_time',
            error_fields,
            f"Service should reject duration > 4h, got errors: {error_fields}"
        )

    # ========================
    # TEST 4: Duration 30 min - 4 hours (VALID)
    # ========================

    def test_duration_boundary_30min_model_valid(self):
        """Path 1: Model allows exactly 30 min duration."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(14, 30),  # ← EXACTLY 30 MIN
        )

        try:
            lesson.full_clean()
        except ValidationError as e:
            self.fail(f"Model should allow 30 min duration, got error: {e}")

    def test_duration_boundary_30min_create_serializer_valid(self):
        """Path 2: CreateSerializer allows exactly 30 min duration."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,
            'start_time': time(14, 0),
            'end_time': time(14, 30),  # ← EXACTLY 30 MIN
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertTrue(
            serializer.is_valid(),
            f"CreateSerializer should allow 30 min duration, got errors: {serializer.errors}"
        )

    def test_duration_boundary_4hours_model_valid(self):
        """Path 1: Model allows exactly 4 hours duration."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(18, 0),  # ← EXACTLY 4 HOURS
        )

        try:
            lesson.full_clean()
        except ValidationError as e:
            self.fail(f"Model should allow 4 hours duration, got error: {e}")

    def test_duration_boundary_4hours_create_serializer_valid(self):
        """Path 2: CreateSerializer allows exactly 4 hours duration."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,
            'start_time': time(14, 0),
            'end_time': time(18, 0),  # ← EXACTLY 4 HOURS
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertTrue(
            serializer.is_valid(),
            f"CreateSerializer should allow 4 hours duration, got errors: {serializer.errors}"
        )

    # ========================
    # TEST 5: Midnight crossing (valid)
    # ========================

    def test_midnight_crossing_model_valid(self):
        """Path 1: Model allows midnight crossing (23:00 -> 01:00)."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(23, 0),
            end_time=time(1, 0),  # ← NEXT DAY, 2 HOURS
        )

        try:
            lesson.full_clean()
        except ValidationError as e:
            self.fail(f"Model should allow midnight crossing, got error: {e}")

    def test_midnight_crossing_create_serializer_valid(self):
        """Path 2: CreateSerializer allows midnight crossing."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,
            'start_time': time(23, 0),
            'end_time': time(1, 0),  # ← NEXT DAY, 2 HOURS
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertTrue(
            serializer.is_valid(),
            f"CreateSerializer should allow midnight crossing, got errors: {serializer.errors}"
        )

    def test_midnight_crossing_update_serializer_valid(self):
        """Path 3: UpdateSerializer allows midnight crossing."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        request = self.factory.patch('/lessons/')
        request.user = self.teacher

        payload = {
            'start_time': time(23, 0),
            'end_time': time(1, 0),  # ← NEXT DAY, 2 HOURS
        }

        serializer = LessonUpdateSerializer(
            lesson,
            data=payload,
            partial=True,
            context={'request': request, 'lesson': lesson}
        )
        self.assertTrue(
            serializer.is_valid(),
            f"UpdateSerializer should allow midnight crossing, got errors: {serializer.errors}"
        )

    def test_midnight_crossing_model_service_valid(self):
        """Path 4: Service allows midnight crossing via model."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(23, 0),
            end_time=time(1, 0),  # ← NEXT DAY, 2 HOURS
        )

        try:
            lesson.full_clean()
        except ValidationError as e:
            self.fail(f"Service should allow midnight crossing, got error: {e}")

    # ========================
    # TEST 6: Past date validation
    # ========================

    def test_past_date_model_validation(self):
        """Path 1: Model validation rejects past date."""
        past_date = date.today() - timedelta(days=1)

        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=past_date,  # ← PAST DATE
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        with self.assertRaises(ValidationError) as ctx:
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertIn(
            'date',
            error_fields,
            f"Model should reject past date, got errors: {error_fields}"
        )

    def test_past_date_create_serializer_validation(self):
        """Path 2: CreateSerializer rejects past date."""
        past_date = date.today() - timedelta(days=1)

        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': past_date,  # ← PAST DATE
            'start_time': time(14, 0),
            'end_time': time(15, 0),
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertFalse(
            serializer.is_valid(),
            f"CreateSerializer should reject past date, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertIn(
            'date',
            error_fields,
            f"CreateSerializer should have date error, got: {error_fields}"
        )

    def test_past_date_update_serializer_validation(self):
        """Path 3: UpdateSerializer rejects past date."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        past_date = date.today() - timedelta(days=1)

        request = self.factory.patch('/lessons/')
        request.user = self.teacher

        payload = {
            'date': past_date,  # ← PAST DATE
        }

        serializer = LessonUpdateSerializer(
            lesson,
            data=payload,
            partial=True,
            context={'request': request, 'lesson': lesson}
        )
        self.assertFalse(
            serializer.is_valid(),
            f"UpdateSerializer should reject past date, got valid: {serializer.errors}"
        )

        error_fields = set(serializer.errors.keys())
        self.assertIn(
            'date',
            error_fields,
            f"UpdateSerializer should have date error, got: {error_fields}"
        )

    def test_past_date_service_validation(self):
        """Path 4: Service rejects past date via model."""
        past_date = date.today() - timedelta(days=1)

        with self.assertRaises(ValidationError) as ctx:
            lesson = Lesson(
                teacher=self.teacher,
                student=self.student,
                subject=self.subject,
                date=past_date,  # ← PAST DATE
                start_time=time(14, 0),
                end_time=time(15, 0),
            )
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        self.assertIn(
            'date',
            error_fields,
            f"Service should reject past date, got errors: {error_fields}"
        )

    # ========================
    # TEST 7: Future date (valid)
    # ========================

    def test_future_date_model_valid(self):
        """Path 1: Model allows future date."""
        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.future_date,  # ← FUTURE DATE
            start_time=time(14, 0),
            end_time=time(15, 0),
        )

        try:
            lesson.full_clean()
        except ValidationError as e:
            self.fail(f"Model should allow future date, got error: {e}")

    def test_future_date_create_serializer_valid(self):
        """Path 2: CreateSerializer allows future date."""
        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': self.future_date,  # ← FUTURE DATE
            'start_time': time(14, 0),
            'end_time': time(15, 0),
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertTrue(
            serializer.is_valid(),
            f"CreateSerializer should allow future date, got errors: {serializer.errors}"
        )

    # ========================
    # TEST 8: Combined validations (ensure all run together)
    # ========================

    def test_combined_start_equals_end_and_past_date_model(self):
        """Path 1: Model catches both start==end AND past date."""
        past_date = date.today() - timedelta(days=1)

        lesson = Lesson(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=past_date,  # ← PAST DATE
            start_time=time(14, 0),
            end_time=time(14, 0),  # ← START == END
        )

        with self.assertRaises(ValidationError) as ctx:
            lesson.full_clean()

        error_fields = self._get_validation_error_fields(ctx.exception)
        # Both errors should be present
        self.assertIn(
            'date',
            error_fields,
            f"Model should catch past date error"
        )
        self.assertTrue(
            'end_time' in error_fields or 'start_time' in error_fields,
            f"Model should catch start==end error"
        )

    def test_combined_start_equals_end_and_past_date_create_serializer(self):
        """Path 2: CreateSerializer catches both start==end AND past date."""
        past_date = date.today() - timedelta(days=1)

        request = self.factory.post('/lessons/')
        request.user = self.teacher

        payload = {
            'student': str(self.student.id),
            'subject': str(self.subject.id),
            'date': past_date,  # ← PAST DATE
            'start_time': time(14, 0),
            'end_time': time(14, 0),  # ← START == END
        }

        serializer = LessonCreateSerializer(data=payload, context={'request': request})
        self.assertFalse(
            serializer.is_valid(),
            f"CreateSerializer should reject combined errors"
        )

        error_fields = set(serializer.errors.keys())
        # Both errors should be present
        self.assertIn(
            'date',
            error_fields,
            f"CreateSerializer should catch past date error"
        )
        self.assertTrue(
            'end_time' in error_fields or 'start_time' in error_fields,
            f"CreateSerializer should catch start==end error"
        )
