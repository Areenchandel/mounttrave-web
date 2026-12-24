"""Continue with Google. The browser gets a signed ID token from Google and sends it here; this checks it.

Only the public client id is needed: no client secret, and no redirect address in Google's console that would
have to change when the API moves to another host.
"""
from dataclasses import dataclass

import jwt

from app.config import get_settings

ISSUERS = ["https://accounts.google.com", "accounts.google.com"]
_keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", lifespan=3600, timeout=5)   # Google's public keys, cached


class GoogleDown(Exception):
    """Google's public keys could not be loaded."""


@dataclass
class GoogleUser:
    id: str
    email: str
    name: str
    owns_email: bool   # Google runs this mailbox, so its owner is certain. Otherwise it was only checked once, long ago


def read_credential(credential: str) -> GoogleUser | None:
    """None for a token that is not from Google, not for this site, expired, or without a checked email."""
    try:
        key = _keys.get_signing_key_from_jwt(credential).key
        claims = jwt.decode(credential, key, algorithms=["RS256"], audience=get_settings().google_client_id, issuer=ISSUERS,
                            leeway=10, options={"require": ["sub", "aud", "iss", "exp"]})
    except jwt.PyJWKClientConnectionError:
        raise GoogleDown from None
    except jwt.PyJWTError:
        return None
    email = claims.get("email", "").lower()
    if not email or len(email) > 254 or claims.get("email_verified") is not True:
        return None
    return GoogleUser(id=claims["sub"], email=email, name=(claims.get("name") or email.split("@")[0])[:120],
                      owns_email=email.endswith("@gmail.com") or bool(claims.get("hd")))
