"""Build the alert-delivery environment for a job that runs outside the cluster.

The external cluster monitor and the ChirpStack archive watchdog run as LaunchAgents on the
Mac Studio. Both send failure mail through the shared SMTP Secret, and both record each
delivery at the alert-delivery audit endpoint with the sensor-ingestion token. This module
reads the two Secrets with kubectl and prints one shell-quoted ``KEY=value`` line per setting.
The deployers send that text to the Mac, where each runner sources it.

Run it from the repository root on the operator machine::

    python3 -m k8s.failure_logging.remote_alert_env \\
        --smtp-secret nrp-thingsboard/ihv-prometheus-email-smtp \\
        --token-secret nrp-thingsboard/ihv-chirpstack-archive-deadman-token \\
        FAILURE_ALERT_NOTIFICATIONS_ENABLED=1
"""

from __future__ import annotations

import argparse
import base64
from collections.abc import Mapping, Sequence
import re
import shlex
import sys

from common.io import kubectl

SMTP_KEYS = (
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_SECURITY",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_FROM",
    "ALERT_EMAIL_TO",
)
TOKEN_KEY = "SENSOR_INGESTION_TOKEN"
DEFAULT_AUDIT_URL = (
    "https://map-ihv-cenic.nrp-nautilus.io/alert-delivery-audit?event=alert_delivery"
)
_SETTING_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
AUDIT_SETTINGS = {
    "FAILURE_ALERT_AUDIT_REQUIRED": "1",
    "FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS": "5",
    "FAILURE_ALERT_AUDIT_ATTEMPTS": "2",
    "FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS": "1",
    "SMTP_TIMEOUT_SECONDS": "30",
}


def secret_values(reference: str, keys: Sequence[str]) -> dict[str, str]:
    """Read and decode the named keys of one Kubernetes Secret.

    Args:
        reference: The Secret as ``namespace/name``.
        keys: The data keys that the Secret must contain.

    Returns:
        The decoded value of each key, in the order of ``keys``.

    Raises:
        ValueError: If ``reference`` has no namespace, a key is missing, or a value is not
            base64-encoded UTF-8 text.
        common.io.kubectl.KubectlError: If kubectl cannot read the Secret.
    """

    namespace, _, name = reference.partition("/")
    if not namespace or not name:
        raise ValueError(f"Secret reference must be namespace/name: {reference!r}")
    document = kubectl.run_json("get", "secret", name, "-o", "json", namespace=namespace)
    data = (document or {}).get("data") or {}
    missing = [key for key in keys if key not in data]
    if missing:
        raise ValueError(f"Secret {reference} is missing required keys: {', '.join(missing)}")
    return {key: base64.b64decode(data[key], validate=True).decode("utf-8") for key in keys}


def alert_environment(
    *,
    smtp_secret: str,
    token_secret: str,
    audit_url: str = DEFAULT_AUDIT_URL,
    token_settings: Sequence[str] = (),
    settings: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return the SMTP, audit, and job settings for one external alerting job.

    Args:
        smtp_secret: The SMTP Secret as ``namespace/name``. It must hold every key in
            ``SMTP_KEYS``.
        token_secret: The token Secret as ``namespace/name``. It must hold ``TOKEN_KEY``.
        audit_url: The alert-delivery audit endpoint.
        token_settings: More setting names that also receive the token. The watchdog uses
            this for its heartbeat token.
        settings: Job settings. A job setting replaces a shared setting of the same name.

    Returns:
        The settings in write order.

    Raises:
        ValueError: If a Secret reference is malformed, a required key is missing, or a value
            is not base64-encoded UTF-8 text.
        common.io.kubectl.KubectlError: If kubectl cannot read a Secret.
    """

    environment = secret_values(smtp_secret, SMTP_KEYS)
    token = secret_values(token_secret, (TOKEN_KEY,))[TOKEN_KEY]
    environment.update(AUDIT_SETTINGS)
    environment["FAILURE_ALERT_AUDIT_URL"] = audit_url
    environment["FAILURE_ALERT_AUDIT_TOKEN"] = token
    environment.update(dict.fromkeys(token_settings, token))
    environment.update(settings or {})
    return environment


def render(environment: Mapping[str, str]) -> str:
    """Return the environment as text that a shell can ``source``.

    Args:
        environment: Setting names and values in write order.

    Returns:
        One ``KEY=value`` line per setting, with each value shell-quoted.
    """

    return "".join(f"{key}={shlex.quote(value)}\n" for key, value in environment.items())


def _setting_name(text: str) -> str:
    if not _SETTING_NAME.fullmatch(text):
        raise argparse.ArgumentTypeError(f"expected a shell variable name, got {text!r}")
    return text


def _setting(text: str) -> tuple[str, str]:
    key, separator, value = text.partition("=")
    if not separator:
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {text!r}")
    return _setting_name(key), value


def main(argv: Sequence[str] | None = None) -> int:
    """Print the environment for the Secrets and settings on the command line.

    Args:
        argv: Command-line arguments without the program name. ``None`` reads ``sys.argv``.

    Returns:
        0 after the environment is written to standard output.

    Raises:
        SystemExit: With the error text when a Secret cannot be read or is incomplete, and
            with status 2 when an argument is not valid.
    """

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smtp-secret", required=True, metavar="NAMESPACE/NAME")
    parser.add_argument("--token-secret", required=True, metavar="NAMESPACE/NAME")
    parser.add_argument("--audit-url", default=DEFAULT_AUDIT_URL)
    parser.add_argument(
        "--token-setting",
        action="append",
        default=[],
        type=_setting_name,
        metavar="NAME",
        help="another setting that receives the token",
    )
    parser.add_argument("settings", nargs="*", type=_setting, metavar="KEY=VALUE")
    arguments = parser.parse_args(argv)
    try:
        environment = alert_environment(
            smtp_secret=arguments.smtp_secret,
            token_secret=arguments.token_secret,
            audit_url=arguments.audit_url,
            token_settings=arguments.token_setting,
            settings=dict(arguments.settings),
        )
    except (ValueError, kubectl.KubectlError) as error:
        raise SystemExit(str(error)) from error
    sys.stdout.write(render(environment))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
