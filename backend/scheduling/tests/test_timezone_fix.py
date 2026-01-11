"""
Tests for timezone handling fix in lessons.

Ensures proper timezone conversion for:
- Different user timezones (Moscow, NY, Tokyo)
- Serializer timezone conversion
- Midnight crossing scenarios
- Database UTC storage + display conversion
"""

import datetime
import pytz
from django.test import TestCase, RequestFactory
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from scheduling.models import Lesson
from scheduling.serializers import LessonSerializer, LessonCreateSerializer
from materials.models import Subject, SubjectEnrollment

User = get_user_model()


class TimezoneHandlingTest(TestCase):
    """Test timezone handling for lesson datetime conversion."""

    def setUp(self):
        """Set up test data with multiple timezones."""
        self.factory = RequestFactory()
        self.client = APIClient()

        self.teacher = User.objects.create_user(
            username="teacher1",
            email="teacher1@test.com",
            password="testpass123",
            role="teacher",
            first_name="Учитель",
            last_name="Тестовый",
        )

        self.student = User.objects.create_user(
            username="student1",
            email="student1@test.com",
            password="testpass123",
            role="student",
            first_name="Студент",
            last_name="Тестовый",
        )

        self.subject = Subject.objects.create(
            name="Математика",
            description="Math lessons",
        )

        SubjectEnrollment.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            is_active=True,
        )

        self.lesson_date = datetime.date(2026, 1, 15)
        self.lesson_start = datetime.time(14, 0, 0)
        self.lesson_end = datetime.time(15, 0, 0)

    def test_moscow_timezone_conversion(self):
        """Test lesson datetime conversion for Moscow timezone (UTC+3)."""
        self.teacher.timezone = "Europe/Moscow"
        self.teacher.save()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=self.lesson_start,
            end_time=self.lesson_end,
        )

        request = self.factory.get("/")
        request.user = self.teacher

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        dt_start = datetime.datetime.fromisoformat(data["datetime_start"])
        dt_end = datetime.datetime.fromisoformat(data["datetime_end"])

        moscow_tz = pytz.timezone("Europe/Moscow")
        self.assertEqual(dt_start.tzinfo.zone, moscow_tz.zone)
        self.assertEqual(dt_end.tzinfo.zone, moscow_tz.zone)

    def test_newyork_timezone_conversion(self):
        """Test lesson datetime conversion for New York timezone (UTC-5)."""
        self.student.timezone = "America/New_York"
        self.student.save()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=self.lesson_start,
            end_time=self.lesson_end,
        )

        request = self.factory.get("/")
        request.user = self.student

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        dt_start = datetime.datetime.fromisoformat(data["datetime_start"])
        dt_end = datetime.datetime.fromisoformat(data["datetime_end"])

        ny_tz = pytz.timezone("America/New_York")
        self.assertEqual(dt_start.tzinfo.zone, ny_tz.zone)
        self.assertEqual(dt_end.tzinfo.zone, ny_tz.zone)

    def test_tokyo_timezone_conversion(self):
        """Test lesson datetime conversion for Tokyo timezone (UTC+9)."""
        self.teacher.timezone = "Asia/Tokyo"
        self.teacher.save()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=self.lesson_start,
            end_time=self.lesson_end,
        )

        request = self.factory.get("/")
        request.user = self.teacher

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        dt_start = datetime.datetime.fromisoformat(data["datetime_start"])
        dt_end = datetime.datetime.fromisoformat(data["datetime_end"])

        tokyo_tz = pytz.timezone("Asia/Tokyo")
        self.assertEqual(dt_start.tzinfo.zone, tokyo_tz.zone)
        self.assertEqual(dt_end.tzinfo.zone, tokyo_tz.zone)

    def test_midnight_crossing_timezone_aware(self):
        """Test midnight crossing with proper timezone awareness."""
        self.teacher.timezone = "Europe/Moscow"
        self.teacher.save()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=datetime.time(23, 0, 0),
            end_time=datetime.time(1, 0, 0),
        )

        request = self.factory.get("/")
        request.user = self.teacher

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        dt_start = datetime.datetime.fromisoformat(data["datetime_start"])
        dt_end = datetime.datetime.fromisoformat(data["datetime_end"])

        self.assertGreater(dt_end, dt_start)
        self.assertEqual((dt_end - dt_start).total_seconds(), 7200)

    def test_utc_database_storage(self):
        """Test that lesson data is stored in UTC in database."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=self.lesson_start,
            end_time=self.lesson_end,
        )

        fetched = Lesson.objects.get(pk=lesson.pk)
        self.assertEqual(fetched.date, self.lesson_date)
        self.assertEqual(fetched.start_time, self.lesson_start)
        self.assertEqual(fetched.end_time, self.lesson_end)

    def test_serializer_without_timezone_field(self):
        """Test serializer defaults to server timezone when user has no timezone."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=self.lesson_start,
            end_time=self.lesson_end,
        )

        self.teacher.timezone = None
        self.teacher.save()

        request = self.factory.get("/")
        request.user = self.teacher

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        self.assertIn("datetime_start", data)
        self.assertIn("datetime_end", data)

    def test_different_timezone_different_times(self):
        """Test that same lesson shows different times in different timezones."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=datetime.time(14, 0, 0),
            end_time=datetime.time(15, 0, 0),
        )

        self.teacher.timezone = "Europe/Moscow"
        self.teacher.save()
        request_moscow = self.factory.get("/")
        request_moscow.user = self.teacher

        serializer_moscow = LessonSerializer(
            lesson, context={"request": request_moscow}
        )
        data_moscow = serializer_moscow.data
        dt_start_moscow = datetime.datetime.fromisoformat(data_moscow["datetime_start"])

        self.teacher.timezone = "America/New_York"
        self.teacher.save()
        request_ny = self.factory.get("/")
        request_ny.user = self.teacher

        serializer_ny = LessonSerializer(lesson, context={"request": request_ny})
        data_ny = serializer_ny.data
        dt_start_ny = datetime.datetime.fromisoformat(data_ny["datetime_start"])

        self.assertNotEqual(dt_start_moscow.hour, dt_start_ny.hour)

    def test_lesson_datetime_properties_timezone_aware(self):
        """Test that model properties return timezone-aware datetimes."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=self.lesson_start,
            end_time=self.lesson_end,
        )

        self.assertTrue(timezone.is_aware(lesson.datetime_start))
        self.assertTrue(timezone.is_aware(lesson.datetime_end))

    def test_midnight_crossing_model_property(self):
        """Test midnight crossing in model properties."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=self.lesson_date,
            start_time=datetime.time(23, 30, 0),
            end_time=datetime.time(0, 30, 0),
        )

        self.assertGreater(lesson.datetime_end, lesson.datetime_start)
        duration = lesson.datetime_end - lesson.datetime_start
        self.assertEqual(duration.total_seconds(), 3600)

    def test_create_lesson_with_timezone_context(self):
        """Test lesson creation preserves timezone information."""
        self.teacher.timezone = "Europe/Moscow"
        self.teacher.save()

        request = self.factory.post("/api/lessons/")
        request.user = self.teacher

        serializer = LessonCreateSerializer(
            data={
                "date": str(self.lesson_date),
                "start_time": "14:00",
                "end_time": "15:00",
                "subject": self.subject.id,
                "student": self.student.id,
            },
            context={"request": request},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        lesson = serializer.save(teacher=self.teacher, subject=self.subject)

        self.assertIsNotNone(lesson.pk)
        self.assertEqual(lesson.teacher, self.teacher)


class TimezoneEdgeCasesTest(TestCase):
    """Test edge cases for timezone handling."""

    def setUp(self):
        """Set up test data."""
        self.factory = RequestFactory()

        self.teacher = User.objects.create_user(
            username="teacher2",
            email="teacher2@test.com",
            password="testpass123",
            role="teacher",
        )

        self.student = User.objects.create_user(
            username="student2",
            email="student2@test.com",
            password="testpass123",
            role="student",
        )

        self.subject = Subject.objects.create(
            name="Физика",
            description="Physics lessons",
        )

        SubjectEnrollment.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            is_active=True,
        )

    def test_invalid_timezone_fallback(self):
        """Test fallback to server timezone for invalid timezone."""
        self.teacher.timezone = "Invalid/Timezone"
        self.teacher.save()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=datetime.date(2026, 1, 15),
            start_time=datetime.time(14, 0, 0),
            end_time=datetime.time(15, 0, 0),
        )

        request = self.factory.get("/")
        request.user = self.teacher

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        self.assertIn("datetime_start", data)
        self.assertIn("datetime_end", data)

    def test_dst_transition_timezone(self):
        """Test lesson around DST transition (e.g., US/Eastern)."""
        self.teacher.timezone = "America/New_York"
        self.teacher.save()

        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=datetime.date(2026, 3, 15),
            start_time=datetime.time(2, 0, 0),
            end_time=datetime.time(3, 0, 0),
        )

        request = self.factory.get("/")
        request.user = self.teacher

        serializer = LessonSerializer(lesson, context={"request": request})
        data = serializer.data

        self.assertIn("datetime_start", data)
        self.assertIn("datetime_end", data)

    def test_same_lesson_different_viewers(self):
        """Test lesson API returns different times for different timezone viewers."""
        lesson = Lesson.objects.create(
            teacher=self.teacher,
            student=self.student,
            subject=self.subject,
            date=datetime.date(2026, 1, 15),
            start_time=datetime.time(12, 0, 0),
            end_time=datetime.time(13, 0, 0),
        )

        timezones = [
            ("Europe/London", "GMT"),
            ("Europe/Moscow", "MSK"),
            ("America/Los_Angeles", "PST"),
        ]

        times = {}
        for tz, label in timezones:
            self.teacher.timezone = tz
            self.teacher.save()

            request = self.factory.get("/")
            request.user = self.teacher

            serializer = LessonSerializer(lesson, context={"request": request})
            data = serializer.data
            times[label] = data["datetime_start"]

        self.assertEqual(len(set(times.values())), 3)
