"""
API Views для привязки Telegram аккаунтов.
"""
import hmac
import logging

from django.conf import settings as django_settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny

from .telegram_link_service import TelegramLinkService
from .serializers import TelegramConfirmSerializer

logger = logging.getLogger(__name__)


class BotSecretAuthentication:
    """Проверка секретного ключа бота в заголовке X-Bot-Secret."""

    @staticmethod
    def verify_bot_secret(request) -> bool:
        bot_secret = getattr(django_settings, "TELEGRAM_BOT_SECRET", "")
        if not bot_secret:
            logger.error("[TelegramLink] TELEGRAM_BOT_SECRET not configured")
            return False
        request_secret = request.headers.get("X-Bot-Secret", "")
        return hmac.compare_digest(request_secret, bot_secret)


class GenerateTelegramLinkView(APIView):
    """
    POST /api/profile/telegram/generate-link/
    Генерирует токен и ссылку для привязки Telegram.
    Требует авторизации.
    SECURITY: Response does NOT contain raw token, only link URL and TTL.

    FIX #8: Rate limited to 1 generation per minute per user.
    Returns 429 Too Many Requests if rate limit exceeded.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = ["rest_framework.throttling.UserRateThrottle"]

    def post(self, request):
        # FIX #8: Rate limit check (1 request per minute per user)
        from rest_framework.throttling import UserRateThrottle
        from datetime import datetime, timedelta
        from django.core.cache import cache

        rate_limit_key = f"telegram_link_generate:{request.user.id}"
        last_request = cache.get(rate_limit_key)

        if last_request:
            time_since_last = datetime.now() - last_request
            if time_since_last < timedelta(minutes=1):
                logger.warning(
                    f"[TelegramLink] Rate limit exceeded for user_id={request.user.id}, "
                    f"time_since_last={time_since_last.total_seconds()}s"
                )
                return Response(
                    {"error": "Rate limit exceeded: Maximum 1 link generation per minute"},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

        # Set rate limit cache entry for next 1 minute
        cache.set(rate_limit_key, datetime.now(), 60)
        try:
            result = TelegramLinkService.generate_link_token(request.user)
            logger.info(f"[TelegramLink] Generated link token for user_id={request.user.id}")
            response_data = {
                "link": result["link"],
                "expires_at": result["expires_at"],
                "ttl_minutes": result["ttl_minutes"],
            }
            return Response(response_data)
        except ValueError as e:
            logger.warning(f"[TelegramLink] Rate limit exceeded for user_id={request.user.id}: {e}")
            return Response(
                {"error": str(e)},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except Exception as e:
            logger.error(
                f"[TelegramLink] Error generating link for user_id={request.user.id}: {e}",
                exc_info=True,
            )
            return Response(
                {"error": "Failed to generate link"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ConfirmTelegramLinkView(APIView):
    """
    POST /api/profile/telegram/confirm/
    Подтверждает привязку Telegram.
    Вызывается ботом без авторизации (AllowAny), но требует X-Bot-Secret header.

    Headers:
        X-Bot-Secret: секретный ключ бота из settings.TELEGRAM_BOT_SECRET

    Body:
    {
        "token": "...",
        "telegram_id": 123456789
    }
    """

    permission_classes = [AllowAny]

    def post(self, request):
        if not BotSecretAuthentication.verify_bot_secret(request):
            logger.warning(
                f"[TelegramLink] Unauthorized bot request from IP={request.META.get('REMOTE_ADDR')}"
            )
            return Response(
                {"success": False, "error": "Unauthorized"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = TelegramConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            logger.warning(f"[TelegramLink] Validation error: {serializer.errors}")
            return Response(
                {"success": False, "error": "Ошибка валидации данных"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token = serializer.validated_data["token"]
        telegram_id = serializer.validated_data["telegram_id"]

        result = TelegramLinkService.confirm_link(token, telegram_id)

        if result["success"]:
            logger.info(
                f"[TelegramLink] Successfully linked telegram_id={telegram_id} "
                f"to user_id={result.get('user_id')}"
            )
            return Response(result, status=status.HTTP_200_OK)
        else:
            logger.warning(
                f"[TelegramLink] Failed to link telegram_id={telegram_id}: {result.get('error')}"
            )
            return Response(result, status=status.HTTP_400_BAD_REQUEST)


class UnlinkTelegramView(APIView):
    """
    DELETE /api/profile/telegram/unlink/
    Отвязывает Telegram от аккаунта.
    Требует авторизации.
    """

    permission_classes = [IsAuthenticated]

    def delete(self, request):
        result = TelegramLinkService.unlink_telegram(request.user)

        if result["success"]:
            logger.info(f"[TelegramLink] Unlinked telegram from user_id={request.user.id}")
            return Response(result, status=status.HTTP_200_OK)
        else:
            return Response(result, status=status.HTTP_400_BAD_REQUEST)


class TelegramStatusView(APIView):
    """
    GET /api/profile/telegram/status/
    Возвращает статус привязки Telegram.
    Требует авторизации.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "is_linked": bool(request.user.telegram_id),
                "telegram_id": request.user.telegram_id,
            }
        )
