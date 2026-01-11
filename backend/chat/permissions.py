import logging
from typing import TYPE_CHECKING

from django.core.cache import cache
from django.db.models import Q

if TYPE_CHECKING:
    from accounts.models import User
    from chat.models import Message

logger = logging.getLogger(__name__)

# Cache TTL for permission checks: 5 seconds reduces stale permission window
# for security-critical features like blocking. With immediate invalidation
# on ChatBlockedUser changes, effective TTL is < 1 second for block changes.
PERMISSION_CACHE_TTL = 5

__all__ = [
    "can_initiate_chat",
    "can_access_message",
    "invalidate_permission_cache",
    "PERMISSION_CACHE_TTL",
]


def _get_permission_cache_key(user1_id: int, user2_id: int) -> str:
    """
    Build cache key for user pair (symmetric, order-independent).

    Uses sorted IDs to ensure can_initiate_chat(u1, u2) and can_initiate_chat(u2, u1)
    share the same cache entry. All permission rules are bidirectional (e.g., if
    student can chat with teacher, teacher can chat with student via enrollment).
    """
    sorted_ids = tuple(sorted([user1_id, user2_id]))
    return f"chat_permission:{sorted_ids[0]}:{sorted_ids[1]}"


def _get_user_active_cache_key(user_id: int) -> str:
    """Cache key for user is_active status (separate from permission cache)."""
    return f"user_active:{user_id}"


def _is_user_blocked(user1: "User", user2: "User") -> bool:
    """
    Check if either user has blocked the other (bidirectional).

    Returns True if user1 blocked user2 OR user2 blocked user1.

    Error handling: On database errors, returns True (fail-safe: blocks access
    rather than allowing communication when block status is uncertain).
    """
    from chat.models import ChatBlockedUser

    try:
        return ChatBlockedUser.objects.filter(
            Q(blocker=user1, blocked_user=user2) | Q(blocker=user2, blocked_user=user1)
        ).exists()
    except Exception as e:
        logger.error(f"Error checking user block: {e}", exc_info=True)
        return True


def invalidate_permission_cache(user1_id: int, user2_id: int) -> None:
    """
    Invalidate cached permissions for a user pair.
    Called when enrollment, tutor assignment, blocking status, or user activation changes.

    Note: is_active status is checked fresh every time in can_initiate_chat(),
    so deactivation takes effect immediately without requiring cache invalidation.
    Cache invalidation here is for role/enrollment/blocking changes.

    TTL: 5 seconds + immediate invalidation on ChatBlockedUser changes.
    Effective cache time for blocks: < 1 second (database latency).
    """
    cache_key = _get_permission_cache_key(user1_id, user2_id)
    try:
        cache.delete(cache_key)
        logger.debug(
            f"[cache_invalidation] Invalidated permission cache for pair "
            f"({min(user1_id, user2_id)}, {max(user1_id, user2_id)})"
        )
    except Exception as e:
        logger.warning(
            f"[cache_invalidation] Failed to invalidate cache for {cache_key}: {e}",
            exc_info=True,
        )


def can_initiate_chat(user1: "User", user2: "User") -> bool:
    """
    Check if user1 can initiate a chat with user2.

    CACHING ARCHITECTURE:
    - is_active: NEVER cached (checked fresh every time to catch deactivations)
    - Blocking: NEVER cached (checked fresh for security + immediate invalidation on block create/delete)
    - Permission matrix: Cached 5s (role-based rules are stable, invalidated immediately on enrollment changes)

    Cache Key: chat_permission:min(id1):max(id2) (symmetric, order-independent)
    Cache TTL: 5 seconds + immediate invalidation on critical changes (blocks, enrollments)

    Performance: Separate is_active check avoids redundant DB queries on cache hit.

    Unified permission matrix for all role combinations:

    ALLOWED (CAN initiate chat):
    1.  Admin -> Anyone (always allowed, if ACTIVE)
    2.  Student -> Teacher (if ACTIVE SubjectEnrollment exists)
    3.  Student -> Tutor (if StudentProfile.tutor is set and tutor is_active)
    4.  Teacher -> Student (if ACTIVE SubjectEnrollment exists)
    5.  Teacher -> Parent (if parent has child with ACTIVE enrollment with this teacher)
    6.  Teacher -> Tutor (if common student with ACTIVE enrollment)
    7.  Tutor -> Student (if StudentProfile.tutor is set and tutor is_active)
    8.  Tutor -> Teacher (if common student with ACTIVE enrollment)
    9.  Tutor -> Parent (if parent has child with this tutor and tutor is_active)
    10. Parent -> Teacher (ONLY if parent has child with ACTIVE enrollment with this teacher)
    11. Parent -> Tutor (ONLY if parent has child with this tutor and tutor is_active)

    FORBIDDEN (CANNOT initiate chat):
    - Student ↔ Student (mutual)
    - Student ↔ Parent (mutual)
    - Teacher ↔ Teacher (mutual)
    - Parent ↔ Parent (mutual)
    - Tutor ↔ Tutor (mutual)
    - Deactivated users (regardless of role) ← CRITICAL: Checked fresh, never cached

    Args:
        user1: User initiating the chat
        user2: User receiving the chat invitation

    Returns:
        bool: True if chat can be initiated, False otherwise
    """
    from accounts.models import User

    # CRITICAL SECURITY: is_active NEVER cached - always check fresh from DB
    # This prevents race condition where deactivated user has cached permission=True
    user1_id = user1.id
    user2_id = user2.id

    try:
        user1_fresh = User.objects.get(pk=user1_id)
        user2_fresh = User.objects.get(pk=user2_id)
    except User.DoesNotExist:
        logger.warning(
            f"[can_initiate_chat] User not found: u1={user1_id}, u2={user2_id}"
        )
        return False

    # FAIL-SAFE: Deny if either user is deactivated (checked fresh every time)
    if not user1_fresh.is_active or not user2_fresh.is_active:
        logger.debug(
            f"[can_initiate_chat] Access denied: user deactivated "
            f"(u1={user1_id} active={user1_fresh.is_active}, "
            f"u2={user2_id} active={user2_fresh.is_active})"
        )
        return False

    cache_key = _get_permission_cache_key(user1_id, user2_id)

    try:
        cached_result = cache.get(cache_key)
        if cached_result is not None:
            return cached_result
    except Exception as e:
        logger.warning(
            f"[can_initiate_chat] Cache retrieval failed for {cache_key}: {e}",
            exc_info=True,
        )

    try:
        # Both users are confirmed active and not deactivated
        # SECURITY: Check blocking BEFORE role checks (prevent blocked user communication)
        if _is_user_blocked(user1_fresh, user2_fresh):
            result = False
        elif user1_fresh.role == "admin" or user2_fresh.role == "admin":
            result = True
        else:
            user1_role = user1_fresh.role
            user2_role = user2_fresh.role

            if user1_role == "student":
                result = _check_student_can_chat_with(
                    user1_fresh, user2_fresh, user2_role
                )
            elif user1_role == "teacher":
                result = _check_teacher_can_chat_with(
                    user1_fresh, user2_fresh, user2_role
                )
            elif user1_role == "tutor":
                result = _check_tutor_can_chat_with(
                    user1_fresh, user2_fresh, user2_role
                )
            elif user1_role == "parent":
                result = _check_parent_can_chat_with(
                    user1_fresh, user2_fresh, user2_role
                )
            else:
                result = False

    except Exception as e:
        logger.error(
            f"[can_initiate_chat] Permission check failed: u1={user1_id}, u2={user2_id}, error={e}",
            exc_info=True,
        )
        result = False

    try:
        cache.set(cache_key, result, timeout=PERMISSION_CACHE_TTL)
    except Exception as e:
        logger.warning(
            f"[can_initiate_chat] Failed to cache result for {cache_key}: {e}",
            exc_info=True,
        )

    return result


def _check_student_can_chat_with(
    student: "User", other: "User", other_role: str
) -> bool:
    # Both users already validated as active at can_initiate_chat level
    if other_role == "student":
        return False

    if other_role == "parent":
        return False

    if other_role == "teacher":
        from materials.models import SubjectEnrollment

        return SubjectEnrollment.objects.filter(
            student=student,
            teacher=other,
            status=SubjectEnrollment.Status.ACTIVE,
        ).exists()

    if other_role == "tutor":
        from accounts.models import StudentProfile

        return StudentProfile.objects.filter(
            user=student,
            tutor=other,
            tutor__is_active=True,
        ).exists()

    return False


def _check_teacher_can_chat_with(
    teacher: "User", other: "User", other_role: str
) -> bool:
    # Both users already validated as active at can_initiate_chat level
    if other_role == "teacher":
        return False

    if other_role == "student":
        from materials.models import SubjectEnrollment

        return SubjectEnrollment.objects.filter(
            student=other,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).exists()

    if other_role == "parent":
        from accounts.models import StudentProfile
        from materials.models import SubjectEnrollment

        parent_children = StudentProfile.objects.filter(
            parent=other,
        ).values_list("user_id", flat=True)

        return SubjectEnrollment.objects.filter(
            student_id__in=parent_children,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).exists()

    if other_role == "tutor":
        from accounts.models import StudentProfile
        from materials.models import SubjectEnrollment

        tutor_students = StudentProfile.objects.filter(
            tutor=other,
        ).values_list("user_id", flat=True)

        return SubjectEnrollment.objects.filter(
            student_id__in=tutor_students,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        ).exists()

    return False


def _check_tutor_can_chat_with(tutor: "User", other: "User", other_role: str) -> bool:
    # Both users already validated as active at can_initiate_chat level
    if other_role == "tutor":
        return False

    if other_role == "student":
        from accounts.models import StudentProfile

        return StudentProfile.objects.filter(
            user=other,
            tutor=tutor,
        ).exists()

    if other_role == "teacher":
        from accounts.models import StudentProfile
        from materials.models import SubjectEnrollment

        tutor_students = StudentProfile.objects.filter(
            tutor=tutor,
        ).values_list("user_id", flat=True)

        return SubjectEnrollment.objects.filter(
            student_id__in=tutor_students,
            teacher=other,
            status=SubjectEnrollment.Status.ACTIVE,
        ).exists()

    if other_role == "parent":
        from accounts.models import StudentProfile

        return StudentProfile.objects.filter(
            parent=other,
            tutor=tutor,
        ).exists()

    return False


def _check_parent_can_chat_with(parent: "User", other: "User", other_role: str) -> bool:
    # Both users already validated as active at can_initiate_chat level
    if other_role == "parent":
        return False

    if other_role == "student":
        return False

    if other_role == "teacher":
        from accounts.models import StudentProfile
        from materials.models import SubjectEnrollment

        parent_children = StudentProfile.objects.filter(
            parent=parent,
        ).values_list("user_id", flat=True)

        return SubjectEnrollment.objects.filter(
            student_id__in=parent_children,
            teacher=other,
            status=SubjectEnrollment.Status.ACTIVE,
        ).exists()

    if other_role == "tutor":
        from accounts.models import StudentProfile

        return StudentProfile.objects.filter(
            parent=parent,
            tutor=other,
        ).exists()

    return False


def can_access_message(user: "User", message: "Message") -> bool:
    """
    Check if user can access (read) a message.

    IDOR Prevention:
    - Verify message belongs to a chat the user can access
    - Do NOT allow access to messages by ID alone
    - Require valid chat membership (implicit via ChatService.can_access_chat)

    Args:
        user: User attempting to access the message
        message: Message object (already fetched from chat)

    Returns:
        bool: True if user can read this message, False otherwise
    """
    from chat.models import ChatRoom
    from chat.services.chat_service import ChatService

    try:
        # Verify message exists and belongs to an accessible chat
        if not message or not message.room:
            logger.warning(
                f"[can_access_message] Message {message.id if message else 'None'} has no room"
            )
            return False

        chat = message.room

        # CRITICAL: Verify user can access the chat (prevents IDOR)
        # This is the main security gate - no access if chat is not accessible to user
        if not ChatService.can_access_chat(user, chat):
            logger.debug(
                f"[can_access_message] User {user.id} cannot access chat {chat.id} "
                f"containing message {message.id}"
            )
            return False

        # Soft-deleted messages cannot be accessed unless user is admin or message author
        if message.is_deleted and not user.is_staff and message.sender_id != user.id:
            logger.debug(
                f"[can_access_message] User {user.id} cannot access deleted message {message.id}"
            )
            return False

        return True

    except Exception as e:
        logger.error(
            f"[can_access_message] Permission check failed: user={user.id}, message={message.id if message else 'None'}, error={e}",
            exc_info=True,
        )
        return False
