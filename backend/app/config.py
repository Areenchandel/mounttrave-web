"""Runtime configuration. Every setting can be overridden with an environment variable of the same name."""
import os
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_SECRET_PREFIX = "local-development-only"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_name: str = "mounttrave-api"
    environment: str = "local"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"

    # Postgres: local container, Neon or AWS RDS. postgres:// URLs are normalised for psycopg 3, and an
    # RDS address always gets SSL.
    database_url: str = "postgresql+psycopg://mounttrave:mounttrave@localhost:5432/mounttrave"
    db_pool_size: int = 5

    # CORS. ALLOWED_ORIGINS: comma-separated exact origins. ALLOWED_ORIGIN_REGEX: pattern for Vercel
    # production + preview URLs (mounttrave.vercel.app, mounttrave-git-main-<team>.vercel.app, ...).
    cors_origins: str = Field("http://localhost:3000,http://127.0.0.1:3000",
                              validation_alias=AliasChoices("ALLOWED_ORIGINS", "CORS_ORIGINS"))
    cors_origin_regex: str | None = Field(r"https://mounttrave[a-z0-9-]*\.vercel\.app",
                                          validation_alias=AliasChoices("ALLOWED_ORIGIN_REGEX", "CORS_ORIGIN_REGEX"))

    # Catalogue cache, optional (app/cache.py). Local: redis://localhost:6379/0.
    # Upstash: rediss://default:<token>@<host>:6379
    redis_url: str | None = None
    cache_ttl_s: int = Field(300, ge=1)  # bookings clear the cache at once; this only covers a missed clear

    # Sign-in (app/security.py). Without a JWT_SECRET of 32+ characters the /auth endpoints answer 503 and
    # nobody can log in or book; browsing still works.
    jwt_secret: str | None = Field(None, repr=False)
    access_token_minutes: int = Field(1440, ge=1)   # one day, then log in again
    refresh_token_days: int = Field(14, ge=1)

    # Continue with Google (app/google.py). Public, not a secret. Without it that button is off, email login works.
    google_client_id: str | None = None

    # Rate limits per client address and minute (app/ratelimit.py). 0 turns a limit off.
    rate_limit_auth_per_min: int = Field(5, ge=0)
    rate_limit_bookings_per_min: int = Field(20, ge=0)
    # Header in which the nearest proxy writes the visitor's address; its last entry is used, because earlier
    # ones can be sent by the visitor. Render: CF-Connecting-IP. AWS ALB: X-Forwarded-For.
    client_ip_header: str | None = Field("CF-Connecting-IP" if os.environ.get("RENDER") else None)

    # Live updates over /ws/treks (app/live.py): most open sockets per API container, and per visitor's address.
    ws_max_connections: int = Field(200, ge=0)
    ws_max_per_client: int = Field(20, ge=1)

    # Queue behind app.messaging.MessageQueue, chosen by QUEUE_URL:
    #   http(s)://...  AWS SQS or LocalStack queue URL (local DevOps lab)
    #   postgres / unset  jobs table in DATABASE_URL (free tier: no extra service, transactional outbox)
    # QUEUE_BACKEND=sqs|postgres overrides the guess.
    queue_url: str | None = Field(None, validation_alias=AliasChoices("QUEUE_URL", "SQS_QUEUE_URL"))
    queue_backend: Literal["sqs", "postgres"] | None = None
    aws_endpoint_url: str | None = None  # http://localhost:4566 for LocalStack
    aws_region: str = "ap-south-1"
    queue_visibility_timeout_s: int = 30
    queue_max_attempts: int = 5

    # Worker
    worker_embedded: bool = False      # run the worker inside the API process (one free container)
    worker_poll_wait_s: int = 10       # long-poll wait (SQS) or idle sleep ceiling (postgres)
    worker_concurrency: int = 4
    # Embedded worker on the postgres queue only: after this long without a job, stop polling so a
    # serverless database (Neon) can suspend. A new booking wakes the worker at once.
    worker_quiet_after_s: int = 120
    worker_quiet_poll_s: int = 3600    # safety poll while quiet
    confirm_delay_s: float = 2.0       # simulated itinerary PDF + email time, so PENDING is visible in the UI
    worker_failure_rate: float = 0.0   # chaos knob: fraction of messages that fail on purpose
    reconcile_after_s: int = 60        # re-publish bookings stuck in PENDING longer than this

    git_commit: str | None = Field(None, validation_alias=AliasChoices("GIT_COMMIT", "RENDER_GIT_COMMIT"))  # shown on /status

    tax_rate_bp: int = 500  # 5.00 %, matches TAX_RATE in the frontend

    @field_validator("queue_backend", "queue_url", "redis_url", "aws_endpoint_url", "cors_origin_regex", "git_commit",
                     "jwt_secret", "google_client_id", "client_ip_header", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("database_url")
    @classmethod
    def _normalise_db_url(cls, v: str) -> str:
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                v = "postgresql+psycopg://" + v[len(prefix):]
        if ".rds.amazonaws.com" in v and "sslmode=" not in v:
            v += ("&" if "?" in v else "?") + "sslmode=require"
        return v

    @property
    def queue_kind(self) -> Literal["sqs", "postgres"]:
        if self.queue_backend:
            return self.queue_backend
        return "sqs" if (self.queue_url or "").startswith(("http://", "https://")) else "postgres"

    @property
    def auth_ready(self) -> bool:
        secret = self.jwt_secret or ""
        # docker-compose.yml has a public example secret, which must never sign tokens on a real server.
        return len(secret) >= 32 and (self.environment == "local" or not secret.startswith(LOCAL_SECRET_PREFIX))

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
