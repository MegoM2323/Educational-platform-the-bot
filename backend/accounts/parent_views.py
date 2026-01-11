import logging
from rest_framework import status, permissions, viewsets
from rest_framework.response import Response
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import PermissionDenied

from django.db.models import Q, Prefetch

from .models import StudentProfile, User
from .serializers import StudentProfileSerializer
from .permissions import IsParent, ParentCanViewChild

logger = logging.getLogger(__name__)


class ParentStudentsViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet для просмотра родителем своих детей (студентов).

    Режим доступа: read-only
    - GET /api/accounts/my-children/ - список своих детей
    - GET /api/accounts/my-children/{id}/ - детали ребенка

    Фильтрация:
    - Только дети текущего родителя (через StudentProfile.parent)
    - Изоляция по родителю гарантируется на уровне queryset и permission классе
    """

    serializer_class = StudentProfileSerializer
    permission_classes = [permissions.IsAuthenticated, IsParent, ParentCanViewChild]
    authentication_classes = [JWTAuthentication, TokenAuthentication, SessionAuthentication]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        """
        Возвращает только детей текущего родителя.

        Оптимизирует queries через select_related для:
        - user (User FK)
        - tutor (User FK)
        - parent (User FK)
        """
        user = self.request.user

        if not user or not user.is_authenticated or user.role != User.Role.PARENT:
            return StudentProfile.objects.none()

        queryset = StudentProfile.objects.filter(
            parent=user
        ).select_related('user', 'tutor', 'parent')

        logger.info(f"ParentStudentsViewSet.get_queryset: parent_id={user.id}, children_count={queryset.count()}")

        return queryset.order_by('-user__date_joined')

    def list(self, request, *args, **kwargs):
        """
        GET /api/accounts/my-children/

        Возвращает список всех детей родителя с пагинацией.
        """
        logger.info(f"ParentStudentsViewSet.list: parent_id={request.user.id}")
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, pk=None):
        """
        GET /api/accounts/my-children/{id}/

        Возвращает детали конкретного ребенка.
        Автоматически проверяет что ребенок принадлежит родителю через get_queryset.
        """
        logger.info(f"ParentStudentsViewSet.retrieve: parent_id={request.user.id}, student_id={pk}")
        try:
            return super().retrieve(request, pk=pk)
        except StudentProfile.DoesNotExist:
            logger.warning(f"Parent {request.user.id} tried to access student {pk} they don't own")
            raise PermissionDenied("Вы не можете просматривать этого студента")
