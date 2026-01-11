import logging
import time
from typing import TYPE_CHECKING, Optional

from chat.models import ChatParticipant, ChatRoom, Message
from chat.permissions import can_initiate_chat
from chat.services.metrics_service import ChatMetricsService
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import (
    Case,
    Count,
    F,
    IntegerField,
    Prefetch,
    Q,
    QuerySet,
    Value,
    When,
)
from rest_framework.exceptions import PermissionDenied, ValidationError

if TYPE_CHECKING:
    from accounts.models import User

User = get_user_model()
logger = logging.getLogger("chat")


class ChatRoomService:
    """Управление чат-комнатами (создание, получение, доступ)"""

    @staticmethod
    def get_user_chats(user, page=1, page_size=20) -> QuerySet:
        """Get all user chats with optimized queries and annotations.

        **DATABASE QUERY PLAN:**
        Executes 3 queries total for any number of chats:
        1. Main query: Filter ChatRoom + annotate unread_count via conditional Count
        2. Prefetch participants: Fetches ChatParticipant + User in bulk
        3. Prefetch messages: Fetches non-deleted Message objects in bulk

        **ANNOTATION STRATEGY (unread_count):**
        Uses Case/When + Count with filter to calculate unread count per chat:
        - If participant.is_muted=True: return 0 (muted chats show no unread)
        - Else: Count messages where:
          * is_deleted=False
          * created_at > F('participants__last_read_at') or all messages if NULL
          * sender != current user (exclude own messages)
        - Uses distinct=True to avoid double-counting due to multiple participants

        **PREFETCH LOGIC:**
        1. participants: Bulk fetch ChatParticipant + User (select_related)
        2. messages: Bulk fetch non-deleted messages (ordered by -created_at)
        Both executed as separate queries after main query, avoiding complex JOINs.

        **QUERY COUNT & SCALE:**
        - 50 chats: ~3 queries (1 main annotate + 2 prefetch)
        - 500 chats: ~3 queries (bulk prefetch handles 500 chat loads efficiently)
        - 5000 chats: ~3 queries (same pattern, pagination should be added for UX)

        Args:
            user: User instance to get chats for
            page: page number (unused in current version, for future use)
            page_size: page size (unused in current version, for future use)

        Returns:
            QuerySet of ChatRoom objects ordered by -updated_at (newest first)
            Each ChatRoom has annotation: unread_count (calculated per user)
        """
        start = time.time()
        try:
            chats = (
                ChatRoom.objects.filter(participants__user=user, is_active=True)
                .annotate(
                    unread_count=Case(
                        When(
                            participants__user=user,
                            participants__is_muted=True,
                            then=Value(0),
                        ),
                        default=Count(
                            "messages",
                            filter=(
                                Q(
                                    messages__is_deleted=False,
                                    messages__created_at__gt=F(
                                        "participants__last_read_at"
                                    ),
                                )
                                | Q(
                                    messages__is_deleted=False,
                                    participants__last_read_at__isnull=True,
                                )
                            )
                            & ~Q(messages__sender=user),
                            distinct=True,
                        ),
                        output_field=IntegerField(),
                    ),
                )
                .prefetch_related(
                    Prefetch(
                        "participants",
                        queryset=ChatParticipant.objects.select_related("user"),
                    ),
                    Prefetch(
                        "messages",
                        queryset=Message.objects.filter(is_deleted=False).order_by(
                            "-created_at"
                        ),
                    ),
                )
                .order_by("-updated_at")
                .distinct()
            )

            return chats
        finally:
            duration = (time.time() - start) * 1000
            ChatMetricsService.track_metric("chat.list", duration)

    @staticmethod
    def can_access_chat(user, chat_room) -> bool:
        """
        Проверить доступ пользователя к чату.

        IMPORTANT: This method performs a single .exists() query check. To avoid N+1 query
        problems when checking access for multiple chats, ensure:
        1. This method is called once per user-chat pair, not in a loop
        2. Results are cached (e.g., in session or cache layer) if checking same pair repeatedly
        3. For bulk operations, prefetch participant relationships and check in-memory

        Args:
            user: User instance
            chat_room: ChatRoom instance

        Returns:
            True если пользователь участник чата, False иначе
        """
        return ChatParticipant.objects.filter(room=chat_room, user=user).exists()

    @staticmethod
    def get_chat_or_404(chat_id, user) -> ChatRoom:
        """Get chat room with access verification (raises PermissionDenied if denied).

        Unified helper for chat retrieval with permission checks. Replaces duplicate
        logic scattered across views.

        Args:
            chat_id: ChatRoom ID to retrieve
            user: User instance to check access for

        Returns:
            ChatRoom instance if found and user has access

        Raises:
            ValidationError: Chat not found (404)
            PermissionDenied: User does not have access (403)
        """
        try:
            chat = ChatRoom.objects.get(id=chat_id, is_active=True)
        except ChatRoom.DoesNotExist:
            raise ValidationError({"detail": "Chat not found"})

        if not ChatRoomService.can_access_chat(user, chat):
            raise PermissionDenied("You do not have access to this chat")

        return chat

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
                    chat_room = ChatRoom.objects.create(created_by=user1)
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
            ChatMetricsService.track_metric("chat.create_or_get", duration)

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
        from chat.services.contacts_service import (
            _batch_check_parent,
            _batch_check_student,
            _batch_check_teacher,
            _batch_check_tutor,
        )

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
