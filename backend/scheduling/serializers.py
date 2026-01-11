"""
Serializers for scheduling system.

Includes serializers for lesson models with validation.
"""

from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.apps import apps
from django.utils import timezone
from django.utils.html import escape
from django.core.exceptions import ValidationError
from datetime import timedelta, time, datetime, date

from scheduling.models import Lesson, LessonHistory, STATUS_TRANSITIONS

User = get_user_model()


def get_subject_model():
    """Lazy load Subject model to avoid import issues during migrations."""
    return apps.get_model("materials", "Subject")


def validate_date_field(value):
    """
    Validate and parse date field.

    Handles both date objects and YYYY-MM-DD formatted strings.

    Args:
        value: Date object or string in YYYY-MM-DD format

    Returns:
        date object

    Raises:
        serializers.ValidationError: If format is invalid or parsing fails

    Examples:
        >>> validate_date_field("2024-01-15")
        datetime.date(2024, 1, 15)

        >>> validate_date_field("2024/01/15")  # raises ValidationError
        serializers.ValidationError("Invalid date format...")
    """
    if isinstance(value, date):
        return value

    if not isinstance(value, str):
        raise serializers.ValidationError(
            f"Date must be a string in YYYY-MM-DD format or date object, got {type(value).__name__}"
        )

    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError as e:
        raise serializers.ValidationError(
            f"Invalid date format. Expected YYYY-MM-DD format (e.g., 2024-01-15), got '{value}'"
        )
    except (AttributeError, TypeError) as e:
        raise serializers.ValidationError(
            f"Date parsing failed: invalid input type or format"
        )


def validate_time_field(value):
    """
    Validate and parse time field.

    Supports both HH:MM and HH:MM:SS formats for maximum flexibility.
    Automatically normalizes HH:MM to HH:MM:SS.

    Args:
        value: Time object or string in HH:MM or HH:MM:SS format

    Returns:
        time object

    Raises:
        serializers.ValidationError: If format is invalid or parsing fails

    Examples:
        >>> validate_time_field("14:30")
        datetime.time(14, 30, 0)

        >>> validate_time_field("14:30:45")
        datetime.time(14, 30, 45)

        >>> validate_time_field("14:30:60")  # raises ValidationError (invalid seconds)
        serializers.ValidationError("Invalid time format...")
    """
    if isinstance(value, time):
        return value

    if not isinstance(value, str):
        raise serializers.ValidationError(
            f"Time must be a string in HH:MM or HH:MM:SS format, got {type(value).__name__}"
        )

    value = value.strip()

    for fmt in ["%H:%M:%S", "%H:%M"]:
        try:
            return datetime.strptime(value, fmt).time()
        except ValueError:
            continue

    raise serializers.ValidationError(
        f"Invalid time format. Expected HH:MM or HH:MM:SS format (e.g., 14:30 or 14:30:45), got '{value}'"
    )


def normalize_time_format(value):
    """
    Нормализация формата времени: HH:MM -> HH:MM:SS.

    Принимает время в формате HH:MM или HH:MM:SS и возвращает
    объект time или строку в формате HH:MM:SS.

    Args:
        value: Время в виде строки (HH:MM или HH:MM:SS) или объекта time

    Returns:
        Оригинальное значение (если уже time объект или HH:MM:SS строка)
        или строка с добавленными секундами (если HH:MM)
    """
    # Если уже time объект - возвращаем как есть
    if isinstance(value, time):
        return value

    # Если строка в формате HH:MM - добавляем секунды
    if isinstance(value, str) and value.count(":") == 1:
        return value + ":00"

    return value


class TimeFormatValidationMixin:
    """
    Миксин для валидации и нормализации формата времени.

    Обеспечивает обратную совместимость, принимая как HH:MM, так и HH:MM:SS.
    Использует улучшенную обработку ошибок с понятными сообщениями.
    """

    def validate_start_time(self, value):
        """
        Validate and normalize start_time format.

        Accepts HH:MM or HH:MM:SS and converts to time object.

        Args:
            value: Time string in HH:MM or HH:MM:SS format

        Returns:
            time object

        Raises:
            serializers.ValidationError: If format is invalid
        """
        validated = validate_time_field(value)
        return normalize_time_format(validated)

    def validate_end_time(self, value):
        """
        Validate and normalize end_time format.

        Accepts HH:MM or HH:MM:SS and converts to time object.

        Args:
            value: Time string in HH:MM or HH:MM:SS format

        Returns:
            time object

        Raises:
            serializers.ValidationError: If format is invalid
        """
        validated = validate_time_field(value)
        return normalize_time_format(validated)


class SubjectSerializer(serializers.Serializer):
    """Serializer for subjects."""

    id = serializers.IntegerField()
    name = serializers.CharField(max_length=100)
    description = serializers.CharField(required=False, allow_blank=True)
    color = serializers.CharField(max_length=7, default="#3B82F6")


class LessonSerializer(serializers.ModelSerializer):
    """Serializer for lessons with timezone-aware datetime conversion."""

    teacher_name = serializers.CharField(source="teacher.get_full_name", read_only=True)
    student_name = serializers.SerializerMethodField()
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_id = serializers.ReadOnlyField(source="teacher.id")
    subject_id = serializers.ReadOnlyField(source="subject.id")
    student_id = serializers.SerializerMethodField()
    is_upcoming = serializers.BooleanField(read_only=True)
    can_cancel = serializers.BooleanField(read_only=True)
    datetime_start = serializers.SerializerMethodField()
    datetime_end = serializers.SerializerMethodField()

    def get_student_name(self, obj):
        """Get student full name or placeholder if not assigned."""
        if obj.student is None:
            return "(No student assigned)"
        return obj.student.get_full_name()

    def get_student_id(self, obj):
        """Get student ID or None if not assigned."""
        if obj.student is None:
            return None
        return obj.student.id

    def _get_user_timezone(self):
        """Get user timezone from request or use default."""
        user = None
        if hasattr(self, "context") and "request" in self.context:
            user = self.context["request"].user

        if user and hasattr(user, "timezone") and user.timezone:
            try:
                import pytz

                return pytz.timezone(user.timezone)
            except (pytz.exceptions.UnknownTimeZoneError, AttributeError):
                pass

        return timezone.get_current_timezone()

    def get_datetime_start(self, obj):
        """Convert lesson start datetime to user timezone."""
        user_tz = self._get_user_timezone()
        dt = obj.datetime_start

        if timezone.is_aware(dt):
            dt = dt.astimezone(user_tz)
        else:
            dt = timezone.make_aware(dt, timezone=user_tz)

        return dt

    def get_datetime_end(self, obj):
        """Convert lesson end datetime to user timezone."""
        user_tz = self._get_user_timezone()
        dt = obj.datetime_end

        if timezone.is_aware(dt):
            dt = dt.astimezone(user_tz)
        else:
            dt = timezone.make_aware(dt, timezone=user_tz)

        return dt

    class Meta:
        model = Lesson
        fields = [
            "id",
            "teacher",
            "student",
            "subject",
            "teacher_id",
            "student_id",
            "subject_id",
            "teacher_name",
            "student_name",
            "subject_name",
            "date",
            "start_time",
            "end_time",
            "description",
            "telemost_link",
            "status",
            "notes",
            "is_upcoming",
            "can_cancel",
            "datetime_start",
            "datetime_end",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
            "teacher_name",
            "student_name",
            "subject_name",
            "teacher_id",
            "student_id",
            "subject_id",
        ]

    def validate(self, data):
        """Validate lesson data via model clean()."""
        # Create temporary Lesson instance to validate via models.clean()
        lesson = Lesson(**data)
        try:
            lesson.full_clean()
        except ValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else str(e)
            )

        return data


class LessonCreateSerializer(TimeFormatValidationMixin, serializers.Serializer):
    """Serializer for creating lessons with timezone conversion."""

    student = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    subject = serializers.CharField()
    date = serializers.DateField()
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    description = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    telemost_link = serializers.URLField(required=False, allow_blank=True)

    def _get_user_timezone(self):
        """Get user timezone from request or use default."""
        user = None
        if hasattr(self, "context") and "request" in self.context:
            user = self.context["request"].user

        if user and hasattr(user, "timezone") and user.timezone:
            try:
                import pytz

                return pytz.timezone(user.timezone)
            except (pytz.exceptions.UnknownTimeZoneError, AttributeError):
                pass

        return timezone.get_current_timezone()

    def validate_date(self, value):
        """
        Validate date field with improved error handling.

        Args:
            value: Date string or date object

        Returns:
            date object

        Raises:
            serializers.ValidationError: If date format is invalid
        """
        return validate_date_field(value)

    def validate_student(self, value):
        """Validate student exists and has role=student."""
        if value is None or value == "":
            return None
        try:
            user = User.objects.get(id=value, role="student")
        except (User.DoesNotExist, ValueError):
            raise serializers.ValidationError("Student not found")
        return value

    def validate_subject(self, value):
        """Validate subject exists."""
        if value is None:
            return value
        try:
            get_subject_model().objects.get(id=value)
        except (get_subject_model().DoesNotExist, ValueError):
            raise serializers.ValidationError("Subject not found or invalid ID")
        return value

    def validate_description(self, value):
        """Sanitize description to prevent XSS."""
        if value:
            return escape(value)
        return value

    def validate_notes(self, value):
        """Sanitize notes to prevent XSS."""
        if value:
            return escape(value)
        return value

    def validate(self, data):
        """Validate lesson creation."""
        # Проверяем наличие request в контексте
        if "request" not in self.context:
            raise serializers.ValidationError(
                {"non_field_errors": "Request context is required for validation"}
            )

        # DELEGATION: Time validation via models.clean()
        # Create temporary Lesson to validate dates, times, duration, etc.
        teacher = self.context["request"].user
        lesson = Lesson(
            teacher=teacher,
            student=None
            if not data.get("student")
            else User.objects.get(id=data["student"]),
            subject=None
            if not data.get("subject")
            else apps.get_model("materials", "Subject").objects.get(id=data["subject"]),
            date=data.get("date"),
            start_time=data.get("start_time"),
            end_time=data.get("end_time"),
            telemost_link=data.get("telemost_link"),
        )
        try:
            lesson.full_clean()
        except ValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else str(e)
            )

        # CHECK FOR TIME CONFLICTS: This is specific to serializer (teacher assignment)
        # Only check if student is being assigned
        if data.get("student"):
            try:
                from scheduling.services.lesson_service import LessonService
                from django.core.exceptions import (
                    ValidationError as DjangoValidationError,
                )

                teacher = self.context["request"].user
                student_id = data["student"]

                student = User.objects.get(id=student_id)
                LessonService._check_time_conflicts(
                    date=data["date"],
                    start_time=data["start_time"],
                    end_time=data["end_time"],
                    teacher=teacher,
                    student=student,
                )
            except DjangoValidationError as e:
                raise serializers.ValidationError({"non_field_errors": str(e)})

        return data


class LessonUpdateSerializer(TimeFormatValidationMixin, serializers.Serializer):
    """Serializer for updating lessons."""

    date = serializers.DateField(required=False)
    start_time = serializers.TimeField(required=False)
    end_time = serializers.TimeField(required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    telemost_link = serializers.URLField(required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=Lesson.Status.choices, required=False)
    teacher_id = serializers.IntegerField(required=False, allow_null=True)
    student_id = serializers.IntegerField(required=False, allow_null=True)
    subject_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_date(self, value):
        """
        Validate date field with improved error handling.

        Args:
            value: Date string or date object

        Returns:
            date object

        Raises:
            serializers.ValidationError: If date format is invalid
        """
        return validate_date_field(value)

    def validate_teacher_id(self, value):
        """Validate teacher exists and has role=teacher."""
        if value is None:
            return value
        try:
            user = User.objects.get(id=value, role="teacher")
        except User.DoesNotExist:
            raise serializers.ValidationError(
                "Teacher not found or does not have teacher role"
            )
        return value

    def validate_student_id(self, value):
        """Validate student exists and has role=student."""
        if value is None:
            return value
        try:
            user = User.objects.get(id=value, role="student")
        except User.DoesNotExist:
            raise serializers.ValidationError(
                "Student not found or does not have student role"
            )
        return value

    def validate_subject_id(self, value):
        """Validate subject exists."""
        if value is None:
            return value
        try:
            get_subject_model().objects.get(id=value)
        except get_subject_model().DoesNotExist:
            raise serializers.ValidationError("Subject not found")
        return value

    def validate_status(self, value):
        """Validate status transition if lesson context provided."""
        lesson = self.context.get("lesson")
        if lesson and value != lesson.status:
            current_status = lesson.status
            allowed_transitions = STATUS_TRANSITIONS.get(current_status, set())
            if value not in allowed_transitions:
                raise serializers.ValidationError(
                    f"Invalid status transition: {current_status} -> {value}. "
                    f"Allowed transitions: {', '.join(sorted(allowed_transitions)) if allowed_transitions else 'none (final state)'}"
                )
        return value

    def to_internal_value(self, data):
        """Convert IDs to objects for service layer."""
        ret = super().to_internal_value(data)

        # Convert student_id to student object
        if "student_id" in ret:
            student_id = ret.pop("student_id")
            if student_id is not None:
                try:
                    ret["student"] = User.objects.get(id=student_id, role="student")
                except User.DoesNotExist:
                    raise serializers.ValidationError(
                        {"student_id": "Student not found"}
                    )
            else:
                ret["student"] = None

        # Convert teacher_id to teacher object
        if "teacher_id" in ret:
            teacher_id = ret.pop("teacher_id")
            if teacher_id is not None:
                try:
                    ret["teacher"] = User.objects.get(id=teacher_id, role="teacher")
                except User.DoesNotExist:
                    raise serializers.ValidationError(
                        {"teacher_id": "Teacher not found"}
                    )
            else:
                ret["teacher"] = None

        # Convert subject_id to subject object
        if "subject_id" in ret:
            subject_id = ret.pop("subject_id")
            if subject_id is not None:
                try:
                    ret["subject"] = get_subject_model().objects.get(id=subject_id)
                except get_subject_model().DoesNotExist:
                    raise serializers.ValidationError(
                        {"subject_id": "Subject not found"}
                    )
            else:
                ret["subject"] = None

        return ret

    def validate(self, data):
        """Validate update data."""
        # Get lesson from context for conflict checking
        lesson = self.context.get("lesson")
        if not lesson:
            # Only needed if checking conflicts
            if any(
                field in data for field in ["date", "start_time", "end_time", "student"]
            ):
                raise serializers.ValidationError(
                    {
                        "non_field_errors": "Lesson context is required for conflict validation"
                    }
                )
        else:
            # DELEGATION: Time validation via models.clean()
            # Only validate if time fields or telemost_link are being updated
            if any(
                field in data
                for field in ["date", "start_time", "end_time", "telemost_link"]
            ):
                # Create lesson copy with updated values for validation
                update_data = {
                    "date": data.get("date", lesson.date),
                    "start_time": data.get("start_time", lesson.start_time),
                    "end_time": data.get("end_time", lesson.end_time),
                    "teacher": lesson.teacher,
                    "student": data.get("student", lesson.student),
                    "subject": lesson.subject,
                    "telemost_link": data.get("telemost_link", lesson.telemost_link),
                }
                temp_lesson = Lesson(**update_data)
                try:
                    temp_lesson.full_clean()
                except ValidationError as e:
                    raise serializers.ValidationError(
                        e.message_dict if hasattr(e, "message_dict") else str(e)
                    )

            # CHECK FOR TIME CONFLICTS: specific to serializer (requires lesson context)
            # Check for conflicts if date/time changed OR student changed
            should_check_conflicts = any(
                field in data for field in ["date", "start_time", "end_time", "student"]
            )

            if should_check_conflicts:
                from scheduling.services.lesson_service import LessonService
                from django.core.exceptions import (
                    ValidationError as DjangoValidationError,
                )

                # Use updated or existing values
                check_date = data.get("date", lesson.date)
                check_start = data.get("start_time", lesson.start_time)
                check_end = data.get("end_time", lesson.end_time)
                # Use the new student if being changed, otherwise use existing
                check_student = data.get("student", lesson.student)

                try:
                    LessonService._check_time_conflicts(
                        date=check_date,
                        start_time=check_start,
                        end_time=check_end,
                        teacher=lesson.teacher,
                        student=check_student,
                        exclude_lesson_id=lesson.id,
                    )
                except DjangoValidationError as e:
                    raise serializers.ValidationError({"non_field_errors": str(e)})

        return data


class LessonHistorySerializer(serializers.ModelSerializer):
    """Serializer for lesson history entries."""

    performed_by_name = serializers.SerializerMethodField()
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    def get_performed_by_name(self, obj):
        """Get name of user who performed the action."""
        if obj.performed_by:
            return obj.performed_by.get_full_name()
        return "System"

    class Meta:
        model = LessonHistory
        fields = [
            "id",
            "lesson",
            "action",
            "action_display",
            "performed_by",
            "performed_by_name",
            "old_values",
            "new_values",
            "timestamp",
        ]
        read_only_fields = ["id", "timestamp"]

    def to_representation(self, instance):
        """Ensure performed_by can be null in output."""
        ret = super().to_representation(instance)
        ret["performed_by"] = (
            instance.performed_by_id if instance.performed_by else None
        )
        return ret


class AdminLessonSerializer(serializers.ModelSerializer):
    """Serializer for admin lesson view with full details."""

    teacher_name = serializers.SerializerMethodField()
    student_name = serializers.SerializerMethodField()
    subject_name = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = [
            "id",
            "date",
            "start_time",
            "end_time",
            "teacher",
            "teacher_name",
            "student",
            "student_name",
            "subject",
            "subject_name",
            "description",
            "notes",
            "telemost_link",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_teacher_name(self, obj):
        """Get full teacher name."""
        if not obj.teacher:
            return "(Удаленный преподаватель)"
        if obj.teacher.first_name or obj.teacher.last_name:
            return f"{obj.teacher.first_name} {obj.teacher.last_name}".strip()
        return obj.teacher.email

    def get_student_name(self, obj):
        """Get full student name."""
        if not obj.student:
            return "(No student assigned)"
        if obj.student.first_name or obj.student.last_name:
            return f"{obj.student.first_name} {obj.student.last_name}".strip()
        return obj.student.email

    def get_subject_name(self, obj):
        """Get subject name with fallback for deleted subjects."""
        if not obj.subject:
            return "(Удаленный предмет)"
        return obj.subject.name
