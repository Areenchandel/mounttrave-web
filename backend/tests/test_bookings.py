import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Booking, Departure, Job
from app.worker import Worker

URL = "/api/v1/bookings"


def key():
    return str(uuid.uuid4())


def seats(dep_id):
    with SessionLocal() as s:
        return s.get(Departure, dep_id).seats_left


def test_create_booking_pending_with_price(signed_in, booking_body):
    before = seats(booking_body["departure_id"])
    r = signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": key()})
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["status"] == "PENDING" and b["id"].startswith("MT-")
    assert (b["subtotal"], b["tax"], b["total"]) == (49000, 2450, 51450)
    assert b["journey_name"] == "Markha Valley Trek" and b["email"] == "asha@example.com"
    assert seats(booking_body["departure_id"]) == before - 2
    with SessionLocal() as s:  # outbox row written in the same transaction
        assert s.scalar(select(func.count()).select_from(Job)) == 1


def test_idempotent_replay_returns_same_booking(signed_in, booking_body):
    k = key()
    first = signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": k})
    again = signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": k})
    assert first.status_code == 201 and again.status_code == 200
    assert again.headers["Idempotent-Replayed"] == "true"
    assert again.json()["id"] == first.json()["id"]
    assert seats(booking_body["departure_id"]) == 3 - 2  # charged once


def test_same_key_different_body_is_rejected(signed_in, booking_body):
    k = key()
    signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": k})
    r = signed_in.post(URL, json={**booking_body, "guests": 1}, headers={"Idempotency-Key": k})
    assert r.status_code == 422


def test_missing_key_and_bad_body(signed_in, booking_body):
    assert signed_in.post(URL, json=booking_body).status_code == 422
    assert signed_in.post(URL, json={**booking_body, "guests": 0}, headers={"Idempotency-Key": key()}).status_code == 422
    assert signed_in.post(URL, json={**booking_body, "email": "x"}, headers={"Idempotency-Key": key()}).status_code == 422


def test_not_enough_seats_409(signed_in, booking_body):
    r = signed_in.post(URL, json={**booking_body, "guests": 4}, headers={"Idempotency-Key": key()})
    assert r.status_code == 409 and r.json() == {"detail": "Only 3 seats left on this departure"}


def test_unknown_departure_404(signed_in, booking_body):
    r = signed_in.post(URL, json={**booking_body, "departure_id": "nope"}, headers={"Idempotency-Key": key()})
    assert r.status_code == 404


def test_concurrent_buyers_never_oversell(signed_in, booking_body):
    """20 parallel single-seat bookings for a departure with 3 seats: exactly 3 succeed."""
    def book(_):
        return signed_in.post(URL, json={**booking_body, "guests": 1}, headers={"Idempotency-Key": key()}).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(book, range(20)))
    assert codes.count(201) == 3 and codes.count(409) == 17
    assert seats(booking_body["departure_id"]) == 0


def test_concurrent_retries_same_key_create_one_booking(signed_in, booking_body):
    k = key()
    with ThreadPoolExecutor(max_workers=8) as pool:
        resps = list(pool.map(lambda _: signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": k}), range(8)))
    assert sorted(r.status_code for r in resps).count(201) == 1
    assert len({r.json()["id"] for r in resps}) == 1
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(Booking)) == 1


def test_worker_confirms_and_is_idempotent(signed_in, booking_body):
    b = signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": key()}).json()
    w = Worker()
    assert w.run_once(wait_seconds=0) == 1
    got = signed_in.get(f"{URL}/{b['id']}").json()
    assert got["status"] == "CONFIRMED" and got["confirmed_at"]
    # A duplicate delivery is a no-op.
    w.queue.publish("booking.created", {"booking_id": b["id"]})
    assert w.run_once(wait_seconds=0) == 1
    assert signed_in.get(f"{URL}/{b['id']}").json()["confirmed_at"] == got["confirmed_at"]


def test_worker_retries_then_dead_letters(signed_in, booking_body, monkeypatch):
    signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": key()})
    w = Worker()
    monkeypatch.setattr(w.settings, "worker_failure_rate", 1.0)
    w.run_once(wait_seconds=0)
    with SessionLocal() as s:
        job = s.scalars(select(Job)).one()
        assert job.status == "queued" and job.attempts == 1 and "injected" in job.last_error
        job.attempts = w.queue.max_attempts - 1
        job.run_after = func.now()
        s.commit()
    w.run_once(wait_seconds=0)
    with SessionLocal() as s:
        assert s.scalars(select(Job)).one().status == "dead"


def test_cancel_releases_seats(signed_in, sign_up, booking_body):
    b = signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": key()}).json()
    assert signed_in.post(f"{URL}/{b['id']}/cancel", headers=sign_up("other@example.com")).status_code == 404
    r = signed_in.post(f"{URL}/{b['id']}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    assert seats(booking_body["departure_id"]) == 3
    assert signed_in.post(f"{URL}/{b['id']}/cancel").status_code == 409
    Worker().run_once(wait_seconds=0)  # the queued event must not resurrect it
    assert signed_in.get(f"{URL}/{b['id']}").json()["status"] == "CANCELLED"


def test_get_unknown_booking_404(signed_in):
    assert signed_in.get(f"{URL}/MT-NOPE").status_code == 404


def test_addons_are_priced_by_the_server(signed_in, booking_body):
    body = {**booking_body, "addons": ["travel-insurance", "gear-rental", "basecamp-pickup", "gear-rental"]}
    b = signed_in.post(URL, json=body, headers={"Idempotency-Key": key()}).json()
    # 2 guests, 8 days: gear 250*2*8, pickup 900*2, insurance 65*2*8
    assert [(a["slug"], a["amount"]) for a in b["addons"]] == [
        ("gear-rental", 4000), ("basecamp-pickup", 1800), ("travel-insurance", 1040)]
    assert (b["subtotal"], b["tax"], b["total"]) == (55840, 2792, 58632)


def test_unknown_addon_and_client_total_are_rejected(signed_in, booking_body):
    before = seats(booking_body["departure_id"])
    r = signed_in.post(URL, json={**booking_body, "addons": ["helicopter"]}, headers={"Idempotency-Key": key()})
    assert r.status_code == 422 and "helicopter" in r.json()["detail"]
    assert signed_in.post(URL, json={**booking_body, "total": 1}, headers={"Idempotency-Key": key()}).status_code == 422
    assert seats(booking_body["departure_id"]) == before  # nothing held


def test_addons_and_idempotency(signed_in, booking_body):
    k = key()
    a = signed_in.post(URL, json={**booking_body, "addons": ["gear-rental", "travel-insurance"]}, headers={"Idempotency-Key": k})
    b = signed_in.post(URL, json={**booking_body, "addons": ["travel-insurance", "gear-rental"]}, headers={"Idempotency-Key": k})
    assert (a.status_code, b.status_code) == (201, 200) and a.json()["id"] == b.json()["id"]
    assert signed_in.post(URL, json=booking_body, headers={"Idempotency-Key": k}).status_code == 422


def test_hash_is_the_same_with_and_without_an_empty_addon_list(booking_body):
    from app.schemas import BookingCreate
    from app.services.bookings import request_hash
    me = uuid.uuid4()
    assert request_hash(BookingCreate(**booking_body), me) == request_hash(BookingCreate(**booking_body, addons=[]), me)


def test_quiet_embedded_worker_wakes_on_booking(signed_in, booking_body, monkeypatch):
    """The embedded worker stops querying when idle (so Neon can suspend), yet confirms a new booking at once."""
    from app.messaging import get_queue
    queue = get_queue()   # the instance the API publishes to
    w = Worker(queue, embedded=True)
    monkeypatch.setattr(w.settings, "worker_quiet_after_s", 0)
    monkeypatch.setattr(w.settings, "worker_poll_wait_s", 0)
    polls, receive = [], queue.receive
    monkeypatch.setattr(queue, "receive", lambda *a: polls.append(1) or receive(*a))
    t = threading.Thread(target=w.run, daemon=True)
    t.start()
    time.sleep(0.5)
    assert len(polls) <= 2   # one empty poll (two if an earlier test left the wake flag set), then silence

    b = signed_in.post("/api/v1/bookings", json=booking_body, headers={"Idempotency-Key": "quiet-worker-1"}).json()
    deadline = time.monotonic() + 5
    while signed_in.get(f"/api/v1/bookings/{b['id']}").json()["status"] != "CONFIRMED":
        assert time.monotonic() < deadline, "worker never woke up"
        time.sleep(0.05)
    w.stop()
    t.join(5)
    assert not t.is_alive()


def test_healthz_accepts_head(client):
    assert client.head("/healthz").status_code == 200
