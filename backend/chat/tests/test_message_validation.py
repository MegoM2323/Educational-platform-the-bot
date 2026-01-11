"""
Message validation tests for chat serializer.

Tests validate that the MessageSerializer properly handles:
- Empty strings
- Whitespace-only content
- Unicode whitespace characters
- Valid messages
- XSS protection
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import serializers

from chat.models import ChatRoom, Message, ChatParticipant
from chat.serializers import MessageSerializer

User = get_user_model()


class MessageContentValidationTestCase(TestCase):
    """Test message content validation in MessageSerializer"""

    def setUp(self):
        """Set up test fixtures"""
        self.user1 = User.objects.create_user(
            username="user1", email="user1@example.com", password="testpass123"
        )
        self.user2 = User.objects.create_user(
            username="user2", email="user2@example.com", password="testpass123"
        )
        self.chat_room = ChatRoom.objects.create()
        ChatParticipant.objects.create(room=self.chat_room, user=self.user1)
        ChatParticipant.objects.create(room=self.chat_room, user=self.user2)

    def test_valid_message_content(self):
        """Test that valid message content passes validation"""
        data = {"content": "This is a valid message"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data["content"], "This is a valid message"
        )

    def test_valid_message_with_leading_trailing_whitespace(self):
        """Test that whitespace is trimmed from valid messages"""
        data = {"content": "  valid message with padding  "}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data["content"], "valid message with padding"
        )

    def test_empty_string_rejected(self):
        """Test that empty string is rejected"""
        data = {"content": ""}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_whitespace_only_single_space(self):
        """Test that single space is rejected"""
        data = {"content": " "}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_whitespace_only_multiple_spaces(self):
        """Test that multiple spaces are rejected"""
        data = {"content": "     "}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_whitespace_only_tabs(self):
        """Test that tabs are rejected"""
        data = {"content": "\t\t\t"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_whitespace_only_mixed(self):
        """Test that mixed whitespace (spaces, tabs, newlines) is rejected"""
        data = {"content": " \t \n \t "}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_whitespace_only_newlines(self):
        """Test that newlines are rejected"""
        data = {"content": "\n\n\n"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_unicode_whitespace_nbsp(self):
        """Test that non-breaking space (unicode) is rejected"""
        # U+00A0 - Non-breaking space
        data = {"content": "\u00A0\u00A0\u00A0"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_unicode_whitespace_em_space(self):
        """Test that em-space (unicode) is rejected"""
        # U+2003 - Em-space
        data = {"content": "\u2003\u2003\u2003"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_unicode_whitespace_zero_width_space(self):
        """Test that zero-width space (not true whitespace) passes through validation

        Note: U+200B (zero-width space) is NOT considered whitespace by Python's strip(),
        so it passes validation. This is expected behavior as it's a format control character,
        not a spacing character. For stricter validation, separate regex checks would be needed.
        """
        # U+200B - Zero-width space (format control character)
        data = {"content": "\u200B\u200B"}
        serializer = MessageSerializer(data=data, context={"request": None})
        # Zero-width spaces are not whitespace, so they pass through
        # This is acceptable behavior for now
        self.assertTrue(serializer.is_valid())

    def test_message_with_internal_whitespace_preserved(self):
        """Test that internal whitespace is preserved in valid messages"""
        data = {"content": "hello   world"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["content"], "hello   world")

    def test_message_with_newlines_preserved(self):
        """Test that internal newlines are preserved"""
        data = {"content": "line1\nline2\nline3"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["content"], "line1\nline2\nline3")

    def test_single_character_message(self):
        """Test that single character is accepted"""
        data = {"content": "a"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["content"], "a")

    def test_message_exceeds_max_length(self):
        """Test that message exceeding max length is rejected"""
        from chat.serializers import MESSAGE_MAX_LENGTH

        data = {"content": "a" * (MESSAGE_MAX_LENGTH + 1)}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_message_at_max_length(self):
        """Test that message at exactly max length is accepted"""
        from chat.serializers import MESSAGE_MAX_LENGTH

        data = {"content": "a" * MESSAGE_MAX_LENGTH}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())

    def test_xss_script_tags_removed(self):
        """Test that HTML script tags are removed"""
        data = {"content": "Hello <script>alert('xss')</script> world"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        # bleach removes script tags, leaving text
        self.assertEqual(
            serializer.validated_data["content"], "Hello alert('xss') world"
        )

    def test_xss_img_onerror_removed(self):
        """Test that img onerror handlers are removed"""
        data = {"content": "Image <img src=x onerror='alert(1)'> here"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        # bleach removes img tag, leaving text
        self.assertNotIn("onerror", serializer.validated_data["content"])

    def test_only_html_tags_rejected(self):
        """Test that message with only HTML tags is rejected"""
        data = {"content": "<b></b><i></i>"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_html_tags_with_whitespace_rejected(self):
        """Test that HTML tags with only whitespace is rejected"""
        data = {"content": "<b>   </b>"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_special_characters_preserved(self):
        """Test that special characters are processed (some may be HTML-escaped by bleach for safety)"""
        data = {"content": "Hello! @#$%^&*()_+-=[]{}|;:'\",./<>?"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        # bleach may HTML-escape some special chars like & and < > for XSS safety
        result = serializer.validated_data["content"]
        # Check that message is preserved (even if some chars are HTML-escaped)
        self.assertIn("Hello", result)
        self.assertIn("@#$%", result)

    def test_emoji_preserved(self):
        """Test that emoji characters are preserved"""
        data = {"content": "Hello 👋 World 🌍"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["content"], "Hello 👋 World 🌍")

    def test_cyrillic_characters_preserved(self):
        """Test that Cyrillic characters are preserved"""
        data = {"content": "Привет мир"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["content"], "Привет мир")

    def test_mixed_unicode_preserved(self):
        """Test that mixed Unicode (Cyrillic + emoji + special) is preserved"""
        data = {"content": "Привет 👋 @user #tag"}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["content"], "Привет 👋 @user #tag")

    def test_message_content_not_required_field_behavior(self):
        """Test that content field is required"""
        data = {}
        serializer = MessageSerializer(data=data, context={"request": None})
        self.assertFalse(serializer.is_valid())
        self.assertIn("content", serializer.errors)

    def test_validation_preserves_content_on_success(self):
        """Test that validated content matches expected output"""
        test_cases = [
            ("simple", "simple"),
            ("  trimmed  ", "trimmed"),
            ("with\nnewlines", "with\nnewlines"),
            ("mixed\t\ttabs", "mixed\t\ttabs"),
        ]
        for input_text, expected in test_cases:
            data = {"content": input_text}
            serializer = MessageSerializer(data=data, context={"request": None})
            self.assertTrue(serializer.is_valid(), f"Failed for input: {input_text}")
            self.assertEqual(serializer.validated_data["content"], expected)


class MessageSerializerIntegrationTestCase(TestCase):
    """Integration tests for MessageSerializer with database"""

    def setUp(self):
        """Set up test fixtures"""
        self.user = User.objects.create_user(
            username="testuser", email="test@example.com", password="testpass123"
        )
        self.chat_room = ChatRoom.objects.create()
        ChatParticipant.objects.create(room=self.chat_room, user=self.user)

    def test_create_message_with_valid_content(self):
        """Test creating message with valid content"""
        data = {"content": "Test message"}
        request = type("Request", (), {"user": self.user})()
        serializer = MessageSerializer(data=data, context={"request": request})
        self.assertTrue(serializer.is_valid())

    def test_update_message_content(self):
        """Test updating message content"""
        message = Message.objects.create(
            room=self.chat_room, sender=self.user, content="Original content"
        )
        data = {"content": "Updated content"}
        serializer = MessageSerializer(message, data=data, partial=True)
        self.assertTrue(serializer.is_valid())
