"""The cache must never show wrong seats for long, and never be needed. Uses a real Redis (database 15)."""
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app import cache as cache_module
from app.cache import GENERATION, HASH, Cache
from app.services import catalog

URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
LIST, DETAIL = "/api/v1/journeys", "/api/v1/journeys/markha-valley"


def use(monkeypatch, cache):
    monkeypatch.setattr(cache_module, "_cache", cache)
    monkeypatch.setattr(cache_module, "_ready", True)
    return cache


@pytest.fixture
def redis():
    r = Redis.from_url(URL)
    r.flushdb()
    yield r
    r.flushdb()


@pytest.fixture
def cache(redis, monkeypatch):
    return use(monkeypatch, Cache(redis, ttl_s=60))


@pytest.fixture
def dead_cache(monkeypatch):
    client = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, retry=Retry(NoBackoff(), 1))
    return use(monkeypatch, Cache(client, ttl_s=60))


def seats(client, path=LIST, dep="markha-valley-2027-06-12"):
    body = client.get(path).json()
    deps = body["departures"] if "departures" in body else [d for j in body["items"] for d in j["departures"]]
    return next(d["seats_left"] for d in deps if d["id"] == dep)


def book(client, body, key, **changes):
    return client.post("/api/v1/bookings", json={**body, **changes}, headers={"Idempotency-Key": key})


@pytest.mark.parametrize("path", [LIST, DETAIL, "/api/v1/destinations", "/api/v1/experiences", "/api/v1/addons",
                                  "/api/v1/treks?month=6&guests=4&difficulty=Hard"])
def test_hit_is_identical_to_the_database_answer(client, cache, path):
    first, second = client.get(path), client.get(path)
    assert (first.headers["x-cache"], second.headers["x-cache"]) == ("MISS", "HIT")
    assert first.content == second.content
    assert first.headers.get("cache-control") == second.headers.get("cache-control")
    assert second.headers["content-type"] == "application/json"


def test_different_filters_do_not_share_an_answer(client, cache):
    everything, treks = client.get(LIST), client.get("/api/v1/treks")
    cheap = client.get("/api/v1/treks", params={"sort": "price_asc"})
    assert {r.headers["x-cache"] for r in (everything, treks, cheap)} == {"MISS"}
    assert everything.json()["total"] == treks.json()["total"] + 1
    assert client.get("/api/treks").headers["x-cache"] == "HIT"   # same question, older address


def test_booking_and_cancelling_update_cached_seats_at_once(signed_in, cache, booking_body):
    before = seats(signed_in)
    assert seats(signed_in, DETAIL) == before
    b = book(signed_in, booking_body, "cache-book-1").json()
    assert seats(signed_in) == seats(signed_in, DETAIL) == before - 2
    signed_in.post(f"/api/v1/bookings/{b['id']}/cancel")
    assert seats(signed_in) == seats(signed_in, DETAIL) == before


def test_answer_read_before_a_booking_is_not_stored_after_it(signed_in, cache, booking_body, monkeypatch):
    """The race: list read from the database, then a booking commits, then the old list reaches Redis."""
    before, real, booked = seats(signed_in), catalog.search_journeys, []
    cache.clear()

    def slow_read(*args, **kwargs):
        out = real(*args, **kwargs)
        if not booked:
            booked.append(book(signed_in, booking_body, "cache-race-1").status_code)
        return out
    monkeypatch.setattr(catalog, "search_journeys", slow_read)
    assert seats(signed_in) == before and booked == [201]   # this visitor asked before the booking
    assert seats(signed_in) == before - 2                   # nobody after it gets the old answer


def test_stale_cache_cannot_oversell(signed_in, cache, booking_body, monkeypatch):
    left = seats(signed_in)
    monkeypatch.setattr(cache, "clear", lambda: False)   # every clear is lost
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda i: book(signed_in, booking_body, f"cache-over-{i:03}", guests=1).status_code,
                              range(left + 5)))
    assert codes.count(201) == left and codes.count(409) == 5
    assert seats(signed_in) == left                          # the cached list is stale here...
    assert seats(signed_in, "/api/v1/treks/markha-valley/availability") == 0   # ...the booking screen never is


def test_entries_expire_and_are_limited(client, cache, redis, monkeypatch):
    client.get(LIST)
    assert 0 < redis.ttl(HASH) <= 60
    monkeypatch.setattr(cache_module, "MAX_ENTRIES", 2)
    for price in range(1, 6):
        assert client.get(LIST, params={"max_price": price}).status_code == 200
    assert redis.hlen(HASH) == 2


def test_missing_journey_is_not_cached(client, cache, redis):
    assert client.get("/api/v1/journeys/nope").status_code == 404
    assert redis.hlen(HASH) == 0


def test_site_works_while_redis_is_down(signed_in, dead_cache, booking_body):
    r = signed_in.get(LIST)
    assert r.status_code == 200 and r.headers["x-cache"] == "OFF"
    assert book(signed_in, booking_body, "cache-down-1").status_code == 201
    assert signed_in.get("/readyz").status_code == 200
    start = time.perf_counter()
    signed_in.get(LIST)
    assert time.perf_counter() - start < 0.2   # Redis is left alone after a failure, so nobody waits for it


def test_booking_made_while_redis_was_down_shows_when_it_returns(signed_in, cache, redis, booking_body):
    before = seats(signed_in)
    cache._down_until = time.monotonic() + 60
    book(signed_in, booking_body, "cache-back-1")
    assert redis.hlen(HASH) == 1   # the old list is still in Redis
    cache._down_until = 0
    assert seats(signed_in) == before - 2


def test_status_reports_the_cache(client, cache, monkeypatch):
    from app.api.routes import status as status_route
    monkeypatch.setattr(status_route, "_cached", None)
    client.get(LIST)
    client.get(LIST)
    body = client.get("/api/v1/status").json()
    assert body["cache"] == {"state": "ok", "hits": 1, "misses": 1} and body["status"] == "ok"


def test_bad_redis_url_means_no_cache(monkeypatch, caplog):
    from app.config import Settings
    monkeypatch.setattr(cache_module, "_ready", False)
    monkeypatch.setattr(cache_module, "_cache", None)
    monkeypatch.setattr(cache_module, "get_settings", lambda: Settings(redis_url="https://x:secret@y.upstash.io"))
    assert cache_module.get_cache() is None
    assert "secret" not in caplog.text


def test_generation_survives_clears(cache, redis):
    cache.clear()
    cache.clear()
    assert redis.get(GENERATION) == b"2" and redis.ttl(GENERATION) == -1
