import logging
import time
from typing import Optional, TYPE_CHECKING

from django.db import transaction, IntegrityError
from django.db.models import (
    Q,
    Prefetch,
    Count,
    F,
    Max,
    QuerySet,
    Value,
    Case,
    When,
    IntegerField,
)
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.core.cache import cache
from django.contrib.auth import get_user_model
from rest_framework.exceptions import PermissionDenied
from datetime import datetime

from chat.models import ChatRoom, ChatParticipant, Message
from chat.permissions import (
    can_initiate_chat,
    invalidate_permission_cache,
    PERMISSION_CACHE_TTL,
)

if TYPE_CHECKING:
    from accounts.models import User

User = get_user_model()
logger = logging.getLogger("chat")


class ChatService:
    """Сервис для управления чатами и сообщениями"""

    @staticmethod
    def track_metric(name: str, duration_ms: float) -> None:
        """Track performance metric to cache"""
        key = f"metric:{name}"
        data = cache.get(key, {"count": 0, "total_ms": 0})
        data["count"] += 1
        data["total_ms"] += duration_ms
        cache.set(key, data, timeout=3600)

        if data["count"] % 100 == 0:
            avg = data["total_ms"] / data["count"]
            logger.info(f"[METRIC] {name}: avg={avg:.2f}ms, count={data['count']}")

    @staticmethod
    def get_user_chats(user, page=1, page_size=20) -> QuerySet:
        """
        Получить все чаты пользователя с аннотациями.

        Args:
            user: User instance
            page: номер страницы (не используется в текущей версии)
            page_size: размер страницы (не используется в текущей версии)

        Returns:
            QuerySet чатов с аннотациями и сортировкой по последнему сообщению
        """
        start = time.time()
        try:
            chats = (
                ChatRoom.objects.filter(participants__user=user, is_active=True)
                .annotate(
                    participant_count=Count("participants", distinct=True),
                    unread_count=Case(
                        When(
                            participants__user=user,
                            participants__is_muted=True,
                            then=Value(0),
                        ),
                        default=Count(
                            "messages",
                            filter=Q(
                                messages__is_deleted=False,
                                messages__created_at__gt=Coalesce(
                                    F("participants__last_read_at"), Value(datetime.min)
                                ),
                            )
                            & ~Q(messages__sender=user),
                        ),
                        output_field=IntegerField(),
                    ),
                )
                .prefetch_related(
                    Prefetch(
                        "participants",
                        queryset=ChatParticipant.objects.select_related("user").exclude(
                            user=user
                        ),
                    ),
                    Prefetch(
                        "messages",
                        queryset=Message.objects.filter(is_deleted=False).order_by(
                            "-created_at"
                        )[:1],
                    ),
                )
                .order_by("-updated_at")
                .distinct()
            )

            return chats
        finally:
            duration = (time.time() - start) * 1000
            ChatService.track_metric("chat.list", duration)

    @staticmethod
    def can_access_chat(user, chat_room) -> bool:
        """
        Проверить доступ пользователя к чату.

        Args:
            user: User instance
            chat_room: ChatRoom instance

        Returns:
            True если пользователь участник чата, False иначе
        """
        return ChatParticipant.objects.filter(room=chat_room, user=user).exists()

    @staticmethod
    def get_or_create_direct_chat(user1, user2) -> ChatRoom:
        """
        Получить существующий или создать новый direct чат.

        Args:
            user1: инициатор чата
            user2: получатель чата

        Returns:
            ChatRoom instance

        Raises:
            PermissionDenied: если нельзя инициировать чат
        """
        start = time.time()
        try:
            if not can_initiate_chat(user1, user2):
                raise PermissionDenied(
                    f"User {user1.id} cannot initiate chat with {user2.id}"
                )

            existing_chat = (
                ChatRoom.objects.filter(
                    participants__user__in=[user1, user2], is_active=True
                )
                .annotate(participant_count=Count("participants"))
                .filter(participant_count=2)
                .distinct()
                .first()
            )

            if existing_chat:
                return existing_chat

            with transaction.atomic():
                try:
                    chat_room = ChatRoom.objects.create()
                    ChatParticipant.objects.create(room=chat_room, user=user1)
                    ChatParticipant.objects.create(room=chat_room, user=user2)
                    logger.info(
                        f"Created new direct chat {chat_room.id} between {user1.id} and {user2.id}"
                    )
                    return chat_room
                except IntegrityError:
                    existing = (
                        ChatRoom.objects.filter(participants__user=user1)
                        .filter(participants__user=user2)
                        .annotate(pcount=Count("participants"))
                        .filter(pcount=2)
                        .first()
                    )
                    if existing:
                        logger.info(
                            f"Found existing direct chat {existing.id} between {user1.id} and {user2.id} after race condition"
                        )
                        return existing
                    raise
        finally:
            duration = (time.time() - start) * 1000
            ChatService.track_metric("chat.create_or_get", duration)

    @staticmethod
    def mark_messages_as_read(user, chat_room) -> None:
        """
        Отметить все сообщения как прочитанные.

        Args:
            user: User instance
            chat_room: ChatRoom instance

        Updates ChatParticipant.last_read_at = now()
        """
        with transaction.atomic():
            participant, created = ChatParticipant.objects.get_or_create(
                room=chat_room, user=user
            )
            participant.last_read_at = timezone.now()
            participant.save(update_fields=["last_read_at"])

        logger.info(
            f"Marked messages as read for user {user.id} in chat {chat_room.id}"
        )

    @staticmethod
    def get_unread_count(user, chat_room) -> int:
        """
        Получить количество непрочитанных сообщений для пользователя в чате.

        Args:
            user: User instance
            chat_room: ChatRoom instance

        Returns:
            количество непрочитанных сообщений
        """
        try:
            participant = ChatParticipant.objects.get(room=chat_room, user=user)
        except ChatParticipant.DoesNotExist:
            return 0

        if not participant.last_read_at:
            return (
                Message.objects.filter(room=chat_room, is_deleted=False)
                .exclude(sender=user)
                .count()
            )

        return (
            Message.objects.filter(
                room=chat_room,
                is_deleted=False,
                created_at__gt=participant.last_read_at,
            )
            .exclude(sender=user)
            .count()
        )

    @staticmethod
    def get_chat_messages(
        chat_room, limit: int = 50, before_id: Optional[int] = None
    ) -> QuerySet:
        """
        Получить сообщения чата с cursor-based pagination.

        Args:
            chat_room: ChatRoom instance
            limit: количество сообщений
            before_id: ID сообщения (возвращать сообщения ПЕРЕД этим)

        Returns:
            QuerySet сообщений, отсортированных по created_at DESC
        """
        queryset = (
            Message.objects.filter(room=chat_room, is_deleted=False)
            .select_related("sender")
            .order_by("-created_at")
        )

        if before_id:
            try:
                before_message = Message.objects.get(id=before_id)
                queryset = queryset.filter(created_at__lt=before_message.created_at)
            except Message.DoesNotExist:
                pass

        return queryset[:limit]

    @staticmethod
    def create_message(
        user, chat_room, content: str, message_type: str = "text"
    ) -> Message:
        """
        Создать новое сообщение.

        Args:
            user: автор сообщения
            chat_room: ChatRoom instance
            content: текст сообщения
            message_type: тип (text, image, file, system)

        Returns:
            Message instance
        """
        start = time.time()
        try:
            with transaction.atomic():
                message = Message.objects.create(
                    room=chat_room,
                    sender=user,
                    content=content,
                    message_type=message_type,
                )

                chat_room.updated_at = timezone.now()
                chat_room.save(update_fields=["updated_at"])

            logger.info(
                f"Created message {message.id} in chat {chat_room.id} by user {user.id}"
            )
            return message
        finally:
            duration = (time.time() - start) * 1000
            ChatService.track_metric("message.create", duration)

    @staticmethod
    def update_message(user, message: Message) -> Message:
        """
        Отредактировать сообщение (только автор).

        Args:
            user: текущий пользователь
            message: Message instance с новым content

        Returns:
            Message instance

        Raises:
            PermissionDenied: если не автор сообщения
        """
        if message.sender_id != user.id:
            raise PermissionDenied("Only author can edit message")

        with transaction.atomic():
            message.is_edited = True
            message.save(update_fields=["content", "is_edited", "updated_at"])

        logger.info(f"Edited message {message.id} by user {user.id}")
        return message

    @staticmethod
    def delete_message(user, message: Message) -> Message:
        """
        Удалить сообщение (soft delete, только автор или админ).

        Args:
            user: текущий пользователь
            message: Message instance

        Returns:
            Message instance

        Raises:
            PermissionDenied: если не автор и не админ
        """
        if message.sender_id != user.id and not user.is_staff:
            raise PermissionDenied("Only author or admin can delete message")

        with transaction.atomic():
            message.is_deleted = True
            message.deleted_at = timezone.now()
            message.save(update_fields=["is_deleted", "deleted_at"])

        logger.info(f"Deleted message {message.id} by user {user.id}")
        return message

    @staticmethod
    def get_last_message(chat_room) -> Optional[Message]:
        """
        Получить последнее сообщение в чате.

        Args:
            chat_room: ChatRoom instance

        Returns:
            Message instance или None если нет сообщений
        """
        return (
            Message.objects.filter(room=chat_room, is_deleted=False)
            .order_by("-created_at")
            .first()
        )

    @staticmethod
    def batch_get_accessible_contacts(user) -> dict:
        """
        Получить словарь доступных контактов с существующими чатами (O(N) queries).

        Вместо N*M queries (N users * M permission checks), выполняет:
        1. 1 query на получение ролей всех юзеров
        2. 4 batch queries по одному на каждый check функция
        3. 1 query на получение существующих чатов

        Args:
            user: User instance

        Returns:
            dict: {user_id: {'has_chat': bool, 'chat_id': int or None}}
        """
        all_users = User.objects.exclude(id=user.id).values("id", "role", "is_active")
        accessible_ids = set()

        if user.is_active:
            user_role = user.role

            if user_role == "admin":
                accessible_ids = {u["id"] for u in all_users if u["is_active"]}
            elif user_role == "student":
                accessible_ids = _batch_check_student(user, all_users)
            elif user_role == "teacher":
                accessible_ids = _batch_check_teacher(user, all_users)
            elif user_role == "tutor":
                accessible_ids = _batch_check_tutor(user, all_users)
            elif user_role == "parent":
                accessible_ids = _batch_check_parent(user, all_users)

        if not accessible_ids:
            return {}

        existing_chats = (
            ChatRoom.objects.filter(participants__user=user, is_active=True)
            .prefetch_related("participants")
            .annotate(participant_count=Count("participants"))
            .filter(participant_count=2)
            .values_list("participants__user_id", "id")
        )
        existing_chats_dict = {uid: chat_id for uid, chat_id in existing_chats}

        result = {}
        for uid in accessible_ids:
            result[uid] = {
                "has_chat": uid in existing_chats_dict,
                "chat_id": existing_chats_dict.get(uid),
            }

        return result


def _batch_check_student(student: "User", all_users: QuerySet) -> set:
    """Batch permission check for student role."""
    from materials.models import SubjectEnrollment
    from accounts.models import StudentProfile

    accessible = set()

    teacher_ids = {
        u["id"] for u in all_users if u["role"] == "teacher" and u["is_active"]
    }
    if teacher_ids:
        teacher_contacts = SubjectEnrollment.objects.filter(
            student=student,
            teacher_id__in=teacher_ids,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("teacher_id", flat=True)
        accessible.update(teacher_contacts)

    tutor_ids = {u["id"] for u in all_users if u["role"] == "tutor" and u["is_active"]}
    if tutor_ids:
        tutor_contacts = StudentProfile.objects.filter(
            user=student,
            tutor_id__in=tutor_ids,
            tutor__is_active=True,
        ).values_list("tutor_id", flat=True)
        accessible.update(tutor_contacts)

    return accessible


def _batch_check_teacher(teacher: "User", all_users: QuerySet) -> set:
    """Batch permission check for teacher role."""
    from materials.models import SubjectEnrollment
    from accounts.models import StudentProfile

    accessible = set()

    student_ids = {
        u["id"] for u in all_users if u["role"] == "student" and u["is_active"]
    }
    if student_ids:
        student_contacts = SubjectEnrollment.objects.filter(
            student_id__in=student_ids,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("student_id", flat=True)
        accessible.update(student_contacts)

    parent_ids = {
        u["id"] for u in all_users if u["role"] == "parent" and u["is_active"]
    }
    if parent_ids:
        parent_children = StudentProfile.objects.filter(
            parent_id__in=parent_ids,
            parent__is_active=True,
        ).values_list("user_id", flat=True)
        parent_contacts = SubjectEnrollment.objects.filter(
            student_id__in=parent_children,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("student__parent__id", flat=True)
        accessible.update(parent_contacts)

    tutor_ids = {u["id"] for u in all_users if u["role"] == "tutor" and u["is_active"]}
    if tutor_ids:
        tutor_students = StudentProfile.objects.filter(
            tutor_id__in=tutor_ids,
            tutor__is_active=True,
        ).values_list("user_id", flat=True)
        tutor_contacts = SubjectEnrollment.objects.filter(
            student_id__in=tutor_students,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("tutor__id", flat=True)
        accessible.update(tutor_contacts)

    return accessible


def _batch_check_tutor(tutor: "User", all_users: QuerySet) -> set:
    """Batch permission check for tutor role."""
    from materials.models import SubjectEnrollment
    from accounts.models import StudentProfile

    accessible = set()

    student_ids = {
        u["id"] for u in all_users if u["role"] == "student" and u["is_active"]
    }
    if student_ids:
        student_contacts = StudentProfile.objects.filter(
            user_id__in=student_ids,
            tutor=tutor,
            tutor__is_active=True,
        ).values_list("user_id", flat=True)
        accessible.update(student_contacts)

    teacher_ids = {
        u["id"] for u in all_users if u["role"] == "teacher" and u["is_active"]
    }
    if teacher_ids:
        tutor_students = StudentProfile.objects.filter(
            tutor=tutor,
            tutor__is_active=True,
        ).values_list("user_id", flat=True)
        teacher_contacts = SubjectEnrollment.objects.filter(
            student_id__in=tutor_students,
            teacher_id__in=teacher_ids,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("teacher_id", flat=True)
        accessible.update(teacher_contacts)

    parent_ids = {
        u["id"] for u in all_users if u["role"] == "parent" and u["is_active"]
    }
    if parent_ids:
        parent_contacts = StudentProfile.objects.filter(
            parent_id__in=parent_ids,
            tutor=tutor,
            parent__is_active=True,
            tutor__is_active=True,
        ).values_list("parent_id", flat=True)
        accessible.update(parent_contacts)

    return accessible


def _batch_check_parent(parent: "User", all_users: QuerySet) -> set:
    """Batch permission check for parent role."""
    from accounts.models import StudentProfile
    from materials.models import SubjectEnrollment

    accessible = set()

    teacher_ids = {
        u["id"] for u in all_users if u["role"] == "teacher" and u["is_active"]
    }
    if teacher_ids:
        parent_children = StudentProfile.objects.filter(
            parent=parent,
            parent__is_active=True,
        ).values_list("user_id", flat=True)
        teacher_contacts = SubjectEnrollment.objects.filter(
            student_id__in=parent_children,
            teacher_id__in=teacher_ids,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("teacher_id", flat=True)
        accessible.update(teacher_contacts)

    tutor_ids = {u["id"] for u in all_users if u["role"] == "tutor" and u["is_active"]}
    if tutor_ids:
        tutor_contacts = StudentProfile.objects.filter(
            parent=parent,
            tutor_id__in=tutor_ids,
            parent__is_active=True,
            tutor__is_active=True,
        ).values_list("tutor_id", flat=True)
        accessible.update(tutor_contacts)

    return accessible
