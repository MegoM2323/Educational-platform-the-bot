from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.db.models import QuerySet

if TYPE_CHECKING:
    from accounts.models import User

User = get_user_model()


def _batch_check_student(student: "User", all_users: QuerySet) -> set:
    """Batch permission check for student role."""
    from accounts.models import StudentProfile
    from materials.models import SubjectEnrollment

    accessible = set()

    teacher_ids = {
        u["id"] for u in all_users if u["role"] == "teacher" and u["is_active"]
    }
    if teacher_ids:
        teacher_contacts = SubjectEnrollment.objects.filter(
            student=student,
            teacher_id__in=teacher_ids,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("teacher_id", flat=True)
        accessible.update(teacher_contacts)

    tutor_ids = {u["id"] for u in all_users if u["role"] == "tutor" and u["is_active"]}
    if tutor_ids:
        tutor_contacts = StudentProfile.objects.filter(
            user=student,
            tutor_id__in=tutor_ids,
            tutor__is_active=True,
        ).values_list("tutor_id", flat=True)
        accessible.update(tutor_contacts)

    return accessible


def _batch_check_teacher(teacher: "User", all_users: QuerySet) -> set:
    """Batch permission check for teacher role."""
    from accounts.models import StudentProfile
    from materials.models import SubjectEnrollment

    accessible = set()

    student_ids = {
        u["id"] for u in all_users if u["role"] == "student" and u["is_active"]
    }
    if student_ids:
        student_contacts = SubjectEnrollment.objects.filter(
            student_id__in=student_ids,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("student_id", flat=True)
        accessible.update(student_contacts)

    parent_ids = {
        u["id"] for u in all_users if u["role"] == "parent" and u["is_active"]
    }
    if parent_ids:
        parent_children = StudentProfile.objects.filter(
            parent_id__in=parent_ids,
            parent__is_active=True,
        ).values_list("user_id", flat=True)
        parent_contacts = SubjectEnrollment.objects.filter(
            student_id__in=parent_children,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("student__parent__id", flat=True)
        accessible.update(parent_contacts)

    tutor_ids = {u["id"] for u in all_users if u["role"] == "tutor" and u["is_active"]}
    if tutor_ids:
        tutor_students = StudentProfile.objects.filter(
            tutor_id__in=tutor_ids,
            tutor__is_active=True,
        ).values_list("user_id", flat=True)
        tutor_contacts = SubjectEnrollment.objects.filter(
            student_id__in=tutor_students,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("tutor__id", flat=True)
        accessible.update(tutor_contacts)

    return accessible


def _batch_check_tutor(tutor: "User", all_users: QuerySet) -> set:
    """Batch permission check for tutor role."""
    from accounts.models import StudentProfile
    from materials.models import SubjectEnrollment

    accessible = set()

    student_ids = {
        u["id"] for u in all_users if u["role"] == "student" and u["is_active"]
    }
    if student_ids:
        student_contacts = StudentProfile.objects.filter(
            user_id__in=student_ids,
            tutor=tutor,
            tutor__is_active=True,
        ).values_list("user_id", flat=True)
        accessible.update(student_contacts)

    teacher_ids = {
        u["id"] for u in all_users if u["role"] == "teacher" and u["is_active"]
    }
    if teacher_ids:
        tutor_students = StudentProfile.objects.filter(
            tutor=tutor,
            tutor__is_active=True,
        ).values_list("user_id", flat=True)
        teacher_contacts = SubjectEnrollment.objects.filter(
            student_id__in=tutor_students,
            teacher_id__in=teacher_ids,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("teacher_id", flat=True)
        accessible.update(teacher_contacts)

    parent_ids = {
        u["id"] for u in all_users if u["role"] == "parent" and u["is_active"]
    }
    if parent_ids:
        parent_contacts = StudentProfile.objects.filter(
            parent_id__in=parent_ids,
            tutor=tutor,
            parent__is_active=True,
            tutor__is_active=True,
        ).values_list("parent_id", flat=True)
        accessible.update(parent_contacts)

    return accessible


def _batch_check_parent(parent: "User", all_users: QuerySet) -> set:
    """Batch permission check for parent role."""
    from accounts.models import StudentProfile
    from materials.models import SubjectEnrollment

    accessible = set()

    teacher_ids = {
        u["id"] for u in all_users if u["role"] == "teacher" and u["is_active"]
    }
    if teacher_ids:
        parent_children = StudentProfile.objects.filter(
            parent=parent,
            parent__is_active=True,
        ).values_list("user_id", flat=True)
        teacher_contacts = SubjectEnrollment.objects.filter(
            student_id__in=parent_children,
            teacher_id__in=teacher_ids,
            status=SubjectEnrollment.Status.ACTIVE,
        ).values_list("teacher_id", flat=True)
        accessible.update(teacher_contacts)

    tutor_ids = {u["id"] for u in all_users if u["role"] == "tutor" and u["is_active"]}
    if tutor_ids:
        tutor_contacts = StudentProfile.objects.filter(
            parent=parent,
            tutor_id__in=tutor_ids,
            parent__is_active=True,
            tutor__is_active=True,
        ).values_list("tutor_id", flat=True)
        accessible.update(tutor_contacts)

    return accessible
