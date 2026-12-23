"""Sliding-window rate limits for requests that are worth abusing: sign-in and booking.

* Sliding window: the time of each accepted request is kept for 60 seconds, and a new one is accepted while
  fewer than `limit` are left. A fixed window ("reset every full minute") would let 2x the limit through
  around the reset.
* Redis holds the times, so every copy of the API shares one count. The Lua script runs as one step, so two
  requests can't both take the last place. It uses Redis's clock, so the servers' clocks don't matter.
* Redis missing, down or over its quota: the same rule runs in this process's memory. With one API container
  that is just as good; with several, each counts alone until Redis is back. Sign-in is never unprotected.
* A refused client is remembered here until its wait is over, so hammering costs no Redis commands
  (Upstash's free plan counts every one, also those inside a script).
* Only POSTs count. Reading is cached and cheap, and the site asks for a booking's status every 1.5 seconds.
"""
import hashlib
import ipaddress
import logging
import math
import re
import threading
import time
import uuid
from collections import deque
from typing import NamedTuple

from redis import Redis
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.cache import RETRY_AFTER_S, connect
from app.config import get_settings

log = logging.getLogger("mounttrave.ratelimit")

WINDOW_S = 60
MAX_CLIENTS = 10_000   # most clients remembered in memory, so a flood of addresses can't fill it

_SCRIPT = """
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
local window, limit = tonumber(ARGV[1]), tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now - window)
local used = redis.call('ZCARD', KEYS[1])
if used >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return {0, 0, oldest[2] + window - now}
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return {1, limit - used - 1, 0}
"""


class Verdict(NamedTuple):
    allowed: bool
    remaining: int
    retry_after_s: float


class RateLimiter:
    def __init__(self, client: Redis | None, window_s: float = WINDOW_S) -> None:
        self._redis = client
        self._window_s = window_s
        self._lock = threading.Lock()
        self._redis_down_until = 0.0
        self._times: dict[str, deque[float]] = {}   # used only while Redis is away
        self._refused_until: dict[str, float] = {}

    def hit(self, key: str, limit: int) -> Verdict:
        now = time.monotonic()
        with self._lock:
            if (until := self._refused_until.get(key, 0)) > now:
                return Verdict(False, 0, until - now)
        verdict = self._in_redis(key, limit) or self._in_memory(key, limit)
        if not verdict.allowed:
            with self._lock:
                self._make_room(self._refused_until, lambda until: until <= now)
                self._refused_until[key] = now + verdict.retry_after_s
        return verdict

    def _in_redis(self, key: str, limit: int) -> Verdict | None:
        if self._redis is None or time.monotonic() < self._redis_down_until:
            return None
        try:
            allowed, remaining, wait_ms = self._redis.eval(
                _SCRIPT, 1, f"mounttrave:rate:{key}", int(self._window_s * 1000), limit, uuid.uuid4().hex)
        except RedisError as e:
            self._redis_down_until = time.monotonic() + RETRY_AFTER_S
            log.warning("redis unavailable, counting in memory", extra={"error": type(e).__name__})
            return None
        return Verdict(bool(allowed), remaining, wait_ms / 1000)

    def _in_memory(self, key: str, limit: int) -> Verdict:
        now = time.monotonic()
        with self._lock:
            times = self._times.get(key)
            if times is None:
                self._make_room(self._times, lambda t: not t or t[-1] <= now - self._window_s)
                times = self._times[key] = deque()
            while times and times[0] <= now - self._window_s:
                times.popleft()
            if len(times) >= limit:
                return Verdict(False, 0, times[0] + self._window_s - now)
            times.append(now)
            return Verdict(True, limit - len(times), 0)

    @staticmethod
    def _make_room(entries: dict, finished) -> None:
        if len(entries) < MAX_CLIENTS:
            return
        for key in [k for k, v in entries.items() if finished(v)]:
            del entries[key]
        while len(entries) >= MAX_CLIENTS:   # still full: drop the oldest entries
            del entries[next(iter(entries))]


_limiter: RateLimiter | None = None


def get_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        client = None
        if url := get_settings().redis_url:
            try:
                client = connect(url)
            except ValueError:   # app.cache logs the reason
                pass
        _limiter = RateLimiter(client)
    return _limiter


def client_address(scope: Scope) -> str:
    """The visitor's address. IPv6 is cut to its /64, because one home connection owns all of those addresses."""
    address = scope["client"][0] if scope.get("client") else ""
    if name := get_settings().client_ip_header:
        if values := Headers(scope=scope).getlist(name):
            address = values[-1].split(",")[-1].strip() or address
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 6:
        return str(ip.ipv4_mapped or ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


def rule_for(scope: Scope) -> tuple[str, int] | None:
    """(name, requests per minute) for a limited request. /api/v1/... and /api/... share one count."""
    if scope["type"] != "http" or scope["method"] != "POST":
        return None
    s = get_settings()
    match = re.match(rf"(?:{re.escape(s.api_prefix)}|/api)/(auth|bookings)(?:/|$)", scope["path"])
    if match is None:
        return None
    limit = s.rate_limit_auth_per_min if match[1] == "auth" else s.rate_limit_bookings_per_min
    return (match[1], limit) if limit else None


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        rule = rule_for(scope)
        if rule is None:
            return await self.app(scope, receive, send)
        name, limit = rule
        # Addresses are personal data, so Redis only sees a hash, for at most a minute.
        client = hashlib.sha256(client_address(scope).encode()).hexdigest()[:32]
        verdict = await run_in_threadpool(get_limiter().hit, f"{name}:{client}", limit)
        headers = {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(verdict.remaining)}
        if not verdict.allowed:
            seconds = max(1, math.ceil(verdict.retry_after_s))
            log.info("rate limited", extra={"rule": name, "retry_after_s": seconds})
            response = JSONResponse(
                {"detail": f"Too many requests. Please try again in {seconds} second{'s' if seconds != 1 else ''}."},
                status_code=429, headers={**headers, "Retry-After": str(seconds)})
            return await response(scope, receive, send)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(headers)
            await send(message)

        await self.app(scope, receive, send_with_headers)
