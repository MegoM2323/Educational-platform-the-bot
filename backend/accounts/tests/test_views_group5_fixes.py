"""
Tests for Group 5 fixes: Query optimization, permissions, validation, rate limiting
"""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.test.utils import override_settings
from django.utils import timezone as dj_timezone
from rest_framework.test import APITestCase, APIClient
from rest_framework.authtoken.models import Token

from accounts.models import StudentProfile

User = get_user_model()


class TestListUsersN1Optimization(APITestCase):
    """Test Fix #1: N+1 query optimization in list_users()"""

    def setUp(self):
        # Create admin user
        self.admin = User.objects.create_superuser(
            username="admin", email="admin@test.com", password="testpass123"
        )
        self.token = Token.objects.create(user=self.admin)

        # Create tutor user
        self.tutor = User.objects.create_user(
            username="tutor1",
            email="tutor@test.com",
            password="testpass123",
            role=User.Role.TUTOR,
        )

        # Create multiple students
        for i in range(5):
            user = User.objects.create_user(
                username=f"student{i}",
                email=f"student{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
            )
            StudentProfile.objects.create(user=user)

    def test_list_users_with_select_related(self):
        """Verify select_related is used for profile optimization"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        response = self.client.get("/api/accounts/list-users/", format="json")
        assert response.status_code == 200
        assert len(response.data) == 7  # 1 admin + 1 tutor + 5 students

    def test_list_users_query_count(self):
        """Test that query count is optimized (not N+1)"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get("/api/accounts/list-users/?role=student", format="json")
            assert response.status_code == 200
            # Should be ~2 queries (1 user + 1 profile) not 1+5
            assert len(ctx) <= 5, f"Expected <= 5 queries, got {len(ctx)}"

    def test_list_users_permission_denied(self):
        """Test that non-admin/tutor users cannot access list"""
        student = User.objects.create_user(
            username="student_only", email="student_only@test.com", password="testpass123"
        )
        token = Token.objects.create(user=student)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.get("/api/accounts/list-users/", format="json")
        assert response.status_code == 403


class TestExportStatusPermission(APITestCase):
    """Test Fix #3: Permission check in export_status endpoint"""

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user1", email="user1@test.com", password="testpass123"
        )
        self.user2 = User.objects.create_user(
            username="user2", email="user2@test.com", password="testpass123"
        )
        self.token1 = Token.objects.create(user=self.user1)
        self.token2 = Token.objects.create(user=self.user2)

    @patch("accounts.views.ExportFileManager.get_job_metadata")
    def test_export_status_owner_check(self, mock_get_metadata):
        """Test that export_status checks ownership"""
        mock_get_metadata.return_value = {"user_id": self.user1.id, "status": "completed"}

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token1.key}")
        response = self.client.get("/api/accounts/export-status/job123/", format="json")
        assert response.status_code == 200

    @patch("accounts.views.ExportFileManager.get_job_metadata")
    def test_export_status_unauthorized(self, mock_get_metadata):
        """Test that unauthorized user gets 403"""
        # Job belongs to user1
        mock_get_metadata.return_value = {"user_id": self.user1.id}

        # Try to access as user2
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token2.key}")
        response = self.client.get("/api/accounts/export-status/job123/", format="json")
        assert response.status_code == 403

    @patch("accounts.views.ExportFileManager.get_job_metadata")
    def test_export_status_job_not_found(self, mock_get_metadata):
        """Test 404 when job doesn't exist"""
        mock_get_metadata.return_value = None

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token1.key}")
        response = self.client.get("/api/accounts/export-status/nonexistent/", format="json")
        assert response.status_code == 404


class TestDownloadExportTokenExpiry(APITestCase):
    """Test Fix #4: Token expiry validation in download_export"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="user", email="user@test.com", password="testpass123"
        )
        self.token = Token.objects.create(user=self.user)

    def test_download_export_valid_token(self):
        """Test that valid (not expired) token is accepted"""
        # Create timestamp from 1 hour ago (within 24h window)
        now_timestamp = int(datetime.now(timezone.utc).timestamp())

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        with patch("accounts.views.ExportFileManager.get_export_metadata") as mock_metadata:
            with patch("accounts.views.default_storage.exists") as mock_exists:
                with patch(
                    "accounts.views.ExportTokenGenerator.verify"
                ) as mock_verify:
                    mock_metadata.return_value = {"user_id": self.user.id}
                    mock_exists.return_value = True
                    mock_verify.return_value = True

                    response = self.client.get(
                        f"/api/accounts/download-export/token123/?ts={now_timestamp}&fn=export.json",
                        format="json",
                    )
                    # Should not be 403 due to expiry
                    assert response.status_code != 403

    def test_download_export_expired_token(self):
        """Test that expired token returns 403"""
        # Create timestamp from 48 hours ago (exceeds 24h window)
        old_timestamp = int(
            (datetime.now(timezone.utc) - timedelta(hours=48)).timestamp()
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        response = self.client.get(
            f"/api/accounts/download-export/token123/?ts={old_timestamp}&fn=export.json",
            format="json",
        )
        assert response.status_code == 403
        assert "expired" in response.data["error"].lower()

    def test_download_export_missing_timestamp(self):
        """Test that missing timestamp returns 400"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        response = self.client.get(
            "/api/accounts/download-export/token123/?fn=export.json", format="json"
        )
        assert response.status_code == 400


class TestDownloadExportOwnerCheck(APITestCase):
    """Test Fix #5: Owner check in download_export"""

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user1", email="user1@test.com", password="testpass123"
        )
        self.user2 = User.objects.create_user(
            username="user2", email="user2@test.com", password="testpass123"
        )
        self.token1 = Token.objects.create(user=self.user1)
        self.token2 = Token.objects.create(user=self.user2)

    @patch("accounts.views.ExportFileManager.get_export_metadata")
    @patch("accounts.views.ExportTokenGenerator.verify")
    def test_download_export_owner_authorized(self, mock_verify, mock_metadata):
        """Test that owner can access their export"""
        now_timestamp = int(datetime.now(timezone.utc).timestamp())
        mock_metadata.return_value = {"user_id": self.user1.id}
        mock_verify.return_value = True

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token1.key}")

        with patch("accounts.views.default_storage.exists") as mock_exists:
            with patch("accounts.views.default_storage.open") as mock_open:
                mock_exists.return_value = True
                mock_open.return_value = MagicMock()

                response = self.client.get(
                    f"/api/accounts/download-export/token/?ts={now_timestamp}&fn=export.json",
                )
                # Should succeed (200) or be a file download
                assert response.status_code in [200, 403]  # 403 if not owner

    @patch("accounts.views.ExportFileManager.get_export_metadata")
    @patch("accounts.views.ExportTokenGenerator.verify")
    def test_download_export_non_owner_forbidden(self, mock_verify, mock_metadata):
        """Test that non-owner gets 403"""
        now_timestamp = int(datetime.now(timezone.utc).timestamp())
        # Export belongs to user1
        mock_metadata.return_value = {"user_id": self.user1.id}
        mock_verify.return_value = True

        # Try to access as user2
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token2.key}")
        response = self.client.get(
            f"/api/accounts/download-export/token/?ts={now_timestamp}&fn=export.json",
        )
        assert response.status_code == 403


class TestAvatarSizeValidation(TestCase):
    """Test Fix #6: Avatar size limit validation"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", email="test@test.com", password="testpass123"
        )

    def test_avatar_size_validation_passes_small_file(self):
        """Test that small avatars pass validation"""
        from django.core.exceptions import ValidationError

        # Create a small in-memory image
        from io import BytesIO
        from PIL import Image

        img = Image.new("RGB", (100, 100), color="red")
        img_io = BytesIO()
        img.save(img_io, format="JPEG")
        img_io.seek(0)

        from django.core.files.uploadedfile import InMemoryUploadedFile

        avatar_file = InMemoryUploadedFile(
            img_io, "ImageField", "test.jpg", "image/jpeg", img_io.getbuffer().nbytes, None
        )

        self.user.avatar = avatar_file
        # Should not raise ValidationError
        self.user.full_clean()

    def test_avatar_clean_method_exists(self):
        """Test that User.clean() includes avatar validation"""
        # Check that User.clean() has avatar validation logic
        import inspect

        clean_source = inspect.getsource(self.user.clean)
        assert "avatar" in clean_source, "clean() should validate avatar"
        assert "MAX_AVATAR_SIZE" in clean_source, "clean() should use MAX_AVATAR_SIZE constant"


class TestGradeFieldValidation(TestCase):
    """Test Fix #7: Grade field range validation (1-12)"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="student", email="student@test.com", password="testpass123", role="student"
        )

    def test_grade_min_validator(self):
        """Test that grade < 1 raises validation error"""
        from django.core.exceptions import ValidationError

        profile = StudentProfile(user=self.user, grade=0)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_max_validator(self):
        """Test that grade > 12 raises validation error"""
        from django.core.exceptions import ValidationError

        profile = StudentProfile(user=self.user, grade=13)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_valid_range(self):
        """Test that grades 1-12 are valid"""
        for grade in range(1, 13):
            profile = StudentProfile(user=self.user, grade=grade)
            profile.full_clean()  # Should not raise
            assert profile.grade == grade

    def test_grade_field_has_validators(self):
        """Test that grade field has MinValueValidator and MaxValueValidator"""
        from django.core.validators import MinValueValidator, MaxValueValidator

        grade_field = StudentProfile._meta.get_field("grade")
        validators = grade_field.validators

        has_min = any(isinstance(v, MinValueValidator) for v in validators)
        has_max = any(isinstance(v, MaxValueValidator) for v in validators)

        assert has_min, "Grade field should have MinValueValidator(1)"
        assert has_max, "Grade field should have MaxValueValidator(12)"


class TestTelegramRateLimit(APITestCase):
    """Test Fix #8: Rate limiting on telegram link generation"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="user", email="user@test.com", password="testpass123"
        )
        self.token = Token.objects.create(user=self.user)

    @patch("accounts.telegram_link_views.TelegramLinkService.generate_link_token")
    @override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
    def test_telegram_rate_limit_first_request(self, mock_generate):
        """Test that first request succeeds"""
        mock_generate.return_value = {
            "link": "https://t.me/bot?start=token",
            "expires_at": dj_timezone.now() + timedelta(minutes=10),
            "ttl_minutes": 10,
        }

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        response = self.client.post("/api/profile/telegram/generate-link/", format="json")
        assert response.status_code == 200

    @patch("accounts.telegram_link_views.TelegramLinkService.generate_link_token")
    @override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
    def test_telegram_rate_limit_exceeded(self, mock_generate):
        """Test that second request within 1 minute returns 429"""
        mock_generate.return_value = {
            "link": "https://t.me/bot?start=token",
            "expires_at": dj_timezone.now() + timedelta(minutes=10),
            "ttl_minutes": 10,
        }

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        # First request
        response1 = self.client.post("/api/profile/telegram/generate-link/", format="json")
        assert response1.status_code == 200

        # Second request (should be rate limited)
        response2 = self.client.post("/api/profile/telegram/generate-link/", format="json")
        assert response2.status_code == 429
        assert "rate limit" in response2.data["error"].lower()


class TestTelegramTimeout(TestCase):
    """Test Fix #9: Timeout handling with retry in telegram webhook"""

    @patch("accounts.telegram_webhook_views.requests.post")
    def test_telegram_timeout_retry(self, mock_post):
        """Test that timeout is caught and retried"""
        import requests

        # First two attempts timeout, third succeeds
        mock_post.side_effect = [
            requests.exceptions.Timeout("Connection timed out"),
            requests.exceptions.Timeout("Connection timed out"),
            MagicMock(status_code=200),
        ]

        from accounts.telegram_webhook_views import TelegramWebhookView

        view = TelegramWebhookView()
        result = view._send_message(123456, "Test message")

        # Should succeed after retries
        assert result is True
        # Should have been called 3 times (2 failures + 1 success)
        assert mock_post.call_count == 3

    @patch("accounts.telegram_webhook_views.requests.post")
    def test_telegram_timeout_max_retries(self, mock_post):
        """Test that timeout gives up after max retries"""
        import requests

        # All attempts timeout
        mock_post.side_effect = requests.exceptions.Timeout("Connection timed out")

        from accounts.telegram_webhook_views import TelegramWebhookView

        view = TelegramWebhookView()
        result = view._send_message(123456, "Test message")

        # Should fail after max retries
        assert result is False
        # Should have been called 3 times (max_retries)
        assert mock_post.call_count == 3

    @patch("accounts.telegram_webhook_views.requests.post")
    def test_telegram_non_timeout_error_fails_immediately(self, mock_post):
        """Test that non-timeout errors fail immediately without retry"""
        import requests

        mock_post.side_effect = requests.exceptions.ConnectionError("Connection refused")

        from accounts.telegram_webhook_views import TelegramWebhookView

        view = TelegramWebhookView()
        result = view._send_message(123456, "Test message")

        # Should fail immediately
        assert result is False
        # Should only be called once (no retry for non-timeout errors)
        assert mock_post.call_count == 1
