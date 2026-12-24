import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select, update

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.models import RefreshToken, User
from app.security import ISSUER

EMAIL, PASSWORD = "asha@example.com", "snow-leopard-42"
ME = "/api/auth/me"


def register(client, **changes):
    return client.post("/api/auth/register", json={"name": "Asha Rao", "email": EMAIL, "password": PASSWORD, **changes})


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def refresh(client, token):
    return client.post("/api/auth/refresh", json={"refresh_token": token})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_login_me(client):
    r = register(client, email="Asha@Example.com")
    assert r.status_code == 201 and r.headers["cache-control"] == "no-store"
    assert r.json()["user"]["role"] == "USER" and r.json()["user"]["email"] == EMAIL
    signed_in = login(client, email="ASHA@example.com")
    assert signed_in.status_code == 200 and signed_in.json()["expires_in"] == 86400
    me = client.get(ME, headers=bearer(signed_in.json()["access_token"]))
    assert me.json() == r.json()["user"]
    assert client.get("/api/v1/auth/me", headers=bearer(r.json()["access_token"])).status_code == 200


def test_only_hashes_are_stored(client):
    body = register(client).json()
    with SessionLocal() as s:
        stored = s.scalars(select(User)).one().password_hash
        assert stored.startswith("$2b$") and PASSWORD not in stored
        assert s.scalars(select(RefreshToken)).one().token_hash != body["refresh_token"]
    assert "password" not in str(body)


def test_an_account_from_the_argon2_days_still_works_and_moves_to_bcrypt(client):
    register(client)
    with SessionLocal.begin() as s:
        s.scalars(select(User)).one().password_hash = PasswordHasher().hash(PASSWORD)
    assert login(client, password="wrong-password").status_code == 401
    assert login(client).status_code == 200
    with SessionLocal() as s:
        assert s.scalars(select(User)).one().password_hash.startswith("$2b$")
    assert login(client).status_code == 200


def test_same_email_twice_is_refused_even_at_the_same_moment(client):
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: register(client).status_code, range(4)))
    assert sorted(codes) == [201, 409, 409, 409]
    assert register(client, email="ASHA@example.com").status_code == 409


@pytest.mark.parametrize("bad", [{"password": "short"}, {"password": "x" * 73}, {"password": "é" * 40}, {"email": "nope"}, {"name": " a "},
                                 {"role": "ADMIN"}])
def test_bad_registration(client, bad):
    assert register(client, **bad).status_code == 422
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(User)) == 0


def test_wrong_password_and_unknown_email_get_the_same_answer(client):
    register(client)
    wrong, unknown = login(client, password="not-the-password"), login(client, email="who@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Wrong email or password"}


def forged(user_id, secret=None, algorithm="HS256", **changes):
    now = datetime.now(timezone.utc)
    claims = {"sub": user_id, "iss": ISSUER, "iat": now, "exp": now + timedelta(minutes=5), **changes}
    return jwt.encode({k: v for k, v in claims.items() if v is not None},
                      get_settings().jwt_secret if secret is None else secret, algorithm=algorithm)


def test_forged_and_expired_tokens_are_refused(client):
    uid = register(client).json()["user"]["id"]
    assert client.get(ME, headers=bearer(forged(uid))).status_code == 200   # the helper itself makes valid tokens
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    for token in (forged(uid, secret="another-secret-another-secret-123"), forged(uid, exp=past), forged(uid, exp=None),
                  forged(uid, iss="someone-else"), forged(uid, secret="", algorithm="none"),
                  forged(str(uuid.uuid4())), forged("not-a-uuid"), "rubbish"):
        r = client.get(ME, headers=bearer(token))
        assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert client.get(ME).status_code == 401
    assert client.get(ME, headers={"Authorization": "Basic YTpi"}).status_code == 401


def test_refresh_token_works_once_and_reuse_ends_the_session(client):
    first = register(client).json()
    other_device = login(client).json()
    second = refresh(client, first["refresh_token"])
    assert second.status_code == 200
    assert client.get(ME, headers=bearer(second.json()["access_token"])).status_code == 200
    assert refresh(client, first["refresh_token"]).status_code == 401            # a copy of the old one...
    assert refresh(client, second.json()["refresh_token"]).status_code == 401    # ...ends the whole session
    assert refresh(client, other_device["refresh_token"]).status_code == 200     # but not other devices


def test_parallel_refreshes_give_one_new_token(client):
    token = register(client).json()["refresh_token"]
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: refresh(client, token).status_code, range(6)))
    assert codes.count(200) == 1 and codes.count(401) == 5


def test_refresh_does_not_extend_the_session_forever(client):
    token = register(client).json()["refresh_token"]
    with SessionLocal() as s:
        end = s.scalars(select(RefreshToken.expires_at)).one()
        token = refresh(client, token).json()["refresh_token"]
        assert set(s.scalars(select(RefreshToken.expires_at))) == {end}
        s.execute(update(RefreshToken).values(expires_at=datetime.now(timezone.utc)))
        s.commit()
    assert refresh(client, token).status_code == 401


def test_too_many_logins_at_once_get_503_not_a_crash(client, monkeypatch):
    register(client)
    monkeypatch.setattr("app.security.HASH_WAIT_S", 0)
    r = login(client)
    assert r.status_code == 503 and r.headers["retry-after"] == "5"


def test_logout(client):
    token = register(client).json()["refresh_token"]
    assert client.post("/api/auth/logout", json={"refresh_token": token}).status_code == 204
    assert refresh(client, token).status_code == 401
    assert client.post("/api/auth/logout", json={"refresh_token": token}).status_code == 204


def test_without_a_secret_login_and_booking_are_off_and_browsing_works(client, booking_body, monkeypatch):
    monkeypatch.setattr(get_settings(), "jwt_secret", None)
    assert register(client).status_code == login(client).status_code == client.get(ME).status_code == 503
    assert client.get("/api/treks").status_code == 200
    assert client.post("/api/bookings", json=booking_body, headers={"Idempotency-Key": "no-secret-1"}).status_code == 503


def test_weak_and_public_secrets_are_not_accepted():
    public = "local-development-only-never-use-this-on-a-server"
    assert not Settings(jwt_secret="short").auth_ready and not Settings(jwt_secret="").auth_ready
    assert Settings(jwt_secret=public, environment="local").auth_ready
    assert not Settings(jwt_secret=public, environment="production").auth_ready
    assert public not in repr(Settings(jwt_secret=public))


SECRET = "hunter2-S3cr3t"


@pytest.mark.parametrize("path,body", [
    ("register", {"name": "Asha", "email": EMAIL, "password": SECRET[:9]}),              # too short
    ("register", {"name": "Asha", "email": EMAIL, "password": SECRET * 10}),             # too long
    ("register", {"name": "Asha", "password": SECRET}),                                  # a missing field repeats the whole body
    ("register", {"name": "Asha", "email": EMAIL, "password": [SECRET]}),                # wrong type
    ("register", {"name": "Asha", "email": SECRET, "password": SECRET}),                 # password typed as the email
    ("login", {"password": SECRET}),
    ("login", {"email": EMAIL, "password": SECRET, "extra": SECRET}),
    ("login", [SECRET]),
    ("refresh", {"refresh_token": SECRET}),
    ("refresh", {"token": SECRET}),
    ("logout", {"refresh_token": {"value": SECRET}}),
])
def test_validation_errors_and_logs_never_repeat_secrets(client, caplog, path, body):
    caplog.set_level("DEBUG")
    for prefix in ("/api", "/api/v1"):
        r = client.post(f"{prefix}/auth/{path}", json=body)
        assert r.status_code == 422 and SECRET[:9] not in r.text
        assert all(set(e) == {"type", "loc", "msg"} for e in r.json()["detail"])
    assert SECRET[:9] not in caplog.text


def test_broken_json_is_not_repeated(client):
    r = client.post("/api/auth/login", content='{"password": "%s"' % SECRET, headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and SECRET not in r.text


@pytest.mark.parametrize("password", ["short", "x" * 73])
def test_password_length_message_is_clear(client, password):
    (error,) = register(client, password=password).json()["detail"]
    assert error["msg"] == "Password must be 10 to 72 characters long"


def test_database_errors_hide_the_values():
    from sqlalchemy.exc import IntegrityError
    with SessionLocal() as s, pytest.raises(IntegrityError) as e:
        for _ in range(2):
            s.add(User(name="A", email=EMAIL, password_hash=SECRET))
        s.flush()
    assert SECRET not in str(e.value) and "hidden" in str(e.value)
