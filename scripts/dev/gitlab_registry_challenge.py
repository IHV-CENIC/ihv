"""Probe and classify unauthenticated GitLab Registry v2 challenges."""

from __future__ import annotations

from enum import Enum
import urllib.error
import urllib.request

from scripts.dev.gitlab_registry_v2_probe_helpers import parse_www_authenticate


class RegistryAuthOutcome(str, Enum):
    """Classify the response from a registry challenge probe.

    The enum distinguishes the expected GitLab Bearer-token exchange from a plain unauthorized
    response so diagnosis commands can report the next step clearly.
    """

    BEARER_CHALLENGE = "bearer_challenge"
    UNAUTHORIZED = "unauthorized"
    OTHER = "other"


def classify_registry_401(header: str | None) -> RegistryAuthOutcome:
    """Classify a 401 registry response by its auth challenge.

    Args:
        header: Raw ``WWW-Authenticate`` header from the registry response.

    Returns:
        The normalized auth outcome used by diagnosis summaries.
    """

    params = parse_www_authenticate(header)
    if (
        params.get("scheme", "").lower() == "bearer"
        and "jwt/auth" in params.get("realm", "")
        and params.get("service", "") in {"", "container_registry"}
    ):
        return RegistryAuthOutcome.BEARER_CHALLENGE
    return RegistryAuthOutcome.UNAUTHORIZED


def probe_registry_challenge(manifest_url: str) -> tuple[int, str | None]:
    """Probe a registry manifest URL without auth and capture its challenge.

    Args:
        manifest_url: Registry manifest endpoint to probe with ``HEAD``.

    Returns:
        A tuple of ``(status_code, www_authenticate_header)``.

    Raises:
        urllib.error.URLError: If the request fails before receiving an HTTP response.
    """

    request = urllib.request.Request(manifest_url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.headers.get("WWW-Authenticate")
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.headers.get("WWW-Authenticate")


__all__ = ["RegistryAuthOutcome", "classify_registry_401", "probe_registry_challenge"]
