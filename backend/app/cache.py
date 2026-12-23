"""Redis cache for catalogue responses. Optional: without REDIS_URL, or while Redis is down, every
request simply goes to Postgres.

* Reads: the finished JSON is stored, so a hit skips the queries and the serialising. One Redis command per hit.
* Writes: everything lives in one hash, so one DEL clears it when seat counts or the catalogue change.
* Race: a request may read old seats, then store them just after a booking cleared the cache. Each clear
  therefore raises a generation number, and an answer is stored only if the number has not changed since
  before its database read.
* The TTL is the safety net for a clear that never reached Redis.

Postgres stays the only authority on seats: bookings lock the row there and never look in here.
"""
import hashlib
import json
import logging
import threading
import time
from datetime import date

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.config import get_settings

log = logging.getLogger("mounttrave.cache")

HASH = "mounttrave:catalog"
GENERATION = "mounttrave:catalog:gen"
MAX_ENTRIES = 500     # filters come from the visitor; this stops odd ones from filling Redis
RETRY_AFTER_S = 15    # after a failure, leave Redis alone this long so requests don't queue on its timeout

_STORE = """
if (redis.call('GET', KEYS[2]) or '0') ~= ARGV[1] then return 0 end
if redis.call('HLEN', KEYS[1]) >= tonumber(ARGV[4]) then return 0 end
redis.call('HSET', KEYS[1], ARGV[2], ARGV[3])
if redis.call('TTL', KEYS[1]) < 0 then redis.call('EXPIRE', KEYS[1], ARGV[5]) end
return 1
"""


class Cache:
    def __init__(self, client: Redis, ttl_s: int, release: str = "") -> None:
        self._redis = client
        self._ttl_s = ttl_s
        self._release = release   # a new release may change the JSON, so it never reads an older one's
        self._lock = threading.Lock()
        self._down_until = 0.0
        self._missed_clear = False
        self.working = True       # last known state, for /status
        self.hits = self.misses = 0

    @property
    def available(self) -> bool:
        return time.monotonic() >= self._down_until

    def _failed(self, action: str, e: Exception) -> None:
        self._down_until = time.monotonic() + RETRY_AFTER_S
        self.working = False
        log.warning("redis unavailable, using the database", extra={"action": action, "error": type(e).__name__})

    def field(self, name: str, params: dict | None = None) -> str:
        # The date is included because departures drop out of the lists at midnight.
        raw = json.dumps([self._release, date.today().isoformat(), name, params or {}], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, field: str) -> tuple[bytes | None, str | None]:
        """(cached JSON, None), or (None, generation to pass to put). (None, None) means don't store."""
        if not self.available:
            return None, None
        if self._missed_clear and not self._clear_now():
            return None, None
        try:
            body = self._redis.hget(HASH, field)
            generation = None if body is not None else (self._redis.get(GENERATION) or b"0").decode()
        except RedisError as e:
            self._failed("get", e)
            return None, None
        self.working = True
        with self._lock:
            if body is None:
                self.misses += 1
            else:
                self.hits += 1
        return body, generation

    def put(self, field: str, body: bytes, generation: str) -> None:
        try:
            self._redis.eval(_STORE, 2, HASH, GENERATION, generation, field, body, MAX_ENTRIES, self._ttl_s)
        except RedisError as e:
            self._failed("put", e)

    def clear(self) -> bool:
        """Call after the commit. Never raises, and doesn't make a booking wait for a Redis known to be down."""
        if not self.available:
            self._missed_clear = True   # done before the next read instead
            return False
        return self._clear_now()

    def publish(self, channel: str, message: str) -> None:
        """Send to app.live in the other processes. Never raises; one Redis command."""
        if self.available:
            try:
                self._redis.publish(channel, message)
            except RedisError as e:
                self._failed("publish", e)

    def _clear_now(self) -> bool:
        try:
            with self._redis.pipeline(transaction=True) as p:
                p.incr(GENERATION).delete(HASH).execute()
        except RedisError as e:
            self._missed_clear = True
            self._failed("clear", e)
            return False
        self._missed_clear = False
        return True


def connect(url: str) -> Redis:
    """Short timeouts: a slow Redis must never be worse than no Redis. One retry replaces a connection the
    server closed while it was idle. Raises ValueError for an address that isn't redis:// or rediss://."""
    return Redis.from_url(url, socket_connect_timeout=1, socket_timeout=0.5, retry=Retry(NoBackoff(), 1))


_cache: Cache | None = None
_ready = False


def get_cache() -> Cache | None:
    global _cache, _ready
    if not _ready:
        s = get_settings()
        if s.redis_url:
            try:
                _cache = Cache(connect(s.redis_url), s.cache_ttl_s, s.git_commit or "")
            except ValueError:   # e.g. the https:// REST address was pasted; don't log it, it holds the password
                log.error("REDIS_URL is not a redis:// or rediss:// address, running without a cache")
        _ready = True
    return _cache


def clear_catalog() -> None:
    if (cache := get_cache()) is not None:
        cache.clear()
