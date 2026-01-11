"""
Lesson management service with business logic.

Handles lesson creation, retrieval, updates, and deletion with validation.
"""

from typing import List, Optional, Dict, Any
from datetime import timedelta, datetime, date, time
import datetime as dt_module
import logging
from django.utils import timezone
from django.db import transaction
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.core.cache import cache
from uuid import UUID

from scheduling.models import Lesson, LessonHistory

logger = logging.getLogger(__name__)

try:
    from materials.models import SubjectEnrollment
except ImportError:
    SubjectEnrollment = None

User = get_user_model()

# Minimum advance booking time (15 minutes)
MIN_ADVANCE_BOOKING = timedelta(minutes=15)

STATUS_TRANSITIONS = {
    Lesson.Status.PENDING: {Lesson.Status.CONFIRMED, Lesson.Status.CANCELLED},
    Lesson.Status.CONFIRMED: {Lesson.Status.COMPLETED, Lesson.Status.CANCELLED},
    Lesson.Status.COMPLETED: set(),
    Lesson.Status.CANCELLED: set(),
}


class LessonService:
    """Service layer for lesson management with business logic."""

    @staticmethod
    def _invalidate_upcoming_cache(user_ids: List[int]) -> None:
        """
        Invalidate upcoming lessons cache for given user IDs.

        Args:
            user_ids: List of user IDs to invalidate cache for
        """
        for user_id in user_ids:
            if user_id:
                for limit in [3, 10]:
                    cache.delete(f"upcoming_lessons_{user_id}_{limit}")

    @staticmethod
    def _has_time_conflict(user: User, date: date, start_time: time, end_time: time) -> bool:
        """
        Check if user has conflicting lessons without raising exception.

        Args:
            user: User to check for conflicts (teacher or student)
            date: Lesson date
            start_time: Lesson start time
            end_time: Lesson end time

        Returns:
            True if conflicts exist, False otherwise
        """
        from django.db.models import Q

        conflicts = Lesson.objects.filter(
            Q(teacher=user) | Q(student=user),
            date=date,
            start_time__lt=end_time,
            end_time__gt=start_time,
            status__in=[Lesson.Status.PENDING, Lesson.Status.CONFIRMED]
        ).exists()

        return conflicts

    @staticmethod
    @transaction.atomic
    def _check_time_conflicts(
        date: date,
        start_time: time,
        end_time: time,
        teacher: Optional[User] = None,
        student: Optional[User] = None,
        exclude_lesson_id: Optional[UUID] = None,
    ) -> None:
        """
        Check for overlapping lessons for teacher or student.

        Args:
            date: lesson date
            start_time, end_time: lesson time range
            teacher: teacher to check for conflicts
            student: student to check for conflicts
            exclude_lesson_id: lesson to exclude from check (for updates)

        Raises:
            ValidationError if conflicts found
        """
        # Combine datetime для точной проверки пересечений
        # Используем timezone-aware datetime для корректного сравнения
        dt_start = datetime.combine(date, start_time)
        if not timezone.is_aware(dt_start):
            dt_start = timezone.make_aware(dt_start, timezone=dt_module.timezone.utc)

        dt_end = datetime.combine(date, end_time)
        if not timezone.is_aware(dt_end):
            dt_end = timezone.make_aware(dt_end, timezone=dt_module.timezone.utc)

        # Base queryset - уроки в тот же день, не отменённые
        # select_for_update() БЕЗ skip_locked - ждет разблокировки чтобы обнаружить конфликты
        # skip_locked=True пропускает заблокированные строки, приводя к потенциальному двойному резервированию
        # Правильный паттерн: ждем других транзакций, чтобы увидеть все конфликты
        base_qs = Lesson.objects.select_for_update().filter(
            date=date, status__in=[Lesson.Status.PENDING, Lesson.Status.CONFIRMED]
        )
        if exclude_lesson_id:
            base_qs = base_qs.exclude(id=exclude_lesson_id)

        # Проверка конфликтов для преподавателя
        if teacher:
            teacher_conflicts = base_qs.filter(teacher=teacher)
            for existing in teacher_conflicts:
                # Timezone-aware datetime для существующих уроков
                dt_existing_start = datetime.combine(existing.date, existing.start_time)
                if not timezone.is_aware(dt_existing_start):
                    dt_existing_start = timezone.make_aware(
                        dt_existing_start, timezone=dt_module.timezone.utc
                    )

                dt_existing_end = datetime.combine(existing.date, existing.end_time)
                if not timezone.is_aware(dt_existing_end):
                    dt_existing_end = timezone.make_aware(
                        dt_existing_end, timezone=dt_module.timezone.utc
                    )

                # Проверка пересечения: new.start < existing.end AND new.end > existing.start
                if dt_start < dt_existing_end and dt_end > dt_existing_start:
                    raise ValidationError(
                        f"Преподаватель {teacher.get_full_name()} уже занят с "
                        f'{existing.start_time.strftime("%H:%M")} до '
                        f'{existing.end_time.strftime("%H:%M")} в этот день.'
                    )

        # Проверка конфликтов для студента
        if student:
            student_conflicts = base_qs.filter(student=student)
            for existing in student_conflicts:
                # Timezone-aware datetime для существующих уроков
                dt_existing_start = datetime.combine(existing.date, existing.start_time)
                if not timezone.is_aware(dt_existing_start):
                    dt_existing_start = timezone.make_aware(
                        dt_existing_start, timezone=dt_module.timezone.utc
                    )

                dt_existing_end = datetime.combine(existing.date, existing.end_time)
                if not timezone.is_aware(dt_existing_end):
                    dt_existing_end = timezone.make_aware(
                        dt_existing_end, timezone=dt_module.timezone.utc
                    )

                if dt_start < dt_existing_end and dt_end > dt_existing_start:
                    raise ValidationError(
                        f"Ученик {student.get_full_name()} уже запланирован на "
                        f'{existing.start_time.strftime("%H:%M")}-'
                        f'{existing.end_time.strftime("%H:%M")} в этот день '
                        f"(предмет {existing.subject.name} с "
                        f"{existing.teacher.get_full_name()})."
                    )

    @staticmethod
    @transaction.atomic
    def create_lesson(
        teacher: User,
        student: Optional[User] = None,
        subject: "Subject" = None,
        date=None,
        start_time=None,
        end_time=None,
        description: str = "",
        notes: str = "",
        telemost_link: str = "",
    ) -> Lesson:
        """
        Create a new lesson with validation.

        Enrollment Requirements:
        - Teachers/Tutors: MUST have active SubjectEnrollment (raises ValidationError if missing)
        - Admins: CAN bypass enrollment check (audited in LessonHistory with warning log)

        Args:
            teacher: Teacher, Tutor, or Admin user instance
            student: Student user instance
            subject: Subject instance
            date: Lesson date (DateField)
            start_time: Lesson start time (TimeField)
            end_time: Lesson end time (TimeField)
            description: Optional lesson description
            notes: Optional lesson notes
            telemost_link: Optional Yandex Telemost link

        Returns:
            Created Lesson instance

        Raises:
            ValidationError: If validation fails (enrollment check, time conflicts, etc.)

        Audit Trail:
            All lessons are recorded in LessonHistory. If admin creates a lesson without
            SubjectEnrollment, it's flagged in new_values["bypass_enrollment_check"] and
            a warning is logged to ensure compliance auditing.
        """
        # Validate teacher/tutor/admin role
        if teacher.role not in ("teacher", "tutor", "admin"):
            raise ValidationError(
                "Only teachers, tutors, and admins can create lessons"
            )

        # Validate student role
        if student is not None and student.role != "student":
            raise ValidationError(
                "Only users with student role can be enrolled in lessons"
            )

        # SERVICE-SPECIFIC: Advance booking buffer (15 minutes minimum)
        # Time validation (start!=end, date not in past, duration 30min-4h) is delegated to Lesson.clean()
        now = timezone.now()
        if date == now.date():
            lesson_datetime = datetime.combine(date, start_time)
            if not timezone.is_aware(lesson_datetime):
                lesson_datetime = timezone.make_aware(
                    lesson_datetime, timezone=dt_module.timezone.utc
                )
            if lesson_datetime < now + MIN_ADVANCE_BOOKING:
                raise ValidationError(
                    f"Cannot create lesson less than {MIN_ADVANCE_BOOKING.total_seconds() / 60:.0f} minutes in advance"
                )

        # Validate enrollment: Teacher/Tutor must have SubjectEnrollment (admins can bypass with audit)
        # Only check enrollment if student is assigned
        bypass_enrollment_check = False

        if student is not None and teacher.role in ("teacher", "tutor"):
            try:
                SubjectEnrollment.objects.get(
                    student=student, teacher=teacher, subject=subject, is_active=True
                )
            except SubjectEnrollment.DoesNotExist:
                raise ValidationError(
                    f"Teacher {teacher.get_full_name()} does not teach "
                    f"{subject.name} to student {student.get_full_name()}"
                )
        elif student is not None and teacher.role == "admin":
            # Admin can bypass enrollment check, but it MUST be audited.
            # This allows admins to create lessons for any student, with explicit logging.
            # Compliance auditors should monitor LessonHistory for bypass_enrollment_check=True.
            enrollment = SubjectEnrollment.objects.filter(
                teacher=teacher,
                subject=subject,
                student=student,
                is_active=True,
            ).exists()

            if not enrollment:
                bypass_enrollment_check = True
                # Explicit audit warning: admin creating lesson without enrollment
                logger.warning(
                    f"Admin {teacher.id} ({teacher.get_full_name()}) creating lesson for "
                    f"student {student.id} ({student.get_full_name()}) in {subject.name} "
                    f"without SubjectEnrollment. Audited in LessonHistory.",
                    extra={
                        "admin_id": teacher.id,
                        "student_id": student.id,
                        "subject_id": subject.id,
                        "action": "admin_bypass_enrollment",
                    },
                )

        # Lock teacher and student for atomicity (SELECT FOR UPDATE)
        with transaction.atomic():
            teacher = User.objects.select_for_update().get(pk=teacher.pk)
            if student:
                student = User.objects.select_for_update().get(pk=student.pk)

            # Check conflicts with locks held
            if LessonService._has_time_conflict(teacher, date, start_time, end_time):
                raise ValidationError(
                    f"Преподаватель {teacher.get_full_name()} уже занят в это время"
                )

            if student and LessonService._has_time_conflict(student, date, start_time, end_time):
                raise ValidationError(
                    f"Ученик {student.get_full_name()} уже запланирован на это время"
                )

            # Create lesson with locks still held
            lesson = Lesson.objects.create(
                teacher=teacher,
                student=student,
                subject=subject,
                date=date,
                start_time=start_time,
                end_time=end_time,
                description=description,
                notes=notes,
                telemost_link=telemost_link,
                status=Lesson.Status.PENDING,
            )

        # Record in history - audit trail for lesson creation
        # bypass_enrollment_check flag indicates admin bypassed SubjectEnrollment validation
        student_name = student.get_full_name() if student else "(No student assigned)"
        LessonHistory.objects.create(
            lesson=lesson,
            action="created",
            performed_by=teacher,
            new_values={
                "date": str(date),
                "start_time": str(start_time),
                "end_time": str(end_time),
                "student": student_name,
                "subject": subject.name,
                "bypass_enrollment_check": bypass_enrollment_check,
            },
        )

        # Invalidate cache for affected users
        user_ids = [teacher.id]
        if student:
            user_ids.append(student.id)
        LessonService._invalidate_upcoming_cache(user_ids)

        return lesson

    @staticmethod
    def get_teacher_lessons(
        teacher: User,
        filters: Optional[Dict[str, Any]] = None,
        include_cancelled: bool = False,
    ) -> "QuerySet[Lesson]":
        """
        Get all lessons created by a teacher.

        Args:
            teacher: Teacher user instance
            filters: Optional dict with filters:
                - date_from: Start date
                - date_to: End date
                - subject_id: Filter by subject
                - status: Filter by status
            include_cancelled: Если False, исключает отменённые уроки (по умолчанию False)

        Returns:
            Optimized QuerySet of lessons
        """
        queryset = (
            Lesson.objects.filter(teacher=teacher)
            .select_related("teacher", "student", "subject")
            .order_by("date", "start_time")
        )

        # По умолчанию исключаем отменённые уроки для консистентности с get_upcoming_lessons
        if not include_cancelled:
            queryset = queryset.exclude(status=Lesson.Status.CANCELLED)

        if filters:
            if "date_from" in filters and filters["date_from"]:
                queryset = queryset.filter(date__gte=filters["date_from"])

            if "date_to" in filters and filters["date_to"]:
                queryset = queryset.filter(date__lte=filters["date_to"])

            if "subject_id" in filters and filters["subject_id"]:
                queryset = queryset.filter(subject_id=filters["subject_id"])

            if "status" in filters and filters["status"]:
                queryset = queryset.filter(status=filters["status"])

        return queryset

    @staticmethod
    def get_student_lessons(
        student: User,
        filters: Optional[Dict[str, Any]] = None,
        include_cancelled: bool = False,
    ) -> "QuerySet[Lesson]":
        """
        Get all lessons for a student.

        Args:
            student: Student user instance
            filters: Optional dict with filters:
                - date_from: Start date
                - date_to: End date
                - subject_id: Filter by subject
                - teacher_id: Filter by teacher
                - status: Filter by status
            include_cancelled: Если False, исключает отменённые уроки (по умолчанию False)

        Returns:
            Optimized QuerySet of lessons
        """
        queryset = (
            Lesson.objects.filter(student=student)
            .select_related("teacher", "student", "subject")
            .order_by("date", "start_time")
        )

        six_months_ago = timezone.now().date() - timedelta(days=180)
        queryset = queryset.filter(date__gte=six_months_ago)

        if not include_cancelled:
            queryset = queryset.exclude(status=Lesson.Status.CANCELLED)

        if filters:
            if "date_from" in filters and filters["date_from"]:
                queryset = queryset.filter(date__gte=filters["date_from"])

            if "date_to" in filters and filters["date_to"]:
                queryset = queryset.filter(date__lte=filters["date_to"])

            if "subject_id" in filters and filters["subject_id"]:
                queryset = queryset.filter(subject_id=filters["subject_id"])

            if "teacher_id" in filters and filters["teacher_id"]:
                queryset = queryset.filter(teacher_id=filters["teacher_id"])

            if "status" in filters and filters["status"]:
                queryset = queryset.filter(status=filters["status"])

        return queryset

    @staticmethod
    def get_tutor_student_lessons(
        tutor: User, student_id: int, include_cancelled: bool = False
    ) -> "QuerySet[Lesson]":
        """
        Get all lessons for a student (tutor view).

        Validates that tutor manages the student.

        Args:
            tutor: Tutor user instance
            student_id: Student user ID
            include_cancelled: Если False, возвращает только active lessons (pending + confirmed)

        Returns:
            Optimized QuerySet of lessons

        Raises:
            ValidationError: If tutor doesn't manage the student
        """
        # Verify tutor manages student
        from accounts.models import StudentProfile

        try:
            StudentProfile.objects.get(user_id=student_id, tutor=tutor)
        except StudentProfile.DoesNotExist:
            raise ValidationError(f"You do not manage this student")

        queryset = (
            Lesson.objects.filter(student_id=student_id)
            .select_related("teacher", "student", "subject")
            .order_by("date", "start_time")
        )

        six_months_ago = timezone.now().date() - timedelta(days=180)
        queryset = queryset.filter(date__gte=six_months_ago)

        if not include_cancelled:
            queryset = queryset.exclude(status=Lesson.Status.CANCELLED)

        return queryset

    @staticmethod
    @transaction.atomic
    def update_lesson(lesson: Lesson, updates: Dict[str, Any], user: User) -> Lesson:
        """
        Update a lesson with validation.

        Can only edit lessons that haven't started yet.

        Args:
            lesson: Lesson instance to update
            updates: Dict with fields to update
            user: User making the update

        Returns:
            Updated Lesson instance

        Raises:
            ValidationError: If update is not allowed
        """
        # Lock row for concurrent update protection
        # select_for_update() БЕЗ skip_locked - ждет разблокировки для атомарного обновления
        # skip_locked=True позволит пропустить заблокированный урок и создать конфликт
        lesson = Lesson.objects.select_for_update().get(pk=lesson.pk)

        # Verify user is the teacher who created the lesson
        if lesson.teacher != user:
            raise ValidationError(
                "Only the teacher who created the lesson can update it"
            )

        # Can't edit past or current lessons (before start time + some buffer)
        if lesson.date < timezone.now().date():
            raise ValidationError("Cannot update past lessons")

        if lesson.date == timezone.now().date():
            # If lesson is today, check time
            if lesson.datetime_start <= timezone.now():
                raise ValidationError("Cannot update lesson that has already started")

        # Save old values for history
        old_values = {}
        new_values = {}

        # Define allowed fields to update
        allowed_fields = [
            "date",
            "start_time",
            "end_time",
            "description",
            "notes",
            "telemost_link",
            "status",
            "student",
            "teacher",
            "subject",
        ]

        # Validate new student if being changed
        if "student" in updates:
            new_student = updates["student"]
            if new_student is not None and lesson.subject:
                try:
                    enrollment = SubjectEnrollment.objects.get(
                        teacher=user,
                        subject=lesson.subject,
                        student=new_student,
                        is_active=True,
                    )
                except SubjectEnrollment.DoesNotExist:
                    raise ValidationError(
                        f"Teacher {user.get_full_name()} does not have active enrollment "
                        f"for {new_student.get_full_name()} in {lesson.subject.name}"
                    )

        # Валидация перехода статуса перед применением изменений
        if "status" in updates:
            new_status = updates["status"]
            current_status = lesson.status
            allowed_transitions = STATUS_TRANSITIONS.get(current_status, set())

            if new_status != current_status and new_status not in allowed_transitions:
                raise ValidationError(
                    f"Недопустимый переход статуса: {current_status} -> {new_status}. "
                    f'Допустимые переходы: {", ".join(allowed_transitions) if allowed_transitions else "нет"}'
                )

        # Check if date/time changed for conflict detection
        date_time_changed = any(
            field in updates for field in ["date", "start_time", "end_time"]
        )

        for field, value in updates.items():
            if field not in allowed_fields:
                continue

            old_value = getattr(lesson, field)
            old_values[field] = str(old_value)
            new_values[field] = str(value)
            setattr(lesson, field, value)

        # If date/time changed, check for conflicts
        if date_time_changed:
            LessonService._check_time_conflicts(
                date=lesson.date,
                start_time=lesson.start_time,
                end_time=lesson.end_time,
                teacher=lesson.teacher,
                student=lesson.student,
                exclude_lesson_id=lesson.id,
            )

        # Validate after setting values
        lesson.full_clean()

        lesson.save()

        # Record in history
        if old_values:
            LessonHistory.objects.create(
                lesson=lesson,
                action="updated",
                performed_by=user,
                old_values=old_values,
                new_values=new_values,
            )

        # Invalidate cache for affected users
        user_ids = [lesson.teacher.id]
        if lesson.student:
            user_ids.append(lesson.student.id)
        LessonService._invalidate_upcoming_cache(user_ids)

        return lesson

    @staticmethod
    @transaction.atomic
    def delete_lesson(lesson: Lesson, user: User) -> None:
        """
        Delete (cancel) a lesson.

        Only teacher can delete. Must be at least 2 hours before lesson.

        Args:
            lesson: Lesson instance to delete
            user: User making the deletion

        Raises:
            ValidationError: If deletion is not allowed
        """
        # Verify user is the teacher who created the lesson
        if lesson.teacher != user:
            raise ValidationError(
                "Only the teacher who created the lesson can cancel it"
            )

        # Check 2-hour rule
        if not lesson.can_cancel:
            raise ValidationError(
                "Lessons cannot be cancelled less than 2 hours before start time"
            )

        # Mark as cancelled and record history
        old_status = lesson.status
        lesson.status = Lesson.Status.CANCELLED
        lesson.save()

        LessonHistory.objects.create(
            lesson=lesson,
            action="cancelled",
            performed_by=user,
            old_values={"status": old_status},
            new_values={"status": Lesson.Status.CANCELLED},
        )

        # Invalidate cache for affected users
        user_ids = [lesson.teacher.id]
        if lesson.student:
            user_ids.append(lesson.student.id)
        LessonService._invalidate_upcoming_cache(user_ids)

    @staticmethod
    def get_upcoming_lessons(user: User, limit: int = 3) -> "QuerySet[Lesson]":
        """
        Get upcoming lessons for a user (role-aware) with caching.

        Args:
            user: User instance
            limit: Max number of lessons to return

        Returns:
            QuerySet of upcoming lessons (cached for 5 minutes)
        """
        cache_key = f"upcoming_lessons_{user.id}_{limit}"
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        now = timezone.now()

        if user.role == "teacher":
            queryset = Lesson.objects.filter(
                teacher=user,
                date__gte=now.date(),
                status__in=[Lesson.Status.PENDING, Lesson.Status.CONFIRMED],
            )
        elif user.role == "student":
            queryset = Lesson.objects.filter(
                student=user,
                date__gte=now.date(),
                status__in=[Lesson.Status.PENDING, Lesson.Status.CONFIRMED],
            )
        elif user.role == "tutor":
            # Get lessons for managed students
            from accounts.models import StudentProfile

            student_ids = StudentProfile.objects.filter(tutor=user).values_list(
                "user_id", flat=True
            )

            queryset = Lesson.objects.filter(
                student_id__in=student_ids,
                date__gte=now.date(),
                status__in=[Lesson.Status.PENDING, Lesson.Status.CONFIRMED],
            )
        elif user.role == "parent":
            # Get lessons for parent's children
            from accounts.models import StudentProfile

            children_ids = StudentProfile.objects.filter(parent=user).values_list(
                "user_id", flat=True
            )

            queryset = Lesson.objects.filter(
                student_id__in=children_ids,
                date__gte=now.date(),
                status__in=[Lesson.Status.PENDING, Lesson.Status.CONFIRMED],
            )
        else:
            return Lesson.objects.none()

        queryset = queryset.select_related("teacher", "student", "subject").order_by(
            "date", "start_time"
        )[:limit]
        cache.set(cache_key, queryset, timeout=300)  # 5 minutes
        return queryset
