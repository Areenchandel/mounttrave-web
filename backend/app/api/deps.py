"""Who is asking? Shared by every route that cares.

OptionalUser   the signed-in user, or None for a guest. A bad or expired token is a 401, never "guest".
CurrentUser    401 without a valid token.
AdminUser      401 without a valid token, 403 for a normal user.
"""
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.security import read_access_token

DB = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False, description="The access_token from POST /auth/login")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def auth_ready() -> None:
    if not get_settings().auth_ready:
        raise HTTPException(503, "Sign-in is not set up on this server")


def optional_user(request: Request, db: DB,
                  credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> User | None:
    if "authorization" not in request.headers:
        return None
    auth_ready()
    user_id = read_access_token(credentials.credentials) if credentials else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise _unauthorized("Your session has ended. Please sign in again")
    return user


OptionalUser = Annotated[User | None, Depends(optional_user)]


def current_user(user: OptionalUser) -> User:
    if user is None:
        raise _unauthorized("Please sign in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def admin_user(user: CurrentUser) -> User:
    if user.role != "ADMIN":
        raise HTTPException(403, "This needs an admin account")
    return user


AdminUser = Annotated[User, Depends(admin_user)]
