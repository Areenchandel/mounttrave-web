"""Accounts and sessions. A refresh token works once: using it returns a new one from the same "family".
If a used token shows up again, someone copied it, so the whole family is signed out."""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.google import read_credential
from app.models import RefreshToken, User
from app.schemas import UserOut
from app.security import (
    hash_password, hash_refresh_token, needs_rehash, new_access_token, new_refresh_token, verify_password,
)

log = logging.getLogger(__name__)


class AuthError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


def _issue(db: Session, user: User, family_id: uuid.UUID, expires_at: datetime) -> dict:
    """Adds a refresh token to the session (the caller commits) and returns the response body."""
    refresh, token_hash = new_refresh_token()
    db.add(RefreshToken(user_id=user.id, family_id=family_id, token_hash=token_hash, expires_at=expires_at))
    access, seconds = new_access_token(user.id)
    return {"access_token": access, "refresh_token": refresh, "expires_in": seconds,
            "user": UserOut.model_validate(user)}


def _new_session(db: Session, user: User) -> dict:
    return _issue(db, user, uuid.uuid4(), datetime.now(timezone.utc) + timedelta(days=get_settings().refresh_token_days))


def register(db: Session, name: str, email: str, password: str) -> dict:
    taken = AuthError(409, "An account with this email already exists")
    if db.scalar(select(User.id).where(User.email == email)):
        raise taken
    db.rollback()   # hashing is slow: give the database connection back meanwhile
    user = User(name=name, email=email, password_hash=hash_password(password), role="USER")
    db.add(user)
    try:
        db.flush()
    except IntegrityError:   # the same email registered a moment earlier; the unique index decides
        db.rollback()
        raise taken from None
    out = _new_session(db, user)
    db.commit()
    log.info("account created", extra={"user_id": str(user.id)})
    return out


def login(db: Session, email: str, password: str) -> dict:
    row = db.execute(select(User.id, User.password_hash).where(User.email == email)).one_or_none()
    db.rollback()
    if not verify_password(password, row.password_hash if row else None):
        log.info("login refused")
        raise AuthError(401, "Wrong email or password")   # the same answer for both, on purpose
    if needs_rehash(password, row.password_hash):
        db.execute(update(User).where(User.id == row.id).values(password_hash=hash_password(password)))
    user = db.get(User, row.id)
    if user is None:   # deleted while the password was being checked
        raise AuthError(401, "Wrong email or password")
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id,
                                          RefreshToken.expires_at < datetime.now(timezone.utc)))
    out = _new_session(db, user)
    db.commit()
    return out


def google_login(db: Session, credential: str) -> dict:
    """Finds the user by Google's id, else by email, else creates one. All users live in the same table."""
    google = read_credential(credential)
    if google is None:
        raise AuthError(401, "Google sign-in didn't work. Please try again")
    user = db.scalars(select(User).where(User.google_id == google.id)).one_or_none()
    if user is None:
        user = db.scalars(select(User).where(User.email == google.email)).one_or_none()
        if user is None:
            user = User(name=google.name, email=google.email, google_id=google.id, role="USER")
            db.add(user)
        elif google.owns_email and user.google_id is None:
            # We never checked who made the password account, but Google knows whose mailbox this is. So the password
            # goes: otherwise someone could register your email first and keep a way in.
            user.google_id, user.password_hash = google.id, None
            db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
        else:
            raise AuthError(409, "This email already has an account. Log in with your password")
    try:
        db.flush()
    except IntegrityError:   # two first logins at the same moment
        db.rollback()
        raise AuthError(409, "Please try again") from None
    out = _new_session(db, user)
    db.commit()
    return out


def refresh(db: Session, token: str) -> dict:
    invalid = AuthError(401, "Please sign in again")
    token_hash = hash_refresh_token(token)
    # One refresh at a time per user. Locking the user (not the token) also stops a new token from being
    # added to a family while that family is being signed out.
    user = db.scalars(select(User).join(RefreshToken, RefreshToken.user_id == User.id)
                      .where(RefreshToken.token_hash == token_hash)
                      .with_for_update(of=User, key_share=True)).one_or_none()
    row = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == token_hash)).one_or_none()
    now = datetime.now(timezone.utc)
    if user is None or row is None or row.expires_at <= now:
        db.rollback()
        raise invalid
    if row.used_at is not None:
        db.execute(delete(RefreshToken).where(RefreshToken.family_id == row.family_id))
        db.commit()
        log.warning("used refresh token came back, session signed out", extra={"user_id": str(user.id)})
        raise invalid
    row.used_at = now
    out = _issue(db, user, row.family_id, row.expires_at)   # same end date: a session lasts 14 days at most
    db.commit()
    return out


def logout(db: Session, token: str) -> None:
    family = select(RefreshToken.family_id).where(RefreshToken.token_hash == hash_refresh_token(token)).scalar_subquery()
    db.execute(delete(RefreshToken).where(RefreshToken.family_id == family)
               .execution_options(synchronize_session=False))
    db.commit()
