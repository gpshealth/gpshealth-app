"""Sign-in sessions, for pages the browser opens itself rather than through the UI.

The UI sends its token on API calls as a header, but GeoServer's and Keycloak's admin
consoles are pages the browser loads directly, with no header. So after signing in, and
each time its token is renewed, the UI copies the token into a cookie here. The proxy asks
`check-admin` before letting a request through to those consoles.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response, status
from healthgps.api.auth import (
    SESSION_COOKIE,
    BearerToken,
    SessionAdmin,
    user_from_claims,
    verify_token,
)
from healthgps.api.schemas import User

router = APIRouter(prefix="/auth")

# The cookie is sent to every path (the consoles are outside /api), never to page scripts,
# only over HTTPS, and never with a request another site starts.
COOKIE_SETTINGS = {"path": "/", "httponly": True, "secure": True, "samesite": "strict"}


# Plain `def`s, like the checks in auth.py: fetching the signing keys must not block.
@router.post("/session")
def start_session(credentials: BearerToken, response: Response) -> User:
    """Keep the caller's token in the session cookie, until the token expires. Call it
    again with each renewed token."""
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    claims = verify_token(credentials.credentials)
    user = user_from_claims(claims)
    expires = datetime.fromtimestamp(claims["exp"], UTC) if "exp" in claims else None
    response.set_cookie(SESSION_COOKIE, credentials.credentials, expires=expires, **COOKIE_SETTINGS)
    return user


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
def end_session(response: Response) -> None:
    """Remove the session cookie, on sign-out."""
    response.delete_cookie(SESSION_COOKIE, **COOKIE_SETTINGS)


@router.get("/session/check-admin")
def check_admin(user: SessionAdmin) -> User:
    """Whether the session cookie belongs to an admin: 200 if so, 401 when there is no
    cookie or it has expired, 403 for anyone else. The proxy asks this before the admin
    consoles."""
    return user
