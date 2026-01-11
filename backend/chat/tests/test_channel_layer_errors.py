"""Tests for channel layer error handling and logging.

Tests verify that:
- ChatConsumer has _broadcast_error_handler method
- Error handling wraps group_send calls
- Logging includes exc_info=True and structured context
- Client receives error notification
"""

import asyncio
import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from channels.testing import WebsocketCommunicator
from chat.consumers import ChatConsumer
from chat.models import ChatRoom, ChatParticipant, Message
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase

User = get_user_model()


class ChatConsumerErrorHandlerTestCase(TestCase):
    """Test that ChatConsumer has proper error handler."""

    def test_broadcast_error_handler_exists(self):
        """Test that _broadcast_error_handler method exists."""
        assert hasattr(ChatConsumer, "_broadcast_error_handler")
        assert callable(getattr(ChatConsumer, "_broadcast_error_handler"))

    def test_broadcast_error_handler_signature(self):
        """Test that _broadcast_error_handler has correct signature."""
        import inspect

        method = getattr(ChatConsumer, "_broadcast_error_handler")
        sig = inspect.signature(method)
        params = list(sig.parameters.keys())
        assert "self" in params
        assert "error" in params
        assert "broadcast_type" in params
        assert "context" in params

    @pytest.mark.asyncio
    async def test_broadcast_error_handler_logs_with_exc_info(self):
        """Test that _broadcast_error_handler logs with exc_info=True."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"
        consumer.send_json = AsyncMock()

        with patch("chat.consumers.logger") as mock_logger:
            error = Exception("Test Redis error")
            await consumer._broadcast_error_handler(
                error, "chat_message", {"room_id": 1, "user_id": 1, "message_id": 1}
            )

            # Verify logger.error was called
            mock_logger.error.assert_called_once()
            call_args = mock_logger.error.call_args

            # Verify exc_info=True
            assert call_args[1].get("exc_info") is True

    @pytest.mark.asyncio
    async def test_broadcast_error_handler_includes_context(self):
        """Test that _broadcast_error_handler includes structured context in logs."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"
        consumer.send_json = AsyncMock()

        context = {
            "room_id": 42,
            "user_id": 7,
            "message_id": 999,
            "error_type": "custom_error",
        }

        with patch("chat.consumers.logger") as mock_logger:
            error = Exception("Test error")
            await consumer._broadcast_error_handler(error, "chat_message", context)

            # Get the call
            call_args = mock_logger.error.call_args
            extra = call_args[1].get("extra", {})

            # Verify context is included
            assert extra.get("room_id") == 42
            assert extra.get("user_id") == 7
            assert extra.get("message_id") == 999

    @pytest.mark.asyncio
    async def test_broadcast_error_handler_includes_error_type(self):
        """Test that error type is logged."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"
        consumer.send_json = AsyncMock()

        with patch("chat.consumers.logger") as mock_logger:
            error = ValueError("Test value error")
            await consumer._broadcast_error_handler(
                error, "user_typing", {"room_id": 1, "user_id": 1}
            )

            call_args = mock_logger.error.call_args
            extra = call_args[1].get("extra", {})

            # Verify error type is captured
            assert extra.get("error_type") == "ValueError"

    @pytest.mark.asyncio
    async def test_broadcast_error_handler_sends_client_notification(self):
        """Test that client receives error notification."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"
        consumer.send_json = AsyncMock()

        error = Exception("Test error")
        await consumer._broadcast_error_handler(
            error, "chat_message", {"room_id": 1, "user_id": 1, "message_id": 1}
        )

        # Verify send_json was called
        consumer.send_json.assert_called_once()
        call_args = consumer.send_json.call_args
        # Get data from positional or keyword arguments
        if call_args[0]:
            data = call_args[0][0]
        else:
            data = call_args[1].get("content", {})

        # Verify error notification structure
        assert isinstance(data, dict)
        assert data.get("type") == "error"
        assert "message" in data
        assert data.get("error_code") == "DELIVERY_FAILED"

    @pytest.mark.asyncio
    async def test_broadcast_error_handler_handles_send_error(self):
        """Test that handler gracefully handles error sending notification."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"

        # Mock send_json to fail
        async def failing_send(*args, **kwargs):
            raise Exception("Send failed")

        consumer.send_json = failing_send

        with patch("chat.consumers.logger") as mock_logger:
            error = Exception("Test error")
            # Should not raise even if send_json fails
            await consumer._broadcast_error_handler(
                error, "chat_message", {"room_id": 1, "user_id": 1}
            )

            # Verify logger.warning was called for send failure
            warning_calls = [
                c
                for c in mock_logger.warning.call_args_list
                if "send error notification" in str(c)
            ]
            assert len(warning_calls) > 0


class ChatConsumerBroadcastErrorLocationTestCase(TestCase):
    """Test that all broadcast calls are wrapped with error handling."""

    def test_connect_has_error_handling(self):
        """Verify connect method has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer.connect)
        # Check that source contains error handler call
        assert "_broadcast_error_handler" in source
        assert "user_joined" in source

    def test_disconnect_has_error_handling(self):
        """Verify disconnect method has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer.disconnect)
        assert "_broadcast_error_handler" in source
        assert "user_left" in source

    def test_message_send_has_error_handling(self):
        """Verify _handle_message_send has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_message_send)
        assert "_broadcast_error_handler" in source
        assert "chat_message" in source

    def test_message_delete_has_error_handling(self):
        """Verify _handle_message_delete has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_message_delete)
        assert "_broadcast_error_handler" in source
        assert "message_deleted" in source

    def test_message_edit_has_error_handling(self):
        """Verify _handle_message_edit has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_message_edit)
        assert "_broadcast_error_handler" in source
        assert "message_edited" in source

    def test_typing_has_error_handling(self):
        """Verify _handle_typing has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_typing)
        assert "_broadcast_error_handler" in source
        assert "user_typing" in source

    def test_read_has_error_handling(self):
        """Verify _handle_read has try/except for group_send."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_read)
        assert "_broadcast_error_handler" in source
        assert "messages_read" in source


class ChatConsumerErrorContextTestCase(TestCase):
    """Test that error context includes correct fields."""

    def test_user_joined_context_has_room_and_user(self):
        """Test that user_joined error includes room_id and user_id."""
        import inspect

        source = inspect.getsource(ChatConsumer.connect)
        # Verify context dict is being passed
        assert "room_id" in source
        assert "user_id" in source

    def test_chat_message_context_has_message_id(self):
        """Test that chat_message error includes message_id."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_message_send)
        assert "message_id" in source

    def test_message_edited_context_has_content_length(self):
        """Test that message_edited error includes content_length."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_message_edit)
        assert "content_length" in source

    def test_user_typing_context_has_is_typing(self):
        """Test that user_typing error includes is_typing state."""
        import inspect

        source = inspect.getsource(ChatConsumer._handle_typing)
        assert "is_typing" in source


class BroadcastErrorLogValidationTestCase(TestCase):
    """Validate that error logging follows best practices."""

    @pytest.mark.asyncio
    async def test_error_message_format(self):
        """Test that error message includes broadcast type."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"
        consumer.send_json = AsyncMock()

        with patch("chat.consumers.logger") as mock_logger:
            await consumer._broadcast_error_handler(
                Exception("Test"),
                "chat_message",
                {"room_id": 1, "user_id": 1},
            )

            call_args = mock_logger.error.call_args
            message = call_args[0][0]

            # Verify message is descriptive
            assert "Failed to broadcast" in message
            assert "chat_message" in message

    @pytest.mark.asyncio
    async def test_broadcast_type_always_logged(self):
        """Test that broadcast_type is always in extra context."""
        consumer = ChatConsumer()
        consumer.room_group_name = "chat_test"
        consumer.send_json = AsyncMock()

        broadcast_types = [
            "user_joined",
            "user_left",
            "chat_message",
            "message_deleted",
            "message_edited",
            "user_typing",
            "messages_read",
        ]

        with patch("chat.consumers.logger") as mock_logger:
            for btype in broadcast_types:
                mock_logger.reset_mock()
                await consumer._broadcast_error_handler(
                    Exception("Test"), btype, {"room_id": 1, "user_id": 1}
                )

                call_args = mock_logger.error.call_args
                extra = call_args[1].get("extra", {})
                assert extra.get("broadcast_type") == btype
