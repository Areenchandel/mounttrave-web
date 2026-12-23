"""Request latency and errors, kept in memory for the /status page.

Deliberately not stored: writing samples to Postgres would keep a serverless database awake all month.
The numbers therefore start again when the process restarts, and the page says so.
"""
import math
import threading
from collections import deque
from datetime import datetime, timezone

WINDOW = 1000   # most recent requests


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile: always a value that was really observed."""
    if not values:
        return None
    return sorted(values)[max(0, math.ceil(p / 100 * len(values)) - 1)]


class RequestStats:
    def __init__(self, window: int = WINDOW) -> None:
        self._lock = threading.Lock()
        self._samples: deque[tuple[float, bool]] = deque(maxlen=window)
        self.started_at = datetime.now(timezone.utc)

    def record(self, ms: float, status_code: int) -> None:
        with self._lock:
            self._samples.append((ms, status_code >= 500))

    def snapshot(self) -> dict:
        with self._lock:
            samples = list(self._samples)
        ms = [s[0] for s in samples]
        p50, p95 = percentile(ms, 50), percentile(ms, 95)
        return {
            "count": len(samples),
            "errors": sum(s[1] for s in samples),
            "p50_ms": None if p50 is None else round(p50, 1),
            "p95_ms": None if p95 is None else round(p95, 1),
        }


requests = RequestStats()
