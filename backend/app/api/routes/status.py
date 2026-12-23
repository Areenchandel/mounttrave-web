import threading
import time

from fastapi import APIRouter, Request, Response

from app.schemas import StatusOut
from app.services.status import collect

router = APIRouter(tags=["health"])

CACHE_S = 30   # visitors share one check, so a busy (or abusive) page can't hammer the database
_lock = threading.Lock()
_cached: tuple[float, dict] | None = None


@router.get("/status", response_model=StatusOut)
def status(request: Request, response: Response):
    """Live component health for the /status page.

    Always 200 when the API can answer; the body says what is broken. It queries the database, so
    uptime monitors must use /healthz instead: polling this would stop Neon from sleeping."""
    global _cached
    response.headers["Cache-Control"] = "no-store"
    with _lock:
        if _cached is None or time.monotonic() - _cached[0] > CACHE_S:
            state = request.app.state
            _cached = (time.monotonic(), collect(getattr(state, "worker", None), getattr(state, "worker_thread", None)))
        return _cached[1]
