"""
Tests for lesson status transition validation.

Ensures that invalid status transitions are rejected at both
model and serializer levels.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import date, time, timedelta
from rest_framework.test import APIRequestFactory

from scheduling.models import Lesson, STATUS_TRANSITIONS
from scheduling.serializers import LessonUpdateSerializer
from materials.models import Subject, SubjectEnrollment

User = get_user_model()


class StatusTransitionDefinitionTest(TestCase):
    """Test that status transitions are correctly defined."""

    def test_status_transitions_structure(self):
        """Test STATUS_TRANSITIONS constant defines valid structure."""
        # All statuses should be in Lesson.Status choices
        valid_statuses = {status[0] for status in Lesson.Status.choices}
        self.assertEqual(set(STATUS_TRANSITIONS.keys()), valid_statuses)

    def test_pending_status_transitions(self):
        """Test pending status can transition to confirmed or cancelled."""
        allowed = STATUS_TRANSITIONS["pending"]
        self.assertIn("confirmed", allowed)
        self.assertIn("cancelled", allowed)
        self.assertEqual(len(allowed), 2)

    def test_confirmed_status_transitions(self):
        """Test confirmed status can transition to completed or cancelled."""
        allowed = STATUS_TRANSITIONS["confirmed"]
        self.assertIn("completed", allowed)
        self.assertIn("cancelled", allowed)
        self.assertEqual(len(allowed), 2)

    def test_completed_status_is_final(self):
        """Test completed status has no transitions (final state)."""
        allowed = STATUS_TRANSITIONS["completed"]
        self.assertEqual(len(allowed), 0)
        self.assertIsInstance(allowed, set)

    def test_cancelled_status_is_final(self):
        """Test cancelled status has no transitions (final state)."""
        allowed = STATUS_TRANSITIONS["cancelled"]
        self.assertEqual(len(allowed), 0)
        self.assertIsInstance(allowed, set)


class ModelStatusTransitionValidationTest(TestCase):
    """Test status transition validation at model level."""

    def setUp(self):
        """Set up test data."""
        self.teacher = User.objects.create_user(
            username="teacher1",
            email="teacher@test.com",
            role="teacher",
            password="testpass123",
        )
        self.student = User.objects.create_user(
            username="student1",
            email="student@test.com",
            role="student",
            password="testpass123",
        )
        self.subject = Subject.objects.create(name="Math", description="Math subject")
        SubjectEnrollment.objects.create(
            teacher=self.teacher, student=self.student, subject=self.subject
        )

        tomorrow = timezone.now().date() + timedelta(days=1)
        self.lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=tomorrow,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=Lesson.Status.PENDING,
        )

    def test_valid_transition_pending_to_confirmed(self):
        """Test valid transition from pending to confirmed."""
        self.lesson.status = Lesson.Status.CONFIRMED
        # Should not raise error
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CONFIRMED)

    def test_valid_transition_pending_to_cancelled(self):
        """Test valid transition from pending to cancelled."""
        self.lesson.status = Lesson.Status.CANCELLED
        # Should not raise error
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CANCELLED)

    def test_invalid_transition_pending_to_completed(self):
        """Test invalid transition from pending to completed."""
        self.lesson.status = Lesson.Status.COMPLETED
        with self.assertRaises(ValidationError) as context:
            self.lesson.save()
        self.assertIn("Invalid status transition", str(context.exception))

    def test_valid_transition_confirmed_to_completed(self):
        """Test valid transition from confirmed to completed."""
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.COMPLETED
        # Should not raise error
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.COMPLETED)

    def test_valid_transition_confirmed_to_cancelled(self):
        """Test valid transition from confirmed to cancelled."""
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.CANCELLED
        # Should not raise error
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CANCELLED)

    def test_invalid_transition_confirmed_to_pending(self):
        """Test invalid transition from confirmed back to pending."""
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.PENDING
        with self.assertRaises(ValidationError) as context:
            self.lesson.save()
        self.assertIn("Invalid status transition", str(context.exception))

    def test_invalid_transition_completed_to_pending(self):
        """Test completed status cannot transition to any state."""
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.COMPLETED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.PENDING
        with self.assertRaises(ValidationError) as context:
            self.lesson.save()
        self.assertIn("Invalid status transition", str(context.exception))

    def test_invalid_transition_completed_to_confirmed(self):
        """Test completed status cannot transition to confirmed."""
        # Set to completed
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.status = Lesson.Status.COMPLETED
        self.lesson.save()
        self.lesson.refresh_from_db()

        # Try to transition to confirmed
        self.lesson.status = Lesson.Status.CONFIRMED
        with self.assertRaises(ValidationError) as context:
            self.lesson.save()
        self.assertIn("Invalid status transition", str(context.exception))

    def test_invalid_transition_cancelled_to_pending(self):
        """Test cancelled status cannot transition to pending."""
        self.lesson.status = Lesson.Status.CANCELLED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.PENDING
        with self.assertRaises(ValidationError) as context:
            self.lesson.save()
        self.assertIn("Invalid status transition", str(context.exception))

    def test_no_transition_same_status(self):
        """Test that saving with same status doesn't raise error."""
        self.lesson.status = Lesson.Status.PENDING
        # Should not raise error
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.PENDING)


class SerializerStatusTransitionValidationTest(TestCase):
    """Test status transition validation at serializer level."""

    def setUp(self):
        """Set up test data."""
        self.factory = APIRequestFactory()
        self.teacher = User.objects.create_user(
            username="teacher2",
            email="teacher2@test.com",
            role="teacher",
            password="testpass123",
        )
        self.student = User.objects.create_user(
            username="student2",
            email="student2@test.com",
            role="student",
            password="testpass123",
        )
        self.subject = Subject.objects.create(name="Physics", description="Physics")
        SubjectEnrollment.objects.create(
            teacher=self.teacher, student=self.student, subject=self.subject
        )

        tomorrow = timezone.now().date() + timedelta(days=1)
        self.lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=tomorrow,
            start_time=time(14, 0),
            end_time=time(15, 0),
            status=Lesson.Status.PENDING,
        )

    def test_serializer_validates_pending_to_confirmed(self):
        """Test serializer accepts valid pending -> confirmed transition."""
        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "confirmed"},
            context={"lesson": self.lesson, "request": request},
        )
        self.assertTrue(serializer.is_valid())

    def test_serializer_rejects_pending_to_completed(self):
        """Test serializer rejects invalid pending -> completed transition."""
        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "completed"},
            context={"lesson": self.lesson, "request": request},
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)
        self.assertIn("Invalid status transition", str(serializer.errors["status"]))

    def test_serializer_rejects_confirmed_to_pending(self):
        """Test serializer rejects invalid confirmed -> pending transition."""
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()

        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "pending"},
            context={"lesson": self.lesson, "request": request},
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)
        self.assertIn("Invalid status transition", str(serializer.errors["status"]))

    def test_serializer_rejects_completed_transition(self):
        """Test serializer rejects any transition from completed."""
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.status = Lesson.Status.COMPLETED
        self.lesson.save()

        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "cancelled"},
            context={"lesson": self.lesson, "request": request},
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors)

    def test_serializer_allows_same_status(self):
        """Test serializer allows updating same status."""
        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "pending"},
            context={"lesson": self.lesson, "request": request},
        )
        self.assertTrue(serializer.is_valid())

    def test_serializer_without_lesson_context(self):
        """Test serializer skips validation without lesson context."""
        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "completed"},
            context={"request": request},
        )
        # Should be valid because no lesson context to validate against
        self.assertTrue(serializer.is_valid())

    def test_error_message_shows_allowed_transitions(self):
        """Test error message clearly shows allowed transitions."""
        request = self.factory.patch("/lessons/123/")
        serializer = LessonUpdateSerializer(
            data={"status": "completed"},
            context={"lesson": self.lesson, "request": request},
        )
        self.assertFalse(serializer.is_valid())
        error_msg = str(serializer.errors["status"])
        self.assertIn("pending -> completed", error_msg)
        self.assertIn("Allowed transitions", error_msg)
        self.assertIn("cancelled", error_msg)
        self.assertIn("confirmed", error_msg)


class StateTransitionChainTest(TestCase):
    """Test complete status transition chains."""

    def setUp(self):
        """Set up test data."""
        self.teacher = User.objects.create_user(
            username="teacher3",
            email="teacher3@test.com",
            role="teacher",
            password="testpass123",
        )
        self.student = User.objects.create_user(
            username="student3",
            email="student3@test.com",
            role="student",
            password="testpass123",
        )
        self.subject = Subject.objects.create(name="Chemistry", description="Chemistry")
        SubjectEnrollment.objects.create(
            teacher=self.teacher, student=self.student, subject=self.subject
        )

        tomorrow = timezone.now().date() + timedelta(days=1)
        self.lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=tomorrow,
            start_time=time(16, 0),
            end_time=time(17, 0),
            status=Lesson.Status.PENDING,
        )

    def test_complete_chain_pending_confirmed_completed(self):
        """Test full valid chain: pending -> confirmed -> completed."""
        # pending -> confirmed
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CONFIRMED)

        # confirmed -> completed
        self.lesson.status = Lesson.Status.COMPLETED
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.COMPLETED)

    def test_complete_chain_pending_confirmed_cancelled(self):
        """Test valid chain: pending -> confirmed -> cancelled."""
        # pending -> confirmed
        self.lesson.status = Lesson.Status.CONFIRMED
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CONFIRMED)

        # confirmed -> cancelled
        self.lesson.status = Lesson.Status.CANCELLED
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CANCELLED)

    def test_chain_pending_cancelled(self):
        """Test short chain: pending -> cancelled."""
        self.lesson.status = Lesson.Status.CANCELLED
        self.lesson.save()
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, Lesson.Status.CANCELLED)

        # cancelled cannot transition
        self.lesson.status = Lesson.Status.PENDING
        with self.assertRaises(ValidationError):
            self.lesson.save()

    def test_no_alternate_paths(self):
        """Test that state machine doesn't allow shortcuts."""
        # Cannot go pending -> completed directly
        self.lesson.status = Lesson.Status.COMPLETED
        with self.assertRaises(ValidationError):
            self.lesson.save()

        # Cannot go pending -> cancelled -> pending
        self.lesson.status = Lesson.Status.CANCELLED
        self.lesson.save()
        self.lesson.refresh_from_db()

        self.lesson.status = Lesson.Status.PENDING
        with self.assertRaises(ValidationError):
            self.lesson.save()
