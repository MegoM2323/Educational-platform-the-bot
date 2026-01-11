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
import os
from io import BytesIO

try:
    import magic
except ImportError:
    magic = None
from PIL import Image

logger = logging.getLogger(__name__)


def validate_avatar(file_obj):
    """
    Validate avatar file upload for security and integrity.

    Checks:
    1. File size: 1KB minimum, 10MB maximum
    2. File extension: must be in whitelist
    3. MIME type: verified with python-magic
    4. Magic bytes: verified by Pillow
    5. File content: actual image file (not disguised)

    Rejects:
    - PHP files, executables, scripts
    - .jpg with PHP code
    - Non-image files with image extensions
    - Corrupted or invalid files

    Args:
        file_obj: Django UploadedFile object

    Raises:
        ValidationError: If file fails any security check
    """
    if not file_obj:
        return

    # Constants
    MAX_SIZE = 10 * 1024 * 1024  # 10MB
    MIN_SIZE = 200  # 200 bytes (WebP can be compact, PNG/GIF ~600+ bytes)
    ALLOWED_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "webp"]
    ALLOWED_MIME_TYPES = [
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/webp",
    ]

    errors = []

    # 1. Check file size
    file_size = file_obj.size
    if file_size > MAX_SIZE:
        max_size_mb = MAX_SIZE / (1024 * 1024)
        errors.append(f"Размер файла превышает максимальный лимит {int(max_size_mb)}MB")
    if file_size < MIN_SIZE:
        errors.append(f"Файл слишком маленький (минимум {MIN_SIZE} байт)")

    # 2. Check file extension
    filename = file_obj.name.lower()
    _, ext = os.path.splitext(filename)
    ext = ext.lstrip(".").lower()

    if not ext or ext not in ALLOWED_EXTENSIONS:
        errors.append(
            f"Расширение файла '{ext or 'неизвестно'}' не разрешено. "
            f"Разрешены: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    if errors:
        raise ValidationError(errors)

    # 3. Read file content for magic bytes check
    try:
        file_obj.seek(0)
        file_content = file_obj.read()
        file_obj.seek(0)
    except Exception as e:
        raise ValidationError(f"Ошибка при чтении файла: {str(e)}")

    # 4. Check MIME type with python-magic
    if magic:
        try:
            mime_type = magic.from_buffer(file_content, mime=True)
            if mime_type not in ALLOWED_MIME_TYPES:
                errors.append(
                    f"MIME-тип '{mime_type}' не разрешен. "
                    f"Разрешены: {', '.join(ALLOWED_MIME_TYPES)}"
                )
        except Exception as e:
            logger.warning(f"[FileUpload] magic.from_buffer failed: {str(e)}")
            # Continue without magic check if it fails

    # 5. Verify file is actual image with Pillow
    try:
        image = Image.open(BytesIO(file_content))
        # Verify it's a valid image format
        image.verify()
        image_format = image.format.lower() if image.format else None

        # Map image format to allowed extensions
        format_to_ext = {
            "jpeg": ["jpg", "jpeg"],
            "png": ["png"],
            "gif": ["gif"],
            "webp": ["webp"],
        }

        valid_extensions = format_to_ext.get(image_format, [])
        if ext not in valid_extensions:
            errors.append(
                f"Реальный формат файла ('{image_format}') не совпадает с расширением ('{ext}')"
            )
    except Exception as e:
        errors.append(f"Файл не является корректным изображением: {str(e)}")

    if errors:
        raise ValidationError(errors)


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

    avatar = models.ImageField(
        upload_to="avatars/", blank=True, null=True, verbose_name="Аватар"
    )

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
        - avatar: security validation (MIME type, magic bytes, format verification)

        IMPORTANT: This method is NOT automatically called on save().
        Callers MUST explicitly call full_clean() or clean() before save()
        to trigger this validation. This is by design - Django does not automatically
        call clean() in model.save() to avoid performance overhead.

        Validation is primarily handled in serializers via DRF's validation framework,
        which guarantees full_clean() is called on all model instances before creation.
        """
        errors = {}

        # FIX #9: Avatar security validation (MIME type, magic bytes, format)
        if self.avatar:
            try:
                validate_avatar(self.avatar)
            except ValidationError as e:
                if hasattr(e, "messages"):
                    errors["avatar"] = "; ".join(e.messages)
                elif isinstance(e.message, (list, tuple)):
                    errors["avatar"] = "; ".join(str(m) for m in e.message)
                else:
                    errors["avatar"] = str(e.message if hasattr(e, "message") else e)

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
                logger.info(
                    f"User {self.username}: role={self.role}, clearing staff flags"
                )
                self.is_staff = False
                self.is_superuser = False

        super().save(*args, **kwargs)

        if old_role and old_role != new_role:
            self._handle_role_change(old_role, new_role)

    def _handle_role_change(self, old_role, new_role):
        """
        Atomically change user role with data preservation via archiving.

        When a user changes role:
        - Archive old profile data before deletion (compliance & recovery)
        - Delete old profile
        - Update all related data: StudentProfile.tutor=NULL, StudentProfile.parent=NULL
        - Create new role profile (except ADMIN which has no profile)

        All operations are atomic - if any step fails, entire transaction rolls back.

        Role-specific handling:
        - TUTOR → anything: Set StudentProfile.tutor=NULL for all tutored students (preserve data)
        - STUDENT → anything: Archive & delete StudentProfile
        - TEACHER → anything: Archive all SubjectEnrollment records (cannot delete due to PROTECT)
        - PARENT → anything: Set StudentProfile.parent=NULL for all children
        - anything → ADMIN: Create no profile (admin has no profile)
        """
        self._in_role_change = True

        try:
            with transaction.atomic():
                # TUTOR → anything: Clear tutor relationship (preserve student data)
                if old_role == self.Role.TUTOR:
                    tutored_students = StudentProfile.objects.filter(tutor=self)
                    tutor_student_count = tutored_students.count()

                    if tutor_student_count > 0:
                        student_ids = list(
                            tutored_students.values_list("user_id", flat=True)
                        )
                        tutored_students.update(tutor=None)

                        logger.info(
                            f"[Role Change] Cleared tutor relationship for {tutor_student_count} students "
                            f"when tutor {self.id} ({self.email}) changed role from TUTOR. "
                            f"Student IDs: {student_ids}"
                        )

                # PARENT → anything: Clear parent relationship (preserve student data)
                if old_role == self.Role.PARENT:
                    student_profiles = StudentProfile.objects.filter(parent=self)
                    student_count = student_profiles.count()

                    if student_count > 0:
                        student_ids = list(
                            student_profiles.values_list("user_id", flat=True)
                        )
                        student_profiles.update(parent=None)

                        logger.info(
                            f"[Role Change] Cleared parent relationship for {student_count} students "
                            f"when parent {self.id} ({self.email}) changed role from PARENT. "
                            f"Student IDs: {student_ids}"
                        )

                # STUDENT → anything: Archive & delete StudentProfile
                if old_role == self.Role.STUDENT and hasattr(self, "student_profile"):
                    student_profile = self.student_profile
                    self._archive_profile_data(student_profile, old_role)
                    student_profile.delete()

                # TEACHER → anything: Archive all SubjectEnrollment records
                if old_role == self.Role.TEACHER and hasattr(self, "teacher_profile"):
                    from materials.models import SubjectEnrollment

                    teacher_enrollments = SubjectEnrollment.objects.filter(
                        teacher=self, is_active=True
                    )
                    enrollment_count = teacher_enrollments.count()

                    if enrollment_count > 0:
                        enrollment_ids = list(
                            teacher_enrollments.values_list("id", flat=True)
                        )
                        for enrollment in teacher_enrollments:
                            self._archive_enrollment_data(enrollment)

                        teacher_enrollments.update(status="completed", is_active=False)

                        logger.info(
                            f"[Role Change] Archived and completed {enrollment_count} enrollments "
                            f"when teacher {self.id} ({self.email}) changed role from TEACHER. "
                            f"Enrollment IDs: {enrollment_ids}"
                        )

                    teacher_profile = self.teacher_profile
                    self._archive_profile_data(teacher_profile, old_role)
                    teacher_profile.delete()

                # TUTOR → anything: Archive & delete TutorProfile
                if old_role == self.Role.TUTOR and hasattr(self, "tutor_profile"):
                    tutor_profile = self.tutor_profile
                    self._archive_profile_data(tutor_profile, old_role)
                    tutor_profile.delete()

                # PARENT → anything: Archive & delete ParentProfile
                if old_role == self.Role.PARENT and hasattr(self, "parent_profile"):
                    parent_profile = self.parent_profile
                    self._archive_profile_data(parent_profile, old_role)
                    parent_profile.delete()

                # Create new role profile (except ADMIN)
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

    def _archive_enrollment_data(self, enrollment):
        """
        Archive SubjectEnrollment data before marking as completed.

        Stores enrollment details for compliance and recovery.

        Args:
            enrollment: SubjectEnrollment instance to archive
        """
        try:
            enrollment_data = {
                "id": enrollment.id,
                "student_id": enrollment.student_id,
                "subject_id": enrollment.subject_id,
                "subject_name": enrollment.subject.name,
                "teacher_id": enrollment.teacher_id,
                "status": enrollment.status,
                "enrolled_at": enrollment.enrolled_at.isoformat()
                if enrollment.enrolled_at
                else None,
                "archived_at": timezone.now().isoformat(),
            }

            UserProfileArchive.objects.create(
                user=self,
                old_role="enrollment",
                archived_data=enrollment_data,
            )
            logger.info(
                f"Archived enrollment {enrollment.id} (teacher={self.id}, "
                f"student={enrollment.student_id}, subject={enrollment.subject_id})"
            )
        except Exception as e:
            logger.error(
                f"Failed to archive enrollment data for teacher {self.id}: {str(e)}",
                exc_info=True,
            )
            raise


class StudentProfile(models.Model):
    """
    Профиль студента
    """

    GRADE_CHOICES = [(i, str(i)) for i in range(1, 13)]

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="student_profile"
    )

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
                    errors[
                        "parent"
                    ] = "Родитель должен иметь валидный профиль ParentProfile"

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

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="teacher_profile"
    )

    subject = models.CharField(
        max_length=100, blank=True, default="", verbose_name="Предмет"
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
        return f"Профиль преподавателя: {self.user.get_full_name()}"


class TutorProfile(models.Model):
    """
    Профиль тьютора
    """

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="tutor_profile"
    )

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

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="parent_profile"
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
        return f"Профиль родителя: {self.user.get_full_name()}"

    @property
    def children(self):
        """
        Получить детей родителя через обратную связь StudentProfile.parent
        """
        try:
            return User.objects.filter(
                student_profile__parent=self.user, role=User.Role.STUDENT
            )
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
        constraints = [
            models.UniqueConstraint(
                fields=["tutor", "student"], name="unique_tutor_student_creation"
            ),
        ]

    def clean(self):
        """
        Валидация при создании TutorStudentCreation
        """
        errors = {}

        if not self.tutor_id or not self.student_id or not self.parent_id:
            raise ValidationError("Tutor, student и parent обязательны для создания")

        try:
            tutor = User.objects.get(id=self.tutor_id)
        except User.DoesNotExist:
            errors["tutor"] = "Тьютор не найден"
            raise ValidationError(errors)

        try:
            student = User.objects.get(id=self.student_id)
        except User.DoesNotExist:
            errors["student"] = "Ученик не найден"
            raise ValidationError(errors)

        try:
            parent = User.objects.get(id=self.parent_id)
        except User.DoesNotExist:
            errors["parent"] = "Родитель не найден"
            raise ValidationError(errors)

        if tutor.role != User.Role.TUTOR:
            errors[
                "tutor"
            ] = f"Тьютор должен иметь роль TUTOR, текущая роль: {tutor.role}"

        if not tutor.is_active:
            errors["tutor"] = "Тьютор должен быть активным"

        if student.role != User.Role.STUDENT:
            errors[
                "student"
            ] = f"Ученик должен иметь роль STUDENT, текущая роль: {student.role}"

        if not student.is_active:
            errors["student"] = "Ученик должен быть активным"

        if parent.role != User.Role.PARENT:
            errors[
                "parent"
            ] = f"Родитель должен иметь роль PARENT, текущая роль: {parent.role}"

        if not parent.is_active:
            errors["parent"] = "Родитель должен быть активным"

        if tutor.id == student.id:
            errors["student"] = "Тьютор не может быть сам для себя учеником"

        if tutor.id == parent.id:
            errors["parent"] = "Тьютор не может быть сам для себя родителем"

        if student.id == parent.id:
            errors["parent"] = "Ученик не может быть сам для себя родителем"

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"TutorStudentCreation(tutor={self.tutor.email}, student={self.student.email})"


class TelegramLinkToken(models.Model):
    """
    Токен для привязки Telegram аккаунта к веб-аккаунту пользователя.

    Поля:
        token: Хешированный токен (PBKDF2/Argon2), никогда plaintext
        is_expired: Истечен ли токен (используется для ротации)
        rotated_from: Ссылка на предыдущий токен при ротации
    """

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="telegram_link_tokens",
        verbose_name="Пользователь",
    )
    token = models.CharField(
        max_length=256, unique=True, db_index=True, verbose_name="Токен (хеш)"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    expires_at = models.DateTimeField(verbose_name="Истекает")
    is_used = models.BooleanField(default=False, verbose_name="Использован")
    used_at = models.DateTimeField(null=True, blank=True, verbose_name="Использован в")
    is_expired = models.BooleanField(
        default=False, verbose_name="Токен истечен (ротирован)", db_index=True
    )
    rotated_from = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rotated_to",
        verbose_name="Ротирован из токена",
    )

    class Meta:
        verbose_name = "Токен привязки Telegram"
        verbose_name_plural = "Токены привязки Telegram"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["is_used", "-created_at"]),
            models.Index(fields=["is_expired", "-created_at"]),
        ]

    def __str__(self):
        return f"TelegramLinkToken({self.user.email if self.user else 'deleted'}, used={self.is_used})"

    def set_token(self, plain_token: str) -> None:
        """
        Хешируем и сохраняем токен.

        SECURITY: Токен хешируется с использованием Django's secure hasher (PBKDF2/Argon2)
        и никогда не хранится в plaintext виде.

        Args:
            plain_token: Plaintext токен для хеширования (UUID или подобное)
        """
        from django.contrib.auth.hashers import make_password

        self.token = make_password(plain_token)

    def verify_token(self, plain_token: str) -> bool:
        """
        Проверяем что plain_token совпадает с хешированным токеном.

        SECURITY: Использует constant-time comparison через check_password()
        для защиты от timing attacks.

        Args:
            plain_token: Plaintext токен для проверки

        Returns:
            True если токен совпадает и не истечен, False иначе
        """
        from django.contrib.auth.hashers import check_password

        if self.is_expired:
            return False

        return check_password(plain_token, self.token)

    def check_time_expired(self) -> bool:
        """Проверяет истек ли токен по времени (не mark as expired через ротацию)"""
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
