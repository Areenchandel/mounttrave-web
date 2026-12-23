"""Live health for the public /status page. Every number is measured; nothing is estimated."""
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import text

from app.cache import get_cache
from app.config import get_settings
from app.db import engine
from app.live import hub
from app.messaging import get_queue
from app.metrics import requests

log = logging.getLogger("mounttrave.status")

QUEUE_STUCK_S = 120   # a due message older than this means bookings are not being confirmed

# Booking -> confirmation time comes from rows that already exist, so it needs no metrics store.
_CONFIRMATION = text("""
    SELECT count(*) AS n,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM confirmed_at - created_at)) AS p50,
           percentile_cont(0.95) WITHIN GROUP (ORDER BY extract(epoch FROM confirmed_at - created_at)) AS p95
    FROM bookings
    WHERE confirmed_at IS NOT NULL AND created_at > now() - interval '30 days'
""")


def _database() -> tuple[dict, dict | None]:
    try:
        with engine.connect() as c:
            start = time.perf_counter()   # after connecting, so this is query time and not a cold start
            c.execute(text("SELECT 1"))
            ms = (time.perf_counter() - start) * 1000
            r = c.execute(_CONFIRMATION).one()
    except Exception:  # noqa: BLE001
        log.exception("status: database check failed")
        return {"status": "down", "latency_ms": None}, None
    confirmation = {"count": r.n, "p50_s": None if r.p50 is None else round(float(r.p50), 1),
                    "p95_s": None if r.p95 is None else round(float(r.p95), 1)}
    return {"status": "ok", "latency_ms": round(ms, 1)}, confirmation


def _queue() -> dict:
    backend = get_settings().queue_kind
    try:
        s = get_queue().stats()
    except Exception:  # noqa: BLE001
        log.exception("status: queue check failed")
        return {"status": "down", "backend": backend, "waiting": None, "dead": None, "oldest_waiting_s": None}
    stuck = s.oldest_waiting_s is not None and s.oldest_waiting_s > QUEUE_STUCK_S
    return {"status": "degraded" if stuck else "ok", "backend": backend, "waiting": s.waiting, "dead": s.dead,
            "oldest_waiting_s": None if s.oldest_waiting_s is None else round(s.oldest_waiting_s, 1)}


def _worker(worker, thread) -> dict:
    if worker is None:   # runs as its own process (docker compose, Kubernetes), so this process can't see it
        return {"status": "unknown", "state": "separate"}
    if not thread.is_alive():
        return {"status": "down", "state": "stopped"}
    return {"status": "degraded" if worker.state == "failing" else "ok", "state": worker.state}


def _cache() -> dict:
    # From what recent requests saw. No ping: Upstash counts every command.
    if (c := get_cache()) is None:
        return {"state": "off", "hits": 0, "misses": 0}
    return {"state": "ok" if c.working else "down", "hits": c.hits, "misses": c.misses}


def collect(worker=None, thread=None) -> dict:
    s = get_settings()
    database, confirmation = _database()
    components = {"api": {"status": "ok"}, "database": database, "queue": _queue(),
                  "worker": _worker(worker, thread)}
    states = {c["status"] for c in components.values()}
    return {
        "status": "down" if "down" in states else "degraded" if "degraded" in states else "ok",
        "checked_at": datetime.now(timezone.utc),
        "started_at": requests.started_at,
        "environment": s.environment,
        "commit": s.git_commit[:7] if s.git_commit else None,
        "components": components,
        "requests": requests.snapshot(),
        "confirmation": confirmation,
        "cache": _cache(),
        "live": {"connections": len(hub.connections), "redis": hub.redis_state},
    }
