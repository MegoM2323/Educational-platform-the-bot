"""
Сервис управления ротацией Telegram токенов.

Обеспечивает:
- Безопасное хеширование токенов перед хранением
- Контролируемую ротацию токенов с отслеживанием истории
- Предотвращение использования старых токенов после ротации
- Верификацию текущих токенов с поддержкой constant-time comparison
"""

import secrets
from datetime import timedelta
from typing import Dict, Any, Optional
import logging

from django.db import transaction
from django.utils import timezone
from django.conf import settings
from django.contrib.auth.hashers import check_password

from .models import TelegramLinkToken, User

logger = logging.getLogger(__name__)


class TokenRotationService:
    """
    Управление ротацией и верификацией Telegram токенов.

    SECURITY PROPERTIES:
    - Все токены хранятся как PBKDF2/Argon2 хеши, никогда plaintext
    - Старые токены помечаются как is_expired=True при ротации
    - Использует constant-time comparison для защиты от timing attacks
    - Поддерживает историю ротации для аудита
    """

    @classmethod
    def generate_new_token(cls) -> str:
        """
        Генерирует новый cryptographically secure token.

        Returns:
            URL-safe токен (32 байта, base64 encoded)
        """
        return secrets.token_urlsafe(32)

    @classmethod
    def rotate_user_tokens(
        cls, user: User, reason: str = "manual_rotation"
    ) -> Dict[str, Any]:
        """
        Ротирует все активные токены пользователя.

        При ротации:
        1. Все неиспользованные токены помечаются как is_expired=True
        2. Создается новый свежий токен
        3. Старые токены остаются в БД для аудита
        4. Новый токен возвращается для использования

        Args:
            user: User instance
            reason: Причина ротации для логирования (manual_rotation, security, etc)

        Returns:
            Dict with: {new_token (plaintext), expires_at, ttl_minutes, rotated_count}

        SECURITY: Новый токен хешируется перед сохранением, plaintext только в возвращаемом значении
        """
        ttl_minutes = cls._get_token_ttl_minutes()
        expires_at = timezone.now() + timedelta(minutes=ttl_minutes)

        with transaction.atomic():
            # 1. Пометить все неиспользованные токены как истекшие
            old_tokens = TelegramLinkToken.objects.filter(
                user=user, is_used=False, is_expired=False
            )
            rotated_count = old_tokens.count()

            # Mark old tokens as expired
            old_tokens.update(is_expired=True)

            # 2. Создать новый токен
            new_plaintext_token = cls.generate_new_token()
            new_token_obj = TelegramLinkToken(
                user=user,
                expires_at=expires_at,
                is_used=False,
                is_expired=False,
            )
            new_token_obj.set_token(new_plaintext_token)
            new_token_obj.save()

            logger.info(
                f"Token rotated for user_id={user.id}: "
                f"reason={reason}, old_tokens_expired={rotated_count}"
            )

        return {
            "new_token": new_plaintext_token,
            "expires_at": expires_at.isoformat(),
            "ttl_minutes": ttl_minutes,
            "rotated_count": rotated_count,
        }

    @classmethod
    def mark_token_expired(cls, token_id: int) -> bool:
        """
        Помечает конкретный токен как истекший (для явной инвалидации).

        Args:
            token_id: ID токена для инвалидации

        Returns:
            True если токен был помечен, False если не найден или уже истекший
        """
        try:
            token = TelegramLinkToken.objects.get(id=token_id, is_expired=False)
            token.is_expired = True
            token.save(update_fields=["is_expired"])
            logger.info(f"Token {token_id} marked as expired")
            return True
        except TelegramLinkToken.DoesNotExist:
            return False

    @classmethod
    def verify_current_token(cls, user: User, plain_token: str) -> bool:
        """
        Проверяет что токен валиден для пользователя.

        Токен валиден если:
        - Принадлежит пользователю
        - Не истекший (is_expired=False)
        - Не истекший по времени (check_time_expired=False)
        - Не использованный еще (is_used=False)
        - Проходит хеш-верификацию

        Args:
            user: User instance
            plain_token: Plaintext токен для проверки

        Returns:
            True если токен валиден и можно использовать для linking
        """
        # 1. Find token in DB
        candidates = TelegramLinkToken.objects.filter(
            user=user, is_used=False, is_expired=False
        )

        # 2. Check each candidate with constant-time comparison
        for token_obj in candidates:
            if token_obj.check_time_expired():
                continue

            if token_obj.verify_token(plain_token):
                return True

        return False

    @classmethod
    def get_active_token(cls, user: User) -> Optional[TelegramLinkToken]:
        """
        Получает активный (неиспользованный, не истекший) токен пользователя.

        Returns:
            TelegramLinkToken if exists and valid, None otherwise
        """
        token = (
            TelegramLinkToken.objects.filter(user=user, is_used=False, is_expired=False)
            .order_by("-created_at")
            .first()
        )

        if token and not token.check_time_expired():
            return token

        return None

    @classmethod
    def _get_token_ttl_minutes(cls) -> int:
        """Получить TTL для токена из settings"""
        return getattr(settings, "TELEGRAM_LINK_TOKEN_TTL_MINUTES", 10)

    @classmethod
    def get_token_statistics(cls, user: User) -> Dict[str, Any]:
        """
        Получить статистику по токенам пользователя для аудита.

        Returns:
            Dict with: {total, active, used, expired, rotated_history}
        """
        all_tokens = TelegramLinkToken.objects.filter(user=user)
        active = all_tokens.filter(is_used=False, is_expired=False).count()
        used = all_tokens.filter(is_used=True).count()
        expired = all_tokens.filter(is_expired=True).count()

        return {
            "total": all_tokens.count(),
            "active": active,
            "used": used,
            "expired": expired,
            "has_valid_rotation_chain": cls._check_rotation_chain(user),
        }

    @classmethod
    def _check_rotation_chain(cls, user: User) -> bool:
        """
        Проверить что история ротации не нарушена
        (нет orphaned tokens без связи с цепью).
        """
        orphaned = TelegramLinkToken.objects.filter(
            user=user, is_expired=True, rotated_to__isnull=True
        ).count()
        return orphaned == 0
