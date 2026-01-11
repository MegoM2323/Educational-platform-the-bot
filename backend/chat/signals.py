import asyncio
import logging
from typing import Any
from weakref import WeakSet

from django.db.models import Prefetch
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

logger = logging.getLogger("chat.websocket")

active_consumers: WeakSet[Any] = WeakSet()


def register_consumer(consumer):
    """
    Register a consumer for graceful shutdown (weak reference).

    CRITICAL: WeakSet operations are not thread-safe but are atomic in CPython.
    Still safe without lock since add() is atomic in CPython.
    For pypy/jython, consider adding lock, but CPython GIL protects us.
    """
    active_consumers.add(consumer)
    logger.debug(f"Consumer registered: total_active={len(active_consumers)}")


def unregister_consumer(consumer):
    """
    Unregister a consumer (weak reference - may already be garbage collected).

    CRITICAL: WeakSet operations are atomic in CPython due to GIL.
    Safe to call without explicit lock for add/discard operations.
    """
    active_consumers.discard(consumer)
    logger.debug(f"Consumer unregistered: total_active={len(active_consumers)}")


async def shutdown_all_connections(timeout_seconds=5):
    """
    Shutdown all active WebSocket connections gracefully.

    CRITICAL: Uses copy-to-list pattern to avoid "Set changed size during iteration" RuntimeError.
    WeakSet can be modified by garbage collection while iterating, so we snapshot it first.
    This is the H5-003 fix: list() creates strong references and prevents concurrent modification errors.
    """
    consumers_snapshot = list(active_consumers)
    logger.info(f"[shutdown] Graceful shutdown for {len(consumers_snapshot)} connections")

    if not consumers_snapshot:
        logger.info("[shutdown] No active consumers to shutdown")
        return

    tasks = []
    for consumer in consumers_snapshot:
        if consumer is None:
            logger.debug("[shutdown] Consumer garbage collected during iteration")
            continue

        try:
            if hasattr(consumer, "graceful_shutdown"):
                tasks.append(consumer.graceful_shutdown())
            else:
                logger.warning("[shutdown] Consumer has no graceful_shutdown method")
        except AttributeError as e:
            logger.warning(f"[shutdown_error] Consumer became inaccessible (GC'd?): {e}")
        except Exception as e:
            logger.error(f"[shutdown_error] Failed to get task from consumer: {e}")

    if not tasks:
        logger.warning("[shutdown] No valid tasks to wait for")
        return

    try:
        results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True), timeout=timeout_seconds
        )
        failed = sum(1 for r in results if isinstance(r, Exception))
        logger.info(f"[shutdown_complete] total={len(results)}, failed={failed}")
    except asyncio.TimeoutError:
        logger.warning(
            f"[shutdown_timeout] Exceeded {timeout_seconds}s for {len(tasks)} connections"
        )


@receiver(post_save, sender="materials.SubjectEnrollment")
def on_subject_enrollment_change(sender, instance, created, **kwargs):
    """
    Invalidate chat permission cache when enrollment status changes.
    TTL: 5 seconds + immediate invalidation - reduces stale permission window to < 1s.

    CRITICAL: Fires when:
    - New enrollment created (created=True)
    - Enrollment status changed (ACTIVE/COMPLETED)
    - Enrollment updated (e.g., start_date, end_date changes)

    Effect: Student loses chat access immediately when teacher marks enrollment non-ACTIVE.
    """
    from chat.permissions import invalidate_permission_cache

    try:
        student_user_id = instance.student.id
        teacher_id = instance.teacher.id

        invalidate_permission_cache(student_user_id, teacher_id)
        logger.debug(
            f"[T007_cache_invalidation] SubjectEnrollment changed: "
            f"student={student_user_id}, teacher={teacher_id}, status={instance.status}"
        )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_subject_enrollment_change: {e}",
            exc_info=True,
        )


@receiver(post_delete, sender="materials.SubjectEnrollment")
def on_subject_enrollment_delete(sender, instance, **kwargs):
    """
    Invalidate chat permission cache when enrollment is deleted.
    TTL: 5 seconds + immediate invalidation - < 1s effective cache time on deletion.

    Effect: Student loses chat access immediately when enrollment is removed.
    """
    from chat.permissions import invalidate_permission_cache

    try:
        student_user_id = instance.student.id
        teacher_id = instance.teacher.id

        invalidate_permission_cache(student_user_id, teacher_id)
        logger.debug(
            f"[T007_cache_invalidation] SubjectEnrollment deleted: "
            f"student={student_user_id}, teacher={teacher_id}"
        )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_subject_enrollment_delete: {e}",
            exc_info=True,
        )


@receiver(post_save, sender="accounts.StudentProfile")
def on_student_profile_change(sender, instance, created, **kwargs):
    """
    Invalidate chat permission cache when tutor or parent assignment changes.
    TTL: 5 seconds + immediate invalidation - < 1s effective cache time on profile update.

    CRITICAL: Fires when:
    - StudentProfile.tutor changed (tutor assigned or removed)
    - StudentProfile.parent changed (parent assigned or removed)
    - StudentProfile created (new student)

    Effect: Chat permissions immediately reflect tutor/parent assignment changes.
    """
    from chat.permissions import invalidate_permission_cache

    try:
        student_user_id = instance.user.id

        if instance.tutor:
            tutor_id = instance.tutor.id
            invalidate_permission_cache(student_user_id, tutor_id)
            logger.debug(
                f"[T007_cache_invalidation] StudentProfile.tutor changed: "
                f"student={student_user_id}, tutor={tutor_id}"
            )

        if instance.parent:
            parent_id = instance.parent.id
            invalidate_permission_cache(student_user_id, parent_id)
            logger.debug(
                f"[T007_cache_invalidation] StudentProfile.parent changed: "
                f"student={student_user_id}, parent={parent_id}"
            )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_student_profile_change: {e}",
            exc_info=True,
        )


@receiver(post_save, sender="chat.ChatBlockedUser")
def on_chat_blocked_user_created(sender, instance, created, **kwargs):
    """
    Invalidate chat permission cache when user is blocked (create or update).
    TTL: 5 seconds + immediate invalidation = < 1s effective cache time.

    CRITICAL: Fires when:
    - New block created (created=True, blocked_user set)
    - Unblock happens (blocked_user set to different user)

    Effect: Blocked user loses chat access immediately (< 100ms).
    """
    from chat.permissions import invalidate_permission_cache

    try:
        blocker_id = instance.blocker.id
        blocked_user_id = instance.blocked_user.id

        invalidate_permission_cache(blocker_id, blocked_user_id)
        logger.debug(
            f"[T007_cache_invalidation] ChatBlockedUser created/updated: "
            f"blocker={blocker_id}, blocked={blocked_user_id}"
        )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_chat_blocked_user_created: {e}",
            exc_info=True,
        )


@receiver(post_delete, sender="chat.ChatBlockedUser")
def on_chat_blocked_user_deleted(sender, instance, **kwargs):
    """
    Invalidate chat permission cache when user is unblocked (delete).
    TTL: 5 seconds + immediate invalidation = < 1s effective cache time.

    Effect: Unblocked user regains chat access immediately (< 100ms).
    """
    from chat.permissions import invalidate_permission_cache

    try:
        blocker_id = instance.blocker.id
        blocked_user_id = instance.blocked_user.id

        invalidate_permission_cache(blocker_id, blocked_user_id)
        logger.debug(
            f"[T007_cache_invalidation] ChatBlockedUser deleted: "
            f"blocker={blocker_id}, blocked={blocked_user_id}"
        )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_chat_blocked_user_deleted: {e}",
            exc_info=True,
        )


@receiver(post_save, sender="accounts.User")
def on_user_deactivation(sender, instance, created, **kwargs):
    """
    Clear permission cache when user is deactivated.
    TTL: 5 seconds + immediate invalidation = deactivated users lose access immediately.

    CRITICAL: Fires when:
    - User.is_active changed from True to False
    - User is deactivated (admin action or user request)

    Effect: Deactivated user loses all chat access immediately.

    OPTIMIZED: O(K) where K = related chat participants (not O(5000+)).
    Only iterates users who share chats with deactivated user, not ALL users.
    """
    if created:
        return

    from accounts.models import User

    try:
        current_state = User.objects.get(pk=instance.pk)
        if not current_state.is_active:
            from chat.models import ChatParticipant
            from chat.permissions import invalidate_permission_cache
            from django.core.cache import cache

            related_user_ids = (
                ChatParticipant.objects.filter(room__participants__user_id=current_state.id)
                .values_list("user_id", flat=True)
                .distinct()
            )

            invalidated_count = 0
            for other_user_id in related_user_ids:
                if other_user_id != current_state.id:
                    try:
                        invalidate_permission_cache(current_state.id, other_user_id)
                        cache.delete(f"user_chats:{other_user_id}")
                        invalidated_count += 1
                    except Exception as cache_error:
                        logger.warning(
                            f"[T007_cache_invalidation] Failed to invalidate cache for "
                            f"{current_state.id}-{other_user_id}: {cache_error}",
                            exc_info=True,
                        )

            logger.info(
                f"[T007_cache_invalidation] User {current_state.id} deactivated, "
                f"permission cache cleared for {invalidated_count} related participants"
            )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_user_deactivation: {e}",
            exc_info=True,
        )
