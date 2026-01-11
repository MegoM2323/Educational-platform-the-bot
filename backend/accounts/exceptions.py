import uuid
import logging
from typing import Tuple, Dict, Any
from django.db import IntegrityError
from django.core.exceptions import ValidationError, PermissionDenied, ObjectDoesNotExist
from rest_framework import status

logger = logging.getLogger(__name__)

ERROR_MESSAGE_MAP: Dict[str, Tuple[str, int]] = {
    "IntegrityError": ("Ошибка при сохранении данных", status.HTTP_500_INTERNAL_SERVER_ERROR),
    "ValidationError": ("Ошибка валидации данных", status.HTTP_400_BAD_REQUEST),
    "ObjectDoesNotExist": ("Ресурс не найден", status.HTTP_404_NOT_FOUND),
    "DoesNotExist": ("Ресурс не найден", status.HTTP_404_NOT_FOUND),
    "PermissionDenied": ("Доступ запрещен", status.HTTP_403_FORBIDDEN),
    "AuthenticationFailed": ("Ошибка аутентификации", status.HTTP_401_UNAUTHORIZED),
    "NotAuthenticated": ("Требуется аутентификация", status.HTTP_401_UNAUTHORIZED),
    "ValueError": ("Некорректное значение", status.HTTP_400_BAD_REQUEST),
    "TypeError": ("Ошибка типа данных", status.HTTP_400_BAD_REQUEST),
    "KeyError": ("Отсутствует требуемое поле", status.HTTP_400_BAD_REQUEST),
}


def generate_error_id() -> str:
    return str(uuid.uuid4())[:8]


def get_error_message(exception: Exception) -> Tuple[str, int]:
    exc_type = type(exception).__name__
    if exc_type in ERROR_MESSAGE_MAP:
        return ERROR_MESSAGE_MAP[exc_type]
    return ("Произошла ошибка сервера. Свяжитесь с поддержкой.", status.HTTP_500_INTERNAL_SERVER_ERROR)


def build_error_response(error_id: str, exception: Exception | None = None) -> Dict[str, Any]:
    message, _ = (
        get_error_message(exception)
        if exception
        else ("Произошла ошибка сервера. Свяжитесь с поддержкой.", status.HTTP_500_INTERNAL_SERVER_ERROR)
    )
    return {"success": False, "error": message, "error_id": error_id}


def get_error_status(exception: Exception) -> int:
    _, status_code = get_error_message(exception)
    return status_code


def safe_log_error(
    endpoint: str,
    error_id: str,
    exception: Exception,
    user_id: int | None = None,
    extra_info: Dict[str, Any] | None = None,
) -> None:
    log_data = {
        "error_id": error_id,
        "endpoint": endpoint,
        "exception_type": type(exception).__name__,
        "user_id": user_id,
    }
    if extra_info:
        log_data.update(extra_info)

    logger.error(f"[{endpoint}] Exception (ID: {error_id}): {type(exception).__name__}", exc_info=True, extra=log_data)
