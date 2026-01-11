import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase

from chat.models import ChatRoom, Message
from chat.permissions import can_access_message
from chat.services.chat_service import ChatService
from materials.models import SubjectEnrollment, Subject

User = get_user_model()


@pytest.mark.django_db
class TestCanAccessMessageFunction(TestCase):
    """Test can_access_message() permission function directly."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@example.com",
            password="pass123",
            role="teacher",
        )

        self.student = User.objects.create_user(
            username="student",
            email="student@example.com",
            password="pass123",
            role="student",
        )

        self.other_student = User.objects.create_user(
            username="other_student",
            email="other@example.com",
            password="pass123",
            role="student",
        )

        self.subject = Subject.objects.create(name="Math")

        SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher,
            subject=self.subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        # Create chat using ChatService to avoid ChatParticipant issues
        self.chat = ChatService.get_or_create_direct_chat(self.teacher, self.student)

        self.message = Message.objects.create(
            room=self.chat,
            sender=self.teacher,
            content="Secret message",
        )

    def test_can_access_message_chat_member(self):
        """Test that chat members can access messages."""
        assert can_access_message(self.student, self.message) is True
        assert can_access_message(self.teacher, self.message) is True

    def test_can_access_message_non_member(self):
        """Test that non-members cannot access messages."""
        assert can_access_message(self.other_student, self.message) is False

    def test_cannot_access_deleted_message_non_author(self):
        """Test that non-authors cannot access deleted messages."""
        self.message.is_deleted = True
        self.message.save()

        assert can_access_message(self.student, self.message) is False

    def test_can_access_deleted_message_author(self):
        """Test that authors can access their deleted messages."""
        self.message.is_deleted = True
        self.message.save()

        assert can_access_message(self.message.sender, self.message) is True

    def test_can_access_message_none_message(self):
        """Test that can_access_message handles None safely."""
        assert can_access_message(self.student, None) is False

    def test_can_access_message_no_room(self):
        """Test that message without room is not accessible."""
        message = Message(sender=self.teacher, content="Test", room=None)
        assert can_access_message(self.student, message) is False

    def test_deactivated_user_cannot_access(self):
        """Test that deactivated users cannot access messages."""
        self.student.is_active = False
        self.student.save()

        assert can_access_message(self.student, self.message) is False

    def test_deleted_chat_blocks_access(self):
        """Test that messages in deleted chats are not accessible."""
        self.chat.is_active = False
        self.chat.save()

        assert can_access_message(self.student, self.message) is False


@pytest.mark.django_db
class TestMessageAccessThrottleConfiguration(TestCase):
    """Test that MessageAccessThrottle is correctly configured."""

    def test_message_access_throttle_exists(self):
        """Verify MessageAccessThrottle is defined."""
        from chat.views import MessageAccessThrottle

        throttle = MessageAccessThrottle()
        assert throttle.scope == "message_access"
        assert throttle.rate == "300/hour"

    def test_message_detail_view_has_throttle(self):
        """Verify MessageDetailView includes MessageAccessThrottle."""
        from chat.views import MessageDetailView

        view = MessageDetailView()
        throttle_classes = view.throttle_classes
        assert len(throttle_classes) > 0

        # Find the throttle in the list
        throttle_names = [throttle.__name__ for throttle in throttle_classes]
        assert "MessageAccessThrottle" in throttle_names

    def test_message_list_view_has_throttle(self):
        """Verify MessageListCreateView includes MessageAccessThrottle."""
        from chat.views import MessageListCreateView

        view = MessageListCreateView()
        throttle_classes = view.throttle_classes
        assert len(throttle_classes) > 0

        # Find the throttle in the list
        throttle_names = [throttle.__name__ for throttle in throttle_classes]
        assert "MessageAccessThrottle" in throttle_names


@pytest.mark.django_db
class TestIDORPrevention(TestCase):
    """Test IDOR (Insecure Direct Object Reference) prevention."""

    def setUp(self):
        self.teacher1 = User.objects.create_user(
            username="teacher1",
            email="teacher1@example.com",
            password="pass123",
            role="teacher",
        )

        self.student1 = User.objects.create_user(
            username="student1",
            email="student1@example.com",
            password="pass123",
            role="student",
        )

        self.student2 = User.objects.create_user(
            username="student2",
            email="student2@example.com",
            password="pass123",
            role="student",
        )

        self.subject = Subject.objects.create(name="Math")

        SubjectEnrollment.objects.create(
            student=self.student1,
            teacher=self.teacher1,
            subject=self.subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        # Create separate chats for different users
        self.chat1 = ChatService.get_or_create_direct_chat(self.teacher1, self.student1)
        self.chat2 = ChatRoom.objects.create(created_by=self.student2)

        self.message1 = Message.objects.create(
            room=self.chat1,
            sender=self.teacher1,
            content="Message in chat1",
        )

        self.message2 = Message.objects.create(
            room=self.chat2,
            sender=self.student2,
            content="Message in chat2",
        )

    def test_user_cannot_access_message_from_different_chat(self):
        """Test that users cannot access messages from chats they're not in."""
        # student1 is in chat1, not chat2
        assert can_access_message(self.student1, self.message1) is True
        assert can_access_message(self.student1, self.message2) is False

    def test_enumeration_prevention(self):
        """Test that message access requires valid chat membership."""
        # Simulate attempting to enumerate messages by ID
        # student2 tries to access message from chat1
        assert can_access_message(self.student2, self.message1) is False

        # Only the actual chat members should have access
        assert can_access_message(self.teacher1, self.message1) is True
        assert can_access_message(self.student1, self.message1) is True

    def test_permission_check_always_runs(self):
        """Test that permission check is always enforced."""
        # Even with valid message object, access requires valid chat membership
        user_not_in_chat = self.student2
        message_in_other_chat = self.message1

        # This should fail because user is not in the chat
        result = can_access_message(user_not_in_chat, message_in_other_chat)
        assert result is False


@pytest.mark.django_db
class TestMessageAccessEdgeCases(TestCase):
    """Test edge cases in message access control."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@example.com",
            password="pass123",
            role="teacher",
        )

        self.student = User.objects.create_user(
            username="student",
            email="student@example.com",
            password="pass123",
            role="student",
        )

        self.admin = User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="pass123",
            role="admin",
            is_staff=True,
        )

        self.subject = Subject.objects.create(name="Math")

        SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher,
            subject=self.subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        self.chat = ChatService.create_or_get_chat(self.teacher, self.student)

        self.message = Message.objects.create(
            room=self.chat,
            sender=self.teacher,
            content="Message",
        )

    def test_deleted_message_not_accessible_to_others(self):
        """Test that deleted messages are not accessible except to author/admin."""
        self.message.is_deleted = True
        self.message.save()

        # Author can access their deleted message
        assert can_access_message(self.message.sender, self.message) is True

        # Other chat member cannot access
        assert can_access_message(self.student, self.message) is False

    def test_admin_can_access_deleted_message(self):
        """Test that admins with is_staff can access deleted messages."""
        self.message.is_deleted = True
        self.message.save()

        # Admin should have staff access (check is_staff in permission logic)
        # Note: can_access_message checks is_staff OR sender_id
        assert can_access_message(self.admin, self.message) is True

    def test_message_without_chat_not_accessible(self):
        """Test that messages without valid chat are not accessible."""
        orphan_message = Message(
            sender=self.teacher,
            content="Orphan message",
            room=None,
        )

        assert can_access_message(self.student, orphan_message) is False
        assert can_access_message(self.teacher, orphan_message) is False

    def test_chat_member_can_access_all_messages(self):
        """Test that valid chat members can access all non-deleted messages."""
        messages = []
        for i in range(5):
            msg = Message.objects.create(
                room=self.chat,
                sender=self.teacher if i % 2 == 0 else self.student,
                content=f"Message {i}",
            )
            messages.append(msg)

        # Both members should access all non-deleted messages
        for msg in messages:
            assert can_access_message(self.student, msg) is True
            assert can_access_message(self.teacher, msg) is True
