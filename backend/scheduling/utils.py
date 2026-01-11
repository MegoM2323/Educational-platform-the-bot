from datetime import date, datetime, timedelta
from typing import Tuple

from django.utils import timezone


def get_today() -> date:
    """
    Get today's date in server timezone.

    Always use this instead of timezone.now().date() to ensure
    consistency across the scheduling system.

    Returns:
        date object representing today

    Example:
        >>> from scheduling.utils import get_today
        >>> today = get_today()
        >>> lessons = Lesson.objects.filter(date__gte=today)
    """
    return timezone.now().date()


def get_now() -> datetime:
    """
    Get current datetime as timezone-aware UTC.

    Always use this for timezone-aware operations.

    Returns:
        timezone-aware datetime object
    """
    return timezone.now()


def is_date_in_past(check_date: date) -> bool:
    """
    Check if a date is in the past.

    Args:
        check_date: Date to check

    Returns:
        True if check_date < today, False otherwise
    """
    return check_date < get_today()


def is_date_in_future(check_date: date) -> bool:
    """
    Check if a date is in the future.

    Args:
        check_date: Date to check

    Returns:
        True if check_date > today, False otherwise
    """
    return check_date > get_today()


def is_date_today(check_date: date) -> bool:
    """
    Check if a date is today.

    Args:
        check_date: Date to check

    Returns:
        True if check_date == today, False otherwise
    """
    return check_date == get_today()


def get_week_boundaries() -> Tuple[date, date]:
    """
    Get current week boundaries (Monday to Sunday).

    Returns:
        Tuple of (week_start, week_end) as date objects

    Example:
        >>> week_start, week_end = get_week_boundaries()
        >>> lessons = Lesson.objects.filter(date__range=(week_start, week_end))
    """
    today = get_today()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    return week_start, week_end


def get_month_boundaries() -> Tuple[date, date]:
    """
    Get current month boundaries (1st to last day).

    Returns:
        Tuple of (month_start, month_end) as date objects
    """
    today = get_today()
    month_start = today.replace(day=1)

    if today.month == 12:
        month_end = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
    else:
        month_end = today.replace(month=today.month + 1, day=1) - timedelta(days=1)

    return month_start, month_end


def get_date_range_for_period(days: int) -> Tuple[date, date]:
    """
    Get date range for the next N days.

    Args:
        days: Number of days in the future

    Returns:
        Tuple of (today, today + N days)

    Example:
        >>> start, end = get_date_range_for_period(7)
        >>> upcoming = Lesson.objects.filter(date__range=(start, end))
    """
    today = get_today()
    return today, today + timedelta(days=days)
