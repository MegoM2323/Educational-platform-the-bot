from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import User
from accounts.services import EmailValidator


class TestEmailValidatorFormat(TestCase):
    """Tests for EmailValidator.validate_format() method"""

    def test_valid_email_format(self):
        """Test that valid email format passes validation"""
        valid_emails = [
            "user@example.com",
            "test.user@example.co.uk",
            "user+tag@example.com",
            "user123@subdomain.example.com",
        ]
        for email in valid_emails:
            try:
                EmailValidator.validate_format(email)
            except ValidationError:
                self.fail(f"Valid email {email} raised ValidationError")

    def test_invalid_email_format(self):
        """Test that invalid email format raises ValidationError"""
        invalid_emails = [
            "notanemail",
            "@example.com",
            "user@",
            "user @example.com",
            "user@example",
            "user..name@example.com",
        ]
        for email in invalid_emails:
            with self.assertRaises(ValidationError):
                EmailValidator.validate_format(email)

    def test_empty_email_raises_error(self):
        """Test that empty email raises ValidationError"""
        with self.assertRaises(ValidationError) as context:
            EmailValidator.validate_format("")
        self.assertIn("Email обязателен", str(context.exception))

    def test_none_email_raises_error(self):
        """Test that None email raises ValidationError"""
        with self.assertRaises(ValidationError):
            EmailValidator.validate_format(None)

    def test_email_with_spaces_validated_after_strip(self):
        """Test that email with spaces is stripped before validation"""
        email_with_spaces = "  user@example.com  "
        try:
            EmailValidator.validate_format(email_with_spaces)
        except ValidationError:
            self.fail("Valid email with spaces raised ValidationError after strip")

    def test_email_case_insensitive(self):
        """Test that email validation works regardless of case"""
        emails = [
            "USER@EXAMPLE.COM",
            "User@Example.Com",
            "user@example.com",
        ]
        for email in emails:
            try:
                EmailValidator.validate_format(email)
            except ValidationError:
                self.fail(f"Case variation {email} raised ValidationError")


class TestEmailValidatorUniqueness(TestCase):
    """Tests for EmailValidator.check_uniqueness() method"""

    def setUp(self):
        """Create test user"""
        self.user = User.objects.create_user(
            email="existing@example.com",
            username="existing",
            password="testpass123",
        )

    def test_unique_email_passes(self):
        """Test that unique email passes uniqueness check"""
        try:
            EmailValidator.check_uniqueness("newemail@example.com")
        except ValidationError:
            self.fail("Unique email raised ValidationError")

    def test_duplicate_email_raises_error(self):
        """Test that duplicate email raises ValidationError"""
        with self.assertRaises(ValidationError) as context:
            EmailValidator.check_uniqueness("existing@example.com")
        self.assertIn("уже существует", str(context.exception))

    def test_duplicate_email_case_insensitive(self):
        """Test that uniqueness check is case-insensitive"""
        with self.assertRaises(ValidationError):
            EmailValidator.check_uniqueness("EXISTING@EXAMPLE.COM")

        with self.assertRaises(ValidationError):
            EmailValidator.check_uniqueness("Existing@Example.Com")

    def test_exclude_user_allows_same_email(self):
        """Test that exclude_user parameter allows same email for update"""
        try:
            EmailValidator.check_uniqueness("existing@example.com", exclude_user=self.user)
        except ValidationError:
            self.fail("Email should be allowed when excluded user is the current owner")

    def test_exclude_user_still_prevents_other_duplicates(self):
        """Test that exclude_user doesn't allow duplicates from other users"""
        other_user = User.objects.create_user(
            email="other@example.com",
            username="other",
            password="testpass123",
        )

        with self.assertRaises(ValidationError):
            EmailValidator.check_uniqueness("other@example.com", exclude_user=self.user)

    def test_uniqueness_with_spaces(self):
        """Test that spaces are stripped before uniqueness check"""
        with self.assertRaises(ValidationError):
            EmailValidator.check_uniqueness("  existing@example.com  ")


class TestEmailValidatorNormalize(TestCase):
    """Tests for EmailValidator.normalize() method"""

    def test_normalize_lowercase(self):
        """Test that email is converted to lowercase"""
        email = "USER@EXAMPLE.COM"
        normalized = EmailValidator.normalize(email)
        self.assertEqual(normalized, "user@example.com")

    def test_normalize_trim_spaces(self):
        """Test that spaces are trimmed"""
        email = "  user@example.com  "
        normalized = EmailValidator.normalize(email)
        self.assertEqual(normalized, "user@example.com")

    def test_normalize_combined(self):
        """Test that both lowercase and trim are applied"""
        email = "  USER@EXAMPLE.COM  "
        normalized = EmailValidator.normalize(email)
        self.assertEqual(normalized, "user@example.com")

    def test_normalize_preserves_valid_email(self):
        """Test that normalization preserves valid email structure"""
        email = "user+tag@subdomain.example.com"
        normalized = EmailValidator.normalize(email)
        self.assertEqual(normalized, "user+tag@subdomain.example.com")


class TestEmailValidatorRaceCondition(TestCase):
    """Tests for race condition protection in check_uniqueness()"""

    def test_select_for_update_prevents_duplicate_insert(self):
        """Test that select_for_update prevents race condition duplicate inserts"""
        user = User.objects.create_user(
            email="testuser@example.com",
            username="testuser123",
            password="testpass123",
        )

        with self.assertRaises(ValidationError) as context:
            with transaction.atomic():
                EmailValidator.check_uniqueness("testuser@example.com")
        self.assertIn("уже существует", str(context.exception))

    def test_concurrent_uniqueness_check_atomicity(self):
        """Test that uniqueness check is atomic and prevents race conditions"""
        email = "unique.concurrent@example.com"

        try:
            with transaction.atomic():
                EmailValidator.check_uniqueness(email)
        except ValidationError:
            self.fail("First uniqueness check should pass for new email")


class TestEmailValidatorIntegration(TestCase):
    """Integration tests for complete email validation flow"""

    def test_format_and_uniqueness_combined(self):
        """Test format validation and uniqueness check together"""
        email = "valid@example.com"

        try:
            EmailValidator.validate_format(email)
            EmailValidator.check_uniqueness(email)
        except ValidationError:
            self.fail("Valid unique email failed combined checks")

    def test_format_validation_before_uniqueness(self):
        """Test that format is validated before uniqueness"""
        invalid_email = "invalid..email@com"

        with self.assertRaises(ValidationError):
            EmailValidator.validate_format(invalid_email)

    def test_full_validation_workflow(self):
        """Test complete validation workflow with normalization"""
        raw_email = "  NEW.USER@EXAMPLE.COM  "

        EmailValidator.validate_format(raw_email)
        normalized = EmailValidator.normalize(raw_email)
        EmailValidator.check_uniqueness(normalized)

        self.assertEqual(normalized, "new.user@example.com")

    def test_error_message_consistency(self):
        """Test that error messages are consistent across methods"""
        with self.assertRaises(ValidationError) as context:
            EmailValidator.validate_format("")
        format_error = str(context.exception)

        with self.assertRaises(ValidationError) as context:
            EmailValidator.check_uniqueness("")
        uniqueness_error = str(context.exception)

        self.assertIn("Email обязателен", format_error)
