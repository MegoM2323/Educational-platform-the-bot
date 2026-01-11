"""
Test suite for verifying that deleted messages (is_deleted=True) are
excluded from unread count calculations across all code paths.

This ensures that unread_count metrics are accurate and don't include
soft-deleted messages.
"""

from chat.models import ChatParticipant, ChatRoom, Message
from chat.serializers import ChatRoomListSerializer
from chat.services.chat_service import ChatService
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

User = get_user_model()


class DeletedMessagesUnreadCountTestCase(TestCase):
    """Test that deleted messages don't affect unread count in any code path."""

    def setUp(self):
        """Create test users and chat."""
        self.user1 = User.objects.create_user(
            username="user1", password="pass", role="student", is_active=True
        )
        self.user2 = User.objects.create_user(
            username="user2", password="pass", role="student", is_active=True
        )
        self.admin = User.objects.create_user(
            username="admin",
            password="pass",
            role="admin",
            is_active=True,
            is_staff=True,
        )

        # Setup direct chat with admin as intermediary
        self.admin.role = "admin"
        self.admin.save()

        self.chat = ChatRoom.objects.create(created_by=self.admin)
        ChatParticipant.objects.create(room=self.chat, user=self.user1)
        ChatParticipant.objects.create(room=self.chat, user=self.user2)

    def test_deleted_message_not_in_unread_count_service_method(self):
        """Test ChatService.get_unread_count() excludes deleted messages."""
        # Create message from user2
        msg = ChatService.create_message(self.user2, self.chat, "Hello", "text")

        # Initially unread for user1
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 1, "Message should be unread initially")

        # Delete the message
        ChatService.delete_message(self.user2, msg)

        # Should not count as unread
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 0, "Deleted message should not be unread")

    def test_deleted_message_not_in_unread_count_after_reading(self):
        """Test that deleting a message after reading doesn't affect unread count."""
        msg = ChatService.create_message(self.user2, self.chat, "Read me", "text")

        # Mark as read
        ChatService.mark_messages_as_read(self.user1, self.chat)

        # Unread count should be 0
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 0)

        # Delete the message
        ChatService.delete_message(self.user2, msg)

        # Still 0
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 0)

    def test_deleted_message_not_in_unread_count_mixed_messages(self):
        """Test unread count with mix of deleted and active messages."""
        msg1 = ChatService.create_message(self.user2, self.chat, "Keep this", "text")
        msg2 = ChatService.create_message(self.user2, self.chat, "Delete this", "text")
        msg3 = ChatService.create_message(self.user2, self.chat, "Keep this too", "text")

        # All 3 should be unread
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 3)

        # Delete middle message
        ChatService.delete_message(self.user2, msg2)

        # Should be 2
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 2)

    def test_deleted_message_not_in_user_chats_unread_annotation(self):
        """Test that ChatService.get_user_chats() unread_count excludes deleted."""
        msg1 = ChatService.create_message(self.user2, self.chat, "Message 1", "text")
        msg2 = ChatService.create_message(self.user2, self.chat, "Message 2", "text")

        # Get user chats with unread count annotation
        chats = ChatService.get_user_chats(self.user1)
        chat_data = list(chats)
        self.assertEqual(len(chat_data), 1)
        self.assertEqual(chat_data[0].unread_count, 2, "Should have 2 unread messages")

        # Delete one message
        ChatService.delete_message(self.user2, msg1)

        # Get user chats again
        chats = ChatService.get_user_chats(self.user1)
        chat_data = list(chats)
        self.assertEqual(chat_data[0].unread_count, 1, "Should have 1 unread after delete")

    def test_deleted_message_not_in_serializer_unread_count(self):
        """Test that ChatRoomListSerializer.get_unread_count() excludes deleted."""
        msg = ChatService.create_message(self.user2, self.chat, "Serialize me", "text")

        # Create request context
        from rest_framework.test import APIRequestFactory

        factory = APIRequestFactory()
        request = factory.get("/")
        request.user = self.user1

        # Get annotated chat
        chat_data = ChatService.get_user_chats(self.user1).first()

        # Serialize with unread_count
        serializer = ChatRoomListSerializer(
            chat_data, context={"request": request}
        )
        data = serializer.data
        self.assertEqual(data["unread_count"], 1)

        # Delete the message
        ChatService.delete_message(self.user2, msg)

        # Get fresh chat data and serialize again
        chat_data = ChatService.get_user_chats(self.user1).first()
        serializer = ChatRoomListSerializer(
            chat_data, context={"request": request}
        )
        data = serializer.data
        self.assertEqual(data["unread_count"], 0, "Serialized unread_count should exclude deleted")

    def test_deleted_message_not_in_serializer_fallback_unread_count(self):
        """Test fallback path in serializer when unread_count annotation missing."""
        msg = ChatService.create_message(self.user2, self.chat, "Fallback test", "text")

        from rest_framework.test import APIRequestFactory

        factory = APIRequestFactory()
        request = factory.get("/")
        request.user = self.user1

        # Create chat object without annotation (simulates fallback path)
        chat_obj = ChatRoom.objects.get(id=self.chat.id)

        # In fallback, get_unread_count uses obj.messages.filter()
        serializer = ChatRoomListSerializer(
            chat_obj, context={"request": request}
        )
        data = serializer.data
        self.assertEqual(data["unread_count"], 1)

        # Delete message
        ChatService.delete_message(self.user2, msg)

        # Fresh object for fallback serialization
        chat_obj = ChatRoom.objects.get(id=self.chat.id)
        serializer = ChatRoomListSerializer(
            chat_obj, context={"request": request}
        )
        data = serializer.data
        self.assertEqual(
            data["unread_count"],
            0,
            "Fallback unread_count should exclude deleted"
        )

    def test_deleted_message_excluded_from_get_chat_messages(self):
        """Test that deleted messages aren't returned in message list."""
        msg1 = ChatService.create_message(self.user2, self.chat, "Keep", "text")
        msg2 = ChatService.create_message(self.user2, self.chat, "Delete", "text")

        messages = ChatService.get_chat_messages(self.chat, limit=10)
        self.assertEqual(len(messages), 2)

        ChatService.delete_message(self.user2, msg2)

        messages = ChatService.get_chat_messages(self.chat, limit=10)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].id, msg1.id)

    def test_deleted_message_not_in_last_message(self):
        """Test that deleted last message doesn't affect last_message_content."""
        msg1 = ChatService.create_message(self.user2, self.chat, "First", "text")
        msg2 = ChatService.create_message(self.user2, self.chat, "Last", "text")

        # Get last message
        last = ChatService.get_last_message(self.chat)
        self.assertEqual(last.id, msg2.id)

        # Delete last message
        ChatService.delete_message(self.user2, msg2)

        # Last message should now be msg1
        last = ChatService.get_last_message(self.chat)
        self.assertEqual(last.id, msg1.id)

    def test_multiple_deleted_messages_unread_count(self):
        """Test unread count with multiple deleted messages."""
        messages = []
        for i in range(5):
            msg = ChatService.create_message(
                self.user2, self.chat, f"Message {i}", "text"
            )
            messages.append(msg)

        # All 5 unread
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 5)

        # Delete 2, 4 (indices)
        ChatService.delete_message(self.user2, messages[1])
        ChatService.delete_message(self.user2, messages[3])

        # Should be 3
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 3)

        # Delete 1 more
        ChatService.delete_message(self.user2, messages[0])

        # Should be 2
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 2)

    def test_deleted_messages_with_participant_no_last_read_at(self):
        """Test unread count when participant has no last_read_at."""
        # Create participant without last_read_at (None)
        msg1 = ChatService.create_message(self.user2, self.chat, "Msg 1", "text")
        msg2 = ChatService.create_message(self.user2, self.chat, "Msg 2", "text")

        # user1 is participant but never read
        participant = ChatParticipant.objects.get(room=self.chat, user=self.user1)
        self.assertIsNone(participant.last_read_at)

        # Both unread
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 2)

        # Delete one
        ChatService.delete_message(self.user2, msg1)

        # Should be 1
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 1)

    def test_deleted_messages_with_participant_with_last_read_at(self):
        """Test unread count when participant has last_read_at set."""
        msg1 = ChatService.create_message(self.user2, self.chat, "Before read", "text")

        # Mark as read
        ChatService.mark_messages_as_read(self.user1, self.chat)

        # New messages after read
        msg2 = ChatService.create_message(self.user2, self.chat, "After read", "text")
        msg3 = ChatService.create_message(self.user2, self.chat, "Also after", "text")

        # Should be 2 unread
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 2)

        # Delete one after-read message
        ChatService.delete_message(self.user2, msg2)

        # Should be 1
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 1)

    def test_own_deleted_messages_not_in_unread(self):
        """Test that own deleted messages aren't counted."""
        msg1 = ChatService.create_message(self.user1, self.chat, "My msg", "text")
        msg2 = ChatService.create_message(self.user2, self.chat, "Other msg", "text")

        # Should be 1 (only msg2)
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 1)

        # Delete own message
        ChatService.delete_message(self.user1, msg1)

        # Still 1 (own message wasn't counted anyway)
        count = ChatService.get_unread_count(self.user1, self.chat)
        self.assertEqual(count, 1)
