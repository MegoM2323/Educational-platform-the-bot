"""
Cache metrics service for tracking report generation performance.

Tracks:
- Cache hit/miss rates
- Report generation frequency
- Lock wait times
- Response time distribution
"""

import time
import logging
from typing import Dict, Any, Optional
from collections import defaultdict
from dataclasses import dataclass, field
from threading import Lock

from django.core.cache import cache

logger = logging.getLogger(__name__)


@dataclass
class CacheMetrics:
    """Container for cache performance metrics."""

    cache_hits: int = 0
    cache_misses: int = 0
    reports_generated: int = 0
    lock_waits: int = 0
    avg_lock_wait_ms: float = 0.0
    max_lock_wait_ms: float = 0.0
    min_lock_wait_ms: float = float("inf")
    avg_generation_time_ms: float = 0.0
    max_generation_time_ms: float = 0.0
    p95_response_time_ms: float = 0.0
    response_times: list = field(default_factory=list)

    def hit_rate(self) -> float:
        """Calculate cache hit rate (%)."""
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total * 100) if total > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert metrics to dictionary."""
        return {
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "hit_rate_percent": round(self.hit_rate(), 2),
            "reports_generated": self.reports_generated,
            "lock_waits": self.lock_waits,
            "avg_lock_wait_ms": round(self.avg_lock_wait_ms, 2),
            "max_lock_wait_ms": round(self.max_lock_wait_ms, 2),
            "min_lock_wait_ms": round(self.min_lock_wait_ms, 2)
            if self.min_lock_wait_ms != float("inf")
            else 0,
            "avg_generation_time_ms": round(self.avg_generation_time_ms, 2),
            "max_generation_time_ms": round(self.max_generation_time_ms, 2),
            "p95_response_time_ms": round(self.p95_response_time_ms, 2),
        }


class CacheMetricsService:
    """Service for tracking cache and report generation metrics."""

    def __init__(self):
        self.metrics = CacheMetrics()
        self.lock = Lock()
        self.cache_key_stats = defaultdict(lambda: {"hits": 0, "misses": 0})

    def record_cache_hit(self, cache_key: str) -> None:
        """Record a cache hit."""
        with self.lock:
            self.metrics.cache_hits += 1
            self.cache_key_stats[cache_key]["hits"] += 1

    def record_cache_miss(self, cache_key: str) -> None:
        """Record a cache miss."""
        with self.lock:
            self.metrics.cache_misses += 1
            self.cache_key_stats[cache_key]["misses"] += 1

    def record_report_generation(
        self,
        generation_time_ms: float,
        report_type: Optional[str] = None,
    ) -> None:
        """Record a report generation."""
        with self.lock:
            self.metrics.reports_generated += 1

            # Update generation time stats
            if self.metrics.avg_generation_time_ms == 0:
                self.metrics.avg_generation_time_ms = generation_time_ms
            else:
                self.metrics.avg_generation_time_ms = (
                    self.metrics.avg_generation_time_ms * 0.8 + generation_time_ms * 0.2
                )

            self.metrics.max_generation_time_ms = max(
                self.metrics.max_generation_time_ms,
                generation_time_ms,
            )

    def record_lock_wait(self, wait_time_ms: float) -> None:
        """Record a lock wait."""
        with self.lock:
            self.metrics.lock_waits += 1

            # Update lock wait stats
            if self.metrics.avg_lock_wait_ms == 0:
                self.metrics.avg_lock_wait_ms = wait_time_ms
            else:
                self.metrics.avg_lock_wait_ms = (
                    self.metrics.avg_lock_wait_ms * 0.8 + wait_time_ms * 0.2
                )

            self.metrics.max_lock_wait_ms = max(
                self.metrics.max_lock_wait_ms,
                wait_time_ms,
            )
            self.metrics.min_lock_wait_ms = min(
                self.metrics.min_lock_wait_ms,
                wait_time_ms,
            )

    def record_response_time(self, response_time_ms: float) -> None:
        """Record a response time."""
        with self.lock:
            self.metrics.response_times.append(response_time_ms)

            # Keep only last 1000 response times for memory efficiency
            if len(self.metrics.response_times) > 1000:
                self.metrics.response_times = self.metrics.response_times[-1000:]

            # Calculate p95
            if len(self.metrics.response_times) >= 20:
                sorted_times = sorted(self.metrics.response_times)
                p95_idx = int(len(sorted_times) * 0.95)
                self.metrics.p95_response_time_ms = sorted_times[p95_idx]

    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics."""
        with self.lock:
            return self.metrics.to_dict()

    def get_cache_key_stats(self) -> Dict[str, Dict[str, int]]:
        """Get per-key cache statistics."""
        with self.lock:
            return dict(self.cache_key_stats)

    def reset_metrics(self) -> None:
        """Reset all metrics."""
        with self.lock:
            self.metrics = CacheMetrics()
            self.cache_key_stats.clear()

    def store_metrics_to_cache(self) -> None:
        """Store metrics to cache for admin viewing."""
        metrics_data = {
            "metrics": self.get_metrics(),
            "per_key_stats": self.get_cache_key_stats(),
            "timestamp": time.time(),
        }
        cache.set("report:metrics", metrics_data, timeout=3600)

    @classmethod
    def get_stored_metrics(cls) -> Dict[str, Any]:
        """Get metrics from cache."""
        data = cache.get("report:metrics")
        return data or {"metrics": {}, "per_key_stats": {}}


# Global metrics service instance
_metrics_service = None


def get_metrics_service() -> CacheMetricsService:
    """Get global metrics service."""
    global _metrics_service
    if _metrics_service is None:
        _metrics_service = CacheMetricsService()
    return _metrics_service
