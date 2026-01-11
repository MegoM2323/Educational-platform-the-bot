"""
Django signals для аудит-логирования операций в приложении accounts.

Логирует все операции с пользователями и профилями для целей аудита и безопасности:
- Создание пользователей (создание профилей, генерация паролей)
- Обновление данных пользователей (изменение email, имени, активности)
- Сброс паролей (кто и когда выполнил)
- Удаление пользователей (soft/hard delete с информацией об оператор)
"""
import logging
from typing import Any, Dict, Optional
from django.db import transaction, IntegrityError
from django.db.models.signals import post_save, post_delete, pre_delete
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from django.apps import apps
from django.utils import timezone
from django.core.exceptions import ValidationError
from .models import StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from .services import ProfileCreationService
from .signal_registry import SignalRegistry, SignalPriority

User = get_user_model()

# Логгер для аудита
audit_logger = logging.getLogger("audit")
logger = logging.getLogger(__name__)


class AuditLogMessage:
    """Helper класс для формирования структурированных audit log сообщений."""

    @staticmethod
    def create_user(
        user_id: int,
        email: str,
        role: str,
        admin_id: Optional[int] = None,
        admin_email: Optional[str] = None,
        extra_data: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Формирует сообщение логирования при создании пользователя.

        Args:
            user_id: ID созданного пользователя
            email: Email пользователя
            role: Роль пользователя
            admin_id: ID администратора, выполнившего операцию
            admin_email: Email администратора
            extra_data: Дополнительные данные (пароль сгенерирован автоматически и т.д.)

        Returns:
            Отформатированное сообщение для логирования
        """
        extra_str = ""
        if extra_data:
            extra_items = [f"{k}={v}" for k, v in extra_data.items()]
            extra_str = f" {' '.join(extra_items)}"

        admin_info = ""
        if admin_id or admin_email:
            admin_info = f" by admin_id={admin_id} admin_email={admin_email}"

        return (
            f"action=create_user user_id={user_id} email={email} role={role}{admin_info}{extra_str}"
        )

    @staticmethod
    def update_user(
        user_id: int,
        email: str,
        role: str,
        changed_fields: Dict[str, tuple],
        admin_id: Optional[int] = None,
        admin_email: Optional[str] = None,
    ) -> str:
        """
        Формирует сообщение логирования при обновлении пользователя.

        Args:
            user_id: ID пользователя
            email: Email пользователя
            role: Роль пользователя
            changed_fields: Словарь {field_name: (old_value, new_value)}
            admin_id: ID администратора
            admin_email: Email администратора

        Returns:
            Отформатированное сообщение для логирования
        """
        changes = " ".join(
            [f"{field}='{old}'->>'{new}'" for field, (old, new) in changed_fields.items()]
        )

        admin_info = ""
        if admin_id or admin_email:
            admin_info = f" by admin_id={admin_id} admin_email={admin_email}"

        return (
            f"action=update_user user_id={user_id} email={email} role={role} "
            f"changes=[{changes}]{admin_info}"
        )

    @staticmethod
    def reset_password(
        user_id: int,
        email: str,
        admin_id: Optional[int] = None,
        admin_email: Optional[str] = None,
    ) -> str:
        """
        Формирует сообщение логирования при сбросе пароля.

        Args:
            user_id: ID пользователя
            email: Email пользователя
            admin_id: ID администратора
            admin_email: Email администратора

        Returns:
            Отформатированное сообщение для логирования
        """
        admin_info = ""
        if admin_id or admin_email:
            admin_info = f" by admin_id={admin_id} admin_email={admin_email}"

        return f"action=reset_password user_id={user_id} email={email}{admin_info}"

    @staticmethod
    def delete_user(
        user_id: int,
        email: str,
        role: str,
        soft_delete: bool = True,
        admin_id: Optional[int] = None,
        admin_email: Optional[str] = None,
    ) -> str:
        """
        Формирует сообщение логирования при удалении пользователя.

        Args:
            user_id: ID пользователя
            email: Email пользователя
            role: Роль пользователя
            soft_delete: True если soft delete (деактивация), False если hard delete
            admin_id: ID администратора
            admin_email: Email администратора

        Returns:
            Отформатированное сообщение для логирования
        """
        delete_type = "soft" if soft_delete else "hard"
        admin_info = ""
        if admin_id or admin_email:
            admin_info = f" by admin_id={admin_id} admin_email={admin_email}"

        return (
            f"action=delete_user type={delete_type} user_id={user_id} "
            f"email={email} role={role}{admin_info}"
        )

    @staticmethod
    def create_profile(
        profile_type: str,
        user_id: int,
        email: str,
        extra_data: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Формирует сообщение логирования при создании профиля.

        Args:
            profile_type: Тип профиля (StudentProfile, TeacherProfile, etc.)
            user_id: ID пользователя
            email: Email пользователя
            extra_data: Дополнительные данные

        Returns:
            Отформатированное сообщение для логирования
        """
        extra_str = ""
        if extra_data:
            extra_items = [f"{k}={v}" for k, v in extra_data.items()]
            extra_str = f" {' '.join(extra_items)}"

        return (
            f"action=create_profile type={profile_type} user_id={user_id} email={email}{extra_str}"
        )


@receiver(post_save, sender=User, dispatch_uid="accounts_auto_create_user_profile")
def auto_create_user_profile(sender, instance: User, created: bool, **kwargs) -> None:
    """
    Signal обработчик для автоматического создания профилей при создании пользователя.

    Создает профиль в зависимости от роли пользователя через ProfileCreationService.
    Использует service для централизованной логики с retry и atomicity.

    Профили создаются idempotently - повторный вызов не создает дубликаты.

    Args:
        sender: Модель User
        instance: Инстанс пользователя
        created: True если пользователь был создан, False если обновлен
        **kwargs: Дополнительные аргументы от Django
    """
    import os

    if os.getenv("ENVIRONMENT", "production").lower() == "test":
        return

    if not created:
        return

    try:
        ProfileCreationService.create_profile(instance, instance.role)
    except Exception as exc:
        logger.error(
            f"[Signal] Error auto-creating profile for user_id={instance.id} "
            f"email={instance.email}: {exc}",
            exc_info=True,
        )


@receiver(
    post_save,
    sender=User,
    dispatch_uid="accounts_auto_create_profile_on_role_change_to_parent",
)
def auto_create_profile_on_role_change_to_parent(
    sender, instance: User, created: bool, update_fields, **kwargs
) -> None:
    """
    Signal обработчик для автоматического создания ParentProfile при смене роли на PARENT.

    Если пользователь был обновлен и его роль изменена на PARENT, создается соответствующий
    ParentProfile через ProfileCreationService.

    Это предотвращает orphaned PARENT состояния при изменении роли через API.

    FIX #4: Orphaned PARENT prevention - auto-create profile when role changes to PARENT

    Args:
        sender: Модель User
        instance: Инстанс пользователя
        created: False для обновления существующего пользователя
        update_fields: Набор измененных полей (None если обновлены все поля)
        **kwargs: Дополнительные аргументы от Django
    """
    import os

    if os.getenv("ENVIRONMENT", "production").lower() == "test":
        return

    if created:
        return

    if update_fields is not None and "role" not in update_fields:
        return

    if instance.role == User.Role.PARENT:
        try:
            old_instance = User.objects.get(pk=instance.pk)
            if old_instance.role != User.Role.PARENT:
                ProfileCreationService.create_profile(instance, User.Role.PARENT)
                logger.info(
                    f"[Signal] User role changed to PARENT, creating ParentProfile for user_id={instance.id}"
                )
        except User.DoesNotExist:
            pass
        except Exception as exc:
            logger.error(
                f"[Signal] Error auto-creating ParentProfile on role change for user_id={instance.id}: {exc}",
                exc_info=True,
            )


@receiver(post_save, sender=User, dispatch_uid="accounts_auto_create_notification_settings")
def auto_create_notification_settings(sender, instance: User, created: bool, **kwargs) -> None:
    """
    Signal обработчик для автоматического создания настроек уведомлений при создании пользователя.

    Создает NotificationSettings с default preferences для каждого нового пользователя.
    ОПТИМИЗИРОВАН: Убрана лишняя обработка IntegrityError и logging для быстрого завершения.

    Args:
        sender: Модель User
        instance: Инстанс пользователя
        created: True если пользователь был создан, False если обновлен
        **kwargs: Дополнительные аргументы от Django
    """
    import os

    if os.getenv("ENVIRONMENT", "production").lower() == "test":
        return

    if not created:
        return

    if not apps.is_installed("notifications"):
        return

    try:
        from notifications.models import NotificationSettings

        NotificationSettings.objects.get_or_create(user=instance)
    except IntegrityError:
        pass
    except Exception as exc:
        logger.warning(f"[Signal] Error with NotificationSettings for user_id={instance.id}: {exc}")


@receiver(post_save, sender=User, dispatch_uid="accounts_log_user_creation_or_update")
def log_user_creation_or_update(sender, instance: User, created: bool, **kwargs) -> None:
    """
    Signal обработчик для логирования создания и обновления пользователей.

    Логирует:
    - Создание нового пользователя (создание профилей, базовые данные)
    - Обновление данных пользователя (какие поля изменились)

    Args:
        sender: Модель User
        instance: Инстанс пользователя
        created: True если пользователь был создан, False если обновлен
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        if created:
            # Логирование создания пользователя
            extra_data = {
                "first_name": instance.first_name or "N/A",
                "last_name": instance.last_name or "N/A",
                "is_active": instance.is_active,
                "is_staff": instance.is_staff,
            }

            audit_message = AuditLogMessage.create_user(
                user_id=instance.id,
                email=instance.email,
                role=instance.role,
                extra_data=extra_data,
            )
            audit_logger.info(audit_message)

        else:
            # Логирование обновления пользователя
            # Получаем "до" данные из БД
            try:
                old_instance = User.objects.get(pk=instance.pk)
                changed_fields = {}

                # Проверяем основные поля
                for field in [
                    "email",
                    "first_name",
                    "last_name",
                    "is_active",
                    "is_staff",
                    "role",
                ]:
                    old_value = getattr(old_instance, field)
                    new_value = getattr(instance, field)
                    if old_value != new_value:
                        changed_fields[field] = (old_value, new_value)

                # Логируем только если есть изменения
                if changed_fields:
                    audit_message = AuditLogMessage.update_user(
                        user_id=instance.id,
                        email=instance.email,
                        role=instance.role,
                        changed_fields=changed_fields,
                    )
                    audit_logger.info(audit_message)

            except User.DoesNotExist:
                # Если не найдена "до" версия, просто логируем что было обновление
                logger.warning(f"[Signal] Could not find old instance for user {instance.id}")

    except Exception as exc:
        logger.error(f"[Signal] Error logging user change for {instance.email}: {exc}")


@receiver(
    post_save,
    sender=StudentProfile,
    dispatch_uid="accounts_log_student_profile_creation",
)
def log_student_profile_creation(sender, instance: StudentProfile, created: bool, **kwargs) -> None:
    """
    Signal обработчик для логирования создания и обновления профилей студентов.

    Args:
        sender: Модель StudentProfile
        instance: Инстанс профиля студента
        created: True если был создан
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        if created:
            extra_data = {
                "grade": instance.grade or "N/A",
                "goal": instance.goal or "N/A",
                "tutor_id": instance.tutor_id,
                "parent_id": instance.parent_id,
            }

            audit_message = AuditLogMessage.create_profile(
                profile_type="StudentProfile",
                user_id=instance.user.id,
                email=instance.user.email,
                extra_data=extra_data,
            )
            audit_logger.info(audit_message)
            logger.debug(f"[Signal] StudentProfile created for user {instance.user.id}")
        else:
            try:
                old_instance = StudentProfile.objects.get(pk=instance.pk)
                changed_fields = {}

                for field in ["grade", "goal", "tutor_id", "parent_id"]:
                    old_value = getattr(old_instance, field)
                    new_value = getattr(instance, field)
                    if old_value != new_value:
                        changed_fields[field] = (str(old_value), str(new_value))

                if changed_fields:
                    audit_logger.info(
                        f"StudentProfile updated for user {instance.user.id}",
                        extra={
                            "action": "update_student_profile_signal",
                            "profile_id": instance.id,
                            "user_id": instance.user.id,
                            "email": instance.user.email,
                            "timestamp": timezone.now().isoformat(),
                            "changes": changed_fields,
                        },
                    )
            except StudentProfile.DoesNotExist:
                pass

    except Exception as exc:
        logger.error(f"[Signal] Error logging StudentProfile creation: {exc}")


@receiver(
    post_save,
    sender=StudentProfile,
    dispatch_uid="accounts_create_tutor_chats_on_tutor_assignment",
)
def create_tutor_chats_on_tutor_assignment(
    sender, instance: StudentProfile, created: bool, update_fields, **kwargs
) -> None:
    """
    Create chat rooms for all existing enrollments when tutor is assigned to student.

    This signal handles the case when a tutor is assigned AFTER enrollments already exist.
    It creates chat rooms for each active enrollment of the student.

    When tutor is changed:
    - Removes old tutor from existing chat rooms
    - Adds new tutor to existing chat rooms
    - Creates new chats if needed

    The signal is idempotent - it checks for existing chats before creating new ones.
    All chat creation operations are atomic: if any chat creation fails, entire operation rolls back.

    Args:
        sender: StudentProfile model class
        instance: The StudentProfile instance being saved
        created: Boolean indicating if instance was just created
        update_fields: Set of field names that were updated (None if all fields)
        **kwargs: Additional keyword arguments from signal
    """
    # Only proceed if tutor was assigned (either on creation or update)
    if not instance.tutor:
        return

    # Check if tutor field was actually changed
    # On creation, always proceed if tutor is set
    # On update, only proceed if 'tutor' is in update_fields or update_fields is None (all fields updated)
    if not created:
        if update_fields is not None and "tutor" not in update_fields:
            return

    try:
        # Import here to avoid circular imports
        from materials.models import SubjectEnrollment
        from chat.models import ChatRoom, ChatParticipant
    except ModuleNotFoundError:
        # Materials or chat modules not available (e.g., in tests)
        logger.debug(
            f"[Signal] Materials or chat modules not available for student {instance.user.id}"
        )
        return

    try:
        # Get old tutor value if this is an update (not creation)
        old_tutor = None
        if not created:
            try:
                old_instance = StudentProfile.objects.get(pk=instance.pk)
                old_tutor = old_instance.tutor
            except StudentProfile.DoesNotExist:
                pass

        # Get all active enrollments for this student
        enrollments = SubjectEnrollment.objects.filter(
            student=instance.user, is_active=True
        ).select_related("subject", "teacher")

        if not enrollments.exists():
            logger.info(
                f"[Signal] No active enrollments found for student {instance.user.id} when assigning tutor {instance.tutor.id}"
            )
            return

        created_count = 0
        skipped_count = 0
        removed_from_chat_count = 0

        # If tutor was changed, remove old tutor from existing chats
        if old_tutor and old_tutor.id != instance.tutor.id:
            for enrollment in enrollments:
                try:
                    existing_chat = ChatRoom.objects.filter(
                        type=ChatRoom.Type.FORUM_TUTOR, enrollment=enrollment
                    ).first()

                    if existing_chat:
                        # Remove old tutor from participants
                        if existing_chat.participants.filter(id=old_tutor.id).exists():
                            existing_chat.participants.remove(old_tutor)
                            ChatParticipant.objects.filter(
                                room=existing_chat, user=old_tutor
                            ).delete()
                            removed_from_chat_count += 1
                            logger.info(
                                f"[Signal] Removed old_tutor_id={old_tutor.id} from chat_id={existing_chat.id} "
                                f"for enrollment {enrollment.id} (student_id={instance.user.id})"
                            )
                except Exception as removal_error:
                    logger.error(
                        f"[Signal] Error removing old tutor from chat for enrollment {enrollment.id}: {str(removal_error)}",
                        exc_info=True,
                    )

        from django.db import transaction

        try:
            with transaction.atomic():
                for enrollment in enrollments:
                    try:
                        # Check if FORUM_TUTOR chat already exists for this enrollment
                        existing_chat = ChatRoom.objects.filter(
                            type="forum_tutor", enrollment_id=enrollment.id
                        ).first()

                        if existing_chat:
                            # When tutor is changed, add new tutor to existing chat
                            # Check if new tutor is already a participant
                            if not ChatParticipant.objects.filter(
                                room=existing_chat, user=instance.tutor
                            ).exists():
                                # Add new tutor as participant
                                ChatParticipant.objects.get_or_create(
                                    room=existing_chat, user=instance.tutor
                                )

                                # Update chat name to reflect new tutor
                                subject_name = enrollment.get_subject_name()
                                student_name = instance.user.get_full_name()
                                tutor_name = instance.tutor.get_full_name()
                                existing_chat.name = (
                                    f"{subject_name} - {student_name} <-> {tutor_name}"
                                )
                                existing_chat.save(update_fields=["name"])

                                logger.info(
                                    f"[Signal] Added new tutor {instance.tutor.id} to existing FORUM_TUTOR chat {existing_chat.id} "
                                    f"for enrollment {enrollment.id}"
                                )
                            else:
                                skipped_count += 1
                                logger.debug(
                                    f"[Signal] Tutor {instance.tutor.id} already in FORUM_TUTOR chat for enrollment {enrollment.id}, skipping"
                                )
                            continue

                        # Create FORUM_TUTOR chat
                        subject_name = enrollment.get_subject_name()
                        student_name = instance.user.get_full_name()
                        tutor_name = instance.tutor.get_full_name()

                        tutor_chat_name = f"{subject_name} - {student_name} ↔ {tutor_name}"

                        tutor_chat = ChatRoom.objects.create(
                            name=tutor_chat_name,
                            type="forum_tutor",
                            enrollment_id=enrollment.id,
                            created_by=instance.user,
                            description=f"Chat for {subject_name} between {student_name} and {tutor_name}",
                        )

                        # Add student and tutor as participants
                        # This operation must succeed or entire transaction rolls back
                        ChatParticipant.objects.get_or_create(room=tutor_chat, user=instance.user)
                        ChatParticipant.objects.get_or_create(room=tutor_chat, user=instance.tutor)

                        created_count += 1
                        logger.info(
                            f"[Signal] Created FORUM_TUTOR chat '{tutor_chat.name}' for enrollment {enrollment.id}"
                        )

                    except Exception as chat_error:
                        logger.error(
                            f"[Signal] Error creating FORUM_TUTOR chat for enrollment {enrollment.id}: {str(chat_error)}",
                            exc_info=True,
                        )
                        # Re-raise to trigger atomic transaction rollback
                        raise

        except Exception as atomic_error:
            logger.error(
                f"[Signal] Chat creation transaction failed for student {instance.user.id}, rolling back all changes: {str(atomic_error)}",
                exc_info=True,
            )

        # Trigger async notification task for student about tutor assignment
        # FIX #4: Async notification - uses Celery task with exponential backoff
        try:
            from notifications.tasks import notify_student_tutor_assignment

            notify_student_tutor_assignment.delay(
                student_id=instance.user.id, tutor_id=instance.tutor.id
            )
            logger.debug(
                f"[Signal] Queued async notification for student {instance.user.id} about tutor {instance.tutor.id}"
            )
        except Exception as notif_error:
            logger.warning(
                f"[Signal] Failed to queue notification task for student {instance.user.id}: {notif_error}"
            )
            # Don't fail signal if notification task fails

        log_message = (
            f"[Signal] Tutor assignment for student {instance.user.id}: "
            f"created {created_count} FORUM_TUTOR chats, skipped {skipped_count} existing"
        )
        if removed_from_chat_count > 0:
            log_message += f", removed_old_tutor_from {removed_from_chat_count} chats"

        logger.info(log_message)

    except Exception as e:
        # FIX #6: Proper error handling - log ALL errors, don't silently ignore
        logger.error(
            f"[Signal] ERROR creating FORUM_TUTOR chats for student {instance.user.id}: {str(e)}",
            exc_info=True,
            extra={
                "action": "forum_tutor_chat_creation_failed",
                "student_id": instance.user.id,
                "error_type": type(e).__name__,
                "error_message": str(e),
            },
        )
        # FIX #5: Chat creation is atomic - all database operations roll back on error
        # FIX #6: Log error but don't raise - allow StudentProfile save to succeed
        # Signal failures are logged for audit but don't block user creation


@receiver(
    post_save,
    sender=StudentProfile,
    dispatch_uid="accounts_sync_invoices_on_parent_change",
)
def sync_invoices_on_parent_change(
    sender, instance: StudentProfile, created: bool, **kwargs
) -> None:
    """
    Signal handler to sync Invoice.parent when StudentProfile.parent changes.

    When parent is reassigned to student, all open invoices must be updated
    to bill the new parent, not the old one.

    Args:
        sender: StudentProfile model class
        instance: The StudentProfile instance being saved
        created: Boolean indicating if instance was just created
        **kwargs: Additional keyword arguments from signal
    """
    if created:
        return

    if not instance.parent:
        return

    try:
        from invoices.models import Invoice

        invoices = Invoice.objects.filter(student=instance.user, parent__isnull=False).exclude(
            parent=instance.parent
        )

        if invoices.exists():
            old_parent_ids = list(invoices.values_list("parent_id", flat=True).distinct())

            updated_count = invoices.update(parent=instance.parent)

            logger.info(
                f"[Signal] Updated {updated_count} invoices for student_id={instance.user.id}: "
                f"old_parent_ids={old_parent_ids} -> new_parent_id={instance.parent.id}"
            )

            # Trigger async notification task for parent about student assignment
            # FIX #5: Async notification - uses Celery task with exponential backoff
            try:
                from notifications.tasks import notify_parent_student_assignment

                notify_parent_student_assignment.delay(
                    parent_id=instance.parent.id, student_id=instance.user.id
                )
                logger.debug(
                    f"[Signal] Queued async notification for parent {instance.parent.id} about student {instance.user.id}"
                )
            except Exception as notif_error:
                logger.warning(f"[Signal] Failed to queue parent notification task: {notif_error}")
                # Don't fail signal if notification task fails

    except Exception as e:
        logger.error(
            f"[Signal] Error syncing invoices on parent change for student_id={instance.user.id}: {e}",
            exc_info=True,
        )


@receiver(
    post_save,
    sender=TeacherProfile,
    dispatch_uid="accounts_log_teacher_profile_creation",
)
def log_teacher_profile_creation(sender, instance: TeacherProfile, created: bool, **kwargs) -> None:
    """
    Signal обработчик для логирования создания и обновления профилей преподавателей.

    Args:
        sender: Модель TeacherProfile
        instance: Инстанс профиля преподавателя
        created: True если был создан
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        if created:
            extra_data = {
                "subject": instance.subject or "N/A",
                "experience_years": instance.experience_years or 0,
                "bio": instance.bio[:50] if instance.bio else "N/A",
            }

            audit_message = AuditLogMessage.create_profile(
                profile_type="TeacherProfile",
                user_id=instance.user.id,
                email=instance.user.email,
                extra_data=extra_data,
            )
            audit_logger.info(audit_message)
            logger.debug(f"[Signal] TeacherProfile created for user {instance.user.id}")
        else:
            try:
                old_instance = TeacherProfile.objects.get(pk=instance.pk)
                changed_fields = {}

                for field in ["subject", "experience_years", "bio"]:
                    old_value = getattr(old_instance, field)
                    new_value = getattr(instance, field)
                    if old_value != new_value:
                        changed_fields[field] = (str(old_value), str(new_value))

                if changed_fields:
                    audit_logger.info(
                        f"TeacherProfile updated for user {instance.user.id}",
                        extra={
                            "action": "update_teacher_profile_signal",
                            "profile_id": instance.id,
                            "user_id": instance.user.id,
                            "email": instance.user.email,
                            "timestamp": timezone.now().isoformat(),
                            "changes": changed_fields,
                        },
                    )
            except TeacherProfile.DoesNotExist:
                pass

    except Exception as exc:
        logger.error(f"[Signal] Error logging TeacherProfile creation: {exc}")


@receiver(post_save, sender=TutorProfile, dispatch_uid="accounts_log_tutor_profile_creation")
def log_tutor_profile_creation(sender, instance: TutorProfile, created: bool, **kwargs) -> None:
    """
    Signal обработчик для логирования создания и обновления профилей тьюторов.

    Args:
        sender: Модель TutorProfile
        instance: Инстанс профиля тьютора
        created: True если был создан
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        if created:
            extra_data = {
                "specialization": instance.specialization or "N/A",
                "experience_years": instance.experience_years or 0,
                "bio": instance.bio[:50] if instance.bio else "N/A",
            }

            audit_message = AuditLogMessage.create_profile(
                profile_type="TutorProfile",
                user_id=instance.user.id,
                email=instance.user.email,
                extra_data=extra_data,
            )
            audit_logger.info(audit_message)
            logger.debug(f"[Signal] TutorProfile created for user {instance.user.id}")
        else:
            try:
                old_instance = TutorProfile.objects.get(pk=instance.pk)
                changed_fields = {}

                for field in ["specialization", "experience_years", "bio"]:
                    old_value = getattr(old_instance, field)
                    new_value = getattr(instance, field)
                    if old_value != new_value:
                        changed_fields[field] = (str(old_value), str(new_value))

                if changed_fields:
                    audit_logger.info(
                        f"TutorProfile updated for user {instance.user.id}",
                        extra={
                            "action": "update_tutor_profile_signal",
                            "profile_id": instance.id,
                            "user_id": instance.user.id,
                            "email": instance.user.email,
                            "timestamp": timezone.now().isoformat(),
                            "changes": changed_fields,
                        },
                    )
            except TutorProfile.DoesNotExist:
                pass

    except Exception as exc:
        logger.error(f"[Signal] Error logging TutorProfile creation: {exc}")


@receiver(post_save, sender=ParentProfile, dispatch_uid="accounts_log_parent_profile_creation")
def log_parent_profile_creation(sender, instance: ParentProfile, created: bool, **kwargs) -> None:
    """
    Signal обработчик для логирования создания и обновления профилей родителей.

    Args:
        sender: Модель ParentProfile
        instance: Инстанс профиля родителя
        created: True если был создан
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        if created:
            audit_message = AuditLogMessage.create_profile(
                profile_type="ParentProfile",
                user_id=instance.user.id,
                email=instance.user.email,
            )
            audit_logger.info(audit_message)
            logger.debug(f"[Signal] ParentProfile created for user {instance.user.id}")
        else:
            logger.debug(f"[Signal] ParentProfile updated for user {instance.user.id}")

    except Exception as exc:
        logger.error(f"[Signal] Error logging ParentProfile creation: {exc}")


@receiver(
    post_delete,
    sender=StudentProfile,
    dispatch_uid="accounts_log_student_profile_deletion",
)
def log_student_profile_deletion(sender, instance: StudentProfile, **kwargs) -> None:
    """
    Signal обработчик для логирования удаления профилей студентов.

    Args:
        sender: Модель StudentProfile
        instance: Инстанс профиля студента (перед удалением)
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        audit_logger.info(
            f"StudentProfile deleted for user {instance.user.id}",
            extra={
                "action": "delete_student_profile_signal",
                "profile_id": instance.id,
                "user_id": instance.user.id,
                "email": instance.user.email,
            },
        )
        logger.info(f"[Signal] StudentProfile {instance.id} deleted for user {instance.user.id}")
    except Exception as exc:
        logger.error(f"[Signal] Error logging StudentProfile deletion: {exc}")


@receiver(
    post_delete,
    sender=StudentProfile,
    dispatch_uid="accounts_cascade_delete_student_user",
)
def cascade_delete_student_user(sender, instance: StudentProfile, **kwargs) -> None:
    """
    Signal обработчик для CASCADE удаления User при удалении StudentProfile.

    Когда StudentProfile удаляется (например, из-за удаления parent с ON DELETE CASCADE),
    нужно также удалить связанный User объект студента.

    НО: не удаляем User если это происходит во время role change (_in_role_change флаг установлен).

    Args:
        sender: Модель StudentProfile
        instance: Инстанс профиля студента (уже удален из БД)
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        # Проверяем, что user объект еще существует (может быть удален вручную)
        if instance.user:
            if hasattr(instance.user, "_in_role_change") and instance.user._in_role_change:
                logger.debug(
                    f"[Signal] Skipping cascade delete for user {instance.user.id} "
                    f"because StudentProfile deletion is part of role change"
                )
                return

            user_id = instance.user.id
            user_email = instance.user.email

            # Удаляем User объект
            instance.user.delete()

            logger.info(
                f"[Signal] Cascade deleted user {user_id} ({user_email}) "
                f"after StudentProfile {instance.id} deletion"
            )
    except User.DoesNotExist:
        logger.debug(f"[Signal] User for StudentProfile {instance.id} already deleted")
    except Exception as exc:
        logger.error(
            f"[Signal] Error cascade deleting user for StudentProfile {instance.id}: {exc}",
            exc_info=True,
        )


@receiver(
    post_delete,
    sender=TeacherProfile,
    dispatch_uid="accounts_log_teacher_profile_deletion",
)
def log_teacher_profile_deletion(sender, instance: TeacherProfile, **kwargs) -> None:
    """
    Signal обработчик для логирования удаления профилей преподавателей.

    Args:
        sender: Модель TeacherProfile
        instance: Инстанс профиля преподавателя (перед удалением)
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        audit_logger.info(
            f"TeacherProfile deleted for user {instance.user.id}",
            extra={
                "action": "delete_teacher_profile_signal",
                "profile_id": instance.id,
                "user_id": instance.user.id,
                "email": instance.user.email,
            },
        )
        logger.info(f"[Signal] TeacherProfile {instance.id} deleted for user {instance.user.id}")
    except Exception as exc:
        logger.error(f"[Signal] Error logging TeacherProfile deletion: {exc}")


@receiver(post_delete, sender=TutorProfile, dispatch_uid="accounts_log_tutor_profile_deletion")
def log_tutor_profile_deletion(sender, instance: TutorProfile, **kwargs) -> None:
    """
    Signal обработчик для логирования удаления профилей тьюторов.

    Args:
        sender: Модель TutorProfile
        instance: Инстанс профиля тьютора (перед удалением)
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        audit_logger.info(
            f"TutorProfile deleted for user {instance.user.id}",
            extra={
                "action": "delete_tutor_profile_signal",
                "profile_id": instance.id,
                "user_id": instance.user.id,
                "email": instance.user.email,
            },
        )
        logger.info(f"[Signal] TutorProfile {instance.id} deleted for user {instance.user.id}")
    except Exception as exc:
        logger.error(f"[Signal] Error logging TutorProfile deletion: {exc}")


@receiver(
    post_delete,
    sender=ParentProfile,
    dispatch_uid="accounts_log_parent_profile_deletion",
)
def log_parent_profile_deletion(sender, instance: ParentProfile, **kwargs) -> None:
    """
    Signal обработчик для логирования удаления профилей родителей.

    Args:
        sender: Модель ParentProfile
        instance: Инстанс профиля родителя (перед удалением)
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        audit_logger.info(
            f"ParentProfile deleted for user {instance.user.id}",
            extra={
                "action": "delete_parent_profile_signal",
                "profile_id": instance.id,
                "user_id": instance.user.id,
                "email": instance.user.email,
            },
        )
        logger.info(f"[Signal] ParentProfile {instance.id} deleted for user {instance.user.id}")
    except Exception as exc:
        logger.error(f"[Signal] Error logging ParentProfile deletion: {exc}")


@receiver(pre_delete, sender=User, dispatch_uid="accounts_log_user_deletion")
def log_user_deletion(sender, instance: User, **kwargs) -> None:
    """
    Signal обработчик для логирования удаления пользователей.

    Логирует информацию о пользователе перед его удалением.

    Args:
        sender: Модель User
        instance: Инстанс пользователя
        **kwargs: Дополнительные аргументы от Django
    """
    try:
        # Определяем тип удаления: если is_active=False, то это был soft delete
        # hard delete происходит только если явно вызвана операция delete()
        soft_delete = not instance.is_active

        audit_message = AuditLogMessage.delete_user(
            user_id=instance.id,
            email=instance.email,
            role=instance.role,
            soft_delete=soft_delete,
        )
        audit_logger.info(audit_message)

    except Exception as exc:
        logger.error(f"[Signal] Error logging user deletion: {exc}")


@receiver(
    post_save,
    sender=User,
    dispatch_uid="accounts_invalidate_chat_cache_on_deactivation",
)
def invalidate_chat_cache_on_deactivation(
    sender, instance: User, created: bool, update_fields, **kwargs
) -> None:
    """
    Signal обработчик для инвалидирования кеша чатов при деактивации пользователя.

    SECURITY CRITICAL: Когда пользователь деактивируется (is_active меняется с True на False),
    нужно инвалидировать все кешированные разрешения на чат для этого пользователя.

    Это предотвращает race condition где:
    1. can_initiate_chat() проверяет кеш и возвращает cached_result=True
    2. Между тем админ деактивирует пользователя
    3. У деактивированного пользователя остается доступ к чату на 60 сек

    Решение: при деактивации инвалидируем все разрешения (кеш), но is_active
    проверяется ВСЕГДА свежий из БД в can_initiate_chat().
    """
    if created:
        return

    if update_fields is not None and "is_active" not in update_fields:
        return

    try:
        old_instance = User.objects.get(pk=instance.pk)
        if old_instance.is_active == instance.is_active:
            return

        if not instance.is_active:
            from chat.permissions import invalidate_permission_cache

            user_id = instance.id
            invalidated_count = 0

            try:
                profile = StudentProfile.objects.filter(user_id=user_id).first()
                if profile:
                    enrollments = profile.user.student_enrollments.all()
                    for enrollment in enrollments:
                        if enrollment.teacher:
                            invalidate_permission_cache(user_id, enrollment.teacher.id)
                            invalidated_count += 1
                    if profile.tutor:
                        invalidate_permission_cache(user_id, profile.tutor.id)
                        invalidated_count += 1
                    if profile.parent:
                        invalidate_permission_cache(user_id, profile.parent.id)
                        invalidated_count += 1
            except Exception:
                pass

            try:
                profile = TeacherProfile.objects.filter(user_id=user_id).first()
                if profile:
                    enrollments = profile.user.teacher_enrollments.all()
                    for enrollment in enrollments:
                        invalidate_permission_cache(user_id, enrollment.student.id)
                        invalidated_count += 1
            except Exception:
                pass

            try:
                students_with_tutor = StudentProfile.objects.filter(tutor_id=user_id)
                for student_profile in students_with_tutor:
                    invalidate_permission_cache(user_id, student_profile.user.id)
                    invalidated_count += 1
            except Exception:
                pass

            try:
                children = StudentProfile.objects.filter(parent_id=user_id)
                for student_profile in children:
                    invalidate_permission_cache(user_id, student_profile.user.id)
                    invalidated_count += 1
            except Exception:
                pass

            logger.info(
                f"[Signal] User deactivated: user_id={user_id}, "
                f"invalidated {invalidated_count} permission cache entries"
            )

    except User.DoesNotExist:
        pass
    except Exception as e:
        logger.error(
            f"[Signal] Error invalidating chat cache on deactivation for user_id={instance.id}: {e}",
            exc_info=True,
        )
