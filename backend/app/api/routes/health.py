from fastapi import APIRouter, Response
from sqlalchemy import text

from app.config import get_settings
from app.db import engine
from app.messaging import get_queue

router = APIRouter(tags=["health"])


@router.api_route("/healthz", methods=["GET", "HEAD"])
def healthz():
    """Liveness: the process is up. No dependencies, so a DB blip doesn't restart the pod.

    HEAD is allowed because uptime monitors use it."""
    return {"status": "ok"}


@router.get("/readyz")
def readyz(response: Response):
    """Readiness: database and queue reachable."""
    checks: dict[str, str] = {}
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["database"] = f"error: {type(e).__name__}"
    try:
        get_queue().ping()
        checks["queue"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["queue"] = f"error: {type(e).__name__}"
    ok = all(v == "ok" for v in checks.values())
    response.status_code = 200 if ok else 503
    s = get_settings()
    return {"status": "ok" if ok else "degraded", "checks": checks, "queue_backend": s.queue_kind,
            "environment": s.environment}
