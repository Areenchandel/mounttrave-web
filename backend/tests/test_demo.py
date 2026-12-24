"""The public demo accounts work, and can't spoil the site for the next visitor."""
import uuid

import pytest
from sqlalchemy import func, select

from app import demo
from app.config import Settings
from app.db import SessionLocal
from app.models import Departure, User
from app.seed import seed

BOOKINGS = "/api/bookings"
DEPARTURE = "markha-valley-2027-06-12"   # 12 seats, 3 left
SEATS = f"/api/admin/departures/{DEPARTURE}"


@pytest.fixture
def login(client):
    seed()

    def _login(email):
        r = client.post("/api/auth/login", json={"email": email, "password": demo.PASSWORD})
        assert r.status_code == 200 and r.json()["user"]["is_demo"]
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _login


def book(client, body, headers):
    r = client.post(BOOKINGS, json={**body, "guests": 1}, headers={"Idempotency-Key": str(uuid.uuid4()), **headers})
    assert r.status_code == 201, r.text
    return r.json()


def seats_left():
    with SessionLocal() as s:
        return s.get(Departure, DEPARTURE).seats_left


def test_roles_and_every_start_puts_the_accounts_back_in_order(client, login):
    assert client.get("/api/auth/me", headers=login(demo.USER_EMAIL)).json()["role"] == "USER"
    with SessionLocal.begin() as s:
        s.scalars(select(User).where(User.email == demo.ADMIN_EMAIL)).one().role = "USER"
    seed()
    assert client.get("/api/auth/me", headers=login(demo.ADMIN_EMAIL)).json()["role"] == "ADMIN"
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(User)) == 2


def test_demo_admin_changes_seats_but_can_neither_close_a_trek_nor_flood_it(client, login, sign_up):
    admin = login(demo.ADMIN_EMAIL)
    ok = client.patch(SEATS, json={"seats_total": 15}, headers=admin)   # 9 sold
    assert ok.status_code == 200 and ok.json()["seats_left"] == 6
    for total in (9, 30):
        assert client.patch(SEATS, json={"seats_total": total}, headers=admin).status_code == 403
    assert client.patch(SEATS, json={"seats_total": 30}, headers=sign_up("boss@example.com", admin=True)).status_code == 200


def test_demo_admin_cannot_change_treks_or_open_bookings(client, login, booking_body, sign_up):
    admin, owner = login(demo.ADMIN_EMAIL), sign_up("asha@example.com")
    url = f"{BOOKINGS}/{book(client, booking_body, owner)['id']}"
    assert client.get(url, headers=admin).status_code == client.post(f"{url}/cancel", headers=admin).status_code == 404
    for method, path, body in (("PATCH", "treks/markha-valley", {"price": 1}), ("POST", "treks", {}),
                               ("POST", "treks/markha-valley/departures", {"date": "2099-01-01", "seats_total": 5})):
        assert client.request(method, f"/api/admin/{path}", json=body, headers=admin).status_code == 403


def test_demo_bookings_hold_no_real_contact_details_and_give_their_seats_back(client, login, booking_body):
    user, admin = login(demo.USER_EMAIL), login(demo.ADMIN_EMAIL)
    client.patch(SEATS, json={"seats_total": 19}, headers=admin)   # 10 left
    made = [book(client, booking_body, user) for _ in range(5)]
    assert all(b[k] == v for b in made for k, v in demo.CONTACT.items())
    assert seats_left() == 10 - demo.MAX_BOOKINGS
    items = client.get(BOOKINGS, headers=user).json()["items"]
    assert [b["status"] for b in items] == ["PENDING"] * 3 + ["CANCELLED"] * 2


@pytest.mark.parametrize("url,expected", [
    ("postgresql://u:p@db.x.ap-south-1.rds.amazonaws.com:5432/mounttrave", "?sslmode=require"),
    ("postgres://u:p@db.x.ap-south-1.rds.amazonaws.com/mounttrave?connect_timeout=5", "&sslmode=require"),
    ("postgresql://u:p@db.x.ap-south-1.rds.amazonaws.com/mounttrave?sslmode=verify-full", "?sslmode=verify-full"),
    ("postgresql://u:p@localhost/mounttrave", "/mounttrave")])
def test_an_rds_address_always_gets_ssl(url, expected):
    url = Settings(database_url=url).database_url
    assert url.startswith("postgresql+psycopg://") and url.endswith(expected)
