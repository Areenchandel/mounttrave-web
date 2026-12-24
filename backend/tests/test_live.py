"""Live updates: who hears what, and what happens when something is missing. Uses a real Redis (database 15)."""
import json
import os
import time

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from starlette.websockets import WebSocketDisconnect

from app import cache as cache_module
from app import live
from app.cache import Cache
from app.config import get_settings
from app.live import CHANNEL, OUTBOX, Connection, Hub, hub, publish
from app.main import app
from app.worker import Worker

REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
SITE = {"origin": "http://localhost:3000"}
DEP = "markha-valley-2027-06-12"


def token(client):
    return client.headers["authorization"].split()[1]


def connect(client, **headers):
    return client.websocket_connect("/ws/treks", headers={**SITE, **headers})


def book(client, body, key="live-booking-1", headers=None):
    r = client.post("/api/bookings", json=body, headers={"Idempotency-Key": key, **(headers or {})})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def register(client):
    """For the tests that start the app themselves."""
    r = client.post("/api/auth/register", json={"name": "Asha", "email": "asha@example.com", "password": "snow-leopard-42"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def nothing_more(ws):
    """Everything sent so far has arrived when this marker does."""
    publish({"type": "ping"})
    assert ws.receive_json() == {"type": "ping"}


def wait_until(check, seconds=5):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.02)


@pytest.fixture
def redis(monkeypatch):
    """The app with Redis switched on, for both publishing and listening."""
    r = Redis.from_url(REDIS_URL)
    monkeypatch.setattr(get_settings(), "redis_url", REDIS_URL)
    monkeypatch.setattr(cache_module, "_cache", Cache(r, ttl_s=60))
    monkeypatch.setattr(cache_module, "_ready", True)
    yield r
    r.flushdb()


# ---- seats: everyone ---------------------------------------------------------

def test_a_booking_changes_the_seats_everyone_sees(signed_in, booking_body):
    before = signed_in.get("/api/treks/markha-valley/availability").json()["departures"][0]
    with connect(signed_in) as a, connect(signed_in) as b:
        book(signed_in, booking_body)
        news = a.receive_json()
        assert news == {"type": "seats", "slug": "markha-valley", "departure_id": DEP,
                        "seats_left": before["seats_left"] - 2, "seats_total": before["seats_total"],
                        "seats_version": before["seats_version"] + 1}
        assert b.receive_json() == news
    after = signed_in.get("/api/treks/markha-valley/availability").json()["departures"][0]
    assert (after["seats_left"], after["seats_version"]) == (news["seats_left"], news["seats_version"])


def test_cancelling_and_an_admin_change_are_news_too(signed_in, booking_body, sign_up):
    admin = sign_up("admin@example.com", admin=True)
    booking = book(signed_in, booking_body)
    with connect(signed_in) as ws:
        signed_in.post(f"/api/bookings/{booking}/cancel")
        cancelled = ws.receive_json()
        signed_in.patch(f"/api/admin/departures/{DEP}", json={"seats_total": 40}, headers=admin)
        changed = ws.receive_json()
        assert cancelled["seats_version"] == 2 and changed["seats_version"] == 3
        assert changed["seats_total"] == 40
        nothing_more(ws)


def test_a_refused_or_repeated_booking_is_no_news(signed_in, booking_body):
    book(signed_in, booking_body)
    with connect(signed_in) as ws:
        again = signed_in.post("/api/bookings", json=booking_body, headers={"Idempotency-Key": "live-booking-1"})
        assert again.status_code == 200
        signed_in.post("/api/bookings", json={**booking_body, "departure_id": "nope"}, headers={"Idempotency-Key": "live-2-xx"})
        nothing_more(ws)


# ---- booking status: only the person who booked --------------------------------

def test_the_owner_sees_pending_become_confirmed_and_nobody_else_does(signed_in, booking_body):
    booking = book(signed_in, booking_body)
    with connect(signed_in) as owner, connect(signed_in) as stranger:
        owner.send_json({"type": "watch", "booking_id": booking, "token": token(signed_in)})
        assert owner.receive_json() == {"type": "booking", "id": booking, "status": "PENDING"}
        assert Worker().run_once(0) == 1
        assert owner.receive_json() == {"type": "booking", "id": booking, "status": "CONFIRMED"}
        nothing_more(stranger)
        nothing_more(owner)


def test_watching_after_the_confirmation_still_gets_it(signed_in, booking_body):
    booking = book(signed_in, booking_body)
    Worker().run_once(0)
    with connect(signed_in) as ws:
        ws.send_json({"type": "watch", "booking_id": booking, "token": token(signed_in)})
        assert ws.receive_json()["status"] == "CONFIRMED"


def test_watching_needs_the_owners_token(client, booking_body, sign_up):
    owner, other = sign_up("owner@example.com"), sign_up("other@example.com")
    booking = book(client, booking_body, headers=owner)
    with connect(client) as ws:
        for wrong in (None, "nonsense", other["Authorization"].split()[1]):
            ws.send_json({"type": "watch", "booking_id": booking, "token": wrong})
        ws.send_json({"type": "watch", "booking_id": "MT-NOTHING"})
        ws.send_json({"type": "watch", "booking_id": booking, "token": owner["Authorization"].split()[1]})
        assert ws.receive_json() == {"type": "booking", "id": booking, "status": "PENDING"}   # one answer, not five
        nothing_more(ws)


def test_news_during_the_permission_check_is_held_back():
    h, c = Hub(), Connection("x")
    h.connections.add(c)
    c.checking["MT-1"] = None
    h.deliver({"type": "booking", "id": "MT-1", "status": "CONFIRMED"})
    assert c.outbox.empty()                      # not allowed yet
    h.watch(c, "MT-1", "PENDING")                # allowed, but what the database said is old by now
    assert json.loads(c.outbox.get_nowait())["status"] == "CONFIRMED"


# ---- several containers ----------------------------------------------------------

def test_news_from_another_container_arrives_through_redis(client, redis):
    with TestClient(app) as c, connect(c) as ws:
        wait_until(lambda: hub.redis_state == "ok")
        event = {"type": "seats", "slug": "x", "departure_id": "x-1", "seats_left": 3, "seats_total": 9, "seats_version": 7}
        redis.publish(CHANNEL, "not json")       # must not end the subscription
        redis.publish(CHANNEL, json.dumps({"from": "another container", "event": event}))
        assert ws.receive_json() == event


def test_own_news_is_shown_once_and_sent_to_the_others(redis, booking_body):
    with TestClient(app) as c, connect(c) as ws, redis.pubsub(ignore_subscribe_messages=True) as other:
        wait_until(lambda: hub.redis_state == "ok")
        other.subscribe(CHANNEL)
        other.get_message(timeout=1)
        book(c, booking_body, headers=register(c))
        assert ws.receive_json()["type"] == "seats"
        sent = other.get_message(timeout=2)
        assert json.loads(sent["data"])["event"]["seats_version"] == 1
        for private in (booking_body["lead_name"], booking_body["email"], booking_body["phone"]):
            assert private not in sent["data"].decode()
        time.sleep(0.2)                          # time for our own message to come back
        nothing_more(ws)


def test_after_a_lost_redis_connection_browsers_are_told_to_load_again(redis):
    with TestClient(app) as c, connect(c) as ws:
        wait_until(lambda: hub.redis_state == "ok")
        redis.client_kill_filter(_type="pubsub")
        assert ws.receive_json() == {"type": "resync"}
        assert hub.redis_state == "ok"


def test_works_in_one_container_while_redis_is_down(monkeypatch, booking_body):
    monkeypatch.setattr(get_settings(), "redis_url", "redis://127.0.0.1:1/0")
    with TestClient(app) as c, connect(c) as ws:
        book(c, booking_body, headers=register(c))
        assert ws.receive_json()["type"] == "seats"
        assert c.get("/healthz").status_code == 200


# ---- limits ------------------------------------------------------------------------

@pytest.mark.parametrize("origin", ["https://evil.example", "https://mounttrave.vercel.app.evil.example", "null", ""])
def test_other_websites_are_refused(client, origin):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws/treks", headers={"origin": origin}):
        pass
    assert not hub.connections


def test_preview_sites_are_allowed_and_a_missing_origin_is_not(client):
    with connect(client, origin="https://mounttrave-git-x.vercel.app"):
        pass
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws/treks"):
        pass


@pytest.mark.parametrize("setting", ["ws_max_connections", "ws_max_per_client"])
def test_connection_limits(client, monkeypatch, setting):
    monkeypatch.setattr(get_settings(), setting, 1)
    with connect(client):
        with pytest.raises(WebSocketDisconnect), connect(client):
            pass
    wait_until(lambda: not hub.connections)
    with connect(client):                        # the place is free again
        pass


@pytest.mark.parametrize("message", ["hello", "{}", '{"type":"watch"}', '{"type":"publish","booking_id":"x"}',
                                     json.dumps({"type": "watch", "booking_id": "x" * 17})])
def test_anything_but_a_watch_message_ends_the_connection(client, message):
    with connect(client) as ws:
        ws.send_text(message)
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 1008


def test_a_visitor_who_cannot_keep_up_is_dropped():
    c = Connection("x")
    for _ in range(OUTBOX):
        c.send("{}")
    assert not c.kicked.is_set()
    c.send("{}")
    assert c.kicked.is_set()


def test_heartbeat_and_status_page(client, monkeypatch):
    monkeypatch.setattr(live, "HEARTBEAT_S", 0.05)
    with TestClient(app) as c, connect(c) as ws:
        assert ws.receive_json() == {"type": "ping"}
        from app.services.status import collect
        assert collect()["live"] == {"connections": 1, "redis": "off"}
