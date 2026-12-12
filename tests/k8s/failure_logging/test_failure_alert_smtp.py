"""Protect direct SMTP configuration and transport ownership for failure alerts."""

from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest

from k8s.failure_logging import k8s_failure_alert_delivery as alert_delivery
from k8s.failure_logging import k8s_failure_alert_notification as notification_policy
from k8s.failure_logging import k8s_failure_alert_smtp as smtp_transport
from k8s.failure_logging import send_k8s_failure_alert


def _environment(**overrides: str) -> dict[str, str]:
    """Return complete deterministic SMTP environment values.

    Args:
        **overrides: Environment values to replace in the defaults.

    Returns:
        Complete SMTP environment mapping.
    """

    values = {
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "587",
        "SMTP_SECURITY": "none",
        "SMTP_FROM": "alerts@example.test",
        "ALERT_EMAIL_TO": "ops@example.test",
    }
    values.update(overrides)
    return values


def test_failure_alert_smtp_has_one_direct_owner() -> None:
    """Keep SMTP configuration and network I/O out of the alert-policy command."""

    assert smtp_transport.__all__ == [
        "SmtpSettings",
        "missing_required_environment",
        "send_message",
    ]
    for name in ("_missing_required_env", "_send_message"):
        assert not hasattr(send_k8s_failure_alert, name)

    command_source = Path(send_k8s_failure_alert.__file__).read_text(encoding="utf-8")
    policy_source = Path(notification_policy.__file__).read_text(encoding="utf-8")
    delivery_source = Path(alert_delivery.__file__).read_text(encoding="utf-8")
    assert "import smtplib" not in command_source + policy_source + delivery_source
    assert "import ssl" not in command_source + policy_source + delivery_source
    assert "_smtp.SmtpSettings.from_env()" in delivery_source
    assert "_smtp.send_message(" in delivery_source
    for transport_call in ("SmtpSettings", "send_message("):
        assert transport_call not in command_source
    assert "_smtp.missing_required_environment()" in command_source


def test_smtp_settings_validate_configuration_before_connecting() -> None:
    """Normalize security and reject unsupported or incomplete authentication settings."""

    settings = smtp_transport.SmtpSettings.from_env(
        _environment(
            SMTP_SECURITY="STARTTLS",
            SMTP_USERNAME="mailer",
            SMTP_PASSWORD="secret",
            SMTP_TIMEOUT_SECONDS="12",
        )
    )

    assert settings.security == "starttls"
    assert settings.port == 587
    assert settings.timeout_seconds == 12
    assert settings.username == "mailer"

    with pytest.raises(ValueError, match="Unsupported SMTP_SECURITY"):
        smtp_transport.SmtpSettings.from_env(_environment(SMTP_SECURITY="opportunistic"))
    with pytest.raises(ValueError, match="must both be set"):
        smtp_transport.SmtpSettings.from_env(_environment(SMTP_USERNAME="mailer"))


def test_smtp_settings_report_missing_required_environment_in_contract_order() -> None:
    """Keep soft-skip diagnostics stable when required SMTP settings are blank or absent."""

    assert smtp_transport.missing_required_environment(
        {
            "SMTP_HOST": "",
            "SMTP_SECURITY": "none",
            "SMTP_FROM": "alerts@example.test",
        }
    ) == ["SMTP_HOST", "SMTP_PORT", "ALERT_EMAIL_TO"]


@pytest.mark.parametrize(
    ("security", "client_name", "expected_events"),
    [
        ("none", "SMTP", ["ehlo", "login", "send_message"]),
        (
            "starttls",
            "SMTP",
            ["ehlo", "starttls", "ehlo", "login", "send_message"],
        ),
        ("ssl", "SMTP_SSL", ["login", "send_message"]),
    ],
)
def test_smtp_transport_delivers_each_supported_security_mode(
    monkeypatch: pytest.MonkeyPatch,
    security: str,
    client_name: str,
    expected_events: list[str],
) -> None:
    """Use the security-specific connection flow and optional authentication.

    Args:
        monkeypatch: Pytest patch fixture.
        security: Validated transport security mode.
        client_name: Expected standard-library SMTP client.
        expected_events: Expected connection event sequence.
    """

    connections: list[dict[str, Any]] = []
    tls_context = object()

    class _RecordingSmtp:
        """Record one context-managed SMTP connection."""

        def __init__(self, host: str, port: int, **kwargs: Any) -> None:
            """Record connection construction.

            Args:
                host: SMTP server hostname.
                port: SMTP server port.
                **kwargs: Timeout and optional SSL context.
            """

            self.record = {
                "client": client_name,
                "host": host,
                "port": port,
                "kwargs": kwargs,
                "events": [],
            }
            connections.append(self.record)

        def __enter__(self) -> "_RecordingSmtp":
            """Return the connected test client."""

            return self

        def __exit__(self, *_args: object) -> None:
            """Close the test context without suppressing errors."""

        def ehlo(self) -> None:
            """Record an SMTP greeting."""

            self.record["events"].append("ehlo")

        def starttls(self, *, context: object) -> None:
            """Record a STARTTLS upgrade.

            Args:
                context: TLS context created by the transport owner.
            """

            assert context is tls_context
            self.record["events"].append("starttls")

        def login(self, username: str, password: str) -> None:
            """Record SMTP authentication.

            Args:
                username: Configured SMTP username.
                password: Configured SMTP password.
            """

            assert (username, password) == ("mailer", "secret")
            self.record["events"].append("login")

        def send_message(self, message: EmailMessage) -> None:
            """Record delivery of the expected message.

            Args:
                message: Alert email supplied by the policy owner.
            """

            assert message["Subject"] == "test alert"
            self.record["events"].append("send_message")

    monkeypatch.setattr(smtp_transport.smtplib, client_name, _RecordingSmtp)
    monkeypatch.setattr(smtp_transport.ssl, "create_default_context", lambda: tls_context)
    settings = smtp_transport.SmtpSettings.from_env(
        _environment(
            SMTP_SECURITY=security,
            SMTP_USERNAME="mailer",
            SMTP_PASSWORD="secret",
        )
    )
    message = EmailMessage()
    message["Subject"] = "test alert"

    smtp_transport.send_message(message, settings)

    assert len(connections) == 1
    assert connections[0]["client"] == client_name
    assert connections[0]["host"] == "smtp.example.test"
    assert connections[0]["port"] == 587
    assert connections[0]["events"] == expected_events
    assert connections[0]["kwargs"]["timeout"] == 30
    if security == "ssl":
        assert connections[0]["kwargs"]["context"] is tls_context
    else:
        assert "context" not in connections[0]["kwargs"]
