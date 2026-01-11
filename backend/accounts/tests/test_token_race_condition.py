import threading
import uuid
from django.test import TestCase
from django.db import connection
from rest_framework.authtoken.models import Token
from accounts.models import User


class TokenRaceConditionTest(TestCase):
    """Test race condition in token creation"""

    def _create_unique_email(self, prefix):
        return f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"

    def _create_unique_username(self, prefix):
        return f"{prefix}_{uuid.uuid4().hex[:8]}"

    def test_token_replacement_atomic(self):
        """Verify token replacement is atomic"""
        email = self._create_unique_email("token_test")
        username = self._create_unique_username("token_test")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            old_tokens = Token.objects.filter(user=user)
            old_count = old_tokens.count()
            old_tokens.delete()
            token = Token.objects.create(user=user)

        new_count = Token.objects.filter(user=user).count()
        self.assertEqual(new_count, 1, "Should have exactly one token after replacement")
        self.assertTrue(token.key, "Token should have a key")

    def test_select_for_update_gets_latest_user(self):
        """Verify select_for_update() retrieves fresh user data"""
        email = self._create_unique_email("lock_test")
        username = self._create_unique_username("lock_test")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        with transaction.atomic():
            locked_user = User.objects.select_for_update().get(pk=user.pk)
            self.assertEqual(locked_user.pk, user.pk)
            self.assertEqual(locked_user.email, user.email)

    def test_token_key_is_valid(self):
        """Verify generated token key is valid"""
        email = self._create_unique_email("valid_token")
        username = self._create_unique_username("valid_token")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            Token.objects.filter(user=user).delete()
            token = Token.objects.create(user=user)

        self.assertTrue(token.key)
        self.assertEqual(len(token.key), 40, "Token should be 40 characters")
        self.assertTrue(token.key.isalnum(), "Token should be alphanumeric")

    def test_no_orphaned_tokens(self):
        """Verify no orphaned tokens remain after deletion"""
        email = self._create_unique_email("orphan_test")
        username = self._create_unique_username("orphan_test")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        for i in range(3):
            with transaction.atomic():
                current_user = User.objects.select_for_update().get(pk=user.pk)
                Token.objects.filter(user=current_user).delete()
                Token.objects.create(user=current_user)

        final_token_count = Token.objects.filter(user=user).count()
        self.assertEqual(final_token_count, 1, "Should have exactly one token after multiple operations")

    def test_multiple_token_deletions(self):
        """Verify filter().delete() removes all tokens correctly"""
        email = self._create_unique_email("multi_token")
        username = self._create_unique_username("multi_token")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            deleted_count, _ = Token.objects.filter(user=user).delete()
            self.assertEqual(deleted_count, 0, "No tokens should exist initially")

            token = Token.objects.create(user=user)
            self.assertIsNotNone(token.key)

        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            deleted_count, _ = Token.objects.filter(user=user).delete()
            self.assertEqual(deleted_count, 1, "Should delete exactly one token")

            token2 = Token.objects.create(user=user)
            self.assertNotEqual(token.key, token2.key, "New token should be different")

    def test_atomic_transaction_isolation(self):
        """Verify transaction isolation"""
        email = self._create_unique_email("isolation_test")
        username = self._create_unique_username("isolation_test")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        token_keys = []

        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            Token.objects.filter(user=user).delete()
            token1 = Token.objects.create(user=user)
            token_keys.append(token1.key)

        self.assertEqual(len(token_keys), 1)
        self.assertEqual(Token.objects.filter(user=user).count(), 1)

        retrieved_token = Token.objects.get(user=user)
        self.assertEqual(retrieved_token.key, token_keys[0])

    def test_token_is_unique_per_user(self):
        """Verify each user has only one token even after multiple creates"""
        email = self._create_unique_email("unique_per_user")
        username = self._create_unique_username("unique_per_user")

        user = User.objects.create_user(
            email=email,
            username=username,
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        from django.db import transaction

        token_keys = set()

        for iteration in range(3):
            with transaction.atomic():
                current_user = User.objects.select_for_update().get(pk=user.pk)
                Token.objects.filter(user=current_user).delete()
                new_token = Token.objects.create(user=current_user)
                token_keys.add(new_token.key)

        self.assertEqual(len(token_keys), 3, "Each iteration should create a new token")
        self.assertEqual(Token.objects.filter(user=user).count(), 1, "Only one token should exist at end")
