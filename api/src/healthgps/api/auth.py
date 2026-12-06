"""Sign-in. Checks the token the browser got from the OpenID Connect (OIDC) provider.

The API never sees passwords. The UI signs the user in with Keycloak and sends the
resulting access token on each request as `Authorization: Bearer <token>`. Here we verify
that token and read who it belongs to.

Use `CurrentUser` on a route that needs a signed-in user, `AdminUser` on a route only
admins may call, and `OptionalUser` on a route that works signed out but shows more when
signed in.

Pages the browser opens itself (GeoServer's and Keycloak's admin consoles) carry no
`Authorization` header, so for those the UI also hands its token to `/api/auth/session`,
which keeps it in a cookie. Only `SessionAdmin`, used by `/api/auth/session/check-admin`,
reads that cookie; every other route takes the header alone, so another website cannot
act through a signed-in browser.
"""

from typing import Annotated

import jwt
from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from healthgps.api.schemas import Role, User
from healthgps.api.settings import api_settings

# Fetches and caches the provider's public signing keys.
jwks = jwt.PyJWKClient(api_settings.oidc_jwks_url, cache_keys=True)
bearer = HTTPBearer(auto_error=False)

# The cookie that `/api/auth/session` sets: the same token, for pages the browser opens itself.
SESSION_COOKIE = "healthgps_session"


def verify_token(token: str) -> dict:
    """The token's claims, once its signature, issuer, audience and expiry are checked.
    Answers 401 for a token that fails any of them."""
    try:
        key = jwks.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            key.key,
            algorithms=api_settings.oidc_algorithms,
            issuer=api_settings.oidc_issuer,
            audience=api_settings.oidc_audience,
        )
    except jwt.PyJWTError as error:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from error


def user_from_claims(claims: dict) -> User:
    """Who a verified token belongs to, and their role."""
    username = (claims.get("preferred_username") or "").lower()
    email = (claims.get("email") or "").lower() or None
    if not username:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Token has no username")
    # Everyone who signs in is a researcher; the admin role comes from the token.
    roles = claims.get(api_settings.oidc_roles_claim) or []
    role = Role.ADMIN if Role.ADMIN in roles else Role.RESEARCHER
    return User(username=username, email=email, name=claims.get("name"), role=role)


# A plain `def` (not async): FastAPI runs it in a thread, so the key fetch can't block.
def authenticated_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User | None:
    """The signed-in user, or None when the request carries no token."""
    if credentials is None:
        return None
    return user_from_claims(verify_token(credentials.credentials))


def current_user(user: Annotated[User | None, Depends(authenticated_user)]) -> User:
    """The signed-in user. Answers 401 when the request carries no token."""
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    return user


def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    """The signed-in user, who must be an admin. Answers 403 for anyone else."""
    if user.role is not Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


def session_admin(
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE, include_in_schema=False)] = None,
) -> User:
    """The admin named by the session cookie. Answers 401 when there is no cookie or its
    token has expired, and 403 for anyone who is not an admin. For
    `/api/auth/session/check-admin` only (see the top of this file)."""
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    user = user_from_claims(verify_token(token))
    if user.role is not Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


# What a route asks for: `user: OptionalUser`, `user: CurrentUser` or `user: AdminUser`.
OptionalUser = Annotated[User | None, Depends(authenticated_user)]
CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(admin_user)]
# The raw `Authorization: Bearer` token, for the route that copies it into the cookie.
BearerToken = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
# The session cookie's admin. Only `/api/auth/session/check-admin` uses this.
SessionAdmin = Annotated[User, Depends(session_admin)]
