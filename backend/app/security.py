"""Password hashing and tokens. No database and no web framework in here.

* Passwords: bcrypt. Accounts made before 24 Dec 2026 have an Argon2 hash; it still works, and the next login
  replaces it with a bcrypt one. Hashing is slow on purpose, so it has two threads of its own: a rush of
  logins must not hold up every other request.
* Access token: a standard signed JWT that lives one day. It names the user, not the role: the role is read from the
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

import bcrypt
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

ISSUER = "mounttrave-api"
ALGORITHM = "HS256"
MAX_PARALLEL_HASHES = 2
HASH_WAIT_S = 10
BCRYPT_ROUNDS = 10          # 2^10 passes, OWASP's minimum: the live server has a tenth of a CPU
BCRYPT_MAX_BYTES = 72       # bcrypt can't use more of a password than this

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
    return _run(bcrypt.hashpw, password.encode(), bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


# Checked when the email is unknown, so that case takes as long as a wrong password.
_NOBODY = hash_password(secrets.token_urlsafe(32))


def _matches(password: str, password_hash: str) -> bool:
    try:
        if password_hash.startswith("$argon2"):
            return PasswordHasher().verify(password_hash, password)
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except (VerificationError, InvalidHashError, ValueError):   # ValueError: longer than bcrypt can use
        return False


def verify_password(password: str, password_hash: str | None) -> bool:
    return _run(_matches, password, password_hash or _NOBODY) and password_hash is not None


def needs_rehash(password: str, password_hash: str) -> bool:
    """True for an old Argon2 hash that bcrypt can replace."""
    return password_hash.startswith("$argon2") and len(password.encode()) <= BCRYPT_MAX_BYTES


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
