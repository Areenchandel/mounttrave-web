"""Sliding-window limits, with a real Redis (database 14) and without one."""
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app import ratelimit
from app.config import get_settings
from app.ratelimit import RateLimiter, client_address

URL = os.environ.get("TEST_RATE_REDIS_URL", "redis://localhost:6379/14")
LOGIN = {"email": "asha@example.com", "password": "not-the-password"}


@pytest.fixture
def redis():
    r = Redis.from_url(URL)
    r.flushdb()
    yield r
    r.flushdb()


def dead_redis():
    return Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, retry=Retry(NoBackoff(), 1))


@pytest.fixture
def limits(monkeypatch):
    """The real limits, counted by the given limiter."""
    def use(limiter):
        monkeypatch.setattr(ratelimit, "_limiter", limiter)
        monkeypatch.setattr(get_settings(), "rate_limit_auth_per_min", 5)
        monkeypatch.setattr(get_settings(), "rate_limit_bookings_per_min", 20)
        return limiter
    return use


def login(client, path="/api/auth/login", **headers):
    return client.post(path, json=LOGIN, headers=headers)


@pytest.mark.parametrize("make", ["redis", "memory", "dead"])
def test_sixth_sign_in_attempt_is_refused(client, redis, limits, make):
    """Also when Redis is missing or down: the count then lives in memory."""
    limits(RateLimiter({"redis": redis, "memory": None, "dead": dead_redis()}[make]))
    first = [login(client, "/api/auth/login" if i % 2 else "/api/v1/auth/login") for i in range(5)]
    assert [r.status_code for r in first] == [401] * 5
    assert [r.headers["x-ratelimit-remaining"] for r in first] == ["4", "3", "2", "1", "0"]
    r = login(client, Origin="http://localhost:3000")
    assert r.status_code == 429 and 1 <= int(r.headers["retry-after"]) <= 60
    assert "Too many requests" in r.json()["detail"]   # the site shows `detail` to the visitor
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "Retry-After" in r.headers["access-control-expose-headers"]
    assert client.post("/api/auth/register", json={}).status_code == 429   # one count for all of /auth
    assert client.get("/api/treks").status_code == 200
    assert client.get("/api/auth/me").status_code == 401                   # reading is not limited


def test_bookings_have_their_own_limit_and_polling_is_free(client, redis, limits, booking_body, sign_up):
    me = sign_up("asha@example.com")
    limits(RateLimiter(redis))
    for _ in range(6):
        login(client)
    codes, booking = [], None
    for i in range(21):
        r = client.post("/api/bookings", json={**booking_body, "guests": 1}, headers={"Idempotency-Key": f"limit-{i:04}", **me})
        booking = booking or r.json()
        codes.append(r.status_code)
    assert codes == [201] * 3 + [409] * 17 + [429]   # 3 seats, then sold out, then too many requests
    assert {client.get(f"/api/bookings/{booking['id']}", headers=me).status_code for _ in range(30)} == {200}


def test_window_slides(redis):
    """Places come back one by one, 1 s after each request, not all at once."""
    for limiter in (RateLimiter(redis, window_s=1), RateLimiter(None, window_s=1)):
        assert limiter.hit("a", 2).allowed
        time.sleep(0.6)
        assert limiter.hit("a", 2).allowed
        refused = limiter.hit("a", 2)
        assert not refused.allowed and 0.2 < refused.retry_after_s <= 0.41
        time.sleep(0.45)
        assert limiter.hit("a", 2).allowed        # the first request has left the window
        assert not limiter.hit("a", 2).allowed    # the second one hasn't


def test_api_copies_share_one_count_and_parallel_requests_cannot_slip_through(redis):
    copies = [RateLimiter(redis), RateLimiter(redis)]
    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(lambda i: copies[i % 2].hit("a", 5).allowed, range(40)))
    assert results.count(True) == 5
    assert copies[0].hit("b", 5).allowed   # another visitor


def test_hammering_costs_no_redis_commands(redis):
    limiter = RateLimiter(redis)
    for _ in range(6):
        limiter.hit("a", 5)
    before = redis.info("commandstats")["cmdstat_eval"]["calls"]
    assert not any(limiter.hit("a", 5).allowed for _ in range(100))
    assert redis.info("commandstats")["cmdstat_eval"]["calls"] == before


def test_nothing_personal_or_permanent_in_redis(client, redis, limits):
    limits(RateLimiter(redis))
    login(client)
    (key,) = redis.keys()
    assert b"testclient" not in key and 0 < redis.ttl(key) <= 60


def test_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_CLIENTS", 50)
    limiter = RateLimiter(None)
    for i in range(500):
        limiter.hit(f"a{i}", 1)
        limiter.hit(f"a{i}", 1)
    assert len(limiter._times) <= 50 and len(limiter._refused_until) <= 50


def scope(peer, *headers):
    return {"type": "http", "client": (peer, 1), "headers": [(k.lower().encode(), v.encode()) for k, v in headers]}


def test_client_address_cannot_be_invented(monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "X-Forwarded-For")
    # The visitor sent "1.1.1.1"; the load balancer appended the address it really saw.
    assert client_address(scope("10.0.0.1", ("X-Forwarded-For", "1.1.1.1, 203.0.113.9"))) == "203.0.113.9"
    assert client_address(scope("10.0.0.1", ("X-Forwarded-For", "1.1.1.1"), ("X-Forwarded-For", "203.0.113.9"))) == "203.0.113.9"
    assert client_address(scope("10.0.0.1")) == "10.0.0.1"
    monkeypatch.setattr(get_settings(), "client_ip_header", None)
    assert client_address(scope("198.51.100.7", ("X-Forwarded-For", "1.1.1.1"))) == "198.51.100.7"


def test_ipv6_neighbours_count_as_one():
    one, two, else_ = (client_address(scope(a)) for a in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1"))
    assert one == two != else_
    assert client_address(scope("::ffff:203.0.113.9")) == "203.0.113.9"
