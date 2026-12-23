import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import admin, auth, bookings, catalog, health, live, status
from app.config import get_settings
from app.live import hub
from app.logging_setup import request_id, setup_logging
from app.metrics import requests as request_stats
from app.ratelimit import RateLimitMiddleware

settings = get_settings()
setup_logging(settings.log_level)
log = logging.getLogger("mounttrave.api")

NOT_MEASURED = ("/healthz", "/readyz", "/status")  # probes would flatter the latency numbers


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.auth_ready:
        log.warning("sign-in is off: JWT_SECRET is missing, shorter than 32 characters, or the public example")
    hub.start()
    worker = None
    if settings.worker_embedded:
        # Free-tier mode: one container runs the API and the worker loop.
        from app.worker import Worker
        worker = Worker(embedded=True)
        thread = threading.Thread(target=worker.run, name="embedded-worker", daemon=True)
        thread.start()
        app.state.worker, app.state.worker_thread = worker, thread
        log.info("embedded worker started", extra={"queue": settings.queue_kind})
    yield
    await hub.stop()
    if worker:
        worker.stop()


app = FastAPI(
    title="MountTrave API",
    version="1.0.0",
    description="Catalogue and booking service for MountTrave. Bookings are created PENDING and confirmed "
                "asynchronously by the worker.",
    lifespan=lifespan,
    docs_url=f"{settings.api_prefix}/docs",
    openapi_url=f"{settings.api_prefix}/openapi.json",
)

app.add_middleware(RateLimitMiddleware)   # inside CORS, so a browser can read the 429 too
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
    expose_headers=["Idempotent-Replayed", "X-Request-ID", "Location", "Retry-After", "X-RateLimit-Limit",
                    "X-RateLimit-Remaining"],
    max_age=600,
)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    """FastAPI's usual 422, without the `input` and `ctx` that repeat what was sent: that could be a password."""
    errors = [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]
    return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)


@app.middleware("http")
async def access_log(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    token = request_id.set(rid)
    start = time.perf_counter()
    status_code = 500   # what the client gets when a handler raises
    try:
        response = await call_next(request)
        status_code = response.status_code
    finally:
        request_id.reset(token)
        ms = (time.perf_counter() - start) * 1000
        if not request.url.path.endswith(NOT_MEASURED):
            request_stats.record(ms, status_code)
    response.headers["X-Request-ID"] = rid
    if request.url.path not in ("/healthz", "/readyz"):
        log.info("request", extra={"request_id": rid, "method": request.method, "path": request.url.path,
                                   "status": response.status_code,
                                   "ms": round(ms, 1)})
    return response


app.include_router(live.router)   # /ws/treks
app.include_router(health.router)
app.include_router(health.router, prefix=settings.api_prefix, include_in_schema=False)  # reachable via NEXT_PUBLIC_API_URL
app.include_router(status.router, prefix=settings.api_prefix)
for r in (catalog.router, bookings.router, auth.router, admin.router):
    app.include_router(r, prefix=settings.api_prefix)
    if settings.api_prefix != "/api":  # unversioned aliases: GET /api/treks, POST /api/auth/login, ...
        app.include_router(r, prefix="/api", include_in_schema=False)


@app.get("/", include_in_schema=False)
def root():
    return {"service": settings.app_name, "docs": f"{settings.api_prefix}/docs"}
