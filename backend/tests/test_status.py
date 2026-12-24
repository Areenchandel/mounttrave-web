import pytest

from app.api.routes import status as status_route
from app.messaging import get_queue
from app.metrics import RequestStats, percentile
from app.metrics import requests as request_stats
from app.worker import Worker

URL = "/api/v1/status"


@pytest.fixture(autouse=True)
def no_cache(monkeypatch):
    monkeypatch.setattr(status_route, "_cached", None)
    monkeypatch.setattr(status_route, "CACHE_S", -1)


def test_percentile_is_an_observed_value():
    assert percentile([], 95) is None
    assert percentile([7.0], 95) == 7.0
    assert percentile([float(i) for i in range(1, 101)], 95) == 95.0


def test_request_stats_window_and_errors():
    s = RequestStats(window=3)
    for ms, code in [(999, 500), (10, 200), (20, 404), (30, 503)]:
        s.record(ms, code)
    assert s.snapshot() == {"count": 3, "errors": 1, "p50_ms": 20, "p95_ms": 30}


def test_status_reports_components_and_real_confirmation_time(signed_in, booking_body):
    body = signed_in.get(URL).json()
    assert body["status"] == "ok"
    assert body["components"]["database"]["latency_ms"] >= 0
    assert body["components"]["queue"] == {"status": "ok", "backend": "postgres", "waiting": 0, "dead": 0,
                                           "oldest_waiting_s": None}
    assert body["components"]["worker"] == {"status": "unknown", "state": "separate"}
    assert body["confirmation"] == {"count": 0, "p50_s": None, "p95_s": None}   # no bookings: no invented number

    signed_in.post("/api/v1/bookings", json=booking_body, headers={"Idempotency-Key": "status-page-1"})
    assert signed_in.get(URL).json()["components"]["queue"]["waiting"] == 1
    Worker().run_once(0)
    body = signed_in.get(URL).json()
    assert body["components"]["queue"]["waiting"] == 0
    assert body["confirmation"]["count"] == 1 and body["confirmation"]["p95_s"] >= 0


def test_probes_are_not_measured(client):
    before = len(request_stats._samples)
    for path in ("/healthz", "/readyz", URL):
        client.get(path)
    assert len(request_stats._samples) == before
    client.get("/api/v1/addons")
    assert len(request_stats._samples) == before + 1


def test_stuck_queue_is_degraded(signed_in, booking_body):
    from sqlalchemy import text

    from app.db import SessionLocal
    signed_in.post("/api/v1/bookings", json=booking_body, headers={"Idempotency-Key": "status-page-2"})
    with SessionLocal.begin() as s:
        s.execute(text("UPDATE jobs SET run_after = now() - interval '10 minutes'"))
    body = signed_in.get(URL).json()
    assert body["status"] == "degraded" and body["components"]["queue"]["status"] == "degraded"


def test_failure_is_reported_without_leaking_details(client, monkeypatch):
    def boom():
        raise RuntimeError("password=secret")
    monkeypatch.setattr(get_queue(), "stats", boom)
    r = client.get(URL)
    assert r.status_code == 200 and r.json()["status"] == "down"
    assert r.json()["components"]["queue"]["status"] == "down" and "secret" not in r.text


def test_embedded_worker_health():
    from types import SimpleNamespace as NS

    from app.services.status import _worker
    alive, dead = NS(is_alive=lambda: True), NS(is_alive=lambda: False)
    assert _worker(NS(state="idle"), alive)["status"] == "ok"
    assert _worker(NS(state="failing"), alive)["status"] == "degraded"
    assert _worker(NS(state="polling"), dead) == {"status": "down", "state": "stopped"}


def test_visitors_share_one_check(client, monkeypatch):
    monkeypatch.setattr(status_route, "CACHE_S", 30)
    assert client.get(URL).json()["checked_at"] == client.get(URL).json()["checked_at"]


def test_sqs_stats_counts_visible_and_in_flight():
    from types import SimpleNamespace as NS

    from app.messaging.sqs_queue import SqsQueue
    q = SqsQueue("http://localhost/q", "ap-south-1")
    q.client = NS(get_queue_attributes=lambda **_: {"Attributes": {
        "ApproximateNumberOfMessages": "2", "ApproximateNumberOfMessagesNotVisible": "1"}})
    assert q.stats().waiting == 3 and q.stats().dead is None
