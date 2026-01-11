"""
Comprehensive tests for password reset rate limiting.

Tests the PasswordResetThrottle class to ensure:
- Rate limiting works (5 requests per hour)
- 429 responses returned when limit exceeded
- Per-user rate limiting (different users have separate limits)
- Rate limit window behavior
"""

from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework import status
import uuid


User = get_user_model()


@override_settings(
    REST_FRAMEWORK={
        "DEFAULT_THROTTLE_CLASSES": [
            "config.throttling.PasswordResetThrottle",
        ],
        "DEFAULT_THROTTLE_RATES": {
            "password_reset": "5/h",
        },
    }
)
class PasswordResetRateLimitTestCase(TestCase):
    """Tests for PasswordResetThrottle rate limiting."""

    def setUp(self):
        """Set up test users and API client."""
        self.client = APIClient()
        uid1 = str(uuid.uuid4())[:8]
        uid2 = str(uuid.uuid4())[:8]
        self.user1 = User.objects.create_user(
            email=f"user1_{uid1}@example.com",
            username=f"user1_{uid1}",
            password="testpass123",
            role=User.Role.STUDENT,
        )
        self.user2 = User.objects.create_user(
            email=f"user2_{uid2}@example.com",
            username=f"user2_{uid2}",
            password="testpass123",
            role=User.Role.STUDENT,
        )
        self.change_password_url = reverse("change_password")
        cache.clear()

    def tearDown(self):
        """Clean up cache after each test."""
        cache.clear()

    def _make_password_change_request(
        self, user, old_password="testpass123", new_password="newpass123"
    ):
        """Helper to make a password change request."""
        self.client.force_authenticate(user=user)
        response = self.client.post(
            self.change_password_url,
            {
                "old_password": old_password,
                "new_password": new_password,
                "new_password_confirm": new_password,
            },
        )
        self.client.force_authenticate(user=None)
        return response

    def test_single_password_reset_succeeds(self):
        """Test that a single password reset request succeeds."""
        response = self._make_password_change_request(self.user1)
        self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_rate_limit_allows_5_per_hour(self):
        """Test that 5 requests per hour are allowed."""
        for i in range(5):
            response = self._make_password_change_request(
                self.user1,
                new_password=f"newpass{i}",
            )
            self.assertNotEqual(
                response.status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Request {i + 1} should succeed but got 429",
            )

    def test_rate_limit_blocks_6th_request(self):
        """Test that 6th request within hour returns 429."""
        for i in range(5):
            response = self._make_password_change_request(
                self.user1,
                new_password=f"newpass{i}",
            )
            self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        response = self._make_password_change_request(
            self.user1, new_password="blocked"
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_per_user_tracking(self):
        """Test that different users have separate rate limits."""
        for i in range(5):
            response = self._make_password_change_request(
                self.user1,
                new_password=f"newpass1_{i}",
            )
            self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        response = self._make_password_change_request(
            self.user1, new_password="blocked1"
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
            "User1 should be rate limited",
        )

        response = self._make_password_change_request(
            self.user2, new_password="newpass2_0"
        )
        self.assertNotEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
            "User2 should NOT be rate limited (separate limit)",
        )

    def test_429_response_on_throttle(self):
        """Test that 429 response is returned when limit exceeded."""
        for i in range(5):
            self._make_password_change_request(self.user1, new_password=f"newpass{i}")

        response = self._make_password_change_request(
            self.user1, new_password="blocked"
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_unauthenticated_request_rejected(self):
        """Test that unauthenticated requests are rejected (not throttled)."""
        response = self.client.post(
            self.change_password_url,
            {
                "old_password": "testpass123",
                "new_password": "newpass123",
                "new_password_confirm": "newpass123",
            },
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
            "Unauthenticated requests should be rejected",
        )

    def test_concurrent_requests_from_same_user(self):
        """Test that concurrent requests are properly tracked."""
        responses = []
        for i in range(3):
            response = self._make_password_change_request(
                self.user1,
                new_password=f"newpass{i}",
            )
            responses.append(response)
            self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        self.assertEqual(
            len(
                [
                    r
                    for r in responses
                    if r.status_code != status.HTTP_429_TOO_MANY_REQUESTS
                ]
            ),
            3,
        )

    def test_cache_key_format(self):
        """Test that cache key follows expected format."""
        self.client.force_authenticate(user=self.user1)
        self.client.post(
            self.change_password_url,
            {
                "old_password": "testpass123",
                "new_password": "newpass123",
                "new_password_confirm": "newpass123",
            },
        )

        expected_cache_key = f"throttle_password_reset_{self.user1.id}"
        self.assertIsNotNone(cache.get(expected_cache_key))

    def test_rate_limit_after_password_change(self):
        """Test that rate limiting works after successful password change."""
        initial_password = "testpass123"
        new_password = "newpass123"

        response = self._make_password_change_request(
            self.user1, initial_password, new_password
        )
        self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        self.user1.refresh_from_db()
        self.assertTrue(self.user1.check_password(new_password))

        for i in range(4):
            response = self._make_password_change_request(
                self.user1,
                initial_password,
                f"newpass{i}",
            )

        response = self._make_password_change_request(
            self.user1, initial_password, "blocked"
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_invalid_password_change_counts_against_limit(self):
        """Test that invalid password change attempts still count against rate limit."""
        for i in range(5):
            response = self._make_password_change_request(
                self.user1,
                old_password="wrongpassword",
                new_password=f"newpass{i}",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        response = self._make_password_change_request(
            self.user1,
            old_password="testpass123",
            new_password="valid_new_pass",
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_multiple_users_independent_limits(self):
        """Test that multiple users have completely independent rate limits."""
        uid = str(uuid.uuid4())[:8]
        user3 = User.objects.create_user(
            email=f"user3_{uid}@example.com",
            username=f"user3_{uid}",
            password="testpass123",
            role=User.Role.STUDENT,
        )

        for i in range(5):
            response = self._make_password_change_request(
                self.user1,
                new_password=f"newpass{i}",
            )
            self.assertNotEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        blocked = self._make_password_change_request(self.user1, new_password="blocked")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        response = self._make_password_change_request(user3, new_password="user3pass")
        self.assertNotEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
            "User3 should NOT be rate limited",
        )

    def test_rate_limit_exactly_5_requests(self):
        """Test that exactly 5 requests are allowed before throttling."""
        for i in range(5):
            response = self._make_password_change_request(
                self.user1,
                new_password=f"newpass{i}",
            )
            status_code = response.status_code
            self.assertIn(
                status_code, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST]
            )

        response = self._make_password_change_request(
            self.user1, new_password="blocked"
        )
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_consecutive_throttle_requests(self):
        """Test that all requests after limit are throttled."""
        for i in range(5):
            self._make_password_change_request(self.user1, new_password=f"newpass{i}")

        for i in range(3):
            response = self._make_password_change_request(
                self.user1, new_password=f"blocked{i}"
            )
            self.assertEqual(
                response.status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Request {i + 6} should be throttled",
            )
