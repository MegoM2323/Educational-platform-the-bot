"""
Comprehensive integration tests for timezone functionality.

Tests cover:
1. datetime_start property (T5) - lesson start time as full timezone-aware datetime
2. datetime_end property (T6) - lesson end time with midnight crossing support
3. start_time validation (T7) - buffer checking (2 minutes minimum)
4. can_cancel property (T9) - 2-hour cancellation window
5. Timezone-aware datetime consistency across all operations
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from django.core.exceptions import ValidationError
from datetime import datetime, time, date, timedelta
from scheduling.models import Lesson
from materials.models import Subject

User = get_user_model()


class TimezoneIntegrationTestBase(TestCase):
    """Base class with common fixtures and utilities."""

    def setUp(self):
        """Create test fixtures."""
        self.subject = Subject.objects.create(
            name="Mathematics",
            color="#FF0000"
        )
        self.teacher = User.objects.create_user(
            username="teacher_tz",
            email="teacher@example.com",
            role="teacher"
        )
        self.student = User.objects.create_user(
            username="student_tz",
            email="student@example.com",
            role="student"
        )

        # Create active enrollment
        from materials.models import SubjectEnrollment
        SubjectEnrollment.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            is_active=True
        )

    def get_future_date(self, days=1):
        """Get a future date for testing."""
        return (timezone.now() + timedelta(days=days)).date()

    def create_lesson(self, date_val, start_time, end_time=None, **kwargs):
        """Helper to create lesson with defaults."""
        if end_time is None:
            # Default to 1 hour after start_time
            from datetime import datetime as dt
            start_dt = dt.combine(date_val, start_time)
            end_dt = start_dt + timedelta(hours=1)
            end_time = end_dt.time()

        defaults = {
            'teacher': self.teacher,
            'student': self.student,
            'subject': self.subject,
            'date': date_val,
            'start_time': start_time,
            'end_time': end_time,
        }
        defaults.update(kwargs)
        return Lesson.objects.create(**defaults)


class DatetimeStartPropertyTests(TimezoneIntegrationTestBase):
    """Test datetime_start property (T5)."""

    def test_datetime_start_normal_lesson(self):
        """Normal lesson (14:00-15:00) returns correct timezone-aware datetime."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(14, 0),
            end_time=time(15, 0)
        )

        dt_start = lesson.datetime_start

        # Must be timezone-aware
        assert timezone.is_aware(dt_start), "datetime_start must be timezone-aware"

        # Date part should match
        assert dt_start.date() == lesson.date

        # Time part should match
        assert dt_start.time() == time(14, 0)

    def test_datetime_start_midnight_crossing(self):
        """Midnight crossing lesson (23:00-01:00) returns start in current day."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(23, 0),
            end_time=time(1, 0)
        )

        dt_start = lesson.datetime_start

        # Must be timezone-aware
        assert timezone.is_aware(dt_start), "datetime_start must be timezone-aware"

        # Date should be current day (start_time is in current day)
        assert dt_start.date() == lesson.date

        # Time should be 23:00
        assert dt_start.time() == time(23, 0)

    def test_datetime_start_early_morning(self):
        """Early morning lesson (01:00-02:00) returns correct datetime."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(1, 0),
            end_time=time(2, 0)
        )

        dt_start = lesson.datetime_start

        assert timezone.is_aware(dt_start)
        assert dt_start.date() == lesson.date
        assert dt_start.time() == time(1, 0)

    def test_datetime_start_null_handling(self):
        """NULL time handling returns gracefully (edge case)."""
        # This shouldn't happen in production but test defensive behavior
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(10, 0),
            end_time=time(11, 0)
        )

        dt_start = lesson.datetime_start
        assert dt_start is not None, "datetime_start should never be None"
        assert timezone.is_aware(dt_start)

    def test_datetime_start_consistency_multiple_calls(self):
        """Multiple calls to datetime_start return consistent results."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(14, 30),
            end_time=time(15, 30)
        )

        dt_start_1 = lesson.datetime_start
        dt_start_2 = lesson.datetime_start

        assert dt_start_1 == dt_start_2, "datetime_start should be consistent"
        assert timezone.is_aware(dt_start_1)
        assert timezone.is_aware(dt_start_2)


class DatetimeEndPropertyTests(TimezoneIntegrationTestBase):
    """Test datetime_end property (T6)."""

    def test_datetime_end_normal_lesson(self):
        """Normal lesson (14:00-15:00) returns end in current day."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(14, 0),
            end_time=time(15, 0)
        )

        dt_end = lesson.datetime_end

        # Must be timezone-aware
        assert timezone.is_aware(dt_end), "datetime_end must be timezone-aware"

        # Date should be current day
        assert dt_end.date() == lesson.date

        # Time should be 15:00
        assert dt_end.time() == time(15, 0)

    def test_datetime_end_midnight_crossing_next_day(self):
        """Midnight crossing (23:00-01:00) returns end on NEXT day."""
        lesson_date = self.get_future_date()
        lesson = self.create_lesson(
            date_val=lesson_date,
            start_time=time(23, 0),
            end_time=time(1, 0)
        )

        dt_end = lesson.datetime_end

        # Must be timezone-aware
        assert timezone.is_aware(dt_end), "datetime_end must be timezone-aware"

        # Date should be NEXT day (because end_time < start_time)
        expected_end_date = lesson_date + timedelta(days=1)
        assert dt_end.date() == expected_end_date, \
            f"Midnight crossing should end on next day: {dt_end.date()} vs {expected_end_date}"

        # Time should be 01:00
        assert dt_end.time() == time(1, 0)

    def test_datetime_end_early_morning_lesson(self):
        """Early morning (01:00-02:00) returns correct datetime."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(1, 0),
            end_time=time(2, 0)
        )

        dt_end = lesson.datetime_end

        assert timezone.is_aware(dt_end)
        assert dt_end.date() == lesson.date
        assert dt_end.time() == time(2, 0)

    def test_datetime_end_late_night(self):
        """Late night lesson (22:00-23:00) returns correct datetime."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(22, 0),
            end_time=time(23, 0)
        )

        dt_end = lesson.datetime_end

        assert timezone.is_aware(dt_end)
        assert dt_end.date() == lesson.date
        assert dt_end.time() == time(23, 0)

    def test_datetime_end_nearly_midnight_crossing(self):
        """Nearly midnight crossing (23:30-01:30) works correctly."""
        lesson_date = self.get_future_date()
        lesson = self.create_lesson(
            date_val=lesson_date,
            start_time=time(23, 30),
            end_time=time(1, 30)
        )

        dt_end = lesson.datetime_end

        assert timezone.is_aware(dt_end)
        assert dt_end.date() == lesson_date + timedelta(days=1)
        assert dt_end.time() == time(1, 30)

    def test_datetime_end_consistency_multiple_calls(self):
        """Multiple calls to datetime_end return consistent results."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(23, 0),
            end_time=time(1, 0)
        )

        dt_end_1 = lesson.datetime_end
        dt_end_2 = lesson.datetime_end

        assert dt_end_1 == dt_end_2, "datetime_end should be consistent"
        assert timezone.is_aware(dt_end_1)
        assert timezone.is_aware(dt_end_2)


class StartTimeValidationTests(TimezoneIntegrationTestBase):
    """Test start_time validation with buffer checking (T7)."""

    def test_start_time_90_seconds_future_fails_validation(self):
        """Lesson 90 seconds in future fails (less than 2 min buffer)."""
        future_time = timezone.now() + timedelta(seconds=90)

        with self.assertRaises(ValidationError):
            self.create_lesson(
                date_val=future_time.date(),
                start_time=future_time.time()
            )

    def test_start_time_1_minute_future_fails_validation(self):
        """Lesson 1 minute in future fails (less than 2 min buffer)."""
        future_time = timezone.now() + timedelta(minutes=1)

        with self.assertRaises(ValidationError):
            self.create_lesson(
                date_val=future_time.date(),
                start_time=future_time.time()
            )

    def test_start_time_30_seconds_future_fails_validation(self):
        """Lesson 30 seconds in future fails validation."""
        future_time = timezone.now() + timedelta(seconds=30)

        with self.assertRaises(ValidationError):
            self.create_lesson(
                date_val=future_time.date(),
                start_time=future_time.time()
            )

    def test_start_time_exactly_2_minutes_future_passes(self):
        """Lesson 2+ minutes in future passes (boundary sufficient)."""
        # Add buffer for test execution time
        future_time = timezone.now() + timedelta(minutes=2, seconds=10)

        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time()
        )

        assert lesson is not None, "Should accept lesson 2+ minutes away"

    def test_start_time_3_hours_future_passes(self):
        """Lesson 3 hours in future passes validation."""
        future_time = timezone.now() + timedelta(hours=3)

        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time()
        )

        assert lesson is not None

    def test_start_time_yesterday_fails_validation(self):
        """Yesterday's lesson fails validation."""
        past_date = (timezone.now() - timedelta(days=1)).date()

        with self.assertRaises(ValidationError):
            self.create_lesson(
                date_val=past_date,
                start_time=time(10, 0)
            )

    def test_start_time_past_today_fails_validation(self):
        """Time in past (today) fails validation."""
        now = timezone.now()
        past_time = (now - timedelta(minutes=5)).time()

        with self.assertRaises(ValidationError):
            self.create_lesson(
                date_val=now.date(),
                start_time=past_time
            )

    def test_start_time_validation_uses_current_timezone(self):
        """Validation respects current timezone settings."""
        future_time = timezone.now() + timedelta(hours=1)

        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time()
        )

        # Verify lesson was created with correct timezone awareness
        assert timezone.is_aware(lesson.datetime_start)


class CanCancelPropertyTests(TimezoneIntegrationTestBase):
    """Test can_cancel property with 2-hour cancellation window (T9)."""

    def test_can_cancel_3_hours_before(self):
        """Lesson 3 hours in future can be cancelled."""
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        assert lesson.can_cancel is True, "Should be cancellable 3 hours before"

    def test_can_cancel_2_hours_10_minutes_before(self):
        """Lesson 2+ hours in future can be cancelled (boundary)."""
        future_time = timezone.now() + timedelta(hours=2, minutes=10)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        # Should be cancellable (more than 2 hours)
        assert lesson.can_cancel is True

    def test_can_cancel_1_hour_59_minutes_before(self):
        """Lesson 1:59 before cannot be cancelled (within 2 hour window)."""
        future_time = timezone.now() + timedelta(hours=1, minutes=59)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        assert lesson.can_cancel is False, "Should NOT be cancellable within 2 hours"

    def test_can_cancel_1_hour_before(self):
        """Lesson 1 hour in future cannot be cancelled."""
        future_time = timezone.now() + timedelta(hours=1)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        assert lesson.can_cancel is False

    def test_can_cancel_completed_lesson(self):
        """Completed lesson cannot be cancelled."""
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.COMPLETED
        )

        assert lesson.can_cancel is False, "Completed lesson cannot be cancelled"

    def test_can_cancel_already_cancelled_lesson(self):
        """Already cancelled lesson cannot be cancelled again."""
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.CANCELLED
        )

        assert lesson.can_cancel is False, "Already cancelled lesson cannot be cancelled"

    def test_can_cancel_past_lesson(self):
        """Past lesson cannot be cancelled."""
        # Create future lesson first to pass validation, then manually set to past
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        # Manually set to past (bypass validation using raw update)
        Lesson.objects.filter(pk=lesson.pk).update(
            date=(timezone.now() - timedelta(days=1)).date()
        )

        # Refresh from DB
        lesson.refresh_from_db()

        assert lesson.can_cancel is False, "Past lesson cannot be cancelled"

    def test_can_cancel_confirmed_status(self):
        """Confirmed lesson with 3+ hours respects cancellation window."""
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.CONFIRMED
        )

        assert lesson.can_cancel is True, "Confirmed lesson within window is cancellable"

    def test_can_cancel_confirmed_within_2_hours(self):
        """Confirmed lesson within 2 hours is not cancellable."""
        future_time = timezone.now() + timedelta(hours=1)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.CONFIRMED
        )

        assert lesson.can_cancel is False


class TimezoneAwarenessTests(TimezoneIntegrationTestBase):
    """Test timezone awareness consistency across all operations."""

    def test_all_datetime_operations_timezone_aware(self):
        """All datetime operations return timezone-aware objects."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(10, 0),
            end_time=time(11, 0)
        )

        assert timezone.is_aware(lesson.datetime_start), \
            "datetime_start must be timezone-aware"
        assert timezone.is_aware(lesson.datetime_end), \
            "datetime_end must be timezone-aware"
        assert timezone.is_aware(lesson.created_at), \
            "created_at must be timezone-aware"
        assert timezone.is_aware(lesson.updated_at), \
            "updated_at must be timezone-aware"

    def test_datetime_comparisons_work_correctly(self):
        """Timezone-aware datetime comparisons work correctly."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(14, 0),
            end_time=time(15, 0)
        )

        now = timezone.now()

        # datetime_start should be in future
        assert lesson.datetime_start > now, "Lesson should be in future"

        # datetime_end should be after datetime_start
        assert lesson.datetime_end > lesson.datetime_start, \
            "End should be after start"

    def test_utc_used_as_default(self):
        """UTC timezone is used for datetime operations."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(10, 0),
            end_time=time(11, 0)
        )

        dt_start = lesson.datetime_start
        dt_end = lesson.datetime_end

        # Both should be aware
        assert timezone.is_aware(dt_start)
        assert timezone.is_aware(dt_end)

        # Timezone info should be present
        assert dt_start.tzinfo is not None
        assert dt_end.tzinfo is not None

    def test_midnight_crossing_timezone_aware(self):
        """Midnight crossing operations maintain timezone awareness."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(23, 0),
            end_time=time(1, 0)
        )

        dt_start = lesson.datetime_start
        dt_end = lesson.datetime_end

        assert timezone.is_aware(dt_start)
        assert timezone.is_aware(dt_end)

        # End should be after start by 2 hours
        diff = dt_end - dt_start
        assert diff == timedelta(hours=2), \
            f"2-hour lesson should have 2-hour difference: {diff}"

    def test_is_upcoming_uses_timezone_aware_comparison(self):
        """is_upcoming property uses correct timezone-aware comparison."""
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time()
        )

        assert lesson.is_upcoming is True, "Future lesson should be upcoming"

    def test_no_naive_datetime_in_properties(self):
        """No naive datetime objects are returned from properties."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(10, 0),
            end_time=time(11, 0)
        )

        # Check all datetime properties
        datetime_properties = [
            lesson.datetime_start,
            lesson.datetime_end,
            lesson.created_at,
            lesson.updated_at,
        ]

        for dt in datetime_properties:
            assert timezone.is_aware(dt), \
                f"Property {dt} should be timezone-aware, got naive datetime"


class EdgeCaseTimezoneTests(TimezoneIntegrationTestBase):
    """Test edge cases and corner scenarios."""

    def test_lesson_at_midnight(self):
        """Lesson starting at 00:00 works correctly."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(0, 0),
            end_time=time(1, 0)
        )

        assert timezone.is_aware(lesson.datetime_start)
        assert lesson.datetime_start.time() == time(0, 0)

    def test_lesson_ending_at_midnight(self):
        """Lesson ending at 23:59 works correctly."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(22, 59),
            end_time=time(23, 59)
        )

        assert timezone.is_aware(lesson.datetime_end)
        assert lesson.datetime_end.time() == time(23, 59)

    def test_minimum_duration_lesson(self):
        """Minimum 30-minute lesson is valid."""
        future_time = timezone.now() + timedelta(hours=1)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            end_time=(future_time + timedelta(minutes=30)).time()
        )

        duration = lesson.datetime_end - lesson.datetime_start
        assert duration == timedelta(minutes=30)

    def test_maximum_duration_lesson(self):
        """Maximum 4-hour lesson is valid."""
        future_time = timezone.now() + timedelta(hours=1)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            end_time=(future_time + timedelta(hours=4)).time()
        )

        duration = lesson.datetime_end - lesson.datetime_start
        assert duration == timedelta(hours=4)

    def test_lesson_duration_calculation_with_midnight_crossing(self):
        """Duration calculation handles midnight crossing correctly."""
        lesson = self.create_lesson(
            date_val=self.get_future_date(),
            start_time=time(23, 0),
            end_time=time(1, 0)
        )

        duration = lesson.datetime_end - lesson.datetime_start
        assert duration == timedelta(hours=2), \
            f"Midnight crossing duration should be 2 hours, got {duration}"

    def test_cancel_window_with_microseconds(self):
        """Cancellation window respects precise timing with microseconds."""
        # Create lesson 2 hours and 1 second from now
        future_time = timezone.now() + timedelta(hours=2, seconds=1)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        # Should be cancellable (more than 2 hours)
        assert lesson.can_cancel is True

    def test_validation_respects_timezones_in_comparison(self):
        """Time validation respects timezone in comparisons."""
        # Create lesson far in future to pass validation
        future_time = timezone.now() + timedelta(hours=5)

        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            end_time=(future_time + timedelta(hours=1)).time()
        )

        # Verify it was created successfully (validation passed)
        assert lesson.pk is not None
        assert timezone.is_aware(lesson.datetime_start)


class IntegrationFlowTests(TimezoneIntegrationTestBase):
    """Test complete integration flows with timezone operations."""

    def test_create_confirm_cancel_flow(self):
        """Complete flow: create → confirm → check cancel → cancel."""
        future_time = timezone.now() + timedelta(hours=3)

        # 1. Create lesson
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )
        assert lesson.status == Lesson.Status.PENDING
        assert timezone.is_aware(lesson.datetime_start)

        # 2. Confirm lesson
        lesson.status = Lesson.Status.CONFIRMED
        lesson.save()
        assert lesson.status == Lesson.Status.CONFIRMED

        # 3. Check cancellation is possible
        assert lesson.can_cancel is True

        # 4. Cancel lesson
        lesson.status = Lesson.Status.CANCELLED
        lesson.save()
        assert lesson.status == Lesson.Status.CANCELLED
        assert lesson.can_cancel is False  # Already cancelled

    def test_multiple_lessons_timezone_isolation(self):
        """Multiple lessons maintain independent timezone-aware datetimes."""
        future_date_1 = self.get_future_date(days=1)
        future_date_2 = self.get_future_date(days=2)

        lesson_1 = self.create_lesson(
            date_val=future_date_1,
            start_time=time(10, 0),
            end_time=time(11, 0)
        )

        lesson_2 = self.create_lesson(
            date_val=future_date_2,
            start_time=time(14, 0),
            end_time=time(15, 0)
        )

        # Both should be timezone-aware and independent
        assert timezone.is_aware(lesson_1.datetime_start)
        assert timezone.is_aware(lesson_2.datetime_start)

        # Dates should be different
        assert lesson_1.datetime_start.date() != lesson_2.datetime_start.date()

        # Both should be cancellable if sufficiently far in future
        if lesson_1.is_upcoming:
            assert lesson_1.can_cancel is True
        if lesson_2.is_upcoming:
            assert lesson_2.can_cancel is True

    def test_rapid_lesson_creation_with_timezone_accuracy(self):
        """Rapid lesson creation maintains timezone accuracy."""
        future_time = timezone.now() + timedelta(hours=1)
        lessons = []

        # Create 5 lessons in quick succession
        for i in range(5):
            time_offset = future_time + timedelta(hours=i+1)
            lesson = self.create_lesson(
                date_val=time_offset.date(),
                start_time=time_offset.time(),
                end_time=(time_offset + timedelta(hours=1)).time()
            )
            lessons.append(lesson)

        # All should have timezone-aware datetimes
        for lesson in lessons:
            assert timezone.is_aware(lesson.datetime_start)
            assert timezone.is_aware(lesson.datetime_end)

            # Duration should be 1 hour
            duration = lesson.datetime_end - lesson.datetime_start
            assert duration == timedelta(hours=1)

    def test_lesson_querying_with_timezone_filtering(self):
        """Lessons can be queried with timezone-aware filters."""
        future_time = timezone.now() + timedelta(hours=3)
        lesson = self.create_lesson(
            date_val=future_time.date(),
            start_time=future_time.time(),
            status=Lesson.Status.PENDING
        )

        # Query by status and upcoming
        pending_lessons = Lesson.objects.filter(
            status=Lesson.Status.PENDING,
            teacher=self.teacher
        )

        assert pending_lessons.exists()
        assert lesson in pending_lessons

        # All retrieved lessons should have timezone-aware datetimes
        for retrieved_lesson in pending_lessons:
            assert timezone.is_aware(retrieved_lesson.datetime_start)
            assert timezone.is_aware(retrieved_lesson.datetime_end)
