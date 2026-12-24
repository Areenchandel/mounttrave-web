"""Continue with Google, with our own key pair in place of Google's."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app import google
from app.config import get_settings
from app.db import SessionLocal
from app.models import RefreshToken, User

CLIENT_ID = "mounttrave.apps.googleusercontent.com"
GOOGLES_KEY, OTHER_KEY = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
EMAIL = "asha@gmail.com"


@pytest.fixture(autouse=True)
def fake_google(monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", CLIENT_ID)
    monkeypatch.setattr(google._keys, "get_signing_key_from_jwt", lambda _: SimpleNamespace(key=GOOGLES_KEY.public_key()))


def credential(key=GOOGLES_KEY, **changes):
    now = datetime.now(timezone.utc)
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "g-1", "email": EMAIL, "email_verified": True,
              "name": "Asha Rao", "iat": now, "exp": now + timedelta(hours=1), **changes}
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm="RS256")


def enter(client, **changes):
    return client.post("/api/auth/google", json={"credential": credential(**changes)})


def user():
    with SessionLocal() as s:
        return s.scalars(select(User)).one()


def test_first_login_saves_a_user_and_the_next_one_finds_it(client):
    first = enter(client)
    assert first.status_code == 200 and first.json()["user"]["role"] == "USER"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {first.json()['access_token']}"}).json()
    assert (me["name"], me["email"]) == ("Asha Rao", EMAIL)
    again = enter(client, email="new-address@gmail.com")   # Google's id counts, the email may change
    assert again.json()["user"] == first.json()["user"]
    assert user().password_hash is None and user().google_id == "g-1"


@pytest.mark.parametrize("bad", [
    {"key": OTHER_KEY}, {"aud": "another-site"}, {"aud": None}, {"iss": "https://evil.example"}, {"sub": None}, {"email": None},
    {"email_verified": False}, {"email_verified": "true"}, {"exp": datetime(2026, 1, 1, tzinfo=timezone.utc)}])
def test_other_tokens_are_refused(client, bad):
    assert enter(client, **bad).status_code == 401
    with SessionLocal() as s:
        assert s.scalar(select(User.id)) is None


def test_our_own_token_and_nonsense_are_refused(client):
    ours = enter(client).json()["access_token"]
    for wrong in (ours, "x" * 50, jwt.encode({"sub": "g-1"}, None, algorithm="none")):
        assert client.post("/api/auth/google", json={"credential": wrong}).status_code == 401


def test_the_mailbox_owner_takes_over_a_password_account_and_keeps_its_role(client, sign_up):
    sign_up(EMAIL, admin=True)
    r = enter(client)
    assert r.status_code == 200 and r.json()["user"]["role"] == "ADMIN"
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": "snow-leopard-42"}).status_code == 401
    with SessionLocal() as s:
        assert len(s.scalars(select(RefreshToken)).all()) == 1   # only the new session


def test_a_google_account_with_another_mailbox_does_not_take_over(client, sign_up):
    sign_up("asha@company.example.com")
    assert enter(client, email="asha@company.example.com").status_code == 409
    assert user().google_id is None
    assert enter(client, email="asha@company.example.com", hd="company.example.com").status_code == 200


def test_a_second_google_account_does_not_take_over(client):
    enter(client)
    assert enter(client, sub="g-2").status_code == 409


def test_off_without_a_client_id_and_503_when_google_is_down(client, monkeypatch):
    def down(_):
        raise jwt.PyJWKClientConnectionError("no network")
    monkeypatch.setattr(google._keys, "get_signing_key_from_jwt", down)
    assert enter(client).status_code == 503
    monkeypatch.setattr(get_settings(), "google_client_id", None)
    assert enter(client).json()["detail"] == "Google sign-in is not set up on this server"
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": "x"}).status_code == 401
