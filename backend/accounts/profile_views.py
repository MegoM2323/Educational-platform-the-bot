"""
API Views для управления профилями пользователей.

Этот модуль содержит REST API Views для всех типов профилей:
- StudentProfileView - GET/PATCH /api/profile/student/
- TeacherProfileView - GET/PATCH /api/profile/teacher/
- TutorProfileView - GET/PATCH /api/profile/tutor/

Каждый View поддерживает:
- GET - получить свой профиль (User + Profile данные)
- PATCH - обновить свой профиль (User + Profile данные + avatar upload)
"""

import logging
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .permissions import (
    IsStaffOrAdmin,
    IsStudent,
    IsTeacher,
    IsTutor,
    IsParent,
    IsActiveUser,
)
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed
from django.db import transaction
from django.db.models import Prefetch
from django.core.exceptions import ValidationError
from typing import Dict, Any

from .models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from .profile_serializers import (
    StudentProfileDetailSerializer,
    TeacherProfileDetailSerializer,
    TutorProfileDetailSerializer,
    ParentProfileDetailSerializer,
    UserProfileUpdateSerializer,
)
from .profile_service import ProfileService

# Logger for profile operations
logger = logging.getLogger(__name__)


class CustomTokenAuthentication(TokenAuthentication):
    """
    Custom authentication class that returns 401 instead of 403
    for unauthenticated requests.
    """

    def authenticate(self, request):
        try:
            result = super().authenticate(request)
            if result is None:
                # No token provided - return None to trigger 401
                return None
            return result
        except AuthenticationFailed:
            # Invalid token - re-raise to get 401
            raise


class StudentProfileView(APIView):
    """
    API endpoint для управления профилем студента.

    GET /api/profile/student/
    - Возвращает объединенные данные User + StudentProfile
    - Доступно только аутентифицированным студентам

    PATCH /api/profile/student/
    - Обновляет данные User и/или StudentProfile
    - Поддерживает загрузку аватара (multipart/form-data)
    - Поля User: first_name, last_name, email, phone, avatar
    - Поля Profile: grade, goal

    NOTE: Telegram is managed via dedicated endpoints:
    - POST /api/profile/telegram/generate-link/ - generates link token
    - DELETE /api/profile/telegram/unlink/ - unlinks account
    - GET /api/profile/telegram/status/ - check link status
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsStudent]

    @transaction.atomic
    def get(self, request) -> Response:
        """
        Получить данные профиля студента.

        FIX #2: Убрать get_or_create из GET - не создавать объекты на GET.
        Использовать safe select_related + exists() check.
        Вернуть 404 если профиля нет.
        """
        try:
            profile = StudentProfile.objects.select_related(
                "user", "tutor", "parent"
            ).get(user=request.user)
        except StudentProfile.DoesNotExist:
            logger.warning(
                f"[StudentProfileView.get] StudentProfile not found for user_id={request.user.id}"
            )
            return Response(
                {"error": "StudentProfile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_data = {
            "id": request.user.id,
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "phone": request.user.phone,
            "avatar": request.user.avatar.url if request.user.avatar else None,
            "role": request.user.role,
            "is_staff": request.user.is_staff,
        }

        profile_serializer = StudentProfileDetailSerializer(profile)

        return Response({"user": user_data, "profile": profile_serializer.data})

    @transaction.atomic
    def patch(self, request) -> Response:
        """
        Обновить данные профиля студента

        FIX #8: Добавлен @transaction.atomic() и full_clean() валидация.
        Гарантирует atomicity при обновлении User и Profile одновременно.
        """
        try:
            profile = StudentProfile.objects.select_related("user").get(
                user=request.user
            )
        except StudentProfile.DoesNotExist:
            logger.warning(
                f"[StudentProfileView.patch] StudentProfile not found for user_id={request.user.id}"
            )
            return Response(
                {"error": "StudentProfile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_fields = ["first_name", "last_name", "email", "phone"]
        profile_fields = ["grade", "goal"]

        user_data = {k: v for k, v in request.data.items() if k in user_fields}
        profile_data = {k: v for k, v in request.data.items() if k in profile_fields}

        try:
            if user_data:
                user_serializer = UserProfileUpdateSerializer(
                    request.user, data=user_data, partial=True
                )
                if user_serializer.is_valid(raise_exception=True):
                    try:
                        # FIX #8: full_clean() для валидации
                        request.user.full_clean()
                    except ValidationError as e:
                        return Response(
                            {"errors": e.message_dict},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    user_serializer.save()

            if "avatar" in request.FILES:
                ProfileService.handle_avatar_upload(
                    user=request.user, file=request.FILES["avatar"]
                )
                request.user.refresh_from_db()

            if profile_data:
                profile_serializer = StudentProfileDetailSerializer(
                    profile, data=profile_data, partial=True
                )
                if profile_serializer.is_valid(raise_exception=True):
                    try:
                        # FIX #8: full_clean() для валидации перед save
                        profile.full_clean()
                    except ValidationError as e:
                        return Response(
                            {"errors": e.message_dict},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    profile = profile_serializer.save()

            profile.refresh_from_db()
            request.user.refresh_from_db()

            user_data = {
                "id": request.user.id,
                "email": request.user.email,
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
                "phone": request.user.phone,
                "avatar": request.user.avatar.url if request.user.avatar else None,
                "role": request.user.role,
            }

            profile_serializer = StudentProfileDetailSerializer(profile)

            return Response(
                {
                    "message": "Profile updated successfully",
                    "user": user_data,
                    "profile": profile_serializer.data,
                }
            )

        except Exception as e:
            logger.exception(
                f"[StudentProfileView.patch] Error updating profile for user_id={request.user.id}: {str(e)}"
            )
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TeacherProfileView(APIView):
    """
    API endpoint для управления профилем преподавателя.

    GET /api/profile/teacher/
    - Возвращает объединенные данные User + TeacherProfile + список предметов

    PATCH /api/profile/teacher/
    - Обновляет данные User и/или TeacherProfile
    - Поддерживает загрузку аватара
    - Поддерживает обновление списка предметов (subject_ids)
    - Поля User: first_name, last_name, email, phone, avatar
    - Поля Profile: subject, experience_years, bio
    - Дополнительно: subject_ids (список ID предметов из materials.Subject)

    NOTE: Telegram is managed via dedicated endpoints:
    - POST /api/profile/telegram/generate-link/ - generates link token
    - DELETE /api/profile/telegram/unlink/ - unlinks account
    - GET /api/profile/telegram/status/ - check link status

    PRODUCTION DEPLOYMENT CHECKS:
    ===========================

    Если возникает 404 ошибка на /api/profile/teacher/ в продакшене, проверьте:

    1. Python Version Compatibility (CRITICAL):
       - Python 3.13+ имеет breaking change: collections.MutableSet → collections.abc.MutableSet
       - Проверка: python --version
       - Решение: используйте Python 3.11 или 3.12, или обновите hyperframe пакет

    2. Nginx/Apache Configuration:
       - Проверьте что /api/profile/ проксируется в Django (не статические файлы)
       - Пример Nginx:
         location /api/ {
             proxy_pass http://localhost:8000;
             proxy_set_header Host $host;
             proxy_set_header X-Real-IP $remote_addr;
         }

    3. ASGI Server (Daphne) Running:
       - Проверка: ps aux | grep daphne
       - Должен быть запущен: daphne -b 0.0.0.0 -p 8000 config.asgi:application
       - НЕ используйте runserver в продакшене (не поддерживает WebSocket)

    4. Token Authentication:
       - Проверьте что токены синхронизированы с БД
       - Тест: curl -H "Authorization: Token <TOKEN>" https://the-bot.ru/api/profile/teacher/
       - Должен быть 200 OK, не 404

    5. Django URL Configuration:
       - config/urls.py должен содержать: path('api/profile/', include('accounts.profile_urls'))
       - accounts/profile_urls.py должен содержать: path('teacher/', TeacherProfileView.as_view())

    6. Логи (для отладки):
       - Все запросы логируются с уровнем INFO
       - Автосоздание профиля логируется с WARNING/INFO
       - Ошибки доступа (неверная роль) - WARNING
       - Проверка: grep "TeacherProfileView" /var/log/django/app.log

    Если эндпоинт работает в development но не в production, проблема НЕ в коде Django,
    а в окружении (Python version, nginx config, ASGI server).
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsTeacher]

    def get(self, request) -> Response:
        """Получить данные профиля преподавателя"""
        logger.info(
            f"[TeacherProfileView] GET request from user_id={request.user.id} "
            f"email={request.user.email} role={request.user.role}"
        )

        from materials.models import TeacherSubject

        teacher_subjects_prefetch = Prefetch(
            "user__teacher_subjects",
            queryset=TeacherSubject.objects.select_related("subject").filter(
                is_active=True
            ),
        )

        profile, created = (
            TeacherProfile.objects.select_related("user")
            .prefetch_related(teacher_subjects_prefetch)
            .get_or_create(user=request.user)
        )
        if created:
            logger.info(
                f"[TeacherProfileView] TeacherProfile auto-created for user_id={request.user.id} "
                f"profile_id={profile.id}"
            )
        else:
            logger.debug(
                f"[TeacherProfileView] TeacherProfile found for user_id={request.user.id} "
                f"profile_id={profile.id}"
            )

        user_data = {
            "id": request.user.id,
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "phone": request.user.phone,
            "avatar": request.user.avatar.url if request.user.avatar else None,
            "role": request.user.role,
            "is_staff": request.user.is_staff,
        }

        profile_serializer = TeacherProfileDetailSerializer(profile)

        logger.info(
            f"[TeacherProfileView] Successfully returning profile for user_id={request.user.id}"
        )
        return Response({"user": user_data, "profile": profile_serializer.data})

    @transaction.atomic
    def patch(self, request) -> Response:
        """Обновить данные профиля преподавателя"""
        from materials.models import TeacherSubject

        teacher_subjects_prefetch = Prefetch(
            "user__teacher_subjects",
            queryset=TeacherSubject.objects.select_related("subject").filter(
                is_active=True
            ),
        )

        profile, created = (
            TeacherProfile.objects.select_related("user")
            .prefetch_related(teacher_subjects_prefetch)
            .get_or_create(user=request.user)
        )
        if created:
            logger.info(
                f"[TeacherProfileView] TeacherProfile auto-created for user_id={request.user.id}"
            )

        user_fields = ["first_name", "last_name", "email", "phone"]
        profile_fields = [
            "subject",
            "experience_years",
            "bio",
            "telegram",
            "telegram_id",
            "avatar",
        ]

        user_data = {k: v for k, v in request.data.items() if k in user_fields}
        profile_data = {k: v for k, v in request.data.items() if k in profile_fields}

        try:
            if user_data:
                user_serializer = UserProfileUpdateSerializer(
                    request.user, data=user_data, partial=True
                )
                if user_serializer.is_valid(raise_exception=True):
                    try:
                        # full_clean() вызывается ТОЛЬКО при обновлении (PATCH/PUT)
                        request.user.full_clean()
                    except ValidationError as e:
                        return Response(
                            {"errors": e.message_dict},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    user_serializer.save()

            if "avatar" in request.FILES:
                # handle_avatar_upload сохраняет файл и обновляет user.avatar
                ProfileService.handle_avatar_upload(
                    user=request.user, file=request.FILES["avatar"]
                )
                # Обновляем request.user из БД для получения актуального avatar
                request.user.refresh_from_db()

            if profile_data:
                profile_serializer = TeacherProfileDetailSerializer(
                    profile, data=profile_data, partial=True
                )
                if profile_serializer.is_valid(raise_exception=True):
                    profile = profile_serializer.save()

            if "subject_ids" in request.data:
                self._update_teacher_subjects(request.user, request.data["subject_ids"])

            profile.refresh_from_db()
            request.user.refresh_from_db()

            user_data = {
                "id": request.user.id,
                "email": request.user.email,
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
                "phone": request.user.phone,
                "avatar": request.user.avatar.url if request.user.avatar else None,
                "role": request.user.role,
                "is_staff": request.user.is_staff,
            }

            profile_serializer = TeacherProfileDetailSerializer(profile)

            return Response(
                {
                    "message": "Profile updated successfully",
                    "user": user_data,
                    "profile": profile_serializer.data,
                }
            )

        except Exception as e:
            logger.exception(
                f"[TeacherProfileView.patch] Error updating profile for user_id={request.user.id}: {str(e)}"
            )
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def _update_teacher_subjects(self, teacher: User, subject_ids: list) -> None:
        """Обновить список предметов преподавателя"""
        from materials.models import TeacherSubject, Subject

        if not isinstance(subject_ids, list):
            raise ValueError("subject_ids must be a list")

        existing_subjects = set(
            TeacherSubject.objects.filter(teacher=teacher, is_active=True).values_list(
                "subject_id", flat=True
            )
        )
        new_subjects = set(subject_ids)

        to_add = new_subjects - existing_subjects
        to_remove = existing_subjects - new_subjects

        if to_add:
            subjects = Subject.objects.filter(id__in=to_add)
            valid_subject_ids = set(subjects.values_list("id", flat=True))
            invalid_subject_ids = to_add - valid_subject_ids
            if invalid_subject_ids:
                raise ValueError(f"Invalid subject IDs: {invalid_subject_ids}")
            for subject in subjects:
                TeacherSubject.objects.create(
                    teacher=teacher, subject=subject, is_active=True
                )

        if to_remove:
            TeacherSubject.objects.filter(
                teacher=teacher, subject_id__in=to_remove
            ).update(is_active=False)


class TutorProfileView(APIView):
    """
    API endpoint для управления профилем тьютора.

    GET /api/profile/tutor/
    - Возвращает объединенные данные User + TutorProfile

    PATCH /api/profile/tutor/
    - Обновляет данные User и/или TutorProfile
    - Поддерживает загрузку аватара
    - Поля User: first_name, last_name, email, phone, avatar
    - Поля Profile: specialization, experience_years, bio

    NOTE: Telegram is managed via dedicated endpoints:
    - POST /api/profile/telegram/generate-link/ - generates link token
    - DELETE /api/profile/telegram/unlink/ - unlinks account
    - GET /api/profile/telegram/status/ - check link status
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsTutor]

    def get(self, request) -> Response:
        """
        Получить данные профиля тьютора

        FIX #7: Убрать get_or_create из GET - не создавать объекты на GET.
        Использовать safe select_related.
        Вернуть 404 если профиля нет.
        """
        try:
            profile = TutorProfile.objects.select_related("user").get(user=request.user)
        except TutorProfile.DoesNotExist:
            logger.warning(
                f"[TutorProfileView.get] TutorProfile not found for user_id={request.user.id}"
            )
            return Response(
                {"error": "TutorProfile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_data = {
            "id": request.user.id,
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "phone": request.user.phone,
            "avatar": request.user.avatar.url if request.user.avatar else None,
            "role": request.user.role,
            "is_staff": request.user.is_staff,
        }

        profile_serializer = TutorProfileDetailSerializer(profile)

        return Response({"user": user_data, "profile": profile_serializer.data})

    @transaction.atomic
    def patch(self, request) -> Response:
        """
        Обновить данные профиля тьютора

        FIX #8: Добавлен @transaction.atomic() и full_clean() валидация.
        Гарантирует atomicity при обновлении User и Profile одновременно.
        """
        try:
            profile = TutorProfile.objects.select_related("user").get(user=request.user)
        except TutorProfile.DoesNotExist:
            logger.warning(
                f"[TutorProfileView.patch] TutorProfile not found for user_id={request.user.id}"
            )
            return Response(
                {"error": "TutorProfile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_fields = ["first_name", "last_name", "email", "phone"]
        profile_fields = ["specialization", "experience_years", "bio"]

        user_data = {k: v for k, v in request.data.items() if k in user_fields}
        profile_data = {k: v for k, v in request.data.items() if k in profile_fields}

        try:
            if user_data:
                user_serializer = UserProfileUpdateSerializer(
                    request.user, data=user_data, partial=True
                )
                if user_serializer.is_valid(raise_exception=True):
                    try:
                        # FIX #8: full_clean() для валидации
                        request.user.full_clean()
                    except ValidationError as e:
                        return Response(
                            {"errors": e.message_dict},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    user_serializer.save()

            if "avatar" in request.FILES:
                ProfileService.handle_avatar_upload(
                    user=request.user, file=request.FILES["avatar"]
                )
                request.user.refresh_from_db()

            if profile_data:
                profile_serializer = TutorProfileDetailSerializer(
                    profile, data=profile_data, partial=True
                )
                if profile_serializer.is_valid(raise_exception=True):
                    try:
                        # FIX #8: full_clean() для валидации перед save
                        profile.full_clean()
                    except ValidationError as e:
                        return Response(
                            {"errors": e.message_dict},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    profile = profile_serializer.save()

            profile.refresh_from_db()
            request.user.refresh_from_db()

            user_data = {
                "id": request.user.id,
                "email": request.user.email,
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
                "phone": request.user.phone,
                "avatar": request.user.avatar.url if request.user.avatar else None,
                "role": request.user.role,
                "is_staff": request.user.is_staff,
            }

            profile_serializer = TutorProfileDetailSerializer(profile)

            return Response(
                {
                    "message": "Profile updated successfully",
                    "user": user_data,
                    "profile": profile_serializer.data,
                }
            )

        except Exception as e:
            logger.exception(
                f"[TutorProfileView.patch] Error updating profile for user_id={request.user.id}: {str(e)}"
            )
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ParentProfileView(APIView):
    """
    API endpoint для управления профилем родителя.

    GET /api/profile/parent/
    - Возвращает объединенные данные User + ParentProfile

    PATCH /api/profile/parent/
    - Обновляет данные User и/или ParentProfile
    - Поддерживает загрузку аватара
    - Поля User: first_name, last_name, email, phone, avatar
    - Поля Profile: (parent profile has no specific fields currently)

    NOTE: Telegram is managed via dedicated endpoints:
    - POST /api/profile/telegram/generate-link/ - generates link token
    - DELETE /api/profile/telegram/unlink/ - unlinks account
    - GET /api/profile/telegram/status/ - check link status
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsParent]

    def get(self, request) -> Response:
        """Получить данные профиля родителя"""

        profile, created = ParentProfile.objects.select_related("user").get_or_create(
            user=request.user
        )
        if created:
            logger.info(
                f"[ParentProfileView] ParentProfile auto-created for user_id={request.user.id}"
            )

        profile_serializer = ParentProfileDetailSerializer(profile)
        profile_data = profile_serializer.data

        combined_data = {
            "id": request.user.id,
            "username": request.user.username,
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "phone": request.user.phone,
            "avatar": request.user.avatar.url if request.user.avatar else None,
            "role": request.user.role,
            "is_staff": request.user.is_staff,
        }
        profile_data_copy = {k: v for k, v in profile_data.items() if k != "id"}
        combined_data.update(profile_data_copy)

        return Response(combined_data)

    @transaction.atomic
    def patch(self, request) -> Response:
        """Обновить данные профиля родителя"""
        profile, created = ParentProfile.objects.select_related("user").get_or_create(
            user=request.user
        )
        if created:
            logger.info(
                f"[ParentProfileView] ParentProfile auto-created for user_id={request.user.id}"
            )

        user_fields: list[str] = ["first_name", "last_name", "phone"]
        profile_fields: list[str] = []
        forbidden_fields: list[str] = ["email", "role", "is_staff"]

        for field in forbidden_fields:
            if field in request.data:
                return Response(
                    {"error": f"Field '{field}' cannot be updated"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        user_data = {k: v for k, v in request.data.items() if k in user_fields}
        profile_data = {k: v for k, v in request.data.items() if k in profile_fields}

        try:
            if user_data:
                user_serializer = UserProfileUpdateSerializer(
                    request.user, data=user_data, partial=True
                )
                if user_serializer.is_valid(raise_exception=True):
                    try:
                        # full_clean() вызывается ТОЛЬКО при обновлении (PATCH/PUT)
                        request.user.full_clean()
                    except ValidationError as e:
                        return Response(
                            {"errors": e.message_dict},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    user_serializer.save()

            if "avatar" in request.FILES:
                # handle_avatar_upload сохраняет файл и обновляет user.avatar
                ProfileService.handle_avatar_upload(
                    user=request.user, file=request.FILES["avatar"]
                )
                # Обновляем request.user из БД для получения актуального avatar
                request.user.refresh_from_db()

            if profile_data:
                profile_serializer = ParentProfileDetailSerializer(
                    profile, data=profile_data, partial=True
                )
                if profile_serializer.is_valid(raise_exception=True):
                    profile = profile_serializer.save()

            profile.refresh_from_db()
            request.user.refresh_from_db()

            profile_serializer = ParentProfileDetailSerializer(profile)
            profile_response_data = profile_serializer.data

            user_data = {
                "id": request.user.id,
                "username": request.user.username,
                "email": request.user.email,
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
                "phone": request.user.phone,
                "avatar": request.user.avatar.url if request.user.avatar else None,
                "role": request.user.role,
                "is_staff": request.user.is_staff,
            }

            profile_data_copy = {
                k: v for k, v in profile_response_data.items() if k != "id"
            }
            profile_data_copy.update(user_data)

            return Response(
                {
                    "user": user_data,
                    "profile": profile_data_copy,
                }
            )

        except Exception as e:
            logger.exception(
                f"[ParentProfileView.patch] Error updating profile for user_id={request.user.id}: {str(e)}"
            )
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProfileReactivationView(APIView):
    """
    API endpoint для повторной активации деактивированных профилей.

    POST /api/profile/reactivate/
    - Устанавливает is_active=True для текущего пользователя
    - Работает для всех ролей (student, teacher, tutor, parent)
    - Возвращает обновленные данные профиля

    FIX #6: Добавлен select_for_update() при is_active изменении.
    Предотвращает race condition при параллельных deactivations.
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request) -> Response:
        """
        Reactivate current user's profile

        FIX #6: Использует select_for_update() для предотвращения race condition
        при одновременном обновлении is_active.
        """
        try:
            # FIX #6: select_for_update() для atomicity при параллельных запросах
            user = User.objects.select_for_update().get(id=request.user.id)
        except User.DoesNotExist:
            logger.error(f"[ProfileReactivationView] User {request.user.id} not found")
            return Response(
                {"error": "User not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if user.is_active:
            return Response(
                {"message": "Profile is already active"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user.is_active = True
            user.save(update_fields=["is_active"])
        except Exception as e:
            logger.error(
                f"[ProfileReactivationView] Error updating user {user.id}: {str(e)}",
                exc_info=True,
            )
            return Response(
                {"error": "Failed to reactivate profile"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        profile_data: Dict[str, Any] = {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "avatar": user.avatar.url if user.avatar else None,
            "role": user.role,
            "is_active": user.is_active,
        }

        return Response(
            {"message": "Profile reactivated successfully", "user": profile_data},
            status=status.HTTP_200_OK,
        )


class AdminTeacherProfileEditView(APIView):
    """
    API endpoint для редактирования профиля преподавателя администратором.

    PATCH /api/admin/teachers/{id}/
    - Обновляет данные User и TeacherProfile
    - Поддерживает управление предметами (subject_ids)
    - Поддерживает обновление статуса активности (is_active)
    - Требует admin permissions (IsStaffOrAdmin)

    SECURITY: permission_classes включает IsStaffOrAdmin для защиты ВСЕХ методов.
    Любой authenticated user без admin/staff прав получит 403 Forbidden.
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsStaffOrAdmin]

    def patch(self, request, teacher_id: int) -> Response:
        """Update teacher profile (admin only)"""

        try:
            teacher_user = User.objects.get(id=teacher_id, role="teacher")
        except User.DoesNotExist:
            return Response(
                {"error": "Teacher not found"}, status=status.HTTP_404_NOT_FOUND
            )

        user_fields = ["first_name", "last_name", "email", "phone", "is_active"]
        profile_fields = ["subject", "experience_years", "bio", "telegram"]

        user_data = {k: v for k, v in request.data.items() if k in user_fields}
        profile_data = {k: v for k, v in request.data.items() if k in profile_fields}
        subject_ids = request.data.get("subject_ids")

        try:
            with transaction.atomic():
                if user_data:
                    for key, value in user_data.items():
                        setattr(teacher_user, key, value)
                    teacher_user.save(update_fields=list(user_data.keys()))

                try:
                    from materials.models import TeacherSubject

                    teacher_subjects_prefetch = Prefetch(
                        "user__teacher_subjects",
                        queryset=TeacherSubject.objects.select_related(
                            "subject"
                        ).filter(is_active=True),
                    )

                    profile = (
                        TeacherProfile.objects.select_related("user")
                        .prefetch_related(teacher_subjects_prefetch)
                        .get(user=teacher_user)
                    )
                except TeacherProfile.DoesNotExist:
                    profile = TeacherProfile.objects.create(user=teacher_user)

                if profile_data:
                    for key, value in profile_data.items():
                        setattr(profile, key, value)
                    profile.save(update_fields=list(profile_data.keys()))

                if subject_ids is not None:
                    self._update_teacher_subjects(teacher_user, subject_ids)

            profile.refresh_from_db()
            teacher_user.refresh_from_db()

            user_response = {
                "id": teacher_user.id,
                "email": teacher_user.email,
                "first_name": teacher_user.first_name,
                "last_name": teacher_user.last_name,
                "phone": teacher_user.phone,
                "is_active": teacher_user.is_active,
                "role": teacher_user.role,
            }

            profile_serializer = TeacherProfileDetailSerializer(profile)

            return Response(
                {
                    "success": True,
                    "message": "Teacher profile updated successfully",
                    "user": user_response,
                    "profile": profile_serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def _update_teacher_subjects(self, teacher: User, subject_ids: list) -> None:
        """Update teacher's subject assignments"""
        from materials.models import TeacherSubject, Subject

        if not isinstance(subject_ids, list):
            raise ValueError("subject_ids must be a list")

        existing_subjects = set(
            TeacherSubject.objects.filter(teacher=teacher, is_active=True).values_list(
                "subject_id", flat=True
            )
        )
        new_subjects = set(subject_ids)

        to_add = new_subjects - existing_subjects
        to_remove = existing_subjects - new_subjects

        if to_add:
            subjects = Subject.objects.filter(id__in=to_add)
            valid_subject_ids = set(subjects.values_list("id", flat=True))
            invalid_subject_ids = to_add - valid_subject_ids
            if invalid_subject_ids:
                raise ValueError(f"Invalid subject IDs: {invalid_subject_ids}")
            for subject in subjects:
                TeacherSubject.objects.get_or_create(
                    teacher=teacher, subject=subject, defaults={"is_active": True}
                )

        if to_remove:
            TeacherSubject.objects.filter(
                teacher=teacher, subject_id__in=to_remove
            ).update(is_active=False)


class AdminTutorProfileEditView(APIView):
    """
    API endpoint для редактирования профиля тьютора администратором.

    PATCH /api/admin/tutors/{id}/
    - Обновляет данные User и TutorProfile
    - Поддерживает обновление статуса активности (is_active)
    - Требует admin permissions (IsStaffOrAdmin)

    SECURITY: permission_classes включает IsStaffOrAdmin для защиты ВСЕХ методов.
    Любой authenticated user без admin/staff прав получит 403 Forbidden.
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsStaffOrAdmin]

    def patch(self, request, tutor_id: int) -> Response:
        """Update tutor profile (admin only)"""

        try:
            tutor_user = User.objects.get(id=tutor_id, role="tutor")
        except User.DoesNotExist:
            return Response(
                {"error": "Tutor not found"}, status=status.HTTP_404_NOT_FOUND
            )

        user_fields = ["first_name", "last_name", "email", "phone", "is_active"]
        profile_fields = ["specialization", "experience_years", "bio", "telegram"]

        user_data = {k: v for k, v in request.data.items() if k in user_fields}
        profile_data = {k: v for k, v in request.data.items() if k in profile_fields}

        try:
            with transaction.atomic():
                if user_data:
                    for key, value in user_data.items():
                        setattr(tutor_user, key, value)
                    tutor_user.save(update_fields=list(user_data.keys()))

                try:
                    profile = TutorProfile.objects.select_related("user").get(
                        user=tutor_user
                    )
                except TutorProfile.DoesNotExist:
                    profile = TutorProfile.objects.create(user=tutor_user)

                if profile_data:
                    for key, value in profile_data.items():
                        setattr(profile, key, value)
                    profile.save(update_fields=list(profile_data.keys()))

            profile.refresh_from_db()
            tutor_user.refresh_from_db()

            user_response = {
                "id": tutor_user.id,
                "email": tutor_user.email,
                "first_name": tutor_user.first_name,
                "last_name": tutor_user.last_name,
                "phone": tutor_user.phone,
                "is_active": tutor_user.is_active,
                "role": tutor_user.role,
            }

            profile_serializer = TutorProfileDetailSerializer(profile)

            return Response(
                {
                    "success": True,
                    "message": "Tutor profile updated successfully",
                    "user": user_response,
                    "profile": profile_serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AdminUserProfileView(APIView):
    """
    Admin endpoint для просмотра профиля любого пользователя.

    GET /api/accounts/admin/users/{user_id}/profile/
    - Требует admin permissions (IsStaffOrAdmin)
    - Возвращает user + role-specific profile для указанного user_id
    - Поддерживает все роли: student, teacher, tutor, parent

    SECURITY: permission_classes включает IsStaffOrAdmin для защиты ВСЕХ методов.
    Любой authenticated user без admin/staff прав получит 403 Forbidden.
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsStaffOrAdmin]

    def get(self, request, user_id: int) -> Response:
        """Получить профиль любого пользователя (admin only)"""

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response(
                {"error": "User not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Получаем профиль в зависимости от роли
        profile = None
        profile_serializer_class = None

        try:
            if user.role == "student":
                profile = StudentProfile.objects.select_related(
                    "user", "tutor", "parent"
                ).get(user=user)
                profile_serializer_class = StudentProfileDetailSerializer
            elif user.role == "teacher":
                from materials.models import TeacherSubject

                teacher_subjects_prefetch = Prefetch(
                    "user__teacher_subjects",
                    queryset=TeacherSubject.objects.select_related("subject").filter(
                        is_active=True
                    ),
                )

                profile = (
                    TeacherProfile.objects.select_related("user")
                    .prefetch_related(teacher_subjects_prefetch)
                    .get(user=user)
                )
                profile_serializer_class = TeacherProfileDetailSerializer
            elif user.role == "tutor":
                profile = TutorProfile.objects.select_related("user").get(user=user)
                profile_serializer_class = TutorProfileDetailSerializer
            elif user.role == "parent":
                profile = ParentProfile.objects.select_related("user").get(user=user)
                profile_serializer_class = ParentProfileDetailSerializer
        except (
            StudentProfile.DoesNotExist,
            TeacherProfile.DoesNotExist,
            TutorProfile.DoesNotExist,
            ParentProfile.DoesNotExist,
        ):
            logger.warning(
                f"[AdminUserProfileView] Profile not found for user_id={user_id} role={user.role}"
            )
            profile = None

        # Формируем user data
        user_data = {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "avatar": user.avatar.url if user.avatar else None,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }

        # Формируем profile data
        profile_data = None
        if profile and profile_serializer_class:
            profile_serializer = profile_serializer_class(profile)
            profile_data = profile_serializer.data

        return Response({"user": user_data, "profile": profile_data})


class AdminUserFullInfoView(APIView):
    """
    Admin endpoint для просмотра полной информации о пользователе.

    GET /api/accounts/admin/users/{user_id}/full-info/
    - Требует admin permissions (IsStaffOrAdmin)
    - Возвращает: user, profile, enrollments, schedule, invoices (для parents), reports
    - Поддерживает все роли: student, teacher, tutor, parent

    SECURITY: permission_classes включает IsStaffOrAdmin для защиты ВСЕХ методов.
    Любой authenticated user без admin/staff прав получит 403 Forbidden.
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsAuthenticated, IsStaffOrAdmin]

    def get(self, request, user_id: int) -> Response:
        """Получить полную информацию о пользователе (admin only)"""

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response(
                {"error": "User not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # User data
        user_data = {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "avatar": user.avatar.url if user.avatar else None,
            "role": user.role,
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "updated_at": user.updated_at.isoformat() if user.updated_at else None,
        }

        # Profile data (role-specific)
        profile_data = None
        try:
            if user.role == "student":
                profile = StudentProfile.objects.select_related(
                    "user", "tutor", "parent"
                ).get(user=user)
                profile_data = StudentProfileDetailSerializer(profile).data
            elif user.role == "teacher":
                from materials.models import TeacherSubject

                teacher_subjects_prefetch = Prefetch(
                    "user__teacher_subjects",
                    queryset=TeacherSubject.objects.select_related("subject").filter(
                        is_active=True
                    ),
                )

                profile = (
                    TeacherProfile.objects.select_related("user")
                    .prefetch_related(teacher_subjects_prefetch)
                    .get(user=user)
                )
                profile_data = TeacherProfileDetailSerializer(profile).data
            elif user.role == "tutor":
                profile = TutorProfile.objects.select_related("user").get(user=user)
                profile_data = TutorProfileDetailSerializer(profile).data
            elif user.role == "parent":
                profile = ParentProfile.objects.select_related("user").get(user=user)
                profile_data = ParentProfileDetailSerializer(profile).data
        except (
            StudentProfile.DoesNotExist,
            TeacherProfile.DoesNotExist,
            TutorProfile.DoesNotExist,
            ParentProfile.DoesNotExist,
        ):
            logger.warning(
                f"[AdminUserFullInfoView] Profile not found for user_id={user_id} role={user.role}"
            )

        # Enrollments (для студентов)
        enrollments = []
        if user.role == "student":
            from materials.models import SubjectEnrollment

            enrollments_qs = SubjectEnrollment.objects.filter(
                student=user
            ).select_related("subject", "teacher", "assigned_by")

            for enrollment in enrollments_qs:
                enrollments.append(
                    {
                        "id": enrollment.id,
                        "subject": enrollment.subject.name
                        if enrollment.subject
                        else None,
                        "teacher": enrollment.teacher.get_full_name()
                        if enrollment.teacher
                        else None,
                        "assigned_by": enrollment.assigned_by.get_full_name()
                        if enrollment.assigned_by
                        else None,
                        "enrolled_at": enrollment.enrolled_at.isoformat()
                        if enrollment.enrolled_at
                        else None,
                    }
                )

        # Schedule (для всех ролей)
        schedule = []
        try:
            from scheduling.models import Lesson

            if user.role == "student":
                lessons_qs = Lesson.objects.filter(student=user).select_related(
                    "teacher", "subject"
                )
            elif user.role == "teacher":
                lessons_qs = Lesson.objects.filter(teacher=user).select_related(
                    "student", "subject"
                )
            else:
                lessons_qs = Lesson.objects.none()

            for lesson in lessons_qs.order_by("-date", "-start_time")[
                :10
            ]:  # Последние 10 уроков
                schedule.append(
                    {
                        "id": lesson.id,
                        "title": lesson.title,
                        "subject": lesson.subject.name if lesson.subject else None,
                        "date": lesson.date.isoformat() if lesson.date else None,
                        "start_time": lesson.start_time.isoformat()
                        if lesson.start_time
                        else None,
                        "end_time": lesson.end_time.isoformat()
                        if lesson.end_time
                        else None,
                        "student": lesson.student.get_full_name()
                        if lesson.student
                        else None,
                        "teacher": lesson.teacher.get_full_name()
                        if lesson.teacher
                        else None,
                    }
                )
        except Exception as e:
            logger.error(f"[AdminUserFullInfoView] Error loading schedule: {e}")

        # Invoices (для родителей)
        invoices = []
        if user.role == "parent":
            try:
                from invoices.models import Invoice

                invoices_qs = (
                    Invoice.objects.filter(parent=user)
                    .select_related("tutor", "student")
                    .order_by("-created_at")[:10]
                )

                for invoice in invoices_qs:
                    invoices.append(
                        {
                            "id": invoice.id,
                            "amount": float(invoice.amount),
                            "status": invoice.status,
                            "student": invoice.student.get_full_name()
                            if invoice.student
                            else None,
                            "tutor": invoice.tutor.get_full_name()
                            if invoice.tutor
                            else None,
                            "created_at": invoice.created_at.isoformat()
                            if invoice.created_at
                            else None,
                            "due_date": invoice.due_date.isoformat()
                            if invoice.due_date
                            else None,
                        }
                    )
            except Exception as e:
                logger.error(f"[AdminUserFullInfoView] Error loading invoices: {e}")

        # Reports (для всех ролей)
        reports = []
        try:
            from reports.models import TutorWeeklyReport, TeacherReport

            if user.role == "tutor":
                reports_qs = TutorWeeklyReport.objects.filter(tutor=user).order_by(
                    "-created_at"
                )[:10]

                for report in reports_qs:
                    reports.append(
                        {
                            "id": report.id,
                            "type": "tutor_weekly",
                            "status": report.status,
                            "created_at": report.created_at.isoformat()
                            if report.created_at
                            else None,
                        }
                    )

            elif user.role == "teacher":
                reports_qs = TeacherReport.objects.filter(teacher=user).order_by(
                    "-created_at"
                )[:10]

                for report in reports_qs:
                    reports.append(
                        {
                            "id": report.id,
                            "type": "teacher",
                            "created_at": report.created_at.isoformat()
                            if report.created_at
                            else None,
                        }
                    )
        except Exception as e:
            logger.error(f"[AdminUserFullInfoView] Error loading reports: {e}")

        return Response(
            {
                "user": user_data,
                "profile": profile_data,
                "enrollments": enrollments,
                "schedule": schedule,
                "invoices": invoices,
                "reports": reports,
            }
        )


class CurrentUserProfileView(APIView):
    """
    Universal endpoint that returns current user's profile based on their role.
    GET /api/profile/me/
    - Returns user data + role-specific profile data
    - Works for students, teachers, and tutors
    - Uses user.role to determine which profile to fetch
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsActiveUser]

    def get(self, request) -> Response:
        """Get profile data for current user based on their role"""
        user_role = request.user.role

        user_data = {
            "id": request.user.id,
            "email": request.user.email,
            "first_name": request.user.first_name,
            "last_name": request.user.last_name,
            "phone": request.user.phone,
            "avatar": request.user.avatar.url if request.user.avatar else None,
            "role": request.user.role,
            "is_staff": request.user.is_staff,
        }

        if user_role == "student":
            profile, created = StudentProfile.objects.select_related(
                "user", "tutor", "parent"
            ).get_or_create(user=request.user)
            if created:
                logger.info(
                    f"[CurrentUserProfileView] StudentProfile auto-created for user_id={request.user.id}"
                )

            profile_data = {
                "id": profile.id,
                "grade": profile.grade,
                "goal": profile.goal,
                "tutor": {"id": profile.tutor.id, "name": str(profile.tutor)}
                if profile.tutor
                else None,
                "parent": {"id": profile.parent.id, "name": str(profile.parent)}
                if profile.parent
                else None,
                "progress_percentage": profile.progress_percentage,
                "streak_days": profile.streak_days,
                "total_points": profile.total_points,
                "accuracy_percentage": profile.accuracy_percentage,
                "telegram": profile.telegram,
            }

        elif user_role == "teacher":
            from materials.models import TeacherSubject

            teacher_subjects_prefetch = Prefetch(
                "user__teacher_subjects",
                queryset=TeacherSubject.objects.select_related("subject").filter(
                    is_active=True
                ),
            )

            profile, created = (
                TeacherProfile.objects.select_related("user")
                .prefetch_related(teacher_subjects_prefetch)
                .get_or_create(user=request.user)
            )
            if created:
                logger.info(
                    f"[CurrentUserProfileView] TeacherProfile auto-created for user_id={request.user.id}"
                )

            profile_data = {
                "id": profile.id,
                "bio": profile.bio,
                "experience_years": profile.experience_years,
                "subject": profile.subject,
                "telegram": profile.telegram,
            }

        elif user_role == "tutor":
            profile, created = TutorProfile.objects.select_related(
                "user"
            ).get_or_create(user=request.user)
            if created:
                logger.info(
                    f"[CurrentUserProfileView] TutorProfile auto-created for user_id={request.user.id}"
                )

            profile_data = {
                "id": profile.id,
                "bio": profile.bio,
                "experience_years": profile.experience_years,
                "specialization": profile.specialization,
                "telegram": profile.telegram,
            }

        else:
            return Response(
                {"error": f"Unknown or unsupported user role: {user_role}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({"user": user_data, "profile": profile_data})


class TeacherListView(APIView):
    """
    API endpoint для получения списка учителей.

    GET /api/teachers/
    - Возвращает список всех активных учителей
    - Доступно активным аутентифицированным пользователям
    - Поддерживает поиск по имени (query param: search)
    - Пример: GET /api/teachers/?search=John

    Возвращаемые данные для каждого учителя:
    - id, email, first_name, last_name, full_name
    - role, role_display
    - bio, experience_years, avatar
    - subject (основной предмет из профиля)
    - subjects_list (список всех назначенных предметов)
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsActiveUser]

    def get(self, request) -> Response:
        """Получить список учителей с опциональным поиском"""

        search_query = request.query_params.get("search", "").strip()

        from materials.models import TeacherSubject

        teacher_subjects_prefetch = Prefetch(
            "teacher_profile__user__teacher_subjects",
            queryset=TeacherSubject.objects.select_related("subject").filter(
                is_active=True
            ),
        )

        teachers_qs = (
            User.objects.filter(role="teacher", is_active=True)
            .select_related("teacher_profile")
            .prefetch_related(teacher_subjects_prefetch)
        )

        if search_query:
            from django.db.models import Q

            teachers_qs = teachers_qs.filter(
                Q(first_name__icontains=search_query)
                | Q(last_name__icontains=search_query)
                | Q(email__icontains=search_query)
            )

        teachers_data = []
        for teacher in teachers_qs.order_by("first_name", "last_name"):
            try:
                profile = teacher.teacher_profile
                profile_serializer = TeacherProfileDetailSerializer(profile)
                profile_dict = profile_serializer.data
            except (TeacherProfile.DoesNotExist, AttributeError):
                profile_dict = {
                    "bio": "",
                    "experience_years": 0,
                    "subject": "",
                    "subjects_list": [],
                    "telegram_id": None,
                    "is_telegram_linked": False,
                }

            teacher_dict = {
                "id": teacher.id,
                "email": teacher.email,
                "first_name": teacher.first_name,
                "last_name": teacher.last_name,
                "full_name": teacher.get_full_name(),
                "role": teacher.role,
                "role_display": teacher.get_role_display(),
                "avatar": teacher.avatar.url if teacher.avatar else None,
                "bio": profile_dict.get("bio", ""),
                "experience_years": profile_dict.get("experience_years", 0),
                "subject": profile_dict.get("subject", ""),
                "subjects_list": profile_dict.get("subjects_list", []),
            }

            teachers_data.append(teacher_dict)

        logger.info(
            f"[TeacherListView] Returned {len(teachers_data)} teachers "
            f"(search_query='{search_query}')"
        )

        return Response({"count": len(teachers_data), "results": teachers_data})


class TeacherDetailView(APIView):
    """
    API endpoint для получения профиля конкретного учителя.

    GET /api/teachers/{id}/
    - Возвращает полный профиль учителя с id={id}
    - Доступно активным аутентифицированным пользователям
    - Возвращает 404 если учитель не найден или неактивен

    Возвращаемые данные:
    - id, email, first_name, last_name, full_name
    - role, role_display
    - bio, experience_years, avatar
    - subject (основной предмет)
    - subjects_list (список всех предметов)
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsActiveUser]

    def get(self, request, teacher_id: int) -> Response:
        """Получить профиль учителя по ID"""

        try:
            teacher = User.objects.get(id=teacher_id, role="teacher", is_active=True)
        except User.DoesNotExist:
            logger.warning(
                f"[TeacherDetailView] Teacher not found or inactive: teacher_id={teacher_id}"
            )
            return Response(
                {"error": "Teacher not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            from materials.models import TeacherSubject

            teacher_subjects_prefetch = Prefetch(
                "user__teacher_subjects",
                queryset=TeacherSubject.objects.select_related("subject").filter(
                    is_active=True
                ),
            )

            profile = (
                TeacherProfile.objects.select_related("user")
                .prefetch_related(teacher_subjects_prefetch)
                .get(user=teacher)
            )
            profile_serializer = TeacherProfileDetailSerializer(profile)
            profile_dict = profile_serializer.data
        except TeacherProfile.DoesNotExist:
            logger.warning(
                f"[TeacherDetailView] TeacherProfile not found for user_id={teacher_id}"
            )
            profile_dict = {
                "bio": "",
                "experience_years": 0,
                "subject": "",
                "subjects_list": [],
                "telegram_id": None,
                "is_telegram_linked": False,
            }

        teacher_dict = {
            "id": teacher.id,
            "email": teacher.email,
            "first_name": teacher.first_name,
            "last_name": teacher.last_name,
            "full_name": teacher.get_full_name(),
            "role": teacher.role,
            "role_display": teacher.get_role_display(),
            "avatar": teacher.avatar.url if teacher.avatar else None,
            "bio": profile_dict.get("bio", ""),
            "experience_years": profile_dict.get("experience_years", 0),
            "subject": profile_dict.get("subject", ""),
            "subjects_list": profile_dict.get("subjects_list", []),
        }

        logger.info(
            f"[TeacherDetailView] Returned teacher profile for teacher_id={teacher_id}"
        )

        return Response(teacher_dict)


class NotificationSettingsView(APIView):
    """
    API endpoint для управления настройками уведомлений пользователя.

    GET /api/accounts/notification-settings/
    - Возвращает настройки уведомлений текущего пользователя
    - Доступно только активным аутентифицированным пользователям

    PATCH /api/accounts/notification-settings/
    - Обновляет настройки уведомлений пользователя
    - Поддерживаемые поля:
      * email_notifications (bool)
      * push_notifications (bool)
      * sms_notifications (bool)
      * in_app_notifications (bool)
      * assignment_notifications (bool)
      * material_notifications (bool)
      * message_notifications (bool)
      * payment_notifications (bool)
      * invoice_notifications (bool)
      * system_notifications (bool)
      * quiet_hours_enabled (bool)
      * quiet_hours_start (HH:MM)
      * quiet_hours_end (HH:MM)
      * timezone (str)
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsActiveUser]

    def get(self, request) -> Response:
        """Получить настройки уведомлений пользователя"""
        try:
            from notifications.models import NotificationSettings
            from notifications.serializers import NotificationSettingsSerializer

            settings, created = NotificationSettings.objects.get_or_create(
                user=request.user
            )
            serializer = NotificationSettingsSerializer(settings)
            return Response(serializer.data)
        except Exception as e:
            logger.error(
                f"Error retrieving notification settings for user {request.user.id}: {str(e)}"
            )
            return Response(
                {"error": "Failed to retrieve notification settings"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request) -> Response:
        """Обновить настройки уведомлений пользователя"""
        try:
            from notifications.models import NotificationSettings
            from notifications.serializers import NotificationSettingsSerializer

            settings, created = NotificationSettings.objects.get_or_create(
                user=request.user
            )
            serializer = NotificationSettingsSerializer(
                settings, data=request.data, partial=True, context={"request": request}
            )

            if serializer.is_valid():
                serializer.save()
                logger.info(f"Notification settings updated for user {request.user.id}")
                return Response(serializer.data)
            else:
                logger.warning(
                    f"Invalid notification settings data for user {request.user.id}: {serializer.errors}"
                )
                return Response(
                    {"success": False, "error": "Ошибка валидации данных"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except Exception as e:
            logger.error(
                f"Error updating notification settings for user {request.user.id}: {str(e)}"
            )
            return Response(
                {"error": "Failed to update notification settings"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ParentProfileDetailView(APIView):
    """
    API endpoint для просмотра профилей других родителей.

    GET /api/accounts/profile/<user_id>/
    - Возвращает профиль конкретного родителя
    - Родители могут видеть только свой профиль (403 для других)
    - Администраторы могут видеть все профили
    - Требует активный статус пользователя (is_active=True)
    """

    authentication_classes = [CustomTokenAuthentication]
    permission_classes = [IsActiveUser]

    def get(self, request, user_id: int) -> Response:
        """Получить профиль родителя по ID"""
        try:
            target_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response(
                {"error": "User not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Проверяем permissions
        if request.user.role == User.Role.PARENT and request.user.id != user_id:
            return Response(
                {"error": "You do not have permission to view this profile"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if target_user.role != User.Role.PARENT:
            return Response(
                {"error": "User is not a parent"},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            profile, created = ParentProfile.objects.select_related(
                "user"
            ).get_or_create(user=target_user)

            user_data = {
                "id": target_user.id,
                "email": target_user.email,
                "first_name": target_user.first_name,
                "last_name": target_user.last_name,
                "phone": target_user.phone,
                "avatar": target_user.avatar.url if target_user.avatar else None,
                "role": target_user.role,
            }

            profile_serializer = ParentProfileDetailSerializer(profile)

            return Response({"user": user_data, "profile": profile_serializer.data})
        except Exception as e:
            logger.exception(
                f"Error retrieving parent profile for user_id={user_id}: {str(e)}"
            )
            return Response(
                {"error": "Failed to retrieve profile"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
