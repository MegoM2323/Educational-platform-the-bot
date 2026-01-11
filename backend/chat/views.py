import logging
import time

from chat.models import ChatRoom, Message
from chat.permissions import can_access_message, can_initiate_chat
from chat.serializers import (
    ChatRoomDetailSerializer,
    ChatRoomListSerializer,
    MessageSerializer,
)
from chat.services.chat_service import ChatService
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

User = get_user_model()
logger = logging.getLogger("chat")


class ChatCreateThrottle(UserRateThrottle):
    """Rate limit chat creation: 10/hour to prevent spam DoS attacks.

    Limits each user to 10 new chat creation requests per hour.
    Excess requests receive HTTP 429 Too Many Requests.

    This threshold protects against:
    - Bulk chat creation spam
    - Resource exhaustion attacks
    - Excessive database writes

    Error response: {"detail": "Request was throttled. Expected available in X seconds."}
    """

    scope = "chat_create"
    rate = "10/hour"


class MessageDeleteThrottle(UserRateThrottle):
    """Rate limit message deletion: 50/hour to prevent DoS attacks.

    Limits each user to 50 message deletions per hour.
    Excess requests receive HTTP 429 Too Many Requests.

    This threshold protects against:
    - Bulk message deletion spam
    - State corruption attacks
    - Excessive database writes

    Error response: {"detail": "Request was throttled. Expected available in X seconds."}
    """

    scope = "message_delete"
    rate = "50/hour"


class MessageEditThrottle(UserRateThrottle):
    """Rate limit message editing: 100/hour to prevent DoS attacks.

    Limits each user to 100 message edits per hour.
    Excess requests receive HTTP 429 Too Many Requests.

    This threshold protects against:
    - Bulk message edit spam
    - Excessive broadcast notifications
    - Database write exhaustion

    Error response: {"detail": "Request was throttled. Expected available in X seconds."}
    """

    scope = "message_edit"
    rate = "100/hour"


class MessageAccessThrottle(UserRateThrottle):
    """Rate limit message access: 300/hour to prevent enumeration attacks.

    Limits each user to 300 message access requests per hour (list + detail).
    Excess requests receive HTTP 429 Too Many Requests.

    This threshold protects against:
    - Message ID enumeration attacks (IDOR)
    - Unauthorized information disclosure
    - Unauthorized bulk message discovery

    Calculation: 300/hour ≈ 5/minute = enough for normal use (paginated
    requests with limit=50 give ~6 full pages/minute), but too slow for
    efficient brute-force enumeration (would need 100+ minutes to discover
    all 30k message IDs in a typical chat).

    Error response: {"detail": "Request was throttled. Expected available in X seconds."}
    """

    scope = "message_access"
    rate = "300/hour"


class ChatListCreateView(APIView):
    """
    GET: Получить список всех чатов текущего пользователя
    POST: Создать новый прямой чат
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ChatCreateThrottle]

    def get(self, request):
        """
        GET /api/chat/ - список чатов пользователя

        Query params:
        - page: номер страницы (default: 1)
        - page_size: размер страницы (default: 20, max: 100)

        Returns: список чатов с аннотациями (last_message, unread_count)
        """
        user = request.user

        # Получить чаты используя ChatService
        chats = ChatService.get_user_chats(user)

        # Пагинация с DoS protection для page_size
        paginator = PageNumberPagination()
        try:
            page_size = int(request.query_params.get("page_size", 20))
        except (ValueError, TypeError):
            logger.debug(
                f"Invalid page_size from user {user.id}: {request.query_params.get('page_size')}"
            )
            page_size = 20

        page_size = max(1, min(page_size, 100))
        paginator.page_size = page_size
        page = paginator.paginate_queryset(chats, request)

        if page is not None:
            serializer = ChatRoomListSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = ChatRoomListSerializer(chats, many=True)
        return Response(serializer.data)

    def post(self, request):
        """
        POST /api/chat/ - создать новый direct чат

        Body:
        {
            "recipient_id": 123
        }

        Returns: созданный ChatRoom или existing если уже есть

        Permission model:
        - View: Checks IsAuthenticated
        - View: Explicit can_initiate_chat() check (defense-in-depth)
        - Service: Checks chat creation business logic via can_initiate_chat()
        """
        user = request.user
        recipient_id = request.data.get("recipient_id")

        if recipient_id is None:
            raise ValidationError({"recipient_id": "This field is required"})

        try:
            recipient_id = int(recipient_id)
        except (ValueError, TypeError):
            raise ValidationError({"recipient_id": "Must be a valid integer"})

        try:
            recipient = User.objects.get(id=recipient_id)
        except User.DoesNotExist:
            raise ValidationError({"recipient_id": "User not found"})

        if not can_initiate_chat(user, recipient):
            logger.warning(
                f"[permission_denied] User {user.id} attempted to create chat with {recipient.id} but permission denied"
            )
            raise PermissionDenied("Cannot create chat with this user")

        try:
            chat_room = ChatService.get_or_create_direct_chat(user, recipient)
        except PermissionDenied:
            raise PermissionDenied("Cannot create chat with this user")

        serializer = ChatRoomListSerializer(chat_room)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ChatDetailDeleteView(APIView):
    """
    GET: Получить детали чата (все участники)
    DELETE: Удалить чат (soft delete - is_active=False)
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ChatCreateThrottle]

    def get_chat_or_404(self, pk, user):
        """Helper для получения чата с проверкой доступа.

        Delegates business logic to service layer:
        - ChatService.can_access_chat() checks if user is participant
        """
        try:
            chat = ChatRoom.objects.get(id=pk, is_active=True)
        except ChatRoom.DoesNotExist:
            raise ValidationError({"detail": "Chat not found"})

        # Проверить доступ через service layer
        if not ChatService.can_access_chat(user, chat):
            raise PermissionDenied("You do not have access to this chat")

        return chat

    def get(self, request, pk):
        """
        GET /api/chat/<id>/ - детали чата

        Returns: чат с информацией об всех участниках
        """
        chat = self.get_chat_or_404(pk, request.user)

        serializer = ChatRoomDetailSerializer(chat)
        return Response(serializer.data)

    def delete(self, request, pk):
        """
        DELETE /api/chat/<id>/ - удалить чат (soft delete)

        Только создатель или админ могут удалить чат
        """
        chat = self.get_chat_or_404(pk, request.user)

        if chat.created_by_id != request.user.id and not request.user.is_staff:
            raise PermissionDenied("Only creator or admin can delete chat")

        with transaction.atomic():
            chat.refresh_from_db()
            if not chat.is_active:
                raise PermissionDenied("Chat already deleted")

            chat.is_active = False
            chat.save(update_fields=["is_active"])

        logger.info(f"Chat {chat.id} soft-deleted by user {request.user.id}")
        return Response(status=status.HTTP_204_NO_CONTENT)


class MessageListCreateView(APIView):
    """
    GET: Получить список сообщений чата
    POST: Отправить новое сообщение в чат
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [MessageAccessThrottle]

    def get_chat_or_404(self, room_id, user):
        """Helper для получения чата с проверкой доступа"""
        try:
            chat = ChatRoom.objects.get(id=room_id, is_active=True)
        except ChatRoom.DoesNotExist:
            raise ValidationError({"detail": "Chat not found"})

        if not ChatService.can_access_chat(user, chat):
            raise PermissionDenied("You do not have access to this chat")

        return chat

    def get(self, request, room_id):
        """
        GET /api/chat/<room_id>/messages/ - список сообщений

        Query params:
        - limit: количество сообщений (default: 50)
        - before_id: ID сообщения для cursor-based pagination

        Returns: список сообщений (новые первыми, sorted old-to-new)
        """
        start = time.time()
        try:
            chat = self.get_chat_or_404(room_id, request.user)

            # Input validation: limit parameter with DoS protection (max 100 per page)
            try:
                limit = int(request.query_params.get("limit", 50))
            except (ValueError, TypeError):
                limit = 50

            limit = max(1, min(limit, 100))

            # Input validation: before_id must be integer or null
            before_id = request.query_params.get("before_id")
            if before_id:
                try:
                    before_id = int(before_id)
                except (ValueError, TypeError):
                    raise ValidationError({"before_id": "Must be an integer"})

            messages = ChatService.get_chat_messages(
                chat, limit=limit, before_id=before_id
            )

            serializer = MessageSerializer(messages, many=True)
            return Response(
                {
                    "count": chat.messages.filter(is_deleted=False).count(),
                    "results": serializer.data,
                    "pagination": {
                        "limit": limit,
                        "before_id": before_id,
                        "has_more": len(messages) == limit,
                    },
                }
            )
        finally:
            duration = (time.time() - start) * 1000
            ChatService.track_metric("api.messages.list", duration)

    def post(self, request, room_id):
        """
        POST /api/chat/<room_id>/send_message/ - отправить сообщение

        Body:
        {
            "content": "Hello there!"
        }

        Returns: созданное сообщение

        Validation: All content validation (XSS, length, whitespace) happens in MessageSerializer.validate_content()
        """
        chat = self.get_chat_or_404(room_id, request.user)
        user = request.user

        # Use serializer for validation (no duplicate validation in view)
        serializer = MessageSerializer(data=request.data)
        if not serializer.is_valid():
            raise ValidationError(serializer.errors)

        validated_content = serializer.validated_data.get("content", "").strip()

        # Создать сообщение с уже валидированным content
        message = ChatService.create_message(
            user, chat, validated_content, message_type="text"
        )

        logger.info(f"Message {message.id} created by user {user.id} in chat {chat.id}")

        response_serializer = MessageSerializer(message)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)


class MessageDetailView(APIView):
    """
    PATCH: Редактировать сообщение (только автор)
    DELETE: Удалить сообщение (soft delete)
    GET: Получить детали сообщения
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [
        MessageAccessThrottle,
        MessageDeleteThrottle,
        MessageEditThrottle,
    ]

    def get_message_or_404(self, room_id, message_id, user):
        """Helper для получения сообщения с проверками"""
        try:
            chat = ChatRoom.objects.get(id=room_id, is_active=True)
        except ChatRoom.DoesNotExist:
            raise ValidationError({"detail": "Chat not found"})

        if not ChatService.can_access_chat(user, chat):
            raise PermissionDenied("You do not have access to this chat")

        try:
            message = Message.objects.get(id=message_id, room=chat)
        except Message.DoesNotExist:
            raise ValidationError({"detail": "Message not found"})

        # IDOR prevention: Verify user can access this specific message
        if not can_access_message(user, message):
            raise PermissionDenied("You do not have access to this message")

        return message, chat

    def patch(self, request, room_id, message_id):
        """
        PATCH /api/chat/<room_id>/messages/<message_id>/ - редактировать сообщение

        Body:
        {
            "content": "Updated message text"
        }

        Только автор может редактировать

        Validation: All content validation happens in MessageSerializer.validate_content()
        """
        message, chat = self.get_message_or_404(room_id, message_id, request.user)

        if message.sender_id != request.user.id:
            raise PermissionDenied("You can only edit your own messages")

        # Use serializer for validation (no duplicate validation in view)
        serializer = MessageSerializer(data=request.data)
        if not serializer.is_valid():
            raise ValidationError(serializer.errors)

        validated_content = serializer.validated_data.get("content", "").strip()

        message.content = validated_content
        message = ChatService.update_message(request.user, message)

        logger.info(f"Message {message.id} edited by user {request.user.id}")

        serializer = MessageSerializer(message)
        return Response(serializer.data)

    def delete(self, request, room_id, message_id):
        """
        DELETE /api/chat/<room_id>/messages/<message_id>/ - удалить сообщение (soft delete)

        Только автор или админ могут удалить
        """
        message, chat = self.get_message_or_404(room_id, message_id, request.user)

        if message.sender_id != request.user.id and not request.user.is_staff:
            raise PermissionDenied("You can only delete your own messages")

        message = ChatService.delete_message(request.user, message)

        logger.info(f"Message {message.id} deleted by user {request.user.id}")

        return Response(status=status.HTTP_204_NO_CONTENT)


class MarkAsReadView(APIView):
    """
    POST: Отметить все сообщения в чате как прочитанные
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, room_id):
        """
        POST /api/chat/<room_id>/mark_as_read/ - отметить как прочитанные

        Updates ChatParticipant.last_read_at = now()

        Returns: количество непрочитанных сообщений (0, т.к. только что прочитали)

        Optimization: After marking all messages as read, unread_count is always 0.
        Avoids N+1 query by not calling get_unread_count() separately.
        """
        user = request.user

        try:
            chat = ChatRoom.objects.get(id=room_id, is_active=True)
        except ChatRoom.DoesNotExist:
            raise ValidationError({"detail": "Chat not found"})

        if not ChatService.can_access_chat(user, chat):
            raise PermissionDenied("You do not have access to this chat")

        ChatService.mark_messages_as_read(user, chat)

        logger.info(f"Marked messages as read for user {user.id} in chat {chat.id}")

        return Response({"chat_id": chat.id, "unread_count": 0})


class ContactsListView(APIView):
    """
    GET: Получить список доступных контактов для чата

    Возвращает всех пользователей, с которыми текущий пользователь
    может инициировать чат (по матрице доступа)
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        """
        GET /api/chat/contacts/ - список доступных контактов

        Returns: список контактов с информацией (id, name, role, has_existing_chat, chat_id)
        """
        start = time.time()
        try:
            user = request.user

            contacts_dict = ChatService.batch_get_accessible_contacts(user)

            if not contacts_dict:
                logger.info(
                    f"User {user.id} requested contacts list - found 0 available"
                )
                return Response({"count": 0, "results": []})

            accessible_ids = contacts_dict.keys()
            users_by_id = User.objects.filter(id__in=accessible_ids).in_bulk(
                id_list=accessible_ids, field_name="id"
            )

            contacts = []
            for user_id, user_obj in users_by_id.items():
                full_name = (
                    f"{user_obj.first_name} {user_obj.last_name}".strip()
                    or user_obj.username
                )
                chat_info = contacts_dict[user_id]

                contact_data = {
                    "id": user_id,
                    "full_name": full_name,
                    "role": getattr(user_obj, "role", "unknown"),
                    "has_existing_chat": chat_info["has_chat"],
                    "chat_id": chat_info["chat_id"],
                }
                contacts.append(contact_data)

            contacts.sort(key=lambda x: x["full_name"])

            logger.info(
                f"User {user.id} requested contacts list - found {len(contacts)} available"
            )

            return Response({"count": len(contacts), "results": contacts})
        finally:
            duration = (time.time() - start) * 1000
            ChatService.track_metric("api.contacts.list", duration)
