"""Load SMTP delivery settings and send Kubernetes failure-alert messages."""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
import os
import smtplib
import ssl
from typing import Mapping


_REQUIRED_ENVIRONMENT = (
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_SECURITY",
    "SMTP_FROM",
    "ALERT_EMAIL_TO",
)
_SUPPORTED_SECURITY = frozenset({"none", "ssl", "starttls"})


@dataclass(frozen=True)
class SmtpSettings:
    """Validated SMTP connection and message-envelope settings.

    Attributes:
        host: SMTP server hostname.
        port: SMTP server port.
        security: Connection security mode: ``none``, ``ssl``, or ``starttls``.
        from_address: Sender address placed on alert messages.
        to_address: Recipient address placed on alert messages.
        username: Optional SMTP authentication username.
        password: Optional SMTP authentication password.
        timeout_seconds: Connection and operation timeout in seconds.
    """

    host: str
    port: int
    security: str
    from_address: str
    to_address: str
    username: str
    password: str
    timeout_seconds: int

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "SmtpSettings":
        """Load and validate SMTP settings from an environment mapping.

        Args:
            environ: Optional environment mapping; process values are used when omitted.

        Returns:
            Validated SMTP connection and envelope settings.

        Raises:
            KeyError: If a required setting is absent.
            ValueError: If numbers, security mode, or authentication pairing are invalid.
        """

        values = os.environ if environ is None else environ
        security = values["SMTP_SECURITY"].strip().lower()
        if security not in _SUPPORTED_SECURITY:
            raise ValueError(f"Unsupported SMTP_SECURITY value: {security}")
        username = values.get("SMTP_USERNAME", "")
        password = values.get("SMTP_PASSWORD", "")
        if bool(username) != bool(password):
            raise ValueError(
                "SMTP_USERNAME and SMTP_PASSWORD must both be set or both be empty"
            )
        return cls(
            host=values["SMTP_HOST"],
            port=int(values["SMTP_PORT"]),
            security=security,
            from_address=values["SMTP_FROM"],
            to_address=values["ALERT_EMAIL_TO"],
            username=username,
            password=password,
            timeout_seconds=int(values.get("SMTP_TIMEOUT_SECONDS", "30")),
        )


def missing_required_environment(environ: Mapping[str, str] | None = None) -> list[str]:
    """Return required SMTP variables that are missing or blank.

    Args:
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        Missing variable names in stable contract order.
    """

    values = os.environ if environ is None else environ
    return [name for name in _REQUIRED_ENVIRONMENT if not values.get(name)]


def send_message(message: EmailMessage, settings: SmtpSettings) -> None:
    """Send one alert message through its validated SMTP connection.

    Args:
        message: Fully composed alert email.
        settings: Validated SMTP connection and authentication settings.
    """

    if settings.security == "ssl":
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(
            settings.host,
            settings.port,
            timeout=settings.timeout_seconds,
            context=context,
        ) as smtp:
            _authenticate_and_send(smtp, message, settings)
        return

    with smtplib.SMTP(
        settings.host,
        settings.port,
        timeout=settings.timeout_seconds,
    ) as smtp:
        smtp.ehlo()
        if settings.security == "starttls":
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
        _authenticate_and_send(smtp, message, settings)


def _authenticate_and_send(
    smtp: smtplib.SMTP,
    message: EmailMessage,
    settings: SmtpSettings,
) -> None:
    """Authenticate when configured and deliver one message.

    Args:
        smtp: Connected SMTP client.
        message: Fully composed alert email.
        settings: Validated authentication settings.
    """

    if settings.username:
        smtp.login(settings.username, settings.password)
    smtp.send_message(message)


__all__ = ["SmtpSettings", "missing_required_environment", "send_message"]
