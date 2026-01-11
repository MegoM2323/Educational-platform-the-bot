import logging

from django.core.cache import cache

logger = logging.getLogger("chat")


class ChatMetricsService:
    """Метрики и аналитика чатов"""

    @staticmethod
    def track_metric(name: str, duration_ms: float) -> None:
        """Track performance metric to cache with atomic operations"""
        calls_key = f"metric:{name}:calls"
        total_key = f"metric:{name}:total_ms"

        try:
            cache.incr(calls_key, 1)
        except ValueError:
            cache.set(calls_key, 1, timeout=3600)

        try:
            cache.incr(total_key, int(duration_ms))
        except ValueError:
            cache.set(total_key, int(duration_ms), timeout=3600)

        calls = cache.get(calls_key, 0)
        if calls % 100 == 0:
            total = cache.get(total_key, 0)
            avg = total / calls if calls > 0 else 0
            logger.info(f"[METRIC] {name}: avg={avg:.2f}ms, count={calls}")

    @staticmethod
    def get_chat_stats() -> dict:
        """Get aggregated chat statistics from metrics cache"""
        from django.core.cache import cache as django_cache

        metrics = {}
        for key in django_cache.keys("metric:*"):
            value = django_cache.get(key)
            if value:
                metrics[key] = value

        return metrics
