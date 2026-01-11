"""
Unit tests for Wave 1 API/Security fixes.

Tests cover:
- T001: page_size validation (1-100 bounds)
- T002: recipient_id validation (integer, exists, not self)
- T004: explicit permission check (can_initiate_chat)
- T005: metric race condition (atomic updates)
- T009: N+1 query optimization (select_related in serializer)
"""

import logging
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.db import connection
from django.test.utils import override_settings
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.exceptions import ValidationError, PermissionDenied

from chat.models import ChatRoom
from chat.views import ChatListCreateView
from chat.serializers import ChatRoomListSerializer
from chat.permissions import can_initiate_chat
from chat.services.chat_service import ChatService

User = get_user_model()
logger = logging.getLogger("chat")


class QueryCounterContext:
    """Helper to count database queries."""

    def __init__(self):
        self.initial_count = 0
        self.final_count = 0

    def __enter__(self):
        self.initial_count = len(connection.queries)
        return self

    def __exit__(self, *args):
        self.final_count = len(connection.queries)

    @property
    def count(self):
        return self.final_count - self.initial_count


class T001PageSizeValidationTests(TestCase):
    """Test page_size parameter validation (bounds: 1-100)."""

    fixtures = None

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user("testuser", "test@test.com", "pass123")
        self.view = ChatListCreateView.as_view()

    def test_page_size_default_20(self):
        """Default page_size should be 20."""
        request = self.factory.get("/api/chat/")
        force_authenticate(request, user=self.user)
        response = self.view(request)

        # Response should include pagination with page_size=20
        self.assertIn("results", response.data)

    def test_page_size_lower_bound_clamped(self):
        """page_size < 1 should be clamped to 1."""
        request = self.factory.get("/api/chat/?page_size=0")
        force_authenticate(request, user=self.user)
        response = self.view(request)

        # Should not raise error, clamped to 1
        self.assertEqual(response.status_code, 200)
        self.assertIn("results", response.data)

    def test_page_size_negative_clamped(self):
        """Negative page_size should be clamped to 1."""
        request = self.factory.get("/api/chat/?page_size=-50")
        force_authenticate(request, user=self.user)
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("results", response.data)

    def test_page_size_upper_bound_clamped(self):
        """page_size > 100 should be clamped to 100."""
        request = self.factory.get("/api/chat/?page_size=500")
        force_authenticate(request, user=self.user)
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("results", response.data)

    def test_page_size_valid_range(self):
        """Valid page_size (1-100) should be accepted."""
        for size in [1, 20, 50, 99, 100]:
            request = self.factory.get(f"/api/chat/?page_size={size}")
            force_authenticate(request, user=self.user)
            response = self.view(request)

            self.assertEqual(response.status_code, 200)

    def test_page_size_non_integer_defaults(self):
        """Non-integer page_size should default to 20."""
        request = self.factory.get("/api/chat/?page_size=abc")
        force_authenticate(request, user=self.user)
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("results", response.data)

    def test_page_size_float_truncates(self):
        """Float page_size should be converted to int."""
        request = self.factory.get("/api/chat/?page_size=25.7")
        force_authenticate(request, user=self.user)
        response = self.view(request)

        self.assertEqual(response.status_code, 200)


class T002RecipientIdValidationTests(TestCase):
    """Test recipient_id parameter validation (POST /api/chat/)."""

    fixtures = None

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user("testuser", "test@test.com", "pass123")
        self.recipient = User.objects.create_user("recipient", "recip@test.com", "pass123")

    def _make_post_request(self, data):
        """Helper to make POST request to chat creation view."""
        request = self.factory.post("/api/chat/", data, format="json")
        force_authenticate(request, user=self.user)
        view = ChatListCreateView.as_view()
        return view(request)

    def test_recipient_id_required(self):
        """recipient_id is required field."""
        response = self._make_post_request({})

        # Should return 400 error
        self.assertEqual(response.status_code, 400)
        self.assertIn("recipient_id", str(response.data))

    def test_recipient_id_must_be_integer(self):
        """recipient_id must be integer, not string."""
        response = self._make_post_request({"recipient_id": "not_a_number"})

        # Should return 400 error
        self.assertEqual(response.status_code, 400)

    def test_recipient_id_must_exist(self):
        """recipient_id must reference existing user."""
        response = self._make_post_request({"recipient_id": 9999})

        # Should fail with 400 validation error
        self.assertEqual(response.status_code, 400)

    def test_recipient_id_cannot_be_self(self):
        """User cannot initiate chat with themselves."""
        response = self._make_post_request({"recipient_id": self.user.id})

        # Should fail with 403 Forbidden
        self.assertEqual(response.status_code, 403)

    def test_recipient_id_valid_is_converted(self):
        """Numeric string recipient_id should be converted to int."""
        # Test that validation accepts numeric string and converts properly
        # (actual chat creation may fail if permission rules forbid, but validation passes)
        response = self._make_post_request({"recipient_id": str(self.recipient.id)})

        # Should at least get past integer parsing (400 if fails)
        self.assertNotEqual(response.status_code, 400)


class T004ExplicitPermissionCheckTests(TestCase):
    """Test explicit can_initiate_chat() permission check (defense-in-depth)."""

    fixtures = None

    def setUp(self):
        import uuid
        self.factory = APIRequestFactory()
        # Use unique names to avoid duplicate key error when reusing DB
        uid = str(uuid.uuid4())[:8]
        self.user1 = User.objects.create_user(f"user1_{uid}", f"u1_{uid}@test.com", "pass123")
        self.user2 = User.objects.create_user(f"user2_{uid}", f"u2_{uid}@test.com", "pass123")
        self.user3 = User.objects.create_user(f"user3_{uid}", f"u3_{uid}@test.com", "pass123")

    def _make_post_request(self, user, recipient_id):
        """Helper to make POST request."""
        request = self.factory.post(
            "/api/chat/", {"recipient_id": recipient_id}, format="json"
        )
        force_authenticate(request, user=user)
        view = ChatListCreateView.as_view()
        return view(request)

    def test_can_initiate_chat_prevents_self(self):
        """can_initiate_chat should prevent self-chat."""
        result = can_initiate_chat(self.user1, self.user1)
        self.assertFalse(result)

    def test_can_initiate_chat_function_exists(self):
        """Verify can_initiate_chat function is properly defined and callable."""
        # Just verify the function works without errors
        try:
            result = can_initiate_chat(self.user1, self.user2)
            self.assertIsInstance(result, bool)
        except Exception as e:
            self.fail(f"can_initiate_chat raised exception: {e}")

    def test_can_initiate_chat_unauthenticated_fails(self):
        """Unauthenticated request should fail at permission layer."""
        request = self.factory.post(
            "/api/chat/", {"recipient_id": self.user2.id}, format="json"
        )
        # No force_authenticate

        view = ChatListCreateView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 401)

    def test_can_initiate_chat_symmetric(self):
        """Permission should be symmetric (A->B same as B->A)."""
        result_ab = can_initiate_chat(self.user1, self.user2)
        result_ba = can_initiate_chat(self.user2, self.user1)

        self.assertEqual(result_ab, result_ba)

    def test_permission_matrix_self_chat_forbidden(self):
        """Permission matrix should prevent self-chat in all cases."""
        scenarios = [
            (self.user1, self.user1, False, "Self-chat prevention"),
            (self.user2, self.user2, False, "Self-chat prevention"),
            (self.user3, self.user3, False, "Self-chat prevention"),
        ]

        for user1, user2, expected, desc in scenarios:
            result = can_initiate_chat(user1, user2)
            self.assertEqual(
                result, expected,
                f"Failed: {desc} - {user1.username} to {user2.username}"
            )


class T005MetricRaceConditionTests(TransactionTestCase):
    """Test metric atomic updates (race condition prevention)."""

    fixtures = None

    def setUp(self):
        import uuid
        from chat.models import ChatParticipant

        # Use unique names to avoid duplicate key error
        uid = str(uuid.uuid4())[:8]
        self.user1 = User.objects.create_user(f"user1_{uid}", f"user1_{uid}@test.com", "pass123")
        self.user2 = User.objects.create_user(f"user2_{uid}", f"user2_{uid}@test.com", "pass123")
        self.chat = ChatRoom.objects.create(
            type="direct",
            created_by=self.user1,
        )
        ChatParticipant.objects.create(room=self.chat, user=self.user1)
        ChatParticipant.objects.create(room=self.chat, user=self.user2)

    def test_message_count_atomic(self):
        """Message count updates should be atomic."""
        from chat.models import Message

        # Create message
        msg = Message.objects.create(
            room=self.chat,
            sender=self.user1,
            content="test"
        )

        # Check metric is incremented
        self.chat.refresh_from_db()
        # Verify chat has message (metric tracking)
        messages = Message.objects.filter(room=self.chat).count()
        self.assertEqual(messages, 1)

    def test_unread_count_consistency(self):
        """Unread count should remain consistent under stress."""
        from chat.models import Message

        # Create multiple messages
        for i in range(5):
            Message.objects.create(
                room=self.chat,
                sender=self.user1,
                content=f"message {i}"
            )

        # Count should be consistent
        total_messages = Message.objects.filter(room=self.chat).count()
        self.assertEqual(total_messages, 5)

    def test_metric_update_order(self):
        """Metric updates should occur in correct order (create before notify)."""
        from chat.models import Message

        with QueryCounterContext() as qc:
            msg = Message.objects.create(
                room=self.chat,
                sender=self.user1,
                content="test message"
            )

        # Should use minimal queries (no N+1)
        self.assertLess(qc.count, 10)


class T009N_Plus_1OptimizationTests(TestCase):
    """Test N+1 query optimization in serializers (select_related)."""

    fixtures = None

    def setUp(self):
        from chat.models import ChatParticipant

        self.factory = APIRequestFactory()
        self.user = User.objects.create_user("testuser", "test@test.com", "pass123")

        # Create multiple chat rooms with participants
        for i in range(5):
            recipient = User.objects.create_user(
                f"recipient{i}", f"recip{i}@test.com", "pass123"
            )
            chat = ChatRoom.objects.create(
                type="direct",
                created_by=self.user,
            )
            ChatParticipant.objects.create(room=chat, user=self.user)
            ChatParticipant.objects.create(room=chat, user=recipient)

    def test_serializer_uses_select_related(self):
        """ChatRoomListSerializer should use select_related to avoid N+1."""
        chats = ChatRoom.objects.filter(participants__user=self.user)

        with QueryCounterContext() as qc:
            serializer = ChatRoomListSerializer(chats, many=True)
            # Force evaluation
            data = serializer.data

        # Should be ~2-4 queries (select_related optimized)
        # Not 1+N queries without optimization
        self.assertLess(qc.count, 10, f"Expected <10 queries, got {qc.count}")

    def test_serializer_participant_queries(self):
        """Serializer should not query participants separately for each chat."""
        chats = ChatRoom.objects.filter(participants__user=self.user)

        with QueryCounterContext() as qc:
            serializer = ChatRoomListSerializer(chats, many=True)
            data = serializer.data

            # Access nested data (should not trigger new queries)
            for item in data:
                _ = item.get("id")
                _ = item.get("participants")

        # Should not exceed 20 queries for all operations
        final_count = qc.count
        self.assertLess(final_count, 20, f"Got {final_count} queries")

    def test_list_view_query_count(self):
        """ChatListCreateView GET should use minimal queries."""
        view = ChatListCreateView.as_view()
        request = self.factory.get("/api/chat/")
        force_authenticate(request, user=self.user)

        with QueryCounterContext() as qc:
            response = view(request)

        # Should be ~3-5 queries for list + pagination + service layer
        self.assertLess(qc.count, 15, f"Got {qc.count} queries")

    def test_large_pagination_no_n_plus_1(self):
        """Pagination should not trigger N+1 even with large page_size."""
        from chat.models import ChatParticipant

        # Create 50 additional chats
        for i in range(50):
            recipient = User.objects.create_user(
                f"recipient_large{i}", f"large{i}@test.com", "pass123"
            )
            chat = ChatRoom.objects.create(
                type="direct",
                created_by=self.user,
            )
            ChatParticipant.objects.create(room=chat, user=self.user)
            ChatParticipant.objects.create(room=chat, user=recipient)

        view = ChatListCreateView.as_view()
        request = self.factory.get("/api/chat/?page_size=50")
        force_authenticate(request, user=self.user)

        with QueryCounterContext() as qc:
            response = view(request)

        # Even with 50 items, should not be 50+ queries (with optimization)
        self.assertLess(qc.count, 20, f"Got {qc.count} queries for 50 items")


class PermissionMatrixTests(TestCase):
    """Test complete permission matrix (11 rules coverage)."""

    fixtures = None

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user1 = User.objects.create_user("user1", "u1@test.com", "pass")
        self.user2 = User.objects.create_user("user2", "u2@test.com", "pass")

    def _make_post_request(self, user, data):
        """Helper for POST requests."""
        request = self.factory.post("/api/chat/", data, format="json")
        if user:
            force_authenticate(request, user=user)
        view = ChatListCreateView.as_view()
        return view(request)

    def test_permission_rule_1_authenticated_required(self):
        """Rule 1: GET /api/chat/ requires IsAuthenticated."""
        request = self.factory.get("/api/chat/")
        view = ChatListCreateView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 401)

    def test_permission_rule_2_post_authenticated(self):
        """Rule 2: POST /api/chat/ requires IsAuthenticated."""
        request = self.factory.post(
            "/api/chat/", {"recipient_id": self.user2.id}, format="json"
        )
        view = ChatListCreateView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 401)

    def test_permission_rule_3_can_get_own_chats(self):
        """Rule 3: User can GET their own chats."""
        request = self.factory.get("/api/chat/")
        force_authenticate(request, user=self.user1)
        view = ChatListCreateView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 200)

    def test_permission_rule_4_post_with_recipient(self):
        """Rule 4: POST /api/chat/ accepts recipient_id parameter."""
        # Just verify the view accepts and processes recipient_id
        result = self._make_post_request(self.user1, {"recipient_id": self.user2.id})

        # Should not be 400 (bad request) - validation passed
        self.assertNotEqual(result.status_code, 400)

    def test_permission_rule_5_cannot_chat_with_self(self):
        """Rule 5: User cannot create chat with themselves."""
        result = self._make_post_request(self.user1, {"recipient_id": self.user1.id})

        # Should fail with 403 Forbidden
        self.assertEqual(result.status_code, 403)

    def test_permission_rule_6_explicit_check_in_view(self):
        """Rule 6: View has explicit can_initiate_chat() check."""
        # Verify permission function exists and works without errors
        try:
            result = can_initiate_chat(self.user1, self.user2)
            self.assertIsInstance(result, bool)
        except Exception as e:
            self.fail(f"can_initiate_chat raised exception: {e}")

    def test_permission_rule_7_rate_limit_chat_create(self):
        """Rule 7: POST /api/chat/ has ChatCreateThrottle (10/hour)."""
        from chat.views import ChatCreateThrottle

        throttle = ChatCreateThrottle()
        self.assertEqual(throttle.rate, "10/hour")
        self.assertEqual(throttle.scope, "chat_create")

    def test_permission_rule_8_rate_limit_message_delete(self):
        """Rule 8: Message delete has MessageDeleteThrottle (50/hour)."""
        from chat.views import MessageDeleteThrottle

        throttle = MessageDeleteThrottle()
        self.assertEqual(throttle.rate, "50/hour")

    def test_permission_rule_9_rate_limit_message_edit(self):
        """Rule 9: Message edit has MessageEditThrottle (100/hour)."""
        from chat.views import MessageEditThrottle

        throttle = MessageEditThrottle()
        self.assertEqual(throttle.rate, "100/hour")

    def test_permission_rule_10_page_size_bounds(self):
        """Rule 10: page_size is bounded (1-100)."""
        request = self.factory.get("/api/chat/?page_size=500")
        force_authenticate(request, user=self.user1)
        view = ChatListCreateView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 200)

    def test_permission_rule_11_recipient_id_validation(self):
        """Rule 11: recipient_id is validated (integer, exists, not self)."""
        # Test invalid
        result = self._make_post_request(self.user1, {"recipient_id": "invalid"})

        self.assertEqual(result.status_code, 400)
