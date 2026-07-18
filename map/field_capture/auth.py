"""Clerk JWT verification for the field-capture API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from map.field_capture.settings import ClerkSettings


class AuthenticationError(ValueError):
    """Raised when a request does not carry a valid Clerk bearer token."""


@dataclass(frozen=True)
class ClerkIdentity:
    """The minimal verified identity available to API handlers."""

    user_id: str
    claims: Mapping[str, object]


class ClerkTokenVerifier:
    """Verify Clerk-issued RS256 access tokens against the configured JWKS endpoint."""

    def __init__(self, settings: ClerkSettings) -> None:
        self._settings = settings

    def verify_header(self, authorization: str | None) -> ClerkIdentity:
        """Validate a bearer header and return its verified Clerk subject."""

        if not authorization or not authorization.startswith("Bearer "):
            raise AuthenticationError("a Clerk bearer token is required")
        token = authorization.removeprefix("Bearer ").strip()
        if not token:
            raise AuthenticationError("a Clerk bearer token is required")
        try:
            import jwt

            signing_key = jwt.PyJWKClient(self._settings.jwks_url).get_signing_key_from_jwt(
                token
            )
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._settings.audience,
                issuer=self._settings.issuer,
                options={"require": ["exp", "iat", "sub"]},
            )
        except Exception as exc:
            raise AuthenticationError("the Clerk bearer token is invalid") from exc
        subject = str(claims.get("sub") or "").strip()
        if not subject:
            raise AuthenticationError("the Clerk bearer token has no subject")
        return ClerkIdentity(user_id=subject, claims=claims)
