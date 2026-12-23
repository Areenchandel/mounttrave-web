"""Who may do what: guest, USER and ADMIN."""
import json
import threading
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.make_admin import set_role
from app.models import Booking, Departure, Journey
from app.seed import seed

BOOKINGS = "/api/bookings"
DEPARTURE = "markha-valley-2027-06-12"   # 12 seats, 3 left
SEATS = f"/api/admin/departures/{DEPARTURE}"
TREK = {"slug": "rupin-pass", "name": "Rupin Pass Trek", "destination": "shimla", "difficulty": "Challenging", "days": 8,
        "max_altitude_m": 4650, "price": 18500, "group_size": 14, "seasons": ["Summer"],
        "summary": "Waterfalls, hanging villages and a steep snow gully.",
        "photo": {"src": "https://images.unsplash.com/photo-1", "alt": "A snowy pass"}}


def book(client, body, headers=None, key=None, **changes):
    return client.post(BOOKINGS, json={**body, "guests": 1, **changes},
                       headers={"Idempotency-Key": key or str(uuid.uuid4()), **(headers or {})})


@pytest.fixture
def user(sign_up):
    return sign_up("asha@example.com")


@pytest.fixture
def other(sign_up):
    return sign_up("ravi@example.com")


@pytest.fixture
def admin(sign_up):
    return sign_up("boss@example.com", admin=True)


# ---- every admin route is closed ---------------------------------------------
def admin_routes():
    paths = app.openapi()["paths"]
    return [(m.upper(), p) for p, methods in paths.items() for m in methods if "/admin" in p]


def test_there_are_admin_routes():
    assert len(admin_routes()) == 4


@pytest.mark.parametrize("method,path", admin_routes())
def test_admin_routes_refuse_guests_and_users(client, user, method, path):
    for address in (path, path.replace("/api/v1", "/api")):
        assert client.request(method, address, json={}).status_code == 401
        assert client.request(method, address, json={}, headers=user).status_code == 403


def test_taking_admin_away_works_at_once(client, admin):
    assert client.patch(SEATS, json={"seats_total": 13}, headers=admin).status_code == 200
    assert set_role("BOSS@example.com", "USER")
    assert client.patch(SEATS, json={"seats_total": 14}, headers=admin).status_code == 403   # same token
    assert not set_role("nobody@example.com", "ADMIN")


# ---- bookings belong to people -----------------------------------------------
def test_history_shows_only_my_bookings_newest_first(client, booking_body, user, other):
    mine = [book(client, booking_body, user).json()["id"] for _ in range(2)]
    guest = book(client, booking_body)   # same email address, but nobody proved it is theirs
    assert guest.status_code == 201
    page = client.get(BOOKINGS, headers=user).json()
    assert [b["id"] for b in page["items"]] == mine[::-1] and page["total"] == 2
    assert page["items"][0] == client.get(f"{BOOKINGS}/{mine[1]}", headers=user).json()
    second = client.get(BOOKINGS, params={"limit": 1, "offset": 1}, headers=user).json()
    assert [b["id"] for b in second["items"]] == mine[:1] and second["total"] == 2
    assert client.get(BOOKINGS, headers=other).json() == {"items": [], "total": 0}
    assert client.get(BOOKINGS).status_code == 401


def test_only_owner_and_admin_see_and_cancel_an_owned_booking(client, booking_body, user, other, admin):
    first, second = (f"{BOOKINGS}/{book(client, booking_body, user).json()['id']}" for _ in range(2))
    for headers in ({}, other):
        assert client.get(first, headers=headers).status_code == 404
        # Knowing the email is enough for guest bookings only.
        assert client.post(f"{first}/cancel", json={"email": booking_body["email"]}, headers=headers).status_code == 404
    assert client.get(first, headers=user).status_code == client.get(first, headers=admin).status_code == 200
    assert client.post(f"{first}/cancel", headers=user).json()["status"] == "CANCELLED"
    assert client.post(f"{second}/cancel", headers=admin).json()["status"] == "CANCELLED"


def test_guest_bookings_work_as_before(client, booking_body, user):
    url = f"{BOOKINGS}/{book(client, booking_body).json()['id']}"
    assert client.get(url).status_code == 200
    assert client.post(f"{url}/cancel", headers=user).status_code == 404
    assert client.post(f"{url}/cancel").status_code == 404
    assert client.post(f"{url}/cancel", json={"email": booking_body["email"]}).status_code == 200


def test_a_bad_token_is_not_treated_as_a_guest(client, booking_body):
    assert book(client, booking_body, {"Authorization": "Bearer expired"}).status_code == 401
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(Booking)) == 0


def test_idempotency_key_never_shows_a_booking_to_someone_else(client, booking_body, user, other):
    first = book(client, booking_body, user, key="shared-key-1")
    again = book(client, booking_body, user, key="shared-key-1")
    assert (first.status_code, again.status_code) == (201, 200) and again.json() == first.json()
    assert again.headers["idempotent-replayed"] == "true"
    for headers in (other, {}):
        r = book(client, booking_body, headers, key="shared-key-1")
        assert r.status_code == 422 and "id" not in r.json()
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(Booking)) == 1
        assert s.get(Departure, DEPARTURE).seats_left == 2


def test_the_database_itself_refuses_a_second_use_of_a_key():
    from sqlalchemy import inspect
    from app.db import engine
    assert inspect(engine).get_pk_constraint("idempotency_keys")["constrained_columns"] == ["key"]


# ---- treks ---------------------------------------------------------------------
def test_new_trek_can_be_booked(client, booking_body, admin):
    r = client.post("/api/admin/treks", json=TREK, headers=admin)
    assert r.status_code == 201 and r.json()["reviews"] == 0 and r.json()["departures"] == []
    assert client.post("/api/admin/treks", json=TREK, headers=admin).status_code == 409
    assert "rupin-pass" in [t["slug"] for t in client.get("/api/treks", params={"region": "Himachal"}).json()["items"]]
    url = "/api/admin/treks/rupin-pass/departures"
    dep = client.post(url, json={"date": "2099-05-10", "seats_total": 14}, headers=admin)
    assert dep.status_code == 201 and dep.json()["seats_left"] == 14
    assert client.post(url, json={"date": "2099-05-10", "seats_total": 9}, headers=admin).status_code == 409
    assert client.post(url, json={"date": "2020-05-10", "seats_total": 9}, headers=admin).status_code == 422
    b = book(client, booking_body, journey_slug="rupin-pass", departure_id=dep.json()["id"])
    assert b.status_code == 201 and b.json()["subtotal"] == 18500


@pytest.mark.parametrize("bad", [
    {"price": 0}, {"difficulty": "Hard"}, {"slug": "Not A Slug"}, {"destination": "atlantis"}, {"rating": 5},
    {"photo": {"src": "https://elsewhere.example/a.jpg", "alt": "x"}}, {"summary": None}, {"seasons": ["Autumn"]}])
def test_bad_trek_is_refused(client, admin, bad):
    assert client.post("/api/admin/treks", json={**TREK, **bad}, headers=admin).status_code == 422


def test_trek_update_changes_only_what_was_sent(client, admin):
    before = client.get("/api/treks/markha-valley").json()
    r = client.patch("/api/admin/treks/markha-valley", json={"price": 26000, "effort": None}, headers=admin)
    assert r.status_code == 200 and r.json() == {**before, "price": 26000, "effort": None}
    assert client.get("/api/treks/markha-valley").json() == r.json()
    for bad in ({}, {"price": None}, {"slug": "new-slug"}, {"destination": "atlantis"}):
        assert client.patch("/api/admin/treks/markha-valley", json=bad, headers=admin).status_code == 422
    assert client.patch("/api/admin/treks/nope", json={"price": 1}, headers=admin).status_code == 404


def test_admin_changes_survive_a_restart(client, admin):
    """The seed runs at every start on Render. It must refresh the other treks and keep this one."""
    client.patch("/api/admin/treks/markha-valley", json={"price": 26000}, headers=admin)
    client.patch(SEATS, json={"seats_total": 20}, headers=admin)
    with SessionLocal.begin() as s:
        s.get(Journey, "hampta-pass").price = 1
    seed()
    data = json.loads((Path(__file__).parents[1] / "app/seed_data.json").read_text(encoding="utf-8"))
    hampta = next(j["price"] for j in data["journeys"] if j["slug"] == "hampta-pass")
    with SessionLocal() as s:
        assert s.get(Journey, "markha-valley").price == 26000 and s.get(Journey, "hampta-pass").price == hampta
        assert s.get(Departure, DEPARTURE).seats_total == 20


# ---- seats -----------------------------------------------------------------------
def test_seat_changes_keep_sold_seats(client, booking_body, admin):
    book(client, booking_body)   # 12 seats: 9 sold in the demo data + this one
    r = client.patch(SEATS, json={"seats_total": 15}, headers=admin)
    assert r.status_code == 200 and (r.json()["seats_total"], r.json()["seats_left"]) == (15, 5)
    assert client.patch(SEATS, json={"seats_total": 10}, headers=admin).json()["seats_left"] == 0
    too_small = client.patch(SEATS, json={"seats_total": 9}, headers=admin)
    assert too_small.status_code == 409 and "10 seats are already sold" in too_small.json()["detail"]
    assert client.patch(SEATS, json={"seats_total": 0}, headers=admin).status_code == 422
    assert client.patch("/api/admin/departures/nope", json={"seats_total": 5}, headers=admin).status_code == 404


def test_seat_change_during_a_booking_loses_neither(client, booking_body, admin):
    """The admin's request waits for the lock that a booking holds, then counts that booking as sold."""
    result = {}
    with SessionLocal() as booking:
        dep = booking.scalars(select(Departure).where(Departure.id == DEPARTURE).with_for_update()).one()
        dep.seats_left -= 2
        booking.flush()
        t = threading.Thread(target=lambda: result.update(
            client.patch(SEATS, json={"seats_total": 20}, headers=admin).json()))
        t.start()
        t.join(0.5)
        assert t.is_alive() and not result
        booking.commit()
        t.join(5)
    assert (result["seats_total"], result["seats_left"]) == (20, 20 - 9 - 2)


def test_admin_changes_clear_the_cache(client, admin, monkeypatch):
    cleared = []
    monkeypatch.setattr("app.services.admin.clear_catalog", lambda: cleared.append(1))
    client.patch(SEATS, json={"seats_total": 14}, headers=admin)
    client.patch("/api/admin/treks/markha-valley", json={"price": 26000}, headers=admin)
    client.post("/api/admin/treks", json=TREK, headers=admin)
    client.post("/api/admin/treks/rupin-pass/departures", json={"date": "2099-05-10", "seats_total": 4}, headers=admin)
    assert len(cleared) == 4
