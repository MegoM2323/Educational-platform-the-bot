"""
Улучшенные сериализеры для профилей пользователей с полной валидацией.

Этот модуль содержит сериализеры для обновления и создания профилей
с подробной валидацией всех полей.
"""
import re
from rest_framework import serializers
from .models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from .permissions import (
    can_view_private_fields,
    STUDENT_PRIVATE_FIELDS,
    TEACHER_PRIVATE_FIELDS,
    TUTOR_PRIVATE_FIELDS,
    PARENT_PRIVATE_FIELDS,
)


# Валидаторы для Telegram
class TelegramValidator:
    """Валидатор для проверки формата Telegram username с поддержкой обновления профиля"""

    def __init__(self, user=None):
        """
        Инициализирует валидатор с пользователем для исключения из дубликат-проверки.

        Args:
            user: User instance для исключения при обновлении профиля (опционально)
        """
        self.user = user

    def __call__(self, value):
        """Проверяет что Telegram имеет формат @username или username"""
        if not value:
            return

        # Нормализируем: удаляем @ и преобразуем в lowercase
        username = value.lstrip("@").lower()

        # Telegram username должен быть 5-32 символа, только буквы/цифры/подчеркивание
        if not re.match(r"^[a-z0-9_]{5,32}$", username):
            raise serializers.ValidationError(
                "Telegram должен быть в формате @username или username, "
                "содержать только буквы, цифры и подчеркивание (5-32 символа)"
            )

        # Проверяем на дубликаты (case-insensitive) во всех профилях
        # Исключаем текущего пользователя при обновлении профиля
        for model_class in [
            StudentProfile,
            TeacherProfile,
            TutorProfile,
            ParentProfile,
        ]:
            query = model_class.objects.filter(telegram__iexact=username)
            if self.user:
                query = query.exclude(user=self.user)
            if query.exists():
                raise serializers.ValidationError(
                    "Этот Telegram username уже используется другим пользователем"
                )


# Валидаторы для телефона
class PhoneValidator:
    """Валидатор для проверки формата телефонного номера"""

    def __call__(self, value):
        """Проверяет что телефон имеет корректный формат"""
        if not value:
            return

        # Убираем пробелы, тире и скобки для проверки
        clean_phone = re.sub(r"[\s\-\(\)]", "", value)

        # Телефон должен содержать минимум 9 цифр
        digits = re.findall(r"\d", clean_phone)
        if len(digits) < 9:
            raise serializers.ValidationError(
                "Телефон должен содержать как минимум 9 цифр"
            )


class StudentProfileDetailSerializer(serializers.ModelSerializer):
    """
    Сериализатор для детального отображения профиля студента.

    Включает все поля профиля с полной информацией о связях.

    FIX #8: Use SerializerMethodField for tutor_name/parent_name to safely handle NULL values.
    Add allow_null=True to tutor/parent FK fields (they can be NULL in model).
    Prevents AttributeError when calling get_full_name() on None.
    """

    tutor_name = serializers.SerializerMethodField()
    parent_name = serializers.SerializerMethodField()
    tutor = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.TUTOR, is_active=True),
        required=False,
        allow_null=True,
    )
    parent = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.PARENT, is_active=True),
        required=False,
        allow_null=True,
    )
    telegram_id = serializers.IntegerField(
        read_only=True, source="user.telegram_id", allow_null=True
    )
    is_telegram_linked = serializers.SerializerMethodField()

    class Meta:
        model = StudentProfile
        fields = (
            "id",
            "grade",
            "goal",
            "tutor",
            "tutor_name",
            "parent",
            "parent_name",
            "progress_percentage",
            "streak_days",
            "total_points",
            "accuracy_percentage",
            "telegram_id",
            "is_telegram_linked",
        )
        read_only_fields = (
            "id",
            "progress_percentage",
            "streak_days",
            "total_points",
            "accuracy_percentage",
        )

    def get_tutor_name(self, obj):
        """
        FIX #5: Safe extraction of tutor name with NULL check.
        Returns None if tutor is None, preventing AttributeError.
        """
        if obj.tutor is None:
            return None
        return obj.tutor.get_full_name()

    def get_parent_name(self, obj):
        """
        FIX #5: Safe extraction of parent name with NULL check.
        Returns None if parent is None, preventing AttributeError.
        """
        if obj.parent is None:
            return None
        return obj.parent.get_full_name()

    def get_is_telegram_linked(self, obj):
        return bool(obj.user.telegram_id) if hasattr(obj, "user") else False

    def to_representation(self, instance):
        """Hide private fields if viewer cannot see them"""
        data = super().to_representation(instance)
        request = self.context.get("request")

        if request and request.user and hasattr(instance, "user"):
            viewer_user = request.user
            profile_owner = instance.user

            if not can_view_private_fields(
                viewer_user, profile_owner, User.Role.STUDENT
            ):
                for field in STUDENT_PRIVATE_FIELDS:
                    data.pop(field, None)

        return data

    def validate_grade(self, value):
        """Валидация поля класса"""
        # При partial update, если поле не передано, оно не должно валидироваться
        if value is None:
            return value

        if not str(value).strip():
            raise serializers.ValidationError("Поле класса не может быть пустым")

        # Класс должен быть разумной длины
        if len(str(value)) > 10:
            raise serializers.ValidationError("Класс не может быть длиннее 10 символов")

        return str(value).strip()

    def validate_goal(self, value):
        """Валидация цели обучения"""
        if value and len(value) > 1000:
            raise serializers.ValidationError(
                "Цель обучения не может быть длиннее 1000 символов"
            )

        return value or ""

    def validate_telegram(self, value):
        """Валидация и нормализация Telegram username"""
        if value:
            # Получаем user из контекста для исключения из дубликат-проверки
            user = None
            if self.instance and hasattr(self.instance, "user"):
                user = self.instance.user

            # Валидируем формат и дубликаты
            validator = TelegramValidator(user=user)
            validator(value)

            # Нормализируем: удаляем @ и преобразуем в lowercase
            normalized = value.lstrip("@").lower()
            return normalized
        return value

    def update(self, instance, validated_data):
        """Обновить профиль студента, сохраняя изменения в БД"""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class TeacherProfileDetailSerializer(serializers.ModelSerializer):
    """
    Сериализатор для детального отображения профиля преподавателя.

    Включает информацию об опыте работы, биографию и контактные данные.
    """

    subjects_list = serializers.SerializerMethodField()
    is_telegram_linked = serializers.SerializerMethodField()

    class Meta:
        model = TeacherProfile
        fields = (
            "id",
            "subject",
            "experience_years",
            "bio",
            "telegram",
            "subjects_list",
            "telegram_id",
            "is_telegram_linked",
        )

    def get_is_telegram_linked(self, obj):
        return bool(obj.user.telegram_id) if hasattr(obj, "user") else False

    def to_representation(self, instance):
        """Hide private fields if viewer cannot see them"""
        data = super().to_representation(instance)
        request = self.context.get("request")

        if request and request.user and hasattr(instance, "user"):
            viewer_user = request.user
            profile_owner = instance.user

            if not can_view_private_fields(
                viewer_user, profile_owner, User.Role.TEACHER
            ):
                for field in TEACHER_PRIVATE_FIELDS:
                    data.pop(field, None)

        return data

    def validate_subject(self, value):
        """Валидация предмета"""
        if value and len(value) > 100:
            raise serializers.ValidationError(
                "Предмет не может быть длиннее 100 символов"
            )
        return value or ""

    def validate_experience_years(self, value):
        """Валидация опыта работы"""
        if value is not None:
            if value < 0:
                raise serializers.ValidationError(
                    "Опыт работы не может быть отрицательным"
                )
            if value > 100:
                raise serializers.ValidationError(
                    "Опыт работы не может быть больше 100 лет"
                )
        return value or 0

    def validate_bio(self, value):
        """Валидация биографии"""
        if value and len(value) > 1000:
            raise serializers.ValidationError(
                "Биография не может быть длиннее 1000 символов"
            )
        return value or ""

    def get_subjects_list(self, obj):
        """
        FIX #6: Safely extract subjects list with proper NULL checks.
        Returns empty list gracefully if subjects not prefetched or user/subject is None.
        Logs warning if prefetch_related not used for optimization.
        """
        import logging

        logger = logging.getLogger(__name__)

        try:
            # FIX #6: Check obj.user exists before accessing
            if not hasattr(obj, "user") or not obj.user:
                return []

            if not hasattr(obj.user, "teacher_subjects"):
                logger.warning(
                    f"TeacherProfile {obj.id}: teacher_subjects not prefetched - "
                    f"add prefetch_related('user__teacher_subjects') to queryset"
                )
                return []

            teacher_subjects = obj.user.teacher_subjects.all()
            subjects = []
            for ts in teacher_subjects:
                # FIX #6: NULL check for subject before accessing name
                if ts and ts.is_active and ts.subject:
                    subjects.append(ts.subject.name)
            return subjects if subjects else []
        except AttributeError as e:
            # FIX #6: Catch AttributeError specifically for missing relationships
            logger.warning(
                f"TeacherProfile {obj.id}: AttributeError accessing subjects_list - {str(e)}"
            )
            return []
        except Exception as e:
            # FIX #6: Catch other exceptions and log for debugging
            logger.warning(
                f"TeacherProfile {obj.id}: Failed to get subjects_list - {str(e)}"
            )
            return []

    def validate_telegram(self, value):
        """Валидация и нормализация Telegram username"""
        if value:
            # Получаем user из контекста для исключения из дубликат-проверки
            user = None
            if self.instance and hasattr(self.instance, "user"):
                user = self.instance.user

            # Валидируем формат и дубликаты
            validator = TelegramValidator(user=user)
            validator(value)

            # Сохраняем как есть (включая @ если есть)
            return value
        return value

    def validate_telegram_id(self, value):
        """Валидация Telegram Chat ID"""
        if value:
            if not isinstance(value, (int, str)):
                raise serializers.ValidationError(
                    "Telegram ID должен быть числом или строкой"
                )
            if isinstance(value, str) and not value.isdigit():
                raise serializers.ValidationError(
                    "Telegram ID должен содержать только цифры"
                )
        return value

    def update(self, instance, validated_data):
        """Обновить профиль преподавателя, сохраняя изменения в БД"""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class TutorProfileDetailSerializer(serializers.ModelSerializer):
    """
    Сериализатор для детального отображения профиля тьютора.

    Включает информацию о специализации, опыте и контактных данных.

    FIX #7: Use IntegerField for telegram_id (BigIntegerField in model).
    Type mismatch: CharField cannot properly serialize BigIntegerField.
    """

    reportsCount = serializers.SerializerMethodField()
    telegram_id = serializers.IntegerField(
        read_only=True, source="user.telegram_id", allow_null=True, required=False
    )
    is_telegram_linked = serializers.SerializerMethodField()

    class Meta:
        model = TutorProfile
        fields = (
            "id",
            "specialization",
            "experience_years",
            "bio",
            "telegram",
            "telegram_id",
            "reportsCount",
            "is_telegram_linked",
        )

    def get_is_telegram_linked(self, obj):
        return bool(obj.user.telegram_id) if hasattr(obj, "user") else False

    def to_representation(self, instance):
        """Hide private fields if viewer cannot see them"""
        data = super().to_representation(instance)
        request = self.context.get("request")

        if request and request.user and hasattr(instance, "user"):
            viewer_user = request.user
            profile_owner = instance.user

            if not can_view_private_fields(viewer_user, profile_owner, User.Role.TUTOR):
                for field in TUTOR_PRIVATE_FIELDS:
                    data.pop(field, None)

        return data

    def validate_specialization(self, value):
        """Валидация специализации"""
        if self.partial and value is None:
            return self.instance.specialization if self.instance else ""

        if not value or not str(value).strip():
            if self.partial:
                return self.instance.specialization if self.instance else ""
            raise serializers.ValidationError("Специализация обязательна")

        if len(value) > 200:
            raise serializers.ValidationError(
                "Специализация не может быть длиннее 200 символов"
            )

        return value.strip()

    def validate_experience_years(self, value):
        """Валидация опыта работы"""
        if value is not None:
            if value < 0:
                raise serializers.ValidationError(
                    "Опыт работы не может быть отрицательным"
                )
            if value > 100:
                raise serializers.ValidationError(
                    "Опыт работы не может быть больше 100 лет"
                )
        return value or 0

    def validate_bio(self, value):
        """Валидация биографии"""
        if value and len(value) > 1000:
            raise serializers.ValidationError(
                "Биография не может быть длиннее 1000 символов"
            )
        return value or ""

    def get_reportsCount(self, obj):
        """
        FIX #6: Получить количество отправленных отчётов тьютора из аннотированного поля.
        Does NOT query database - uses pre-annotated reports_count from queryset if available.
        Falls back to query only if annotation not present (backward compatibility).
        """
        # Check for cached annotation first (preferred)
        cached_count = getattr(obj, "reports_count", None)
        if cached_count is not None:
            return cached_count

        # Fallback: Query if annotation not present (not optimal but safe)
        from reports.models import TutorWeeklyReport

        return (
            TutorWeeklyReport.objects.filter(tutor=obj.user)
            .exclude(status=TutorWeeklyReport.Status.DRAFT)
            .count()
        )

    def validate_telegram(self, value):
        """Валидация и нормализация Telegram username"""
        if value:
            # Получаем user из контекста для исключения из дубликат-проверки
            user = None
            if self.instance and hasattr(self.instance, "user"):
                user = self.instance.user

            # Валидируем формат и дубликаты
            validator = TelegramValidator(user=user)
            validator(value)

            # Нормализируем: preserve @, преобразуем в lowercase
            has_at = value.startswith("@")
            normalized = value.lstrip("@").lower()
            if has_at:
                normalized = "@" + normalized
            return normalized
        return value

    def update(self, instance, validated_data):
        """Обновить профиль тьютора, сохраняя изменения в БД"""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class ParentProfileDetailSerializer(serializers.ModelSerializer):
    """
    Сериализатор для детального отображения профиля родителя.

    Включает информацию о детях и контактные данные.

    FIX #9: Add missing children field to Meta.fields.
    Children should be fetched using prefetch_related for optimization.
    """

    telegram_id = serializers.IntegerField(
        read_only=True, source="user.telegram_id", allow_null=True
    )
    is_telegram_linked = serializers.SerializerMethodField()
    children = serializers.SerializerMethodField()

    class Meta:
        model = ParentProfile
        fields = ("id", "telegram_id", "is_telegram_linked", "children")

    def get_children(self, obj):
        """
        FIX #9: Safely extract children list from parent's user.
        View should use prefetch_related('user__children') for optimization.
        """
        try:
            # Check if obj.user exists
            if not hasattr(obj, "user") or not obj.user:
                return []

            # Get children from prefetched relationship or query
            children = getattr(obj.user, "children", [])
            if children:
                # Return list of child IDs for minimal response
                return [child.id for child in children]
            return []
        except (AttributeError, Exception):
            # Return empty list gracefully on any error
            return []

    def get_is_telegram_linked(self, obj):
        return bool(obj.user.telegram_id) if hasattr(obj, "user") else False

    def to_representation(self, instance):
        """Hide private fields if viewer cannot see them"""
        data = super().to_representation(instance)
        request = self.context.get("request")

        if request and request.user and hasattr(instance, "user"):
            viewer_user = request.user
            profile_owner = instance.user

            if not can_view_private_fields(
                viewer_user, profile_owner, User.Role.PARENT
            ):
                for field in PARENT_PRIVATE_FIELDS:
                    data.pop(field, None)

        return data

    def validate_telegram(self, value):
        """Валидация и нормализация Telegram username"""
        if value:
            # Получаем user из контекста для исключения из дубликат-проверки
            user = None
            if self.instance and hasattr(self.instance, "user"):
                user = self.instance.user

            # Валидируем формат и дубликаты
            validator = TelegramValidator(user=user)
            validator(value)

            # Нормализируем: удаляем @ и преобразуем в lowercase
            normalized = value.lstrip("@").lower()
            return normalized
        return value

    def update(self, instance, validated_data):
        """Обновить профиль родителя, сохраняя изменения в БД"""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class UserProfileUpdateSerializer(serializers.ModelSerializer):
    """
    Сериализатор для обновления профиля текущего пользователя.

    Позволяет обновить основные поля пользователя: имя, фамилию, email, телефон и аватар.
    """

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "avatar")

    def validate_first_name(self, value):
        """Валидация имени"""
        if value and len(value) > 150:
            raise serializers.ValidationError("Имя не может быть длиннее 150 символов")
        return value or ""

    def validate_last_name(self, value):
        """Валидация фамилии"""
        if value and len(value) > 150:
            raise serializers.ValidationError(
                "Фамилия не может быть длиннее 150 символов"
            )
        return value or ""

    def validate_email(self, value):
        """Валидация email"""
        if value:
            # Django's built-in email validator
            from django.core.validators import validate_email
            from django.core.exceptions import ValidationError

            try:
                validate_email(value)
            except ValidationError:
                raise serializers.ValidationError("Введите корректный email адрес")
        return value or ""

    def validate_phone(self, value):
        """Валидация телефонного номера"""
        if value:
            validator = PhoneValidator()
            validator(value)
        return value or ""

    def validate_avatar(self, value):
        """Валидация аватара"""
        if value:
            # Проверяем размер файла (максимум 100MB)
            if value.size > 104857600:
                raise serializers.ValidationError(
                    "Размер файла не должен превышать 100MB"
                )

            # Проверяем расширение файла
            allowed_extensions = ["jpg", "jpeg", "png", "gif", "webp"]
            file_extension = value.name.split(".")[-1].lower()
            if file_extension not in allowed_extensions:
                raise serializers.ValidationError(
                    f"Поддерживаются только форматы: {', '.join(allowed_extensions)}"
                )

        return value
