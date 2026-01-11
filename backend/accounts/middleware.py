import logging
import json
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
from rest_framework import status
from .exceptions import generate_error_id, build_error_response, safe_log_error

logger = logging.getLogger(__name__)


class ExceptionHandlerMiddleware(MiddlewareMixin):
    def process_exception(self, request, exception):
        error_id = generate_error_id()

        user_id = request.user.id if request.user.is_authenticated else None
        endpoint = f"{request.method} {request.path}"

        extra_info = {
            "ip_address": self.get_client_ip(request),
        }

        safe_log_error(endpoint, error_id, exception, user_id=user_id, extra_info=extra_info)

        response_data = build_error_response(error_id, exception)

        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        if hasattr(exception, "status_code"):
            status_code = exception.status_code
        elif type(exception).__name__ in ["ValidationError", "ValueError", "TypeError", "KeyError"]:
            status_code = status.HTTP_400_BAD_REQUEST
        elif type(exception).__name__ in ["ObjectDoesNotExist", "DoesNotExist"]:
            status_code = status.HTTP_404_NOT_FOUND
        elif type(exception).__name__ == "PermissionDenied":
            status_code = status.HTTP_403_FORBIDDEN

        return JsonResponse(response_data, status=status_code)

    @staticmethod
    def get_client_ip(request):
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            ip = x_forwarded_for.split(",")[0]
        else:
            ip = request.META.get("REMOTE_ADDR")
        return ip
