"""ThingsBoard REST transport, login, and typed session dispatch regressions."""

from __future__ import annotations

import pytest

from sensors.thingsboard import thingsboard_auth, thingsboard_transport
from tests.support.thingsboard_test_support import (
    RecordingThingsBoardSessionRequest,
    patch_function_globals,
    probe_session,
)


def test_thingsboard_api_request_applies_an_optional_explicit_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass bounded device-token timeouts without changing the default request path."""

    calls: list[tuple[str, object, int | None]] = []

    class Response:
        """Provide the context-manager response shape used by urllib."""

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"accepted": true}'

    def urlopen(
        request: object,
        *,
        context: object,
        timeout: int | None = None,
    ) -> Response:
        calls.append((request.full_url, context, timeout))
        return Response()

    monkeypatch.setattr(thingsboard_transport, "_urlopen", urlopen)

    result = thingsboard_transport.api_request(
        base_url="https://thingsboard.example.invalid",
        path="/api/v1/token/telemetry",
        method="POST",
        headers={},
        ssl_context=None,
        payload={"temperature": 20},
        timeout_seconds=30,
    )

    assert result == {"accepted": True}
    assert calls == [("https://thingsboard.example.invalid/api/v1/token/telemetry", None, 30)]

    result = thingsboard_transport.api_request(
        base_url="https://thingsboard.example.invalid",
        path="/api/ruleChains",
        method="GET",
        headers={},
        ssl_context=None,
    )

    assert result == {"accepted": True}
    assert calls[-1] == ("https://thingsboard.example.invalid/api/ruleChains", None, None)

    with pytest.raises(ValueError, match="timeout_seconds must be positive"):
        thingsboard_transport.api_request(
            base_url="https://thingsboard.example.invalid",
            path="/api/test",
            method="GET",
            headers={},
            ssl_context=None,
            timeout_seconds=0,
        )


def test_thingsboard_auth_login_headers_uses_the_shared_rest_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build JWT headers through the session client's single JSON-request owner."""

    calls: list[dict[str, object]] = []

    def fake_api_request(**kwargs: object) -> dict[str, object]:
        """Capture the login request and return a minimal JWT payload."""

        calls.append(dict(kwargs))
        return {"token": "access-token", "refreshToken": "refresh-token"}

    patch_function_globals(
        monkeypatch,
        thingsboard_auth.login_headers,
        {"_api_request": fake_api_request},
    )

    headers, auth_mode, has_refresh_token = thingsboard_auth.login_headers(
        base_url="https://thingsboard.example.invalid",
        config={"auth": {"username": "operator", "password": "secret"}},
        ssl_context=None,
    )

    assert headers == {"X-Authorization": "Bearer access-token"}
    assert auth_mode == "jwt-login"
    assert has_refresh_token is True
    assert calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "path": "/api/auth/login",
            "method": "POST",
            "headers": {},
            "ssl_context": None,
            "payload": {"username": "operator", "password": "secret"},
        }
    ]


def test_thingsboard_session_request_uses_the_shared_rest_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bind authenticated connection details once before issuing a request."""

    calls: list[dict[str, object]] = []

    def fake_api_request(**kwargs: object) -> dict[str, object]:
        """Capture the low-level request and return an empty JSON object."""
        calls.append(dict(kwargs))
        return {}

    session = probe_session()
    patch_function_globals(
        monkeypatch,
        thingsboard_transport.session_request,
        {"api_request": fake_api_request},
    )

    assert (
        thingsboard_transport.session_request(session, path="/api/dashboard", method="GET")
        == {}
    )
    assert calls == [
        {
            "base_url": "https://thingsboard.example.invalid",
            "path": "/api/dashboard",
            "method": "GET",
            "headers": {"X-Authorization": "Bearer test"},
            "ssl_context": None,
            "payload": None,
        }
    ]


def test_thingsboard_session_object_request_reuses_dispatch_and_requires_an_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share required-object validation without losing endpoint diagnostics."""

    request = RecordingThingsBoardSessionRequest([{"accepted": True}, []])

    patch_function_globals(
        monkeypatch,
        thingsboard_transport.session_object_request,
        {"session_request": request},
    )
    session = probe_session()

    assert thingsboard_transport.session_object_request(
        session,
        path="/api/dashboard",
        method="POST",
        payload={"title": "Map"},
        error_message="dashboard response is not an object",
    ) == {"accepted": True}
    with pytest.raises(ValueError, match="dashboard response is not an object"):
        thingsboard_transport.session_object_request(
            session,
            path="/api/dashboard",
            method="GET",
            error_message="dashboard response is not an object",
        )
    assert request.calls == [
        (
            session,
            {
                "path": "/api/dashboard",
                "method": "POST",
                "payload": {"title": "Map"},
            },
        ),
        (
            session,
            {"path": "/api/dashboard", "method": "GET", "payload": None},
        ),
    ]


def test_thingsboard_session_list_request_reuses_dispatch_and_requires_a_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share required-list validation without losing endpoint diagnostics."""

    request = RecordingThingsBoardSessionRequest([["temperature"], {}])

    patch_function_globals(
        monkeypatch,
        thingsboard_transport.session_list_request,
        {"session_request": request},
    )
    session = probe_session()

    assert thingsboard_transport.session_list_request(
        session,
        path="/api/telemetry/keys",
        method="GET",
        error_message="telemetry keys are not a list",
    ) == ["temperature"]
    with pytest.raises(ValueError, match="telemetry keys are not a list"):
        thingsboard_transport.session_list_request(
            session,
            path="/api/telemetry/keys",
            method="GET",
            error_message="telemetry keys are not a list",
        )
    assert request.calls == [
        (
            session,
            {"path": "/api/telemetry/keys", "method": "GET", "payload": None},
        ),
        (
            session,
            {"path": "/api/telemetry/keys", "method": "GET", "payload": None},
        ),
    ]
