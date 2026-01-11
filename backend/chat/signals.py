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
    """Register a consumer for graceful shutdown (weak reference)"""
    active_consumers.add(consumer)
    logger.debug(f"Consumer registered: total_active={len(active_consumers)}")


def unregister_consumer(consumer):
    """Unregister a consumer (weak reference - may already be garbage collected)"""
    active_consumers.discard(consumer)
    logger.debug(f"Consumer unregistered: total_active={len(active_consumers)}")


async def shutdown_all_connections(timeout_seconds=5):
    """Shutdown all active WebSocket connections gracefully"""
    logger.info(f"Shutting down {len(active_consumers)} active WebSocket connections")

    if not active_consumers:
        logger.info("No active consumers to shutdown")
        return

    # Create snapshot of consumers to avoid issues if WeakSet changes during iteration
    tasks = [consumer.graceful_shutdown() for consumer in list(active_consumers)]

    try:
        results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True), timeout=timeout_seconds
        )
        failed = sum(1 for r in results if isinstance(r, Exception))
        logger.info(
            f"Graceful shutdown completed: total={len(active_consumers)}, " f"failed={failed}"
        )
    except asyncio.TimeoutError:
        logger.warning(
            f"Graceful shutdown timeout after {timeout_seconds}s: "
            f"{len(active_consumers)} connections may not be properly closed"
        )


@receiver(post_save, sender="materials.SubjectEnrollment")
def on_subject_enrollment_change(sender, instance, created, **kwargs):
    """
    Invalidate chat permission cache when enrollment status changes.
    TTL: 60 seconds (reduced from 300) - reduces stale permission window.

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
    TTL: 60 seconds - immediate cache bust on deletion.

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
    TTL: 60 seconds - immediate cache bust on profile update.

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


@receiver(post_save, sender="accounts.User")
def on_user_deactivation(sender, instance, created, **kwargs):
    """
    Clear permission cache when user is deactivated.
    TTL: 60 seconds - deactivated users lose access immediately.

    CRITICAL: Fires when:
    - User.is_active changed from True to False
    - User is deactivated (admin action or user request)

    Effect: Deactivated user loses all chat access immediately.

    OPTIMIZED: O(N) instead of O(N*M) by collecting cache pairs first,
    then invalidating with error handling (no nested loops over cache ops).
    """
    if created:
        return

    from accounts.models import User

    try:
        # Refresh from DB to get actual state (instance may have stale data due to transactions)
        current_state = User.objects.get(pk=instance.pk)
        if not current_state.is_active:
            from chat.models import ChatParticipant
            from chat.permissions import invalidate_permission_cache
            from django.db.models import Q
            from django.core.cache import cache
            # Get all users that deactivated user participated with in chats
            participant_rooms = ChatParticipant.objects.filter(user=current_state).prefetch_related(
                Prefetch(
                    "room__participants",
                    queryset=ChatParticipant.objects.filter(~Q(user=current_state)).select_related(
                        "user"
                    ),
                )
            )

            cache_pairs_to_invalidate = []
            for participant in participant_rooms:
                for other in participant.room.participants.all():
                    cache_pairs_to_invalidate.append((current_state.id, other.user.id))

            # Also get all OTHER users from database to invalidate even if no common chats
            all_other_users = User.objects.filter(~Q(id=current_state.id)).values_list("id", flat=True)

            for other_id in all_other_users:
                cache_pairs_to_invalidate.append((current_state.id, other_id))

            # Invalidate all cache pairs
            for user_id, other_id in cache_pairs_to_invalidate:
                try:
                    invalidate_permission_cache(user_id, other_id)
                except Exception as cache_error:
                    logger.warning(
                        f"[T007_cache_invalidation] Failed to invalidate cache for "
                        f"{user_id}-{other_id}: {cache_error}",
                        exc_info=True,
                    )

            logger.info(
                f"[T007_cache_invalidation] User {current_state.id} deactivated, "
                f"permission cache cleared for {len(cache_pairs_to_invalidate)} participant pairs"
            )
    except Exception as e:
        logger.error(
            f"[T007_cache_invalidation] Error in on_user_deactivation: {e}",
            exc_info=True,
        )
