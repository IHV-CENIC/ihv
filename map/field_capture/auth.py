"""Better Auth JWT verification for the field-capture API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from map.field_capture.settings import BetterAuthSettings


class AuthenticationError(ValueError):
    """Raised when a request does not carry a valid Better Auth bearer token."""


@dataclass(frozen=True)
class BetterAuthIdentity:
    """The minimal verified identity available to API handlers."""

    user_id: str
    claims: Mapping[str, object]

    @property
    def is_admin(self) -> bool:
        """Use only the role in a verified Better Auth token for cross-owner reads."""

        role = self.claims.get("role")
        return isinstance(role, str) and "admin" in {item.strip() for item in role.split(",")}


class BetterAuthTokenVerifier:
    """Verify Better Auth's EdDSA JWTs against the configured JWKS endpoint."""

    def __init__(self, settings: BetterAuthSettings) -> None:
        """Bind the verifier to its authentication service settings."""

        self._settings = settings

    def verify_header(self, authorization: str | None) -> BetterAuthIdentity:
        """Validate a bearer header and return its verified Better Auth subject."""

        if not authorization or not authorization.startswith("Bearer "):
            raise AuthenticationError("a Better Auth bearer token is required")
        token = authorization.removeprefix("Bearer ").strip()
        if not token:
            raise AuthenticationError("a Better Auth bearer token is required")
        try:
            import jwt

            signing_key = jwt.PyJWKClient(self._settings.jwks_url).get_signing_key_from_jwt(
                token
            )
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["EdDSA"],
                audience=self._settings.audience,
                issuer=self._settings.issuer,
                options={"require": ["exp", "iat", "sub"]},
            )
        except Exception as exc:
            raise AuthenticationError("the Better Auth bearer token is invalid") from exc
        subject = str(claims.get("sub") or "").strip()
        if not subject:
            raise AuthenticationError("the Better Auth bearer token has no subject")
        return BetterAuthIdentity(user_id=subject, claims=claims)
