"""
Simplified lesson scheduling models.

Single Lesson model replacing TeacherAvailability, TimeSlot, and Booking.
"""

import uuid
import datetime
from datetime import timedelta
from django.db import models
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

User = get_user_model()


def validate_telemost_link(value):
    """Валидация телемоста на уровне модели (защита от admin/shell bypass)."""
    if not value:
        return

    allowed_domains = [
        "https://telemost.yandex.ru/",
        "https://meet.google.com/",
    ]

    if not any(value.startswith(domain) for domain in allowed_domains):
        raise ValidationError(
            "Only Yandex Telemost or Google Meet links are allowed. "
            f"Provided: {value[:50]}..."
        )


# Допустимые переходы статусов
STATUS_TRANSITIONS = {
    "pending": {"confirmed", "cancelled"},
    "confirmed": {"completed", "cancelled"},
    "completed": set(),  # Финальное состояние
    "cancelled": set(),  # Финальное состояние
}


class LessonManager(models.Manager):
    """
    Кастомный менеджер для модели Lesson.

    Обеспечивает вызов валидации при создании через Manager.create().
    Это предотвращает обход валидации при использовании Lesson.objects.create().
    """

    def create(self, **kwargs):
        """
        Создание урока с обязательной валидацией.

        Переопределяет стандартный create() чтобы гарантировать вызов full_clean()
        перед сохранением, независимо от способа создания объекта.
        """
        obj = self.model(**kwargs)
        obj.full_clean()
        obj.save(force_insert=True, using=self.db)
        return obj

    def update(self, **kwargs):
        """
        Обновление уроков с опциональной валидацией.

        Используется для bulk updates когда валидация уже проверена на уровне serializer.
        """
        return super().update(**kwargs)


class Lesson(models.Model):
    """
    Single lesson between teacher and student.

    Replaces complex TeacherAvailability + TimeSlot + Booking system
    with direct lesson creation by teachers.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending confirmation"
        CONFIRMED = "confirmed", "Confirmed"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    teacher = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="taught_lessons",
        verbose_name="Teacher",
    )

    student = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="student_lessons",
        limit_choices_to={"role": "student"},
        verbose_name="Student",
        null=True,
        blank=True,
    )

    subject = models.ForeignKey(
        "materials.Subject",
        on_delete=models.PROTECT,
        related_name="lessons",
        verbose_name="Subject",
    )

    date = models.DateField(verbose_name="Lesson date")
    start_time = models.TimeField(verbose_name="Start time")
    end_time = models.TimeField(verbose_name="End time")

    description = models.TextField(blank=True, verbose_name="Lesson description")

    notes = models.TextField(blank=True, default="", verbose_name="Lesson notes")

    telemost_link = models.URLField(
        blank=True,
        max_length=500,
        validators=[validate_telemost_link],
        verbose_name="Yandex Telemost link",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Status",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Кастомный менеджер для валидации при create()
    objects = LessonManager()

    class Meta:
        verbose_name = "Lesson"
        verbose_name_plural = "Lessons"
        ordering = ["date", "start_time"]
        indexes = [
            models.Index(fields=["status", "date"]),
            models.Index(fields=["teacher", "date"]),
            models.Index(fields=["student", "date"]),
            models.Index(fields=["teacher", "student", "date"]),
        ]

    def __str__(self):
        student_name = self.student.get_full_name() if self.student else "(No student)"
        return (
            f"{self.teacher.get_full_name()} - {student_name} - "
            f"{self.subject.name} - {self.date} {self.start_time}"
        )

    @property
    def datetime_start(self):
        """Full datetime of lesson start (always timezone-aware in server timezone)."""
        dt = datetime.datetime.combine(self.date, self.start_time)
        if not timezone.is_aware(dt):
            dt = timezone.make_aware(dt, timezone=timezone.get_current_timezone())
        return dt

    @property
    def datetime_end(self):
        """Full datetime of lesson end (always timezone-aware in server timezone, handles midnight crossing)."""
        dt = datetime.datetime.combine(self.date, self.end_time)

        if self.end_time < self.start_time:
            dt += datetime.timedelta(days=1)

        if not timezone.is_aware(dt):
            dt = timezone.make_aware(dt, timezone=timezone.get_current_timezone())

        return dt

    @property
    def is_upcoming(self):
        """Check if lesson is in the future."""
        return self.datetime_start > timezone.now()

    @property
    def can_cancel(self):
        """
        Check if lesson can be cancelled.

        Rules:
        - Cannot cancel if already cancelled or completed
        - Can only cancel if at least 2 hours before lesson start
        - Returns False if lesson is in the past
        """
        if self.status in [self.Status.CANCELLED, self.Status.COMPLETED]:
            return False

        try:
            time_until_lesson = self.datetime_start - timezone.now()

            if time_until_lesson.total_seconds() < 0:
                return False

            return time_until_lesson > timedelta(hours=2)
        except (AttributeError, TypeError):
            return False

    def clean(self):
        """
        Validate lesson data.

        SINGLE SOURCE OF TRUTH for time validation:
        - start_time != end_time
        - duration 30min-4h (with midnight crossing support)
        - date not in past
        - start_time not in past (for today's lessons)
        - teacher teaches subject to student
        """
        errors = {}

        # Validate teacher role (only if teacher is assigned and saved)
        if self.pk and self.teacher_id:
            try:
                if self.teacher.role not in ["teacher", "tutor"]:
                    errors[
                        "teacher"
                    ] = f"Teacher must have role 'teacher' or 'tutor', got '{self.teacher.role}'"
            except self.teacher.RelatedObjectDoesNotExist:
                pass  # Teacher not yet loaded, will be validated when saved

        # TIME VALIDATION: 1. start_time != end_time (allow midnight crossing)
        if self.start_time and self.end_time:
            if self.start_time == self.end_time:
                errors["end_time"] = "Start time and end time cannot be the same"

            # TIME VALIDATION: 2. Duration must be 30min - 4h
            duration = datetime.datetime.combine(
                datetime.date.today(), self.end_time
            ) - datetime.datetime.combine(datetime.date.today(), self.start_time)

            # Handle midnight crossing (23:00 -> 01:00 = 2 hours, not -22 hours)
            if duration.total_seconds() < 0:
                duration += datetime.timedelta(days=1)

            min_duration = timedelta(minutes=30)
            max_duration = timedelta(hours=4)

            if duration < min_duration:
                errors["end_time"] = "Lesson duration must be at least 30 minutes"
            elif duration > max_duration:
                errors["end_time"] = "Lesson duration must not exceed 4 hours"

        # TIME VALIDATION: 3. Date not in past
        now = timezone.now()
        if self.date:
            if self.date < now.date():
                errors["date"] = "Cannot create lesson in the past"

            # TIME VALIDATION: 4. start_time not in past (for today's lessons)
            # Use full timezone-aware datetime comparison with buffer
            if self.date == now.date() and self.start_time:
                lesson_start = datetime.datetime.combine(self.date, self.start_time)
                # Make timezone-aware using current timezone
                try:
                    lesson_start = timezone.make_aware(
                        lesson_start, timezone=timezone.get_current_timezone()
                    )
                except (ValueError, AttributeError):
                    # Fallback to UTC if current timezone unavailable
                    lesson_start = timezone.make_aware(
                        lesson_start, timezone=datetime.timezone.utc
                    )

                # Check if lesson is less than 2 minutes from now
                if lesson_start < now + datetime.timedelta(minutes=2):
                    errors[
                        "start_time"
                    ] = "Cannot create lesson less than 2 minutes from now"

        # ENROLLMENT VALIDATION: teacher teaches subject to student
        # Only validate if all three are assigned and saved
        if self.pk and self.teacher_id and self.student_id and self.subject_id:
            try:
                from materials.models import SubjectEnrollment

                enrollment = SubjectEnrollment.objects.select_related(
                    "teacher", "student", "subject"
                ).get(
                    student=self.student,
                    teacher=self.teacher,
                    subject=self.subject,
                    is_active=True,
                )
            except (
                SubjectEnrollment.DoesNotExist,
                self.teacher.RelatedObjectDoesNotExist,
                self.student.RelatedObjectDoesNotExist,
                self.subject.RelatedObjectDoesNotExist,
            ):
                try:
                    errors["student"] = (
                        f"Teacher {self.teacher.get_full_name()} does not teach "
                        f"{self.subject.name} to student {self.student.get_full_name()}"
                    )
                except:
                    pass  # FK not yet resolved

        if errors:
            raise ValidationError(errors)

    def save(self, *args, skip_validation=False, **kwargs):
        """
        Override save to enforce validation.

        Всегда вызывает full_clean() перед сохранением.
        Это гарантирует что:
        - start_time < end_time
        - date не в прошлом
        - Существует активный SubjectEnrollment для teacher/student/subject

        Args:
            skip_validation: If True, skip full_clean() (only for testing past dates)
        """
        # Проверка переходов статусов перед сохранением
        if self.pk:  # Это обновление (update)
            try:
                old_instance = Lesson.objects.get(pk=self.pk)
                if old_instance.status != self.status:  # Статус изменился
                    allowed_transitions = STATUS_TRANSITIONS.get(
                        old_instance.status, set()
                    )
                    if self.status not in allowed_transitions:
                        raise ValidationError(
                            f"Invalid status transition: {old_instance.status} -> {self.status}. "
                            f"Allowed transitions: {allowed_transitions}"
                        )
            except Lesson.DoesNotExist:
                pass  # Новый объект, пропускаем проверку

        # Запускаем полную валидацию перед сохранением, если не пропущена
        if not skip_validation:
            self.full_clean()
        super().save(*args, **kwargs)


class LessonHistory(models.Model):
    """
    Audit trail for lesson changes.

    Tracks all modifications to lessons for accountability.
    """

    ACTION_CHOICES = [
        ("created", "Created"),
        ("updated", "Updated"),
        ("cancelled", "Cancelled"),
        ("completed", "Completed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    lesson = models.ForeignKey(
        Lesson, on_delete=models.CASCADE, related_name="history", verbose_name="Lesson"
    )

    action = models.CharField(
        max_length=20, choices=ACTION_CHOICES, verbose_name="Action"
    )

    performed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, verbose_name="Performed by"
    )

    timestamp = models.DateTimeField(auto_now_add=True, verbose_name="Timestamp")

    old_values = models.JSONField(null=True, blank=True, verbose_name="Old values")

    new_values = models.JSONField(null=True, blank=True, verbose_name="New values")

    class Meta:
        verbose_name = "Lesson history"
        verbose_name_plural = "Lesson histories"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["lesson", "-timestamp"]),
        ]

    def __str__(self):
        # Обрабатываем случай когда performed_by может быть None
        performer = self.performed_by.get_full_name() if self.performed_by else "System"
        return f"{self.lesson} - {self.get_action_display()} by {performer} - {self.timestamp}"
