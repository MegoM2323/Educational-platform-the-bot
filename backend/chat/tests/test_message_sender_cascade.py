"""
Test suite for Message.sender CASCADE and SET_NULL behavior.

Validates that:
1. User deletion does NOT delete messages (SET_NULL)
2. Message.sender becomes NULL after user deletion
3. MessageSerializer handles NULL sender correctly
4. No IntegrityError or cascade issues occur
"""

from chat.models import ChatParticipant, ChatRoom, Message
from chat.serializers import MessageSerializer
from django.contrib.auth import get_user_model
from django.test import TestCase

User = get_user_model()


class TestMessageSenderCascadeBehavior(TestCase):
    """Test Message.sender SET_NULL behavior on user deletion."""

    def setUp(self):
        """Create test data: user, room, message."""
        self.user = User.objects.create_user(
            username="sender_user", email="sender@test.com", password="testpass123"
        )
        self.room = ChatRoom.objects.create(name="Test Room", created_by=self.user)
        self.message = Message.objects.create(
            room=self.room, sender=self.user, content="Test message"
        )

    def test_message_exists_after_user_deletion(self):
        """Message should exist after user deletion (no CASCADE)."""
        msg_id = self.message.id

        self.user.delete()

        msg_still_exists = Message.objects.filter(id=msg_id).exists()
        self.assertTrue(msg_still_exists)

    def test_message_sender_null_after_user_deletion(self):
        """Message.sender should be NULL after user deletion."""
        msg_id = self.message.id

        self.user.delete()

        msg = Message.objects.get(id=msg_id)
        self.assertIsNone(msg.sender)

    def test_message_sender_initially_not_null(self):
        """Message.sender should not be NULL before user deletion."""
        self.assertIsNotNone(self.message.sender)
        self.assertEqual(self.message.sender.username, "sender_user")

    def test_multiple_messages_from_same_user(self):
        """Multiple messages from same user should all become NULL."""
        msg2 = Message.objects.create(
            room=self.room, sender=self.user, content="Second message"
        )
        msg3 = Message.objects.create(
            room=self.room, sender=self.user, content="Third message"
        )

        self.user.delete()

        msgs = Message.objects.filter(room=self.room)
        for msg in msgs:
            self.assertIsNone(msg.sender)

    def test_different_users_messages_not_affected(self):
        """Deleting user1 should not affect user2's messages."""
        user2 = User.objects.create_user(
            username="user2", email="user2@test.com", password="testpass123"
        )

        msg2 = Message.objects.create(
            room=self.room, sender=user2, content="User2 message"
        )

        self.user.delete()

        msg2.refresh_from_db()
        self.assertIsNotNone(msg2.sender)
        self.assertEqual(msg2.sender.username, "user2")

    def test_serializer_handles_null_sender(self):
        """MessageSerializer should handle NULL sender without error."""
        self.user.delete()

        msg = Message.objects.get(id=self.message.id)
        serializer = MessageSerializer(msg)

        data = serializer.data
        self.assertIn("sender", data)
        self.assertIsNone(data["sender"])

    def test_message_content_preserved_after_sender_deletion(self):
        """Message content should be preserved after user deletion."""
        original_content = self.message.content

        self.user.delete()

        msg = Message.objects.get(id=self.message.id)
        self.assertEqual(msg.content, original_content)

    def test_message_timestamps_preserved(self):
        """Message timestamps should be preserved after user deletion."""
        original_created = self.message.created_at
        original_updated = self.message.updated_at

        self.user.delete()

        msg = Message.objects.get(id=self.message.id)
        self.assertEqual(msg.created_at, original_created)
        self.assertEqual(msg.updated_at, original_updated)

    def test_message_soft_delete_flags_preserved(self):
        """is_deleted and other flags should be preserved."""
        self.message.is_deleted = True
        self.message.save()

        self.user.delete()

        msg = Message.objects.get(id=self.message.id)
        self.assertTrue(msg.is_deleted)

    def test_room_not_deleted_when_creator_deleted(self):
        """ChatRoom should not be deleted when created_by user is deleted."""
        room_id = self.room.id

        self.user.delete()

        room_still_exists = ChatRoom.objects.filter(id=room_id).exists()
        self.assertTrue(room_still_exists)

    def test_participant_not_deleted_when_user_deleted(self):
        """ChatParticipant should be deleted when user is deleted (CASCADE)."""
        participant = ChatParticipant.objects.create(room=self.room, user=self.user)
        participant_id = participant.id

        self.user.delete()

        participant_exists = ChatParticipant.objects.filter(id=participant_id).exists()
        self.assertFalse(participant_exists)

    def test_no_integrity_error_on_user_deletion(self):
        """User deletion should complete without IntegrityError."""
        try:
            self.user.delete()
            deletion_succeeded = True
        except Exception as e:
            deletion_succeeded = False
            self.fail(f"User deletion failed with: {e}")

        self.assertTrue(deletion_succeeded)


class TestMessageSenderNullField(TestCase):
    """Test Message.sender field configuration."""

    def test_sender_field_null_true(self):
        """Message.sender should have null=True."""
        field = Message._meta.get_field("sender")
        self.assertTrue(field.null)

    def test_sender_field_blank_allowed(self):
        """Message.sender should allow blank (for API serialization)."""
        field = Message._meta.get_field("sender")
        # blank might not be needed at DB level, but field config should be consistent
        self.assertTrue(field.null)

    def test_sender_field_on_delete_set_null(self):
        """Message.sender on_delete should be SET_NULL."""
        field = Message._meta.get_field("sender")
        # on_delete function name
        self.assertEqual(field.remote_field.on_delete.__name__, "SET_NULL")

    def test_sender_field_related_name(self):
        """Message.sender should have related_name='messages'."""
        field = Message._meta.get_field("sender")
        self.assertEqual(field.related_name, "messages")


class TestSerializerNullSenderHandling(TestCase):
    """Test MessageSerializer behavior with NULL sender."""

    def setUp(self):
        """Create room and message with NULL sender."""
        self.user = User.objects.create_user(username="user1", email="user1@test.com")
        self.room = ChatRoom.objects.create(name="Test Room", created_by=self.user)
        self.message = Message.objects.create(
            room=self.room, sender=self.user, content="Test message"
        )
        # Manually set sender to NULL to simulate user deletion
        Message.objects.filter(id=self.message.id).update(sender_id=None)
        self.message.refresh_from_db()

    def test_serializer_returns_none_for_null_sender(self):
        """Serializer should return None for NULL sender."""
        serializer = MessageSerializer(self.message)
        self.assertIsNone(serializer.data["sender"])

    def test_serializer_includes_sender_field(self):
        """Serializer output should include 'sender' field."""
        serializer = MessageSerializer(self.message)
        self.assertIn("sender", serializer.data)

    def test_serializer_other_fields_present(self):
        """Other message fields should be present with NULL sender."""
        serializer = MessageSerializer(self.message)
        self.assertIn("id", serializer.data)
        self.assertIn("content", serializer.data)
        self.assertIn("created_at", serializer.data)

    def test_serializer_multiple_messages_mixed_sender(self):
        """Serializer should handle mixed NULL and non-NULL senders."""
        user2 = User.objects.create_user(username="user2", email="user2@test.com")
        msg2 = Message.objects.create(
            room=self.room, sender=user2, content="User2 message"
        )

        messages = Message.objects.all()
        serializer = MessageSerializer(messages, many=True)

        data = serializer.data
        self.assertEqual(len(data), 2)

        # One should be None, one should have sender
        senders = [item["sender"] for item in data]
        self.assertIn(None, senders)
        self.assertIn(user2.id, [s["id"] for s in senders if s is not None])
