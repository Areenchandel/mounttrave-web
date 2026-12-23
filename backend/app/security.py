"""Password hashing and tokens. No database and no web framework in here.

* Passwords: Argon2id with OWASP's 19 MiB / 2 passes / 1 lane. Each hash needs that memory, so all
  hashing happens on two threads of its own: 40 logins at once must not take a 512 MB container down.
* Access token: a signed JWT that lives 15 minutes. It names the user, not the role: the role is read from the
  database on every request, so taking admin rights away works at once.
* Refresh token: a random string, not a JWT, because it is looked up in the database anyway. Only its SHA-256
  is stored. A fast hash is fine here: 256 random bits can't be guessed, unlike a password.
"""
import hashlib
import secrets
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

ISSUER = "mounttrave-api"
ALGORITHM = "HS256"
MAX_PARALLEL_HASHES = 2
HASH_WAIT_S = 10

_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_threads = ThreadPoolExecutor(MAX_PARALLEL_HASHES, thread_name_prefix="password")


class Busy(Exception):
    """Too many passwords are being checked right now."""


def _run[T](work: Callable[..., T], *args) -> T:
    job = _threads.submit(work, *args)
    try:
        return job.result(timeout=HASH_WAIT_S)
    except TimeoutError:
        job.cancel()
        raise Busy from None


def hash_password(password: str) -> str:
    return _run(_hasher.hash, password)


# Checked when the email is unknown, so that case takes as long as a wrong password.
_NOBODY = _hasher.hash(secrets.token_urlsafe(32))


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _run(_hasher.verify, password_hash or _NOBODY, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True after the settings above were raised; the next login then stores a stronger hash."""
    return _hasher.check_needs_rehash(password_hash)


def new_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    """(token, seconds it lives)"""
    s = get_settings()
    now, life = datetime.now(timezone.utc), timedelta(minutes=s.access_token_minutes)
    claims = {"sub": str(user_id), "iss": ISSUER, "iat": now, "exp": now + life, "jti": uuid.uuid4().hex}
    return jwt.encode(claims, s.jwt_secret, algorithm=ALGORITHM), int(life.total_seconds())


def read_access_token(token: str) -> uuid.UUID | None:
    """The user id, or None for a token that is expired, changed, or not ours."""
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM], issuer=ISSUER,
                            options={"require": ["sub", "iss", "iat", "exp"]})
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None


def new_refresh_token() -> tuple[str, str]:
    """(token for the client, hash for the database)"""
    token = secrets.token_urlsafe(32)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
