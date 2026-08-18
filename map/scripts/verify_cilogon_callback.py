#!/usr/bin/env python3
"""Verify that Better Auth's live CILogon callback is registered upstream."""

from __future__ import annotations

import argparse
import json
import urllib.request
from typing import Protocol
from urllib.parse import parse_qs, urljoin, urlsplit

DEFAULT_BASE_URL = "https://map-ihv-cenic.nrp-nautilus.io"
_INVALID_REDIRECT_MESSAGE = "The given redirect_uri is not valid for this client."
_IDENTITY_PROVIDER_PROMPT = "Select an Identity Provider"
_MAX_JSON_BYTES = 64 * 1024
_MAX_HTML_BYTES = 512 * 1024


class CallbackVerificationError(RuntimeError):
    """Raised when the live OAuth flow does not accept the configured callback."""


class _ReadableResponse(Protocol):
    """Bounded response surface consumed by the verifier."""

    def read(self, amount: int = -1) -> bytes:
        """Read at most ``amount`` response bytes."""

        ...


def expected_callback_url(base_url: str) -> str:
    """Return the exact Better Auth callback URI for one public map origin."""

    normalized_base_url = base_url.rstrip("/")
    parsed = urlsplit(normalized_base_url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
        raise CallbackVerificationError(
            "the public Better Auth base URL must be an HTTPS origin"
        )
    return f"{normalized_base_url}/api/auth/oauth2/callback/cilogon"


def _read_bounded(response: _ReadableResponse, *, limit: int, label: str) -> bytes:
    """Read one bounded HTTP response or reject an unexpectedly large payload."""

    payload = response.read(limit + 1)
    if len(payload) > limit:
        raise CallbackVerificationError(f"{label} exceeded the {limit}-byte response limit")
    return payload


def _authorization_url(base_url: str, *, timeout: float) -> str:
    """Ask Better Auth for the same CILogon authorization URL used by the UI."""

    request = urllib.request.Request(
        urljoin(f"{base_url.rstrip('/')}/", "api/auth/sign-in/social"),
        data=json.dumps(
            {
                "provider": "cilogon",
                "callbackURL": "/field-capture",
                "disableRedirect": True,
                "errorCallbackURL": "/field-capture",
            }
        ).encode(),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = _read_bounded(response, limit=_MAX_JSON_BYTES, label="Better Auth response")
    try:
        result = json.loads(payload)
        authorization_url = result["url"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise CallbackVerificationError(
            "Better Auth did not return an OAuth authorization URL"
        ) from exc
    if not isinstance(authorization_url, str):
        raise CallbackVerificationError("Better Auth returned a non-string authorization URL")
    return authorization_url


def _validate_authorization_url(authorization_url: str, *, expected_callback: str) -> None:
    """Reject a Better Auth redirect that does not target the exact CILogon contract."""

    parsed = urlsplit(authorization_url)
    query = parse_qs(parsed.query)
    if parsed.scheme != "https" or parsed.netloc != "cilogon.org":
        raise CallbackVerificationError("Better Auth did not target https://cilogon.org")
    if query.get("redirect_uri") != [expected_callback]:
        raise CallbackVerificationError(
            f"Better Auth emitted an unexpected redirect_uri; expected {expected_callback}"
        )
    if len(query.get("client_id", [])) != 1:
        raise CallbackVerificationError(
            "Better Auth did not emit exactly one CILogon client_id"
        )


def verify_cilogon_callback(base_url: str, *, timeout: float = 15.0) -> str:
    """Verify Better Auth output and CILogon's registration for its exact callback URI."""

    expected_callback = expected_callback_url(base_url)
    authorization_url = _authorization_url(base_url, timeout=timeout)
    _validate_authorization_url(authorization_url, expected_callback=expected_callback)

    with urllib.request.urlopen(authorization_url, timeout=timeout) as response:
        payload = _read_bounded(response, limit=_MAX_HTML_BYTES, label="CILogon response")
    response_text = payload.decode("utf-8", errors="replace")
    if _INVALID_REDIRECT_MESSAGE in response_text:
        raise CallbackVerificationError(
            f"CILogon has not registered {expected_callback}; ask help@cilogon.org to add it "
            "without removing the existing JupyterHub callback"
        )
    if _IDENTITY_PROVIDER_PROMPT not in response_text:
        raise CallbackVerificationError(
            "CILogon returned an unrecognized authorization page instead of its identity "
            "provider prompt"
        )
    return expected_callback


def build_argument_parser() -> argparse.ArgumentParser:
    """Build the command-line contract for the live callback verifier."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help="Public Better Auth origin (default: %(default)s).",
    )
    parser.add_argument(
        "--timeout",
        default=15.0,
        type=float,
        help="Per-request timeout in seconds (default: %(default)s).",
    )
    return parser


def main() -> int:
    """Run the callback check and print one deployment-oriented result."""

    args = build_argument_parser().parse_args()
    try:
        callback_url = verify_cilogon_callback(args.base_url, timeout=args.timeout)
    except (CallbackVerificationError, OSError) as exc:
        print(f"CILogon callback verification failed: {exc}")
        return 1
    print(f"CILogon callback registration verified: {callback_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
