import logging
import time
from typing import Optional, Union, Dict, Type, Any, List
from django.db import transaction, IntegrityError
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from django.core.validators import EmailValidator as DjangoEmailValidator

from .models import (
    User,
    StudentProfile,
    TeacherProfile,
    TutorProfile,
    ParentProfile,
    UserProfileArchive,
)

logger = logging.getLogger(__name__)


class PasswordValidator:
    """Centralized password validation service."""

    PASSWORD_REQUIREMENTS = (
        "Пароль должен содержать: "
        "минимум 8 символов, "
        "по крайней мере одну букву и одну цифру"
    )

    @staticmethod
    def validate(password: str, user: Optional[User] = None) -> List[str]:
        """
        Validate password and return list of errors.

        Args:
            password: Password to validate
            user: Optional User instance for contextual validation

        Returns:
            List of error messages. Empty list if password is valid.
        """
        errors = []
        try:
            validate_password(password, user=user)
        except ValidationError as e:
            errors = list(e.messages)
        return errors

    @staticmethod
    def is_valid(password: str, user: Optional[User] = None) -> bool:
        """
        Check if password is valid.

        Args:
            password: Password to check
            user: Optional User instance for contextual validation

        Returns:
            True if valid, False otherwise
        """
        return len(PasswordValidator.validate(password, user)) == 0

    @staticmethod
    def get_requirements() -> str:
        """Return password requirements string for display to user."""
        return PasswordValidator.PASSWORD_REQUIREMENTS


class EmailValidator:
    """
    Centralized email validation service with race condition protection.
    Ensures consistent validation logic across all serializers.
    """

    @staticmethod
    def validate_format(email: str) -> bool:
        """
        Validate email format using Django's EmailValidator.

        Args:
            email: Email address to validate

        Returns:
            True if valid, raises ValidationError if invalid

        Raises:
            ValidationError: If email format is invalid
        """
        if not email:
            raise ValidationError("Email обязателен")

        email = email.strip().lower()
        validator = DjangoEmailValidator()

        try:
            validator(email)
        except ValidationError:
            raise ValidationError("Невалидный формат email")

        return True

    @staticmethod
    def check_uniqueness(email: str, exclude_user: Optional[User] = None) -> bool:
        """
        Check email uniqueness with race condition protection.
        Uses select_for_update to prevent concurrent duplicate insertions.

        Args:
            email: Email address to check
            exclude_user: Optional user to exclude from uniqueness check (for updates)

        Returns:
            True if email is unique

        Raises:
            ValidationError: If email already exists
        """
        email = email.strip().lower()

        try:
            with transaction.atomic():
                query = User.objects.select_for_update().filter(email=email)

                if exclude_user:
                    query = query.exclude(id=exclude_user.id)

                if query.exists():
                    raise ValidationError("Пользователь с таким email уже существует")

        except IntegrityError as e:
            logger.error(
                f"[EmailValidator.check_uniqueness] Database integrity error for email={email}: {e}",
                exc_info=True,
            )
            raise ValidationError("Ошибка при проверке email. Попробуйте позже.")

        return True

    @staticmethod
    def normalize(email: str) -> str:
        """
        Normalize email: lowercase, trim spaces.

        Args:
            email: Raw email address

        Returns:
            Normalized email address
        """
        return email.strip().lower()


class RoleValidator:
    """Centralized service for role validation across the system."""

    @staticmethod
    def validate_role_assignment(
        user: User, expected_role: str, role_display_name: str
    ) -> None:
        """
        Validates that a user has the expected role and is active.

        Args:
            user: User instance to validate
            expected_role: Expected role (User.Role.TUTOR, User.Role.PARENT, etc.)
            role_display_name: Display name for error messages ('тьютор', 'родитель')

        Raises:
            ValidationError: If role doesn't match or user is inactive
        """
        if user.role != expected_role:
            raise ValidationError(
                f"{role_display_name.capitalize()} должен иметь роль '{role_display_name}', "
                f"текущая роль: {user.get_role_display()}"
            )
        if not user.is_active:
            raise ValidationError(
                f"{role_display_name.capitalize()} должен быть активным пользователем"
            )

    @staticmethod
    def validate_role_for_profile(role: str, profile_type: str) -> bool:
        """
        Checks that role matches the profile type.

        Args:
            role: Role value (STUDENT, TUTOR, PARENT, TEACHER)
            profile_type: Profile type class name (StudentProfile, TutorProfile, etc.)

        Returns:
            True if role matches profile type, False otherwise
        """
        role_profile_map = {
            User.Role.STUDENT: "StudentProfile",
            User.Role.TUTOR: "TutorProfile",
            User.Role.PARENT: "ParentProfile",
            User.Role.TEACHER: "TeacherProfile",
        }
        return role_profile_map.get(role) == profile_type

    @staticmethod
    def prevent_self_assignment(
        assigner: User, target: User, relation_type: str = "tutor"
    ) -> None:
        """
        Prevents self-assignment of relations (tutor, parent).

        Args:
            assigner: User making the assignment
            target: User being assigned
            relation_type: Type of relation ('tutor', 'родитель', etc.)

        Raises:
            ValidationError: If assigner tries to self-assign
        """
        if assigner.id == target.id:
            raise ValidationError(f"Не можно назначить {relation_type} самому себе")


class ProfileCreationService:
    """Centralized service for managing profile creation operations."""

    PROFILE_MODELS: Dict[
        Any, Type[Union[StudentProfile, TeacherProfile, TutorProfile, ParentProfile]]
    ] = {
        User.Role.STUDENT: StudentProfile,
        User.Role.TEACHER: TeacherProfile,
        User.Role.TUTOR: TutorProfile,
        User.Role.PARENT: ParentProfile,
    }

    @staticmethod
    def create_profile(
        user: User, role: Optional[str] = None
    ) -> Optional[Union[StudentProfile, TeacherProfile, TutorProfile, ParentProfile]]:
        """
        Create a profile for user based on their role.

        Args:
            user: User instance
            role: Optional role override (if not provided, uses user.role)

        Returns:
            Created profile instance or None on error

        Raises:
            ValidationError: If profile validation fails
        """
        profile_role = role or user.role

        if profile_role == User.Role.ADMIN:
            logger.debug(
                f"[ProfileCreationService] Skipping profile creation for admin user_id={user.id}"
            )
            return None

        profile_model = ProfileCreationService.PROFILE_MODELS.get(profile_role)
        if not profile_model:
            logger.warning(
                f"[ProfileCreationService] Unknown role for profile creation: {profile_role}, user_id={user.id}"
            )
            return None

        try:
            with transaction.atomic():
                profile = profile_model(user=user)
                profile.full_clean()
                profile.save()

                logger.info(
                    f"[ProfileCreationService] Created {profile_model.__name__} for user_id={user.id}, "
                    f"email={user.email}, role={profile_role}"
                )
                return profile

        except ValidationError as e:
            logger.error(
                f"[ProfileCreationService] Validation error creating {profile_model.__name__} "
                f"for user_id={user.id}: {e}",
                exc_info=True,
            )
            raise
        except Exception as e:
            logger.error(
                f"[ProfileCreationService] Error creating {profile_model.__name__} for user_id={user.id}: {e}",
                exc_info=True,
            )
            raise

    @staticmethod
    def ensure_profile_exists(
        user: User,
    ) -> Optional[Union[StudentProfile, TeacherProfile, TutorProfile, ParentProfile]]:
        """
        Guarantee that a profile exists for user, creating if needed.

        Uses get_or_create with retry logic for race condition handling in concurrent scenarios.
        All operations are atomic - if validation fails, nothing is persisted.

        Args:
            user: User instance

        Returns:
            Profile instance (existing or newly created)

        Raises:
            Exception: After max retries, if profile creation keeps failing
        """
        profile_role = user.role

        if profile_role == User.Role.ADMIN:
            return None

        profile_model = ProfileCreationService.PROFILE_MODELS.get(profile_role)
        if not profile_model:
            logger.warning(
                f"[ProfileCreationService.ensure_profile_exists] Unknown role: {profile_role}, user_id={user.id}"
            )
            return None

        max_retries = 3
        retry_delay_ms = 100

        for attempt in range(max_retries):
            try:
                with transaction.atomic():
                    profile, created = profile_model.objects.get_or_create(user=user)

                    if created:
                        profile.full_clean()
                        profile.save()
                        logger.info(
                            f"[ProfileCreationService.ensure_profile_exists] Created {profile_model.__name__} "
                            f"for user_id={user.id}, email={user.email}"
                        )
                    else:
                        logger.debug(
                            f"[ProfileCreationService.ensure_profile_exists] {profile_model.__name__} "
                            f"already exists for user_id={user.id}"
                        )

                    return profile

            except IntegrityError as e:
                if attempt < max_retries - 1:
                    logger.info(
                        f"[ProfileCreationService.ensure_profile_exists] Race condition creating "
                        f"{profile_model.__name__} for user_id={user.id}, attempt {attempt + 1}/{max_retries}, "
                        f"retrying..."
                    )
                    time.sleep(retry_delay_ms / 1000.0)
                else:
                    logger.warning(
                        f"[ProfileCreationService.ensure_profile_exists] Failed to create "
                        f"{profile_model.__name__} for user_id={user.id} after {max_retries} attempts: {e}"
                    )
                    raise

            except ValidationError as e:
                logger.error(
                    f"[ProfileCreationService.ensure_profile_exists] Validation error for {profile_model.__name__} "
                    f"user_id={user.id}: {e}",
                    exc_info=True,
                )
                raise

            except Exception as e:
                logger.error(
                    f"[ProfileCreationService.ensure_profile_exists] Unexpected error creating "
                    f"{profile_model.__name__} for user_id={user.id}: {e}",
                    exc_info=True,
                )
                raise

        return None

    @staticmethod
    def delete_profile(user: User) -> None:
        """
        Archive and delete a user's profile.

        When a profile is deleted, data is archived in UserProfileArchive for compliance.
        All operations are atomic - if archiving fails, deletion is rolled back.

        Args:
            user: User instance

        Raises:
            Exception: If archiving or deletion fails
        """
        profile_role = user.role
        profile_model = ProfileCreationService.PROFILE_MODELS.get(profile_role)

        if not profile_model:
            logger.debug(
                f"[ProfileCreationService.delete_profile] No profile model for role {profile_role}, user_id={user.id}"
            )
            return

        try:
            with transaction.atomic():
                try:
                    profile = profile_model.objects.get(user=user)
                except profile_model.DoesNotExist:
                    logger.debug(
                        f"[ProfileCreationService.delete_profile] {profile_model.__name__} not found "
                        f"for user_id={user.id}"
                    )
                    return

                ProfileCreationService._archive_profile(profile, profile_role)
                profile.delete()

                logger.info(
                    f"[ProfileCreationService.delete_profile] Deleted {profile_model.__name__} "
                    f"for user_id={user.id}, email={user.email}"
                )

        except Exception as e:
            logger.error(
                f"[ProfileCreationService.delete_profile] Error deleting profile for user_id={user.id}: {e}",
                exc_info=True,
            )
            raise

    @staticmethod
    def bulk_create_users_with_profiles(
        users_data: List[Dict[str, Any]]
    ) -> tuple:
        """
        Create multiple users with their profiles atomically.

        Ensures that for bulk_create operations, profiles are created explicitly
        since bulk_create() does not trigger signals.

        Args:
            users_data: List of dicts with user creation data.
                       Each dict should contain: email, password, role, and optional profile fields

        Returns:
            Tuple of (created_users, created_profiles)

        Raises:
            ValidationError: If any user or profile validation fails
            IntegrityError: If database constraints are violated
        """
        created_users = []
        created_profiles = []

        try:
            with transaction.atomic():
                users_to_create = []

                for user_data in users_data:
                    email = user_data.get("email", "")
                    username = email.split("@")[0] if email else ""

                    user = User(
                        email=email,
                        username=username,
                        first_name=user_data.get("first_name", ""),
                        last_name=user_data.get("last_name", ""),
                        role=user_data.get("role", User.Role.STUDENT),
                        is_active=user_data.get("is_active", True),
                        is_staff=user_data.get("is_staff", False),
                    )

                    if user_data.get("password"):
                        user.set_password(user_data["password"])

                    user.full_clean()
                    users_to_create.append(user)

                created_users = User.objects.bulk_create(users_to_create)

                logger.debug(
                    f"[ProfileCreationService.bulk_create_users_with_profiles] Created {len(created_users)} users via bulk_create"
                )

                profiles_to_create = []

                for user in created_users:
                    profile_model = ProfileCreationService.PROFILE_MODELS.get(user.role)

                    if not profile_model:
                        logger.warning(
                            f"[ProfileCreationService.bulk_create_users_with_profiles] Skipping profile creation for unknown role {user.role}, user_id={user.id}"
                        )
                        continue

                    if user.role == User.Role.ADMIN:
                        logger.debug(
                            f"[ProfileCreationService.bulk_create_users_with_profiles] Skipping profile creation for admin user_id={user.id}"
                        )
                        continue

                    profile = profile_model(user=user)
                    profile.full_clean()
                    profiles_to_create.append(profile)

                if profiles_to_create:
                    created_profiles = StudentProfile.objects.bulk_create(
                        [p for p in profiles_to_create if isinstance(p, StudentProfile)],
                        ignore_conflicts=False,
                    )
                    created_profiles += TeacherProfile.objects.bulk_create(
                        [p for p in profiles_to_create if isinstance(p, TeacherProfile)],
                        ignore_conflicts=False,
                    )
                    created_profiles += TutorProfile.objects.bulk_create(
                        [p for p in profiles_to_create if isinstance(p, TutorProfile)],
                        ignore_conflicts=False,
                    )
                    created_profiles += ParentProfile.objects.bulk_create(
                        [p for p in profiles_to_create if isinstance(p, ParentProfile)],
                        ignore_conflicts=False,
                    )

                logger.info(
                    f"[ProfileCreationService.bulk_create_users_with_profiles] Created {len(created_users)} users and {len(created_profiles)} profiles atomically"
                )

                return created_users, created_profiles

        except ValidationError as e:
            logger.error(
                f"[ProfileCreationService.bulk_create_users_with_profiles] Validation error: {e}",
                exc_info=True,
            )
            raise

        except IntegrityError as e:
            logger.error(
                f"[ProfileCreationService.bulk_create_users_with_profiles] Database integrity error: {e}",
                exc_info=True,
            )
            raise

        except Exception as e:
            logger.error(
                f"[ProfileCreationService.bulk_create_users_with_profiles] Unexpected error: {e}",
                exc_info=True,
            )
            raise

    @staticmethod
    def _archive_profile(
        profile: Union[StudentProfile, TeacherProfile, TutorProfile, ParentProfile],
        role: str,
    ) -> None:
        """
        Archive profile data before deletion for compliance.

        Args:
            profile: Profile instance to archive
            role: Role type (User.Role.STUDENT, etc.)

        Raises:
            Exception: If archiving fails
        """
        try:
            from django.utils import timezone

            profile_data: Dict[str, Any] = {
                "id": profile.id,
                "user_id": profile.user_id,
                "role": role,
                "archived_at": timezone.now().isoformat(),
            }

            for field in profile._meta.fields:
                if field.name not in ["id", "user"]:
                    value = getattr(profile, field.name, None)
                    if isinstance(value, (str, int, float, bool, type(None))):
                        profile_data[field.name] = value

            UserProfileArchive.objects.create(
                user=profile.user, old_role=role, archived_data=profile_data
            )

            logger.info(
                f"[ProfileCreationService._archive_profile] Archived {role} profile for user_id={profile.user.id}"
            )

        except Exception as e:
            logger.error(
                f"[ProfileCreationService._archive_profile] Failed to archive profile for user_id={profile.user.id}: {e}",
                exc_info=True,
            )
            raise
