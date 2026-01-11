from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.core.validators import (
    RegexValidator,
    MaxValueValidator,
    MinValueValidator,
    MaxLengthValidator,
)
from django.core.exceptions import ValidationError
from django.utils import timezone
import logging
import json

logger = logging.getLogger(__name__)


class User(AbstractUser):
    """
    Расширенная модель пользователя с ролями
    """

    class Role(models.TextChoices):
        STUDENT = "student", "Студент"
        TEACHER = "teacher", "Преподаватель"
        TUTOR = "tutor", "Тьютор"
        PARENT = "parent", "Родитель"
        ADMIN = "admin", "Администратор"

    password = models.CharField(max_length=256, blank=True, null=True)

    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.STUDENT, verbose_name="Роль"
    )

    phone = models.CharField(
        max_length=20,
        validators=[
            RegexValidator(
                regex=r"^\+?1?\d{9,15}$",
                message="Номер телефона должен быть в формате: '+999999999'. До 15 цифр.",
            )
        ],
        blank=True,
        verbose_name="Телефон",
    )

    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True, verbose_name="Аватар")

    is_verified = models.BooleanField(default=False, verbose_name="Подтвержден")

    created_by_tutor = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_users",
        verbose_name="Создан тьютором",
    )

    telegram_id = models.BigIntegerField(
        null=True,
        blank=True,
        unique=True,
        verbose_name="Telegram ID",
        help_text="Числовой ID пользователя в Telegram",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.get_full_name()} ({self.get_role_display()})"

    def clean(self):
        """
        Validate user data integrity:
        - created_by_tutor: must have TUTOR role, be active, and not reference self
        - password: active users (is_active=True) must have a password set (not NULL/empty)
        - avatar: size must not exceed 10MB

        IMPORTANT: This method is NOT automatically called on save().
        Callers MUST explicitly call full_clean() or clean() before save()
        to trigger this validation. This is by design - Django does not automatically
        call clean() in model.save() to avoid performance overhead.

        Validation is primarily handled in serializers via DRF's validation framework,
        which guarantees full_clean() is called on all model instances before creation.
        """
        errors = {}

        # FIX #6: Avatar size validation (max 10MB)
        MAX_AVATAR_SIZE = 10 * 1024 * 1024  # 10MB
        if self.avatar:
            if self.avatar.size > MAX_AVATAR_SIZE:
                max_size_mb = MAX_AVATAR_SIZE / (1024 * 1024)
                errors["avatar"] = f"Avatar size exceeds maximum limit of {int(max_size_mb)}MB"

        if self.created_by_tutor:
            if self.created_by_tutor.role != User.Role.TUTOR:
                errors["created_by_tutor"] = "created_by_tutor must have TUTOR role"
            elif not self.created_by_tutor.is_active:
                errors["created_by_tutor"] = "created_by_tutor must be active"
            elif self.created_by_tutor.id == self.id:
                errors["created_by_tutor"] = "Cannot set created_by_tutor to self"

        if self.is_active and not self.password:
            errors["password"] = "Active users must have a password set"

        # FIX #4: Prevent orphaned PARENT state - User.role=PARENT must have ParentProfile
        if self.role == self.Role.PARENT and self.id:  # Only check existing users
            try:
                _ = ParentProfile.objects.get(user=self)
            except ParentProfile.DoesNotExist:
                errors["role"] = f"User with role PARENT must have a ParentProfile"
                logger.warning(
                    f"[Orphaned State] Attempted to set role=PARENT without ParentProfile: user_id={self.id}, email={self.email}"
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, _admin_override=False, **kwargs):
        """
        Protected fields enforcement and role/is_staff/is_superuser synchronization.

        Protected fields (cannot be changed by non-admin users):
        - role: User role (student, teacher, tutor, parent, admin)
        - email: Email address (unique identifier)
        - is_active: Account active status
        - username: Username (unique identifier)

        Model-level protection: if instance already exists in DB, preserve protected fields
        unless _admin_override=True is passed (for admin API operations).

        Role/is_staff/is_superuser synchronization:
        - If role="admin" → set is_staff=True and is_superuser=True
        - If role != "admin" → clear both flags (security on role change)

        Args:
            _admin_override: If True, allows changes to protected fields (use only for admin operations)
        """
        old_role = None
        new_role = self.role  # Capture intended new role before any restoration

        if self.pk and not _admin_override:
            original = User.objects.get(pk=self.pk)
            old_role = original.role

            protected_fields = ["role", "email", "is_active", "username"]

            for field in protected_fields:
                setattr(self, field, getattr(original, field))
        elif self.pk and _admin_override:
            original = User.objects.get(pk=self.pk)
            old_role = original.role

        if self.role == self.Role.ADMIN:
            if not self.is_staff or not self.is_superuser:
                logger.debug(
                    f"User {self.username}: role=admin, syncing is_staff=True, is_superuser=True"
                )
                self.is_staff = True
                self.is_superuser = True
        else:
            if self.is_staff or self.is_superuser:
                logger.info(f"User {self.username}: role={self.role}, clearing staff flags")
                self.is_staff = False
                self.is_superuser = False

        super().save(*args, **kwargs)

        if old_role and old_role != new_role:
            self._handle_role_change(old_role, new_role)

    def _handle_role_change(self, old_role, new_role):
        """
        Atomically change user role with data preservation via archiving.

        When a user changes role, archive the old profile data, delete the old profile,
        and create a new one. Admin role does not have a profile.

        All operations are atomic - if any step fails, the entire transaction rolls back.
        Profile data is archived in UserProfileArchive for compliance and recovery.

        Sets a flag to prevent cascade delete signal from deleting the User
        when deleting the old profile during role change.

        Special handling for TUTOR role change:
        - When tutor changes role from TUTOR, delete all StudentProfiles where tutor=self
        - This cascades delete all enrollments/lessons/chats via StudentProfile.delete()
        - Logs all deletions for audit trail
        """
        self._in_role_change = True

        try:
            with transaction.atomic():
                # Handle TUTOR role change: delete all tutored students
                if old_role == self.Role.TUTOR:
                    tutored_students = StudentProfile.objects.filter(tutor=self)
                    tutor_student_count = tutored_students.count()

                    if tutor_student_count > 0:
                        student_ids = list(tutored_students.values_list("user_id", flat=True))
                        student_emails = list(
                            tutored_students.values_list("user__email", flat=True)
                        )

                        # Delete all tutored student profiles (cascades to enrollments/lessons/chats)
                        tutored_students.delete()

                        logger.info(
                            f"[Role Change] Deleted {tutor_student_count} student profiles when tutor {self.id} "
                            f"({self.email}) changed role from TUTOR. Student IDs: {student_ids}, Emails: {student_emails}"
                        )

                # Handle PARENT role change: clear parent relationship in all student profiles
                if old_role == self.Role.PARENT:
                    student_profiles = StudentProfile.objects.filter(parent=self)
                    student_count = student_profiles.count()

                    if student_count > 0:
                        student_ids = list(student_profiles.values_list("user_id", flat=True))
                        # Set parent to NULL but keep student profiles
                        student_profiles.update(parent=None)

                        logger.info(
                            f"[Role Change] Cleared parent relationship for {student_count} students when parent {self.id} "
                            f"({self.email}) changed role from PARENT. Student IDs: {student_ids}"
                        )

                # Archive and delete old role profile
                if old_role == self.Role.STUDENT and hasattr(self, "student_profile"):
                    self._archive_profile_data(self.student_profile, old_role)
                    self.student_profile.delete()
                elif old_role == self.Role.TEACHER and hasattr(self, "teacher_profile"):
                    self._archive_profile_data(self.teacher_profile, old_role)
                    self.teacher_profile.delete()
                elif old_role == self.Role.TUTOR and hasattr(self, "tutor_profile"):
                    self._archive_profile_data(self.tutor_profile, old_role)
                    self.tutor_profile.delete()
                elif old_role == self.Role.PARENT and hasattr(self, "parent_profile"):
                    self._archive_profile_data(self.parent_profile, old_role)
                    self.parent_profile.delete()

                # Create new role profile
                if new_role == self.Role.STUDENT:
                    StudentProfile.objects.get_or_create(user=self)
                elif new_role == self.Role.TEACHER:
                    TeacherProfile.objects.get_or_create(user=self)
                elif new_role == self.Role.TUTOR:
                    TutorProfile.objects.get_or_create(user=self)
                elif new_role == self.Role.PARENT:
                    ParentProfile.objects.get_or_create(user=self)

        except Exception as e:
            logger.error(
                f"Role change failed for user {self.id} ({self.email}): {str(e)}",
                exc_info=True,
            )
            raise
        finally:
            self._in_role_change = False

    def _archive_profile_data(self, profile, role_type):
        """
        Archive profile data before deletion for compliance and recovery.

        Creates a UserProfileArchive record containing serialized profile data
        before the profile is deleted.

        Args:
            profile: The profile instance to archive (StudentProfile, TeacherProfile, etc.)
            role_type: The role type being changed from (User.Role.STUDENT, etc.)
        """
        try:
            profile_data = {
                "id": profile.id,
                "user_id": profile.user_id,
                "role": role_type,
                "archived_at": timezone.now().isoformat(),
            }

            for field in profile._meta.fields:
                if field.name not in ["id", "user"]:
                    value = getattr(profile, field.name)
                    if isinstance(value, (str, int, float, bool, type(None))):
                        profile_data[field.name] = value

            UserProfileArchive.objects.create(
                user=self, old_role=role_type, archived_data=profile_data
            )
            logger.info(f"Archived {role_type} profile data for user {self.id}")
        except Exception as e:
            logger.error(
                f"Failed to archive profile data for user {self.id}: {str(e)}",
                exc_info=True,
            )
            raise


class StudentProfile(models.Model):
    """
    Профиль студента
    """

    GRADE_CHOICES = [(i, str(i)) for i in range(1, 13)]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")

    # FIX #7: Grade field with range validation (1-12)
    grade = models.IntegerField(
        choices=GRADE_CHOICES,
        blank=True,
        null=True,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
        verbose_name="Класс",
        help_text="Student grade (1-12)",
    )

    goal = models.TextField(
        blank=True,
        max_length=1000,
        validators=[MaxLengthValidator(1000)],
        verbose_name="Цель обучения",
    )

    tutor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tutored_students",
        limit_choices_to={"role": "tutor"},
        verbose_name="Тьютор",
    )

    parent = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children_students",
        limit_choices_to={"role": "parent"},
        verbose_name="Родитель",
    )

    progress_percentage = models.PositiveIntegerField(
        default=0, validators=[MaxValueValidator(100)], verbose_name="Прогресс (%)"
    )

    streak_days = models.PositiveIntegerField(default=0, verbose_name="Дней подряд")

    total_points = models.PositiveIntegerField(default=0, verbose_name="Общие баллы")

    accuracy_percentage = models.PositiveIntegerField(
        default=0, validators=[MaxValueValidator(100)], verbose_name="Точность (%)"
    )

    generated_username = models.CharField(
        max_length=150, blank=True, verbose_name="Сгенерированное имя пользователя"
    )

    telegram = models.CharField(
        max_length=100, blank=True, verbose_name="Telegram (например: @username)"
    )

    telegram_id = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Telegram Chat ID",
        help_text="Числовой ID чата Telegram для отправки уведомлений (например: 123456789)",
    )

    def __str__(self):
        return f"Профиль студента: {self.user.get_full_name()}"

    def clean(self):
        """
        Validate tutor and parent relationships with comprehensive NULL handling.

        Ensures:
        - Student profile is only created for users with STUDENT role
        - If tutor is set, tutor must have TUTOR role and be active
        - If parent is set, parent must have PARENT role and be active
        - Prevent self-assignment (student cannot be their own tutor/parent)
        """
        errors = {}

        if self.user.role != User.Role.STUDENT:
            errors[
                "user"
            ] = f"Профиль студента может быть создан только для студентов, текущая роль: {self.user.get_role_display()}"

        if self.tutor:
            if self.tutor.role != User.Role.TUTOR:
                errors[
                    "tutor"
                ] = f"Тьютор должен иметь роль 'Тьютор', текущая роль: {self.tutor.get_role_display()}"
            elif not self.tutor.is_active:
                errors["tutor"] = "Тьютор должен быть активным пользователем"
            elif self.tutor.id == self.user.id:
                errors["tutor"] = "Студент не может быть своим тьютором"

        if self.parent:
            if self.parent.role != User.Role.PARENT:
                errors[
                    "parent"
                ] = f"Родитель должен иметь роль 'Родитель', текущая роль: {self.parent.get_role_display()}"
            elif not self.parent.is_active:
                errors["parent"] = "Родитель должен быть активным пользователем"
            elif self.parent.id == self.user.id:
                errors["parent"] = "Студент не может быть своим родителем"
            else:
                try:
                    _ = self.parent.parent_profile
                except Exception:
                    errors["parent"] = "Родитель должен иметь валидный профиль ParentProfile"

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        """
        Save StudentProfile.

        Validation happens in clean() method and should be called explicitly
        from serializers or other code layers. save() method persists data only.
        """
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """
        Atomically cascade delete related data when StudentProfile is deleted.

        Removes all enrollments, lessons, and chat participants associated with the student.
        All cascade operations are performed in a single transaction - if any operation fails,
        the entire deletion is rolled back and no orphaned records are created.
        """
        from materials.models import SubjectEnrollment
        from scheduling.models import Lesson
        from chat.models import ChatParticipant

        with transaction.atomic():
            SubjectEnrollment.objects.filter(student=self.user).delete()
            Lesson.objects.filter(student=self.user).delete()
            ChatParticipant.objects.filter(user=self.user).delete()
            super().delete(*args, **kwargs)


class TeacherProfile(models.Model):
    """
    Профиль преподавателя
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="teacher_profile")

    subject = models.CharField(max_length=100, blank=True, default="", verbose_name="Предмет")

    experience_years = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Опыт работы (лет)",
    )

    bio = models.TextField(blank=True, verbose_name="Биография")

    telegram = models.CharField(
        max_length=100, blank=True, verbose_name="Telegram (например: @username)"
    )

    telegram_id = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Telegram Chat ID",
        help_text="Числовой ID чата Telegram для отправки уведомлений (например: 123456789)",
    )

    def __str__(self):
        return f"Профиль преподавателя: {self.user.get_full_name()}"


class TutorProfile(models.Model):
    """
    Профиль тьютора
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="tutor_profile")

    specialization = models.CharField(
        max_length=200, blank=True, default="", verbose_name="Специализация"
    )

    experience_years = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Опыт работы (лет)",
    )

    bio = models.TextField(blank=True, verbose_name="Биография")

    telegram = models.CharField(
        max_length=100, blank=True, verbose_name="Telegram (например: @username)"
    )

    telegram_id = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Telegram Chat ID",
        help_text="Числовой ID чата Telegram для отправки уведомлений (например: 123456789)",
    )

    def __str__(self):
        return f"Профиль тьютора: {self.user.get_full_name()}"


class ParentProfile(models.Model):
    """
    Профиль родителя
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="parent_profile")

    telegram = models.CharField(
        max_length=100, blank=True, verbose_name="Telegram (например: @username)"
    )

    telegram_id = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Telegram Chat ID",
        help_text="Числовой ID чата Telegram для отправки уведомлений (например: 123456789)",
    )

    def __str__(self):
        return f"Профиль родителя: {self.user.get_full_name()}"

    @property
    def children(self):
        """
        Получить детей родителя через обратную связь StudentProfile.parent
        """
        try:
            return User.objects.filter(student_profile__parent=self.user, role=User.Role.STUDENT)
        except Exception:
            return User.objects.none()


class TutorStudentCreation(models.Model):
    """
    Запись о создании ученика тьютором с сохранением выданных учетных данных
    """

    tutor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="created_students",
        verbose_name="Тьютор",
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="creation_record",
        verbose_name="Ученик",
    )
    parent = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="parent_creation_record",
        verbose_name="Родитель",
    )
    student_username = models.CharField(
        max_length=150, default="", verbose_name="Имя пользователя ученика"
    )
    parent_username = models.CharField(
        max_length=150, default="", verbose_name="Имя пользователя родителя"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")

    class Meta:
        verbose_name = "Создание ученика тьютором"
        verbose_name_plural = "Создания учеников тьютором"
        ordering = ["-created_at"]


class TelegramLinkToken(models.Model):
    """
    Токен для привязки Telegram аккаунта к веб-аккаунту пользователя
    """

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="telegram_link_tokens",
        verbose_name="Пользователь",
    )
    token = models.CharField(max_length=256, unique=True, db_index=True, verbose_name="Токен")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    expires_at = models.DateTimeField(verbose_name="Истекает")
    is_used = models.BooleanField(default=False, verbose_name="Использован")
    used_at = models.DateTimeField(null=True, blank=True, verbose_name="Использован в")

    class Meta:
        verbose_name = "Токен привязки Telegram"
        verbose_name_plural = "Токены привязки Telegram"
        ordering = ["-created_at"]

    def __str__(self):
        return f"TelegramLinkToken({self.user.email}, used={self.is_used})"

    def set_token(self, plain_token: str) -> None:
        """
        Хешируем и сохраняем токен.

        Args:
            plain_token: Plaintext токен для хеширования (UUID или подобное)
        """
        from django.contrib.auth.hashers import make_password

        self.token = make_password(plain_token)

    def verify_token(self, plain_token: str) -> bool:
        """
        Проверяем что plain_token совпадает с хешированным токеном.

        Args:
            plain_token: Plaintext токен для проверки

        Returns:
            True если токен совпадает, False иначе
        """
        from django.contrib.auth.hashers import check_password

        return check_password(plain_token, self.token)

    def is_expired(self) -> bool:
        """Проверяет истек ли токен"""
        from django.utils import timezone

        return timezone.now() > self.expires_at


class UserProfileArchive(models.Model):
    """
    Archive of deleted user profiles for compliance and recovery.

    When a user changes roles, their old profile data is archived before deletion.
    This allows for compliance, audit trails, and potential data recovery.

    Fields:
        user: Reference to the User whose profile was archived
        old_role: The role being changed FROM (e.g., User.Role.STUDENT)
        archived_data: JSON object containing serialized profile fields
        archived_at: Timestamp when the profile was archived
    """

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="profile_archives",
        verbose_name="Пользователь",
    )

    old_role = models.CharField(
        max_length=20,
        choices=User.Role.choices,
        verbose_name="Старая роль",
    )

    archived_data = models.JSONField(
        default=dict,
        verbose_name="Архивированные данные профиля",
    )

    archived_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата архивирования",
    )

    class Meta:
        verbose_name = "Архив профиля пользователя"
        verbose_name_plural = "Архивы профилей пользователей"
        ordering = ["-archived_at"]
        indexes = [
            models.Index(fields=["user", "-archived_at"]),
            models.Index(fields=["old_role", "-archived_at"]),
        ]

    def __str__(self):
        return f"Archive: {self.user.email} ({self.old_role}) at {self.archived_at}"
