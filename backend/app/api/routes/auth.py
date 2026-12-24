from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import DB, CurrentUser, auth_ready
from app.config import get_settings
from app.google import GoogleDown
from app.schemas import GoogleIn, LoginIn, RefreshIn, RegisterIn, TokenOut, UserOut
from app.security import Busy
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(auth_ready)],
                   responses={429: {"description": "Too many attempts; see the Retry-After header"}})


def _call(response: Response, action, *args) -> dict:
    response.headers["Cache-Control"] = "no-store"   # tokens must not end up in any cache
    try:
        return action(*args)
    except svc.AuthError as e:
        raise HTTPException(e.status, e.detail)
    except Busy:
        raise HTTPException(503, "Too many people are signing in. Please try again", headers={"Retry-After": "5"})
    except GoogleDown:
        raise HTTPException(503, "Google can't be reached right now. Please try again")


@router.post("/register", response_model=TokenOut, status_code=201,
             responses={409: {"description": "The email already has an account"}})
def register(body: RegisterIn, db: DB, response: Response):
    """Creates a USER account and signs it in. Nobody can register as an admin."""
    return _call(response, svc.register, db, body.name, body.email, body.password.get_secret_value())


@router.post("/login", response_model=TokenOut, responses={401: {"description": "Wrong email or password"}})
def login(body: LoginIn, db: DB, response: Response):
    return _call(response, svc.login, db, body.email, body.password.get_secret_value())


@router.post("/google", response_model=TokenOut, responses={401: {"description": "Not a valid Google token for this site"},
                                                            409: {"description": "The email has a password account"}})
def google(body: GoogleIn, db: DB, response: Response):
    """Logs in with the ID token from Google's button. The first time, this creates the account."""
    if not get_settings().google_client_id:
        raise HTTPException(503, "Google sign-in is not set up on this server")
    return _call(response, svc.google_login, db, body.credential.get_secret_value())


@router.post("/refresh", response_model=TokenOut, responses={401: {"description": "Sign in again"}})
def refresh(body: RefreshIn, db: DB, response: Response):
    """Swaps a refresh token for a new pair. Each refresh token works once."""
    return _call(response, svc.refresh, db, body.refresh_token.get_secret_value())


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: DB):
    """Ends this session. The current access token still works until it expires (one day at most)."""
    svc.logout(db, body.refresh_token.get_secret_value())


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return user
