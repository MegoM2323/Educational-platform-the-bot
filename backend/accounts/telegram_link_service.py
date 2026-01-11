"""
Сервис для привязки Telegram аккаунтов к веб-аккаунтам пользователей.
"""
import secrets
from datetime import timedelta
from typing import Dict, Any

from django.db import transaction
from django.utils import timezone
from django.conf import settings
from django.contrib.auth.hashers import check_password

from .models import TelegramLinkToken, User


class TelegramLinkService:
    """Сервис управления привязкой Telegram"""

    MAX_TOKENS_PER_WINDOW = 5
    TOKEN_WINDOW_MINUTES = 10

    @classmethod
    def _get_token_ttl_minutes(cls) -> int:
        return getattr(settings, "TELEGRAM_LINK_TOKEN_TTL_MINUTES", 10)

    @classmethod
    def _check_rate_limit(cls, user: User) -> bool:
        window_start = timezone.now() - timedelta(minutes=cls.TOKEN_WINDOW_MINUTES)
        recent_tokens_count = TelegramLinkToken.objects.filter(
            user=user, created_at__gte=window_start
        ).count()
        return recent_tokens_count < cls.MAX_TOKENS_PER_WINDOW

    @classmethod
    def generate_link_token(cls, user: User) -> Dict[str, Any]:
        """
        Генерирует токен для привязки Telegram.
        Ротирует старые неиспользованные токены (помечает как expired).
        Rate limit: не более 5 токенов за 10 минут.

        SECURITY GUARANTEES:
        - Token is HASHED with PBKDF2/Argon2 before storage
        - Token is NEVER plaintext in DB
        - Token is NOT returned in API response to clients
        - Only Telegram link URL is exposed (contains plaintext token)

        Returns:
            Dict with keys:
            - token: plaintext (INTERNAL USE ONLY - for Telegram link generation)
            - link: Telegram deep link URL
            - expires_at: ISO format expiration timestamp
            - ttl_minutes: Token time-to-live in minutes

            NOTE: API response should remove 'token' field before sending to client.
                  Only 'link', 'expires_at', 'ttl_minutes' should be in API response.
        """
        from .token_rotation_service import TokenRotationService

        if not cls._check_rate_limit(user):
            raise ValueError(
                "Too many token requests. Please wait before trying again."
            )

        # Generate new token using rotation service
        rotation_result = TokenRotationService.rotate_user_tokens(
            user, reason="new_link_generation"
        )

        plaintext_token = rotation_result["new_token"]
        bot_username = getattr(settings, "TELEGRAM_BOT_USERNAME", "THE_BOT_edu_bot")

        return {
            "token": plaintext_token,  # INTERNAL USE ONLY
            "link": f"https://t.me/{bot_username}?start=link_{plaintext_token}",
            "expires_at": rotation_result["expires_at"],
            "ttl_minutes": rotation_result["ttl_minutes"],
        }

    @classmethod
    def confirm_link(cls, token: str, telegram_id: int) -> Dict[str, Any]:
        """
        Подтверждает привязку Telegram по токену.
        Вызывается ботом после получения /start link_TOKEN.

        SECURITY GUARANTEES:
        - Uses transaction with select_for_update to prevent race conditions
        - Uses constant-time comparison via verify_token() for hashed token check
        - Checks token expiration by both is_expired flag AND time-based expiry
        - Prevents duplicate telegram_id linking via select_for_update lock
        - Returns generic error for invalid tokens (no user data leakage)

        Args:
            token: plaintext token from Telegram /start command
            telegram_id: Telegram user ID

        Returns:
            Dict with: {success, user_id, email, full_name, role} on success
                       {success: False, error: generic_message} on failure
        """
        with transaction.atomic():
            # Lock user table to prevent duplicate telegram_id assignments
            existing_user = (
                User.objects.select_for_update().filter(telegram_id=telegram_id).first()
            )
            if existing_user:
                return {
                    "success": False,
                    "error": "Telegram already linked to another account",
                }

            # Find and verify token
            all_tokens = (
                TelegramLinkToken.objects.select_for_update()
                .filter(is_used=False, is_expired=False)
                .select_related("user")
            )

            found_token = None
            for link_token in all_tokens:
                if not link_token.check_time_expired():
                    if link_token.verify_token(token):
                        found_token = link_token
                        break

            if not found_token:
                return {"success": False, "error": "Invalid or expired token"}

            user = found_token.user
            user.telegram_id = telegram_id
            user.save(update_fields=["telegram_id"])

            found_token.is_used = True
            found_token.used_at = timezone.now()
            found_token.save(update_fields=["is_used", "used_at"])

            return {
                "success": True,
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.get_full_name(),
                "role": user.role,
            }

    @classmethod
    def _token_matches(cls, plaintext_token: str, stored_token: str) -> bool:
        """
        Check if plaintext token matches stored token (deprecated).

        DEPRECATED: Use TelegramLinkToken.verify_token() instead.

        Kept for backward compatibility during migration.
        Uses constant-time comparison via check_password().
        """
        if not plaintext_token or not stored_token:
            return False

        try:
            return check_password(plaintext_token, stored_token)
        except Exception:
            return False

    @classmethod
    def unlink_telegram(cls, user: User) -> Dict[str, Any]:
        """Отвязывает Telegram от аккаунта пользователя."""
        if not user.telegram_id:
            return {"success": False, "error": "Telegram not linked"}

        user.telegram_id = None
        user.save(update_fields=["telegram_id"])
        return {"success": True}

    @classmethod
    def get_user_by_telegram_id(cls, telegram_id: int) -> User | None:
        """Получает пользователя по Telegram ID."""
        return User.objects.filter(telegram_id=telegram_id).first()

    @classmethod
    def is_telegram_linked(cls, user: User) -> bool:
        """Проверяет, привязан ли Telegram к аккаунту."""
        return bool(user.telegram_id)
