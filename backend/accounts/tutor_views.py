import logging
import csv
from rest_framework import status, permissions, generics, viewsets
from rest_framework.decorators import (
    action,
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.http import HttpResponse

from django.db.models import Q, Prefetch
from django.db import transaction
from .models import StudentProfile
from .tutor_service import StudentCreationService, SubjectAssignmentService
from .tutor_serializers import (
    TutorStudentCreateSerializer,
    TutorStudentSerializer,
    SubjectAssignSerializer,
    SubjectEnrollmentSerializer,
    SubjectBulkAssignSerializer,
)
from .serializers import UserSerializer
from .permissions import IsTutor, IsTutorOrParent


logger = logging.getLogger(__name__)
User = get_user_model()


class TutorStudentsViewSet(viewsets.ViewSet):
    authentication_classes = [
        JWTAuthentication,
        TokenAuthentication,
        SessionAuthentication,
    ]
    permission_classes = [permissions.IsAuthenticated, IsTutorOrParent]

    def list(self, request):
        logger.info(f"TutorStudentsViewSet.list started")

        from materials.models import SubjectEnrollment

        enrollments_prefetch = Prefetch(
            "user__subject_enrollments",
            queryset=SubjectEnrollment.objects.filter(is_active=True)
            .select_related("subject", "teacher")
            .order_by("-enrolled_at", "-id"),
            to_attr="active_enrollments",
        )

        # Проверяем роль пользователя и фильтруем студентов соответственно
        if request.user.role == User.Role.PARENT:
            # Родители видят только своих детей
            students_queryset = (
                StudentProfile.objects.filter(parent=request.user)
                .select_related("user", "tutor", "parent")
                .prefetch_related(enrollments_prefetch)
                .order_by("-user__date_joined")
            )
            logger.info(f"TutorStudentsViewSet.list: parent_id={request.user.id}, filtering by parent")
        else:
            # Тьюторы видят своих студентов
            students_queryset = (
                StudentProfile.objects.filter(
                    Q(tutor=request.user) | Q(user__created_by_tutor=request.user)
                )
                .select_related("user", "tutor", "parent")
                .prefetch_related(enrollments_prefetch)
                .distinct()
                .order_by("-user__date_joined")
            )
            logger.info(f"TutorStudentsViewSet.list: tutor_id={request.user.id}, filtering by tutor")

        is_active = request.query_params.get("is_active")
        if is_active is not None:
            is_active_bool = is_active.lower() in ("true", "1", "yes")
            students_queryset = students_queryset.filter(user__is_active=is_active_bool)
            logger.info(f"Filtered by is_active={is_active_bool}")

        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter.lower() == "active":
                students_queryset = students_queryset.filter(user__is_active=True)
            elif status_filter.lower() == "inactive":
                students_queryset = students_queryset.filter(user__is_active=False)
            logger.info(f"Filtered by status={status_filter}")

        grade = request.query_params.get("grade")
        if grade:
            students_queryset = students_queryset.filter(grade=grade)
            logger.info(f"Filtered by grade={grade}")

        subject_id = request.query_params.get("subject_id")
        if subject_id is not None:
            students_queryset = students_queryset.filter(
                user__subject_enrollments__subject_id=subject_id,
                user__subject_enrollments__is_active=True,
            ).distinct()
            logger.info(f"Filtered by subject_id={subject_id}")

        search = request.query_params.get("search")
        if search:
            students_queryset = students_queryset.filter(
                Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(user__email__icontains=search)
            )
            logger.info(f"Searched by query={search}")

        paginator = PageNumberPagination()
        paginated_queryset = paginator.paginate_queryset(students_queryset, request)

        logger.info(f"Found {paginator.page.paginator.count} students total")

        # Используем правильный serializer в зависимости от роли пользователя
        if request.user.role == User.Role.PARENT:
            from .serializers import StudentProfileSerializer
            serializer = StudentProfileSerializer(
                paginated_queryset, many=True, context={"request": request}
            )
        else:
            serializer = TutorStudentSerializer(
                paginated_queryset, many=True, context={"request": request}
            )

        return paginator.get_paginated_response(serializer.data)

    def update(self, request, pk=None):
        """PUT запрос - возвращаем 403 для всех ролей кроме админов"""
        try:
            from .serializers import StudentProfileSerializer
            from .permissions import ParentCanViewChild, TutorCanViewStudentData

            if request.user.role == User.Role.PARENT:
                profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                    Q(user_id=pk) & Q(parent=request.user)
                )
            else:
                profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                    Q(user_id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                )
        except StudentProfile.DoesNotExist:
            try:
                if request.user.role == User.Role.PARENT:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & Q(parent=request.user)
                    )
                else:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                    )
            except StudentProfile.DoesNotExist:
                return Response(
                    {"detail": "Ученик не найден или не принадлежит вам"},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if not request.user.is_staff and not request.user.is_superuser:
            return Response(
                {"detail": "Вы не можете редактировать данные студентов"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(
            {"detail": "Метод не поддерживается"},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def partial_update(self, request, pk=None):
        """PATCH запрос - возвращаем 403 для всех ролей кроме админов"""
        try:
            from .serializers import StudentProfileSerializer
            from .permissions import ParentCanViewChild, TutorCanViewStudentData

            if request.user.role == User.Role.PARENT:
                profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                    Q(user_id=pk) & Q(parent=request.user)
                )
            else:
                profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                    Q(user_id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                )
        except StudentProfile.DoesNotExist:
            try:
                if request.user.role == User.Role.PARENT:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & Q(parent=request.user)
                    )
                else:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                    )
            except StudentProfile.DoesNotExist:
                return Response(
                    {"detail": "Ученик не найден или не принадлежит вам"},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if not request.user.is_staff and not request.user.is_superuser:
            return Response(
                {"detail": "Вы не можете редактировать данные студентов"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(
            {"detail": "Метод не поддерживается"},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def destroy(self, request, pk=None):
        """DELETE запрос - возвращаем 403 для всех ролей кроме админов"""
        try:
            if request.user.role == User.Role.PARENT:
                profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                    Q(user_id=pk) & Q(parent=request.user)
                )
            else:
                profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                    Q(user_id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                )
        except StudentProfile.DoesNotExist:
            try:
                if request.user.role == User.Role.PARENT:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & Q(parent=request.user)
                    )
                else:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                    )
            except StudentProfile.DoesNotExist:
                return Response(
                    {"detail": "Ученик не найден или не принадлежит вам"},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if not request.user.is_staff and not request.user.is_superuser:
            return Response(
                {"detail": "Вы не можете удалять студентов"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(
            {"detail": "Метод не поддерживается"},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def create(self, request):
        logger.info(f"TutorStudentsViewSet.create started")

        # Только тьюторы и админы могут создавать студентов, не родители
        if request.user.role == User.Role.PARENT:
            return Response(
                {"detail": "Родители не могут создавать студентов"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = TutorStudentCreateSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as e:
            logger.error(
                f"ValidationError in TutorStudentsViewSet.create: {e.detail}",
                extra={"full_error": e.detail},
            )
            raise

        data = serializer.validated_data
        try:
            with transaction.atomic():
                (
                    student_user,
                    parent_user,
                    student_creds,
                    parent_creds,
                ) = StudentCreationService.create_student_with_parent(
                    tutor=request.user,
                    student_first_name=data["first_name"],
                    student_last_name=data["last_name"],
                    grade=data["grade"],
                    goal=data.get("goal", ""),
                    parent_first_name=data["parent_first_name"],
                    parent_last_name=data["parent_last_name"],
                    parent_email=data.get("parent_email", ""),
                    parent_phone=data.get("parent_phone", ""),
                )
        except PermissionError as e:
            logger.error(f"PermissionError creating student: {e}")
            return Response({"detail": str(e)}, status=status.HTTP_403_FORBIDDEN)
        except Exception as e:
            logger.exception(f"Exception creating student: {e}")
            return Response(
                {"detail": f"Ошибка создания ученика: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            # Принудительно перезагружаем студента из базы для получения свежих данных
            student_profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                id=student_user.student_profile.id
            )
        except StudentProfile.DoesNotExist:
            logger.error(f"StudentProfile not found for user {student_user.id}")
            return Response(
                {"detail": "Профиль студента не был создан"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # Принудительно обновляем данные из базы
        student_profile.refresh_from_db()
        student_user.refresh_from_db()

        logger.info(f"Student profile created: id={student_profile.id}")

        # Проверяем, что студент действительно виден в списке студентов этого тьютора
        # Это гарантирует, что связи установлены правильно
        students_count = StudentProfile.objects.filter(
            Q(id=student_profile.id)
            & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
        ).count()
        logger.info(f"Student visibility check: {students_count} students found (should be 1)")

        if students_count == 0:
            logger.warning(
                f"Created student is not visible in tutor's student list! "
                f"tutor_id={student_profile.tutor_id}, request.user.id={request.user.id}, "
                f"created_by_tutor_id={student_profile.user.created_by_tutor_id}"
            )

        # Проверяем связь родитель-ребенок
        if parent_user:
            try:
                parent_profile = parent_user.parent_profile
                children = list(parent_profile.children)
            except Exception as e:
                logger.error(f"Error getting ParentProfile: {e}")

        # Сериализуем данные студента - это гарантирует, что предметы тоже будут загружены
        student_data = TutorStudentSerializer(student_profile).data

        response = {
            "student": student_data,
            "parent": {
                "id": parent_user.id,
                "full_name": parent_user.get_full_name() or parent_user.username,
            },
            "credentials": {
                "student": {
                    "username": student_creds.username,
                    "password": student_creds.password,
                },
                "parent": {
                    "username": parent_creds.username,
                    "password": parent_creds.password,
                },
            },
        }
        return Response(response, status=status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        logger.info(f"TutorStudentsViewSet.retrieve started: user_role={request.user.role}, pk={pk}")
        try:
            from .serializers import StudentProfileSerializer
            from .permissions import ParentCanViewChild, TutorCanViewStudentData

            # pk может быть либо StudentProfile ID, либо User ID
            # Сначала пытаемся найти по User ID (self.student.id в тестах)
            try:
                # Проверяем принадлежность студента текущему пользователю
                if request.user.role == User.Role.PARENT:
                    # Родители видят только своих детей
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(user_id=pk) & Q(parent=request.user)
                    )
                else:
                    # Тьюторы видят только своих студентов
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(user_id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                    )
            except StudentProfile.DoesNotExist:
                # Если не найдено по User ID, пытаемся по StudentProfile ID
                if request.user.role == User.Role.PARENT:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & Q(parent=request.user)
                    )
                else:
                    profile = StudentProfile.objects.select_related("user", "tutor", "parent").get(
                        Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
                    )
        except StudentProfile.DoesNotExist:
            return Response(
                {"detail": "Ученик не найден или не принадлежит вам"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error(f"Error retrieving student: {e}")
            return Response(
                {"detail": f"Ошибка получения ученика: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Проверяем объект-уровень permissions для родителей
        if request.user.role == User.Role.PARENT:
            permission = ParentCanViewChild()
            if not permission.has_object_permission(request, self, profile):
                return Response(
                    {"detail": "Вы не можете просматривать этого студента"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            serializer = StudentProfileSerializer(profile, context={"request": request})
        else:
            # Проверяем object-уровень permissions для тьюторов
            permission = TutorCanViewStudentData()
            if not permission.has_object_permission(request, self, profile):
                return Response(
                    {"detail": "Вы не можете просматривать этого студента"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            serializer = TutorStudentSerializer(profile)

        return Response(serializer.data)

    @action(detail=True, methods=["post", "get"], url_path="subjects")
    def subjects(self, request, pk=None):
        # pk — это id StudentProfile
        try:
            # Проверяем, что ученик принадлежит тьютору
            student_profile = StudentProfile.objects.select_related("user").get(
                Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
            )
        except StudentProfile.DoesNotExist:
            return Response(
                {"detail": "Ученик не найден или не принадлежит вам"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error(f"Error getting student for subjects operation: {e}")
            return Response(
                {"detail": f"Ошибка получения ученика: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.method.lower() == "get":
            from materials.models import SubjectEnrollment

            enrollments = SubjectEnrollment.objects.filter(
                student=student_profile.user
            ).select_related("subject", "teacher")
            return Response(SubjectEnrollmentSerializer(enrollments, many=True).data)

        assign_serializer = SubjectAssignSerializer(data=request.data)
        try:
            assign_serializer.is_valid(raise_exception=True)
        except ValidationError as e:
            logger.error(
                f"ValidationError in TutorStudentsViewSet.subjects (POST): {e.detail}",
                extra={"full_error": e.detail},
            )
            raise
        subject = assign_serializer.validated_data["subject"]
        teacher = assign_serializer.validated_data.get("teacher")

        logger.info(
            f"Assigning subject: subject_id={subject.id}, teacher_id={teacher.id if teacher else None}, "
            f"student_id={student_profile.user.id}"
        )

        try:
            # Создаем или обновляем enrollment
            enrollment = SubjectAssignmentService.assign_subject(
                tutor=request.user,
                student=student_profile.user,
                subject=subject,
                teacher=teacher,
            )
            logger.info(f"Enrollment processed: id={enrollment.id}")

            # Принудительно перезагружаем enrollment из базы с актуальными данными
            from materials.models import SubjectEnrollment

            # Перезагружаем enrollment с актуальными данными
            enrollment = SubjectEnrollment.objects.select_related(
                "subject", "teacher", "student"
            ).get(id=enrollment.id)

            # Принудительно обновляем данные из базы для студента
            student_profile.refresh_from_db()
            student_profile.user.refresh_from_db()

            # Инвалидируем кэш родителя для обновления дашборда
            try:
                from materials.cache_utils import DashboardCacheManager

                cache_manager = DashboardCacheManager()

                # Получаем родителя студента и инвалидируем его кэш
                parent = getattr(student_profile, "parent", None)
                if parent:
                    cache_manager.invalidate_parent_cache(parent.id)
                    logger.info(
                        f"Parent cache invalidated: parent_id={parent.id}, "
                        f"student_id={student_profile.user.id}, enrollment_id={enrollment.id}"
                    )
            except Exception as e:
                logger.warning(f"Failed to invalidate parent cache: {e}")

            # Возвращаем данные enrollment
            enrollment_data = SubjectEnrollmentSerializer(enrollment).data

            return Response(enrollment_data, status=status.HTTP_200_OK)
        except PermissionError as e:
            return Response({"detail": str(e)}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error assigning subject: {e}")
            return Response(
                {"detail": f"Ошибка назначения предмета: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["delete"], url_path="subjects/(?P<subject_id>[^/.]+)")
    def unassign_subject(self, request, pk=None, subject_id=None):
        try:
            # Проверяем, что ученик принадлежит тьютору
            student_profile = StudentProfile.objects.select_related("user").get(
                Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
            )
        except StudentProfile.DoesNotExist:
            return Response(
                {"detail": "Ученик не найден или не принадлежит вам"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error(f"Error getting student for unassign: {e}")
            return Response(
                {"detail": f"Ошибка получения ученика: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            from materials.models import Subject

            subject = Subject.objects.get(id=subject_id)
        except Subject.DoesNotExist:
            return Response({"detail": "Предмет не найден"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error getting subject for unassign: {e}")
            return Response(
                {"detail": f"Ошибка получения предмета: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            SubjectAssignmentService.unassign_subject(
                tutor=request.user,
                student=student_profile.user,
                subject=subject,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)
        except PermissionError as e:
            return Response({"detail": str(e)}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error unassigning subject: {e}")
            return Response(
                {"detail": f"Ошибка отмены назначения предмета: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def update(self, request, pk=None):
        try:
            profile = StudentProfile.objects.select_related("user").get(
                Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
            )
        except StudentProfile.DoesNotExist:
            return Response(
                {"detail": "Ученик не найден или не принадлежит вам"},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = profile.user
        first_name = request.data.get("first_name")
        last_name = request.data.get("last_name")

        if first_name:
            user.first_name = first_name
        if last_name:
            user.last_name = last_name

        user.save()
        profile.refresh_from_db()

        return Response(TutorStudentSerializer(profile).data, status=status.HTTP_200_OK)

    def partial_update(self, request, pk=None):
        return self.update(request, pk)

    def destroy(self, request, pk=None):
        try:
            profile = StudentProfile.objects.select_related("user").get(
                Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
            )
        except StudentProfile.DoesNotExist:
            return Response(
                {"detail": "Ученик не найден или не принадлежит вам"},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = profile.user
        user.is_active = False
        user.save()

        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["get"], url_path="search")
    def search(self, request):
        query = request.query_params.get("q", "").strip()

        if not query:
            return Response([], status=status.HTTP_200_OK)

        from materials.models import SubjectEnrollment

        enrollments_prefetch = Prefetch(
            "user__subject_enrollments",
            queryset=SubjectEnrollment.objects.filter(is_active=True)
            .select_related("subject", "teacher")
            .order_by("-enrolled_at", "-id"),
            to_attr="active_enrollments",
        )

        students_queryset = (
            StudentProfile.objects.filter(
                Q(tutor=request.user) | Q(user__created_by_tutor=request.user)
            )
            .filter(
                Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
                | Q(user__email__icontains=query)
            )
            .select_related("user", "tutor", "parent")
            .prefetch_related(enrollments_prefetch)
            .distinct()
        )

        paginator = PageNumberPagination()
        paginated_queryset = paginator.paginate_queryset(students_queryset, request)

        serializer = TutorStudentSerializer(
            paginated_queryset, many=True, context={"request": request}
        )

        return paginator.get_paginated_response(serializer.data)

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        from materials.models import SubjectEnrollment

        format_type = request.query_params.get("format", "csv").lower()

        if format_type not in ["csv"]:
            return Response(
                {"detail": "Поддерживаемые форматы: csv"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        enrollments_prefetch = Prefetch(
            "user__subject_enrollments",
            queryset=SubjectEnrollment.objects.filter(is_active=True)
            .select_related("subject", "teacher")
            .order_by("-enrolled_at", "-id"),
            to_attr="active_enrollments",
        )

        students_queryset = (
            StudentProfile.objects.filter(
                Q(tutor=request.user) | Q(user__created_by_tutor=request.user)
            )
            .select_related("user", "tutor", "parent")
            .prefetch_related(enrollments_prefetch)
            .order_by("-user__date_joined")
        )

        if format_type == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = "attachment; filename=students.csv"
            writer = csv.writer(response)
            writer.writerow(
                [
                    "ID",
                    "Имя",
                    "Фамилия",
                    "Email",
                    "Класс",
                    "Статус",
                    "Предметы",
                    "Дата создания",
                ]
            )

            for profile in students_queryset:
                subjects = (
                    ", ".join([e.get_subject_name() for e in profile.user.active_enrollments])
                    if hasattr(profile.user, "active_enrollments")
                    else ""
                )
                writer.writerow(
                    [
                        profile.id,
                        profile.user.first_name,
                        profile.user.last_name,
                        profile.user.email,
                        profile.grade,
                        "Активен" if profile.user.is_active else "Неактивен",
                        subjects,
                        profile.user.date_joined.strftime("%Y-%m-%d"),
                    ]
                )

            return response

        return Response({"detail": "Неподдерживаемый формат"}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="subjects/bulk")
    def assign_subjects_bulk(self, request, pk=None):
        """Массовое назначение нескольких предметов одному ученику.
        Тело запроса: {"items": [{"subject_id": int, "teacher_id": int|null}, ...]}
        Возвращает список созданных/актуализированных зачислений.
        """
        try:
            # Проверяем, что ученик принадлежит тьютору
            student_profile = StudentProfile.objects.select_related("user").get(
                Q(id=pk) & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
            )
        except StudentProfile.DoesNotExist:
            return Response(
                {"detail": "Ученик не найден или не принадлежит вам"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error(f"Error getting student for bulk assign: {e}")
            return Response(
                {"detail": f"Ошибка получения ученика: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = SubjectBulkAssignSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as e:
            logger.error(
                f"ValidationError in TutorStudentsViewSet.assign_subjects_bulk: {e.detail}",
                extra={"full_error": e.detail},
            )
            raise

        enrollments = []
        errors = []
        for item in serializer.validated_data["items"]:
            subject = item["subject"]
            teacher = item.get("teacher")
            try:
                enrollment = SubjectAssignmentService.assign_subject(
                    tutor=request.user,
                    student=student_profile.user,
                    subject=subject,
                    teacher=teacher,
                )
                enrollments.append(enrollment)
            except (PermissionError, ValueError) as e:
                errors.append(f"Предмет {subject.name}: {str(e)}")
            except Exception as e:
                logger.error(f"Error assigning subject {subject.id} in bulk: {e}")
                errors.append(f"Предмет {subject.name}: Ошибка назначения")

        if errors and not enrollments:
            return Response(
                {"detail": "Ошибки при назначении предметов", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if errors:
            return Response(
                {
                    "enrollments": SubjectEnrollmentSerializer(enrollments, many=True).data,
                    "errors": errors,
                    "warning": "Некоторые предметы не были назначены",
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            SubjectEnrollmentSerializer(enrollments, many=True).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="bulk_assign_subjects")
    def bulk_assign_subjects(self, request):
        """Bulk assignment of subjects to multiple students.

        POST /api/accounts/tutors/bulk_assign_subjects/

        Request body:
        {
            "assignments": [
                {"student_id": <int>, "subject_id": <int>, "teacher_id": <int|null>},
                ...
            ]
        }

        Parameters:
        - assignments: List of assignment objects (max 100 per request)
        - student_id: ID of student to assign subject to (required)
        - subject_id: ID of subject to assign (required)
        - teacher_id: ID of teacher for this subject (optional)

        Response status codes:
        - 200 OK: All assignments successful
        - 207 Multi-Status: Partial success (some assignments failed)
            Returns: {
                "successful": <int>,
                "failed": [
                    {"student_id": <int>, "subject_id": <int>, "error": "<error_message>"},
                    ...
                ]
            }
        - 400 Bad Request: Validation error (missing assignments, max 100 exceeded)
        """
        from materials.models import SubjectEnrollment, Subject

        assignments = request.data.get("assignments", [])
        if not assignments:
            return Response(
                {"detail": "Поле assignments не может быть пустым"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(assignments) > 100:
            return Response(
                {"detail": "Максимум 100 назначений за один запрос"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        successful = 0
        failed = []

        student_ids = [a.get("student_id") for a in assignments if a.get("student_id")]
        subject_ids = [a.get("subject_id") for a in assignments if a.get("subject_id")]
        teacher_ids = [
            a.get("teacher_id") for a in assignments if a.get("teacher_id") and a.get("teacher_id")
        ]

        students_map = {}
        if student_ids:
            students_list = StudentProfile.objects.filter(
                Q(id__in=student_ids)
                & (Q(tutor=request.user) | Q(user__created_by_tutor=request.user))
            ).select_related("user")
            students_map = {s.id: s for s in students_list}

        subjects_map = {}
        if subject_ids:
            subjects_list = Subject.objects.filter(id__in=subject_ids)
            subjects_map = {s.id: s for s in subjects_list}

        teachers_map = {}
        if teacher_ids:
            teachers_list = User.objects.filter(
                id__in=teacher_ids, role=User.Role.TEACHER, is_active=True
            )
            teachers_map = {t.id: t for t in teachers_list}

        for assignment in assignments:
            student_id = assignment.get("student_id")
            subject_id = assignment.get("subject_id")
            teacher_id = assignment.get("teacher_id")

            if not student_id or not subject_id:
                failed.append(
                    {
                        "student_id": student_id,
                        "subject_id": subject_id,
                        "error": "student_id и subject_id обязательны",
                    }
                )
                continue

            student_profile = students_map.get(student_id)
            if not student_profile:
                failed.append(
                    {
                        "student_id": student_id,
                        "subject_id": subject_id,
                        "error": "Ученик не найден или не принадлежит вам",
                    }
                )
                continue

            subject = subjects_map.get(subject_id)
            if not subject:
                failed.append(
                    {
                        "student_id": student_id,
                        "subject_id": subject_id,
                        "error": "Предмет не найден",
                    }
                )
                continue

            teacher = None
            if teacher_id:
                teacher = teachers_map.get(teacher_id)
                if not teacher:
                    failed.append(
                        {
                            "student_id": student_id,
                            "subject_id": subject_id,
                            "error": "Преподаватель не найден или неактивен",
                        }
                    )
                    continue

            try:
                SubjectAssignmentService.assign_subject(
                    tutor=request.user,
                    student=student_profile.user,
                    subject=subject,
                    teacher=teacher,
                )
                successful += 1
            except (PermissionError, ValueError) as e:
                failed.append(
                    {
                        "student_id": student_id,
                        "subject_id": subject_id,
                        "error": str(e),
                    }
                )
            except Exception as e:
                logger.error(f"Error assigning subject {subject_id} to student {student_id}: {e}")
                failed.append(
                    {
                        "student_id": student_id,
                        "subject_id": subject_id,
                        "error": f"Ошибка назначения предмета: {e}",
                    }
                )

        return Response(
            {"successful": successful, "failed": failed},
            status=status.HTTP_200_OK if not failed else status.HTTP_207_MULTI_STATUS,
        )


@api_view(["GET"])
@authentication_classes([JWTAuthentication, TokenAuthentication, SessionAuthentication])
@permission_classes([permissions.IsAuthenticated, IsTutor])
def list_teachers(request):
    """
    Получить список всех преподавателей для тьютора.
    Доступно только для тьюторов и администраторов.
    Возвращает только активных пользователей с ролью TEACHER (исключает админов и других ролей).
    """
    try:
        # Получаем только активных пользователей с ролью TEACHER
        # Явно исключаем админов и других ролей
        teachers = User.objects.filter(
            role=User.Role.TEACHER,  # Только преподаватели
            is_active=True,  # Только активные
            is_staff=False,  # Исключаем администраторов (is_staff=True)
            is_superuser=False,  # Исключаем суперпользователей
        ).order_by("first_name", "last_name", "email")

        logger.info(
            f"Found {teachers.count()} teachers (role=TEACHER, is_active=True, "
            f"is_staff=False, is_superuser=False) for tutor {request.user.username}"
        )

        # Removed excessive debug logging for teachers list

        # Сериализуем данные - UserSerializer должен правильно обработать всех преподавателей
        serializer = UserSerializer(teachers, many=True)

        # Возвращаем массив напрямую
        return Response(serializer.data, status=status.HTTP_200_OK)
    except Exception as e:
        logger.exception(f"Error getting teachers list: {e}")
        return Response(
            {"error": f"Ошибка получения списка преподавателей: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
