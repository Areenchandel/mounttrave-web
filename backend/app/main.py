import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import bookings, catalog, health
from app.config import get_settings
from app.logging_setup import request_id, setup_logging

settings = get_settings()
setup_logging(settings.log_level)
log = logging.getLogger("mounttrave.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = None
    if settings.worker_embedded:
        # Free-tier mode: one container runs the API and the worker loop.
        from app.worker import Worker
        worker = Worker(embedded=True)
        threading.Thread(target=worker.run, name="embedded-worker", daemon=True).start()
        log.info("embedded worker started", extra={"queue": settings.queue_kind})
    yield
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
    expose_headers=["Idempotent-Replayed", "X-Request-ID", "Location"],
    max_age=600,
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    token = request_id.set(rid)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        request_id.reset(token)
    response.headers["X-Request-ID"] = rid
    if request.url.path not in ("/healthz", "/readyz"):
        log.info("request", extra={"request_id": rid, "method": request.method, "path": request.url.path,
                                   "status": response.status_code,
                                   "ms": round((time.perf_counter() - start) * 1000, 1)})
    return response


app.include_router(health.router)
app.include_router(health.router, prefix=settings.api_prefix, include_in_schema=False)  # reachable via NEXT_PUBLIC_API_URL
app.include_router(catalog.router, prefix=settings.api_prefix)
app.include_router(bookings.router, prefix=settings.api_prefix)
if settings.api_prefix != "/api":  # unversioned aliases: GET /api/treks, POST /api/bookings, ...
    app.include_router(catalog.router, prefix="/api", include_in_schema=False)
    app.include_router(bookings.router, prefix="/api", include_in_schema=False)


@app.get("/", include_in_schema=False)
def root():
    return {"service": settings.app_name, "docs": f"{settings.api_prefix}/docs"}
