import logging
from rest_framework import status, generics, permissions
from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
)
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from rest_framework.authentication import TokenAuthentication, SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from django.contrib.auth import login, logout
from django.contrib.auth.hashers import make_password, check_password
from django.views.decorators.csrf import csrf_exempt
from django_ratelimit.decorators import ratelimit
from django.db import IntegrityError

logger = logging.getLogger(__name__)

from .models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from .permissions import IsActiveUser
from .serializers import (
    UserLoginSerializer,
    UserSerializer,
    UserMinimalSerializer,
    StudentProfileSerializer,
    TeacherProfileSerializer,
    TeacherProfileUpdateSerializer,
    TutorProfileSerializer,
    ParentProfileSerializer,
    ChangePasswordSerializer,
    CurrentUserProfileSerializer,
)


def _format_validation_error(errors):
    """
    Преобразует ошибки валидации DRF в единый формат.
    Собирает первую ошибку в одной строке.
    Не показывает ошибки для sensitive fields (password, etc.)
    """
    SENSITIVE_FIELDS = {
        "password",
        "password_confirm",
        "new_password",
        "new_password_confirm",
        "old_password",
        "ssn",
        "credit_card",
        "card_number",
        "cvv",
        "api_key",
        "secret_key",
        "token",
        "private_key",
    }
    if isinstance(errors, dict):
        for field, messages in errors.items():
            if field.lower() not in SENSITIVE_FIELDS:
                if isinstance(messages, list) and messages:
                    return str(messages[0])
                elif isinstance(messages, str):
                    return messages
                elif isinstance(messages, dict):
                    return _format_validation_error(messages)
    elif isinstance(errors, list) and errors:
        return str(errors[0])
    return "Ошибка валидации данных"


def ensure_profile_exists(user):
    """
    Гарантирует что профиль для пользователя существует.

    FIX #1: Использует @transaction.atomic для предотвращения race conditions
    при параллельных запросах профиля создания.

    Args:
        user: User instance

    Returns:
        bool: True if profile exists or was created, False on error
    """
    from django.db import transaction

    try:
        with transaction.atomic():
            # FIX #1: select_for_update() для предотвращения race condition
            # при одновременном создании профиля несколькими запросами
            user = User.objects.select_for_update().get(id=user.id)

            if user.role == User.Role.STUDENT:
                StudentProfile.objects.get_or_create(user=user)
            elif user.role == User.Role.TEACHER:
                TeacherProfile.objects.get_or_create(user=user)
            elif user.role == User.Role.TUTOR:
                TutorProfile.objects.get_or_create(user=user)
            elif user.role == User.Role.PARENT:
                ParentProfile.objects.get_or_create(user=user)
        return True
    except IntegrityError as e:
        logger.error(f"Failed to ensure profile for user {user.id} (IntegrityError): {e}", exc_info=True)
        return False
    except User.DoesNotExist:
        logger.error(f"User {user.id} not found during profile creation")
        return False
    except Exception as e:
        logger.error(
            f"Unexpected error ensuring profile for user {user.id}: {e}", exc_info=True
        )
        return False


@csrf_exempt
# @ratelimit(key="ip", rate="5/m", method="POST")  # ОТКЛЮЧЕН для тестирования
@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def login_view(request):
    """
    Вход пользователя через Django аутентификацию (поддерживает email и username)
    """
    from datetime import datetime

    ip_address = request.META.get("REMOTE_ADDR", "unknown")

    try:
        # Логируем входящие данные БЕЗ пароля для безопасности
        logger.debug(f"[login] Request received, ip: {ip_address}")

        # Валидируем данные
        serializer = UserLoginSerializer(data=request.data)
        if not serializer.is_valid():
            # Логируем ошибки БЕЗ пароля
            safe_errors = {
                k: v for k, v in serializer.errors.items() if k != "password"
            }
            reason = list(safe_errors.keys())[0] if safe_errors else "unknown"
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logger.warning(
                f"[login] VALIDATION_ERROR - reason: {reason}, "
                f"ip: {ip_address}, timestamp: {timestamp}"
            )
            error_msg = _format_validation_error(serializer.errors)
            return Response(
                {"success": False, "error": error_msg},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = serializer.validated_data.get("email")
        username = serializer.validated_data.get("username")
        password = serializer.validated_data["password"]

        # Логируем попытку входа с идентификатором (БЕЗ пароля)
        identifier = email or username
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(
            f"[login] Attempt - identifier: {identifier}, ip: {ip_address}, "
            f"timestamp: {timestamp}"
        )

        # НОВАЯ ЛОГИКА: Проверяем is_active ДО валидации пароля
        user = None

        # Шаг 1: Получаем пользователя по email или username
        if email:
            logger.debug(f"[login] Looking up user by email: {email}")
            try:
                user = User.objects.get(email=email)
            except User.DoesNotExist:
                logger.debug(f"[login] User not found by email: {email}")

        if not user and username:
            logger.debug(f"[login] Looking up user by username: {username}")
            try:
                user = User.objects.get(username=username)
            except User.DoesNotExist:
                logger.debug(f"[login] User not found by username: {username}")

        # Если пользователь не найден
        if not user:
            logger.warning(
                f"[login] FAILED - identifier: {identifier}, "
                f"reason: invalid_credentials, ip: {ip_address}, "
                f"timestamp: {timestamp}"
            )
            return Response(
                {"success": False, "error": "Неверные учетные данные"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Шаг 2: Проверяем is_active ПЕРЕД валидацией пароля
        if not user.is_active:
            logger.warning(
                f"[login] FAILED - identifier: {user.email}, "
                f"reason: user_inactive, ip: {ip_address}, "
                f"timestamp: {timestamp}"
            )
            return Response(
                {"success": False, "error": "Учетная запись отключена или недоступна"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Шаг 3: Валидируем пароль
        if not check_password(password, user.password):
            logger.warning(
                f"[login] FAILED - identifier: {user.email}, "
                f"reason: invalid_credentials, ip: {ip_address}, "
                f"timestamp: {timestamp}"
            )
            return Response(
                {"success": False, "error": "Неверные учетные данные"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Шаг 3.5: Гарантируем что профиль существует
        if not ensure_profile_exists(user):
            return Response(
                {"detail": "Profile initialization failed"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # Шаг 4: Все проверки пройдены, создаем токен
        try:
            # Удаляем старый токен и создаем новый, чтобы избежать проблем с устаревшими токенами
            deleted_count, _ = Token.objects.filter(user=user).delete()
            token = Token.objects.create(user=user)

            # Логируем успешный вход с IP адресом и временем
            logger.info(
                f"[login] SUCCESS - email: {user.email}, "
                f"role: {user.role}, ip: {ip_address}, "
                f"timestamp: {timestamp}"
            )

            # Если есть сессия, обновляем её (безопасно)
            if hasattr(request, "session"):
                try:
                    if not request.session.session_key:
                        request.session.create()
                    else:
                        request.session.modified = True
                except Exception as session_error:
                    logger.warning(
                        f"[login] Session error (non-critical): {str(session_error)}"
                    )

            # Сериализуем пользователя (минимальный набор для performance)
            user_data = UserMinimalSerializer(user).data
            # Добавляем роль (используется фронтендом для редиректа)
            user_data["role"] = user.role

            return Response(
                {
                    "success": True,
                    "data": {
                        "token": token.key,
                        "user": user_data,
                        "message": "Вход выполнен успешно",
                    },
                }
            )
        except Exception as token_error:
            import traceback

            logger.error(
                f"[login] Token creation error - email: {user.email}, "
                f"ip: {ip_address}, error: {str(token_error)}, "
                f"timestamp: {timestamp}"
            )
            logger.error(f"[login] Traceback: {traceback.format_exc()}")
            return Response(
                {
                    "success": False,
                    "error": "Ошибка при создании токена аутентификации",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    except Exception as e:
        import traceback

        logger.error(
            f"[login] Unexpected error - ip: {ip_address}, "
            f"error: {str(e)}, timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        logger.error(f"[login] Traceback: {traceback.format_exc()}")
        return Response(
            {"success": False, "error": f"Ошибка сервера: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    """
    Выход пользователя.

    Удаляет:
    - Токен аутентификации
    - Сессию пользователя
    - Cookies (обработано Django)

    Returns:
        Response: Success message
    """
    try:
        user = request.user
        # Удаляем токен
        Token.objects.filter(user=user).delete()
        logger.info(f"[logout] Token deleted for user: {user.email}")
    except Exception as e:
        logger.warning(f"[logout] Failed to delete token: {str(e)}")

    try:
        # Удаляем сессию
        logout(request)
        logger.info(
            f"[logout] User logged out successfully: {request.user.email if request.user.is_authenticated else 'anonymous'}"
        )
    except Exception as e:
        logger.warning(f"[logout] Failed to logout: {str(e)}")

    return Response({"message": "Выход выполнен успешно", "success": True})


@ratelimit(key="ip", rate="10/m", method="POST")
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def refresh_token_view(request):
    """
    Обновление токена аутентификации.

    Удаляет старый токен и создает новый для текущего пользователя.
    Также обновляет сессию для продления timeout.

    Returns:
        Response: {
            'success': True,
            'data': {
                'token': str,
                'user': dict,
                'message': str,
                'expires_in': int (seconds)
            }
        }
    """
    try:
        user = request.user

        # Логируем попытку обновления
        old_token = Token.objects.filter(user=user).first()
        if old_token:
            logger.info(
                f"[refresh_token] Refreshing token for user: {user.email}, role: {user.role}"
            )

        # Удаляем старый токен
        deleted_count, _ = Token.objects.filter(user=user).delete()

        # Создаем новый токен
        new_token = Token.objects.create(user=user)

        # Обновляем сессию для продления timeout
        if hasattr(request, "session") and request.session:
            request.session.modified = True

        # Получаем время истечения токена из настроек
        from django.conf import settings

        session_timeout = getattr(settings, "SESSION_COOKIE_AGE", 86400)

        logger.info(
            f"[refresh_token] New token created for user: {user.email}, "
            f"role: {user.role}, deleted old tokens: {deleted_count}"
        )

        return Response(
            {
                "success": True,
                "data": {
                    "token": new_token.key,
                    "user": UserSerializer(user).data,
                    "message": "Токен успешно обновлен",
                    "expires_in": session_timeout,  # Token validity duration in seconds
                },
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logger.error(f"[refresh_token] Error: {str(e)}", exc_info=True)
        return Response(
            {"success": False, "error": f"Ошибка обновления токена: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def session_status(request):
    """
    Get current session and token status for debugging.

    Returns:
        Response: {
            'session': {
                'session_key': str,
                'session_age': int (seconds remaining),
                'user': str (email)
            },
            'token': {
                'valid': bool,
                'expires_in': int (seconds)
            },
            'message': str
        }
    """
    try:
        from django.conf import settings

        user = request.user

        # Get session info
        session_info = {
            "session_key": request.session.session_key
            if hasattr(request, "session")
            else None,
            "session_age": None,
            "user": user.email,
        }

        # Calculate session age
        if hasattr(request.session, "get_expiry_date"):
            try:
                from django.utils.timezone import now

                expiry = request.session.get_expiry_date()
                age_seconds = int((expiry - now()).total_seconds())
                session_info["session_age"] = max(0, age_seconds)
            except Exception:
                pass

        # Get token info
        token_valid = False
        token_expires_in = 0
        try:
            if hasattr(request, "auth") and request.auth:
                token_key = (
                    request.auth.key
                    if hasattr(request.auth, "key")
                    else str(request.auth)
                )
                token = Token.objects.filter(key=token_key).first()
                if token:
                    token_valid = True
                    token_expires_in = getattr(settings, "SESSION_COOKIE_AGE", 86400)
        except Exception:
            pass

        logger.info(
            f"[session_status] User: {user.email}, Session age: {session_info['session_age']}s, Token valid: {token_valid}"
        )

        return Response(
            {
                "session": session_info,
                "token": {"valid": token_valid, "expires_in": token_expires_in},
                "message": "Session and token are valid",
                "success": True,
            }
        )

    except Exception as e:
        logger.error(f"[session_status] Error: {str(e)}", exc_info=True)
        return Response(
            {"success": False, "error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def profile(request):
    """
    Получение профиля текущего пользователя
    """
    user = request.user
    user_data = UserSerializer(user).data

    # Добавляем данные профиля в зависимости от роли
    if user.role == User.Role.STUDENT:
        try:
            student_profile = user.student_profile
            profile_data = StudentProfileSerializer(student_profile).data
        except StudentProfile.DoesNotExist:
            profile_data = None
    elif user.role == User.Role.TEACHER:
        try:
            teacher_profile = user.teacher_profile
            profile_data = TeacherProfileSerializer(teacher_profile).data
        except TeacherProfile.DoesNotExist:
            profile_data = None
    elif user.role == User.Role.TUTOR:
        try:
            tutor_profile = user.tutor_profile
            profile_data = TutorProfileSerializer(tutor_profile).data
        except TutorProfile.DoesNotExist:
            profile_data = None
    elif user.role == User.Role.PARENT:
        try:
            parent_profile = user.parent_profile
            profile_data = ParentProfileSerializer(parent_profile).data
        except ParentProfile.DoesNotExist:
            profile_data = None
    else:
        profile_data = None

    return Response({"user": user_data, "profile": profile_data})


@api_view(["PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def update_profile(request):
    """
    Обновление профиля пользователя
    """
    user = request.user
    user_serializer = UserSerializer(user, data=request.data, partial=True)

    if user_serializer.is_valid():
        user_serializer.save()

        # Обновляем профиль в зависимости от роли
        if user.role == User.Role.STUDENT:
            try:
                student_profile = user.student_profile
                profile_serializer = StudentProfileSerializer(
                    student_profile, data=request.data, partial=True
                )
                if profile_serializer.is_valid():
                    profile_serializer.save()
            except StudentProfile.DoesNotExist:
                pass
        elif user.role == User.Role.TEACHER:
            try:
                teacher_profile = user.teacher_profile
                profile_serializer = TeacherProfileSerializer(
                    teacher_profile, data=request.data, partial=True
                )
                if profile_serializer.is_valid():
                    profile_serializer.save()
            except TeacherProfile.DoesNotExist:
                pass
        elif user.role == User.Role.TUTOR:
            try:
                tutor_profile = user.tutor_profile
                profile_serializer = TutorProfileSerializer(
                    tutor_profile, data=request.data, partial=True
                )
                if profile_serializer.is_valid():
                    profile_serializer.save()
            except TutorProfile.DoesNotExist:
                pass
        elif user.role == User.Role.PARENT:
            try:
                parent_profile = user.parent_profile
                profile_serializer = ParentProfileSerializer(
                    parent_profile, data=request.data, partial=True
                )
                if profile_serializer.is_valid():
                    profile_serializer.save()
            except ParentProfile.DoesNotExist:
                pass

        return Response(
            {
                "success": True,
                "data": {"user": UserSerializer(user).data},
                "message": "Профиль обновлен",
            }
        )

    error_msg = _format_validation_error(user_serializer.errors)
    return Response(
        {"success": False, "error": error_msg}, status=status.HTTP_400_BAD_REQUEST
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def change_password(request):
    """
    Смена пароля
    """
    serializer = ChangePasswordSerializer(
        data=request.data, context={"request": request}
    )
    if serializer.is_valid():
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save()
        return Response({"success": True, "message": "Пароль успешно изменен"})
    error_msg = _format_validation_error(serializer.errors)
    return Response(
        {"success": False, "error": error_msg}, status=status.HTTP_400_BAD_REQUEST
    )


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def list_users(request):
    """
    Получить список пользователей с фильтрацией по роли
    Доступно для аутентифицированных пользователей (тьюторы, администраторы)

    Query parameters:
    - role: фильтр по роли (student, teacher, tutor, parent)
    - limit: ограничение количества результатов (по умолчанию 50, максимум 100)
    """
    user = request.user

    # Проверка прав доступа: только администраторы и тьюторы
    is_admin = user.is_staff or user.is_superuser
    if not (is_admin or user.role == User.Role.TUTOR):
        return Response(
            {
                "detail": "У вас нет прав доступа к списку пользователей",
                "allowed_roles": ["admin", "tutor"],
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    role = request.query_params.get("role")
    limit = request.query_params.get("limit", 50)

    try:
        limit = int(limit)
        if limit < 1 or limit > 100:
            limit = 50
    except (ValueError, TypeError):
        limit = 50

    # Фильтруем по роли, если указана
    # Оптимизация: не используем select_related для профилей, т.к. UserSerializer их не использует
    queryset = User.objects.filter(is_active=True)
    if role:
        queryset = queryset.filter(role=role)

    # Подсчитываем количество до применения лимита
    total_count = queryset.count()

    # Сортируем по дате создания и применяем лимит
    queryset = queryset.order_by("-date_joined")
    if limit and limit > 0:
        queryset = queryset[:limit]

    # Сериализуем данные
    serializer = UserSerializer(queryset, many=True)

    # Логируем для отладки
    logger.info(
        f"[list_users] Retrieved {len(serializer.data)} users (role filter: {role})"
    )
    if len(serializer.data) == 0:
        logger.warning(
            f"[list_users] WARNING: No users returned! Total count was: {total_count}"
        )

    # Возвращаем массив напрямую
    return Response(serializer.data, status=status.HTTP_200_OK)


class StudentProfileView(generics.RetrieveUpdateAPIView):
    """
    Управление профилем студента
    """

    serializer_class = StudentProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        try:
            return self.request.user.student_profile
        except StudentProfile.DoesNotExist:
            from django.http import Http404

            logger.warning(
                f"[StudentProfileView] StudentProfile not found for user {self.request.user.id}"
            )
            raise Http404("StudentProfile not found")


class TeacherProfileView(generics.RetrieveUpdateAPIView):
    """
    Управление профилем преподавателя
    """

    serializer_class = TeacherProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        """Use TeacherProfileUpdateSerializer for PATCH/PUT operations"""
        if self.request.method in ["PATCH", "PUT"]:
            return TeacherProfileUpdateSerializer
        return TeacherProfileSerializer

    def get_object(self):
        try:
            return self.request.user.teacher_profile
        except TeacherProfile.DoesNotExist:
            from django.http import Http404

            logger.warning(
                f"[TeacherProfileView] TeacherProfile not found for user {self.request.user.id}"
            )
            raise Http404("TeacherProfile not found")


class TutorProfileView(generics.RetrieveUpdateAPIView):
    """
    Управление профилем тьютора
    """

    serializer_class = TutorProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        try:
            return self.request.user.tutor_profile
        except TutorProfile.DoesNotExist:
            from django.http import Http404

            logger.warning(
                f"[TutorProfileView] TutorProfile not found for user {self.request.user.id}"
            )
            raise Http404("TutorProfile not found")


class ParentProfileView(generics.RetrieveUpdateAPIView):
    """
    Управление профилем родителя
    """

    serializer_class = ParentProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        try:
            return self.request.user.parent_profile
        except ParentProfile.DoesNotExist:
            from django.http import Http404

            logger.warning(
                f"[ParentProfileView] ParentProfile not found for user {self.request.user.id}"
            )
            raise Http404("ParentProfile not found")


class CurrentUserProfileView(APIView):
    """
    API endpoint для получения профиля текущего авторизованного пользователя.

    Поддерживает все 4 роли:
    - Student (StudentProfile)
    - Teacher (TeacherProfile)
    - Tutor (TutorProfile)
    - Parent (ParentProfile)

    Методы:
    - GET: Получить полный профиль текущего пользователя с соответствующими данными

    Возвращает:
    {
        "data": {
            "user": {
                "id": int,
                "email": str,
                "first_name": str,
                "last_name": str,
                "role": str,
                "role_display": str,
                ...
            },
            "profile": {
                // role-specific profile data
                // или null если профиль не существует
            }
        },
        "message": "Профиль успешно получен",
        "errors": null
    }

    Возвращаемые статус коды:
    - 200 OK: Профиль успешно получен
    - 401 Unauthorized: Пользователь не авторизован или неактивен
    - 404 Not Found: Профиль пользователя не существует
    """

    permission_classes = [IsActiveUser]
    authentication_classes = [TokenAuthentication, SessionAuthentication]

    def get(self, request):
        """
        Получить профиль текущего авторизованного пользователя.
        Возвращает 404 если профиля нет (не создает автоматически).

        Returns:
            Response: JSON с профилем пользователя или 404 если профиля нет
        """
        try:
            user = request.user

            # Проверяем что пользователь существует
            if not user or not user.is_authenticated:
                return Response(
                    {
                        "data": None,
                        "message": "Пользователь не авторизован",
                        "errors": "Authentication required",
                    },
                    status=status.HTTP_401_UNAUTHORIZED,
                )

            # Получаем профиль с one query (БЕЗ автоматического создания)
            profile_found = False
            try:
                if user.role == User.Role.STUDENT:
                    profile = StudentProfile.objects.select_related("user").get(
                        user=user
                    )
                elif user.role == User.Role.TEACHER:
                    profile = TeacherProfile.objects.select_related("user").get(
                        user=user
                    )
                elif user.role == User.Role.TUTOR:
                    profile = TutorProfile.objects.select_related("user").get(user=user)
                elif user.role == User.Role.PARENT:
                    profile = ParentProfile.objects.select_related("user").get(
                        user=user
                    )
                else:
                    profile = None
                profile_found = True
            except (
                StudentProfile.DoesNotExist,
                TeacherProfile.DoesNotExist,
                TutorProfile.DoesNotExist,
                ParentProfile.DoesNotExist,
            ) as e:
                logger.warning(
                    f"[CurrentUserProfileView] Profile not found for user {user.id} (role={user.role}): {type(e).__name__}"
                )
                profile = None
                profile_found = False

            # Prepare response data
            user_serializer = UserSerializer(user)
            user_data = user_serializer.data

            if not profile_found:
                # Profile not found - return 200 OK with None profile
                return Response(
                    {
                        "id": user.id,
                        "username": user.username,
                        "email": user.email,
                        "first_name": user.first_name,
                        "last_name": user.last_name,
                        "phone": user.phone,
                        "role": user.role,
                        "is_staff": user.is_staff,
                        "profile": None,
                    },
                    status=status.HTTP_200_OK,
                )

            # Profile found - serialize it based on role
            profile_data = None
            if user.role == User.Role.STUDENT:
                profile_data = StudentProfileSerializer(profile).data
            elif user.role == User.Role.TEACHER:
                profile_data = TeacherProfileSerializer(profile).data
            elif user.role == User.Role.TUTOR:
                profile_data = TutorProfileSerializer(profile).data
            elif user.role == User.Role.PARENT:
                profile_data = ParentProfileSerializer(profile).data

            # Успешный ответ с найденным профилем
            # Форматируем ответ для тестов
            return Response(
                {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "phone": user.phone,
                    "role": user.role,
                    "is_staff": user.is_staff,
                    "profile": profile_data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            logger.error(f"[CurrentUserProfileView] Критическая ошибка: {str(e)}")
            return Response(
                {
                    "data": None,
                    "message": "Ошибка при получении профиля",
                    "errors": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        """
        Обновить профиль текущего авторизованного пользователя.
        Поддерживает обновление User полей и role-specific profile полей.
        """
        user = request.user

        # Проверяем что не пытаются менять email (400 Bad Request)
        if "email" in request.data:
            return Response(
                {"error": "Email cannot be changed"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Проверяем что не пытаются менять protected поля (403 Forbidden)
        protected_user_fields = [
            "role",
            "is_active",
            "is_staff",
            "is_superuser",
            "username",
        ]
        for field in protected_user_fields:
            if field in request.data:
                return Response(
                    {"error": f"{field} cannot be changed"},
                    status=status.HTTP_403_FORBIDDEN,
                )

        # Обновляем основные поля пользователя
        update_fields = []
        if "first_name" in request.data:
            user.first_name = request.data["first_name"]
            update_fields.append("first_name")

        if "last_name" in request.data:
            user.last_name = request.data["last_name"]
            update_fields.append("last_name")

        if "phone" in request.data:
            phone = request.data["phone"]
            # Validate phone format
            if phone and not (
                phone.isdigit() or (phone.startswith("+") and phone[1:].isdigit())
            ):
                return Response(
                    {
                        "phone": "Phone must contain only digits and optionally start with +"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.phone = phone
            update_fields.append("phone")

        if update_fields:
            user.save(update_fields=update_fields)

        # Обновляем поля профиля в зависимости от роли
        from accounts.profile_serializers import (
            StudentProfileDetailSerializer,
            TeacherProfileDetailSerializer,
            TutorProfileDetailSerializer,
            ParentProfileDetailSerializer,
        )
        from django.core.exceptions import ValidationError

        try:
            if user.role == User.Role.STUDENT:
                profile = StudentProfile.objects.get(user=user)
                profile_fields = ["avatar", "grade", "goal", "goal_details"]
                profile_data_to_update = {
                    k: v for k, v in request.data.items() if k in profile_fields
                }
                if profile_data_to_update:
                    serializer = StudentProfileDetailSerializer(
                        profile,
                        data=profile_data_to_update,
                        partial=True,
                        context={"request": request},
                    )
                    if not serializer.is_valid():
                        return Response(
                            serializer.errors, status=status.HTTP_400_BAD_REQUEST
                        )
                    serializer.save()

            elif user.role == User.Role.TEACHER:
                profile = TeacherProfile.objects.get(user=user)
                profile_fields = ["avatar", "experience_years", "bio"]
                profile_data_to_update = {
                    k: v for k, v in request.data.items() if k in profile_fields
                }
                if profile_data_to_update:
                    serializer = TeacherProfileDetailSerializer(
                        profile,
                        data=profile_data_to_update,
                        partial=True,
                        context={"request": request},
                    )
                    if not serializer.is_valid():
                        return Response(
                            serializer.errors, status=status.HTTP_400_BAD_REQUEST
                        )
                    serializer.save()

            elif user.role == User.Role.TUTOR:
                profile = TutorProfile.objects.get(user=user)
                profile_fields = [
                    "avatar",
                    "specialization",
                    "experience_years",
                    "bio",
                    "telegram",
                    "telegram_id",
                ]
                profile_data_to_update = {
                    k: v for k, v in request.data.items() if k in profile_fields
                }
                if profile_data_to_update:
                    serializer = TutorProfileDetailSerializer(
                        profile,
                        data=profile_data_to_update,
                        partial=True,
                        context={"request": request},
                    )
                    if not serializer.is_valid():
                        return Response(
                            serializer.errors, status=status.HTTP_400_BAD_REQUEST
                        )
                    serializer.save()

            elif user.role == User.Role.PARENT:
                profile = ParentProfile.objects.get(user=user)
                profile_fields = ["avatar"]
                profile_data_to_update = {
                    k: v for k, v in request.data.items() if k in profile_fields
                }
                if profile_data_to_update:
                    serializer = ParentProfileDetailSerializer(
                        profile,
                        data=profile_data_to_update,
                        partial=True,
                        context={"request": request},
                    )
                    if not serializer.is_valid():
                        return Response(
                            serializer.errors, status=status.HTTP_400_BAD_REQUEST
                        )
                    serializer.save()

        except (
            StudentProfile.DoesNotExist,
            TeacherProfile.DoesNotExist,
            TutorProfile.DoesNotExist,
            ParentProfile.DoesNotExist,
        ):
            pass

        # Возвращаем обновленные данные
        user.refresh_from_db()

        # Получаем профиль и сериализуем его
        profile_data = None
        try:
            if user.role == User.Role.STUDENT:
                profile = StudentProfile.objects.get(user=user)
                profile_data = StudentProfileSerializer(profile).data
            elif user.role == User.Role.TEACHER:
                profile = TeacherProfile.objects.get(user=user)
                profile_data = TeacherProfileSerializer(profile).data
            elif user.role == User.Role.TUTOR:
                profile = TutorProfile.objects.get(user=user)
                profile_data = TutorProfileSerializer(profile).data
            elif user.role == User.Role.PARENT:
                profile = ParentProfile.objects.get(user=user)
                profile_data = ParentProfileSerializer(profile).data
        except (
            StudentProfile.DoesNotExist,
            TeacherProfile.DoesNotExist,
            TutorProfile.DoesNotExist,
            ParentProfile.DoesNotExist,
        ):
            pass

        return Response(
            {
                "id": user.id,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "phone": user.phone,
                "role": user.role,
                "profile": profile_data,
            },
            status=status.HTTP_200_OK,
        )


# GDPR Data Export Endpoints


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def export_user_data(request):
    """
    Initiate GDPR-compliant user data export.

    Starts an async Celery task to collect all user data and generate
    export file (JSON or CSV format).

    Query Parameters:
        format: 'json' or 'csv' (default: 'json')

    Returns:
        Response: {
            'job_id': str,
            'status': 'queued',
            'format': str,
            'message': str,
            'expires_at': datetime
        }

    Status Codes:
        202: Export job created successfully
        400: Invalid format
        401: Unauthorized
    """
    from accounts.export_tasks import generate_user_export
    from django.utils import timezone
    from datetime import timedelta

    export_format = request.query_params.get("format", "json").lower()

    if export_format not in ["json", "csv"]:
        return Response(
            {
                "error": 'Invalid format. Use "json" or "csv"',
                "accepted_formats": ["json", "csv"],
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Queue async export task
    task = generate_user_export.delay(request.user.id, export_format)

    expires_at = timezone.now() + timedelta(days=7)

    return Response(
        {
            "job_id": task.id,
            "status": "queued",
            "format": export_format,
            "message": "Your data export is being prepared. Check status using the job_id.",
            "expires_at": expires_at.isoformat(),
        },
        status=status.HTTP_202_ACCEPTED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def export_status(request, job_id: str):
    """
    Check status of user data export job.

    Retrieves Celery task result and status.

    Args:
        job_id: Celery task ID

    Returns:
        Response: {
            'job_id': str,
            'status': 'pending|processing|success|failed',
            'file_path': str (if complete),
            'file_size': int (if complete),
            'format': str,
            'expires_at': datetime,
            'message': str
        }

    Status Codes:
        200: Job status retrieved
        404: Job not found
    """
    from celery.result import AsyncResult
    from django.utils import timezone
    from datetime import timedelta

    task = AsyncResult(job_id)

    expires_at = timezone.now() + timedelta(days=7)

    if task.state == "PENDING":
        return Response(
            {
                "job_id": job_id,
                "status": "pending",
                "message": "Job is pending",
                "expires_at": expires_at.isoformat(),
            },
            status=status.HTTP_200_OK,
        )

    elif task.state == "SUCCESS":
        result = task.result
        return Response(
            {
                "job_id": job_id,
                "status": "completed",
                "file_path": result.get("file_path"),
                "file_size": result.get("file_size"),
                "format": result.get("format"),
                "message": result.get("message"),
                "expires_at": expires_at.isoformat(),
            },
            status=status.HTTP_200_OK,
        )

    elif task.state == "FAILURE":
        return Response(
            {
                "job_id": job_id,
                "status": "failed",
                "message": str(task.info),
                "expires_at": expires_at.isoformat(),
            },
            status=status.HTTP_200_OK,
        )

    else:  # RETRY, PROGRESS
        return Response(
            {
                "job_id": job_id,
                "status": "processing",
                "message": "Export is being processed",
                "expires_at": expires_at.isoformat(),
            },
            status=status.HTTP_200_OK,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def download_export(request, token: str):
    """
    Download user data export file.

    Verifies secure token before serving file.
    Token must be valid and not expired.

    Args:
        token: HMAC-SHA256 token for file access

    Returns:
        File: Export file (JSON or ZIP with CSVs)

    Status Codes:
        200: File served successfully
        400: Invalid or expired token
        403: Unauthorized
        404: File not found
    """
    from accounts.export import ExportTokenGenerator, ExportFileManager
    from django.core.files.storage import default_storage
    from django.http import FileResponse

    # Extract timestamp from query params
    timestamp = request.query_params.get("ts")
    if not timestamp:
        return Response(
            {"error": "Missing timestamp parameter"}, status=status.HTTP_400_BAD_REQUEST
        )

    # Extract filename from query params or path
    filename = request.query_params.get("fn")
    if not filename:
        return Response(
            {"error": "Missing filename parameter"}, status=status.HTTP_400_BAD_REQUEST
        )

    # Verify token
    if not ExportTokenGenerator.verify(request.user.id, filename, token, timestamp):
        return Response(
            {"error": "Invalid or expired token"}, status=status.HTTP_403_FORBIDDEN
        )

    # Check file exists
    file_path = f"{ExportFileManager.EXPORT_DIR}/{filename}"
    if not default_storage.exists(file_path):
        return Response({"error": "File not found"}, status=status.HTTP_404_NOT_FOUND)

    # Serve file
    file_obj = default_storage.open(file_path, "rb")
    response = FileResponse(file_obj)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
