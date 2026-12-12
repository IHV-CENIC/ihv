"""Verify the alert-delivery environment that the Mac Studio deployers send to each job."""

from __future__ import annotations

import base64
from typing import Any

import pytest

from common.io import kubectl
from k8s.failure_logging import remote_alert_env

SMTP = {key: f"{key.lower()} value" for key in remote_alert_env.SMTP_KEYS}


def _encoded(values: dict[str, str]) -> dict[str, Any]:
    return {
        "data": {
            key: base64.b64encode(value.encode()).decode() for key, value in values.items()
        }
    }


def _fake_secrets(
    monkeypatch: pytest.MonkeyPatch, secrets: dict[str, dict[str, str]]
) -> list[tuple[str, str]]:
    reads: list[tuple[str, str]] = []

    def run_json(*args: str, namespace: str | None = None, **_: object) -> Any:
        assert args[:2] == ("get", "secret") and args[3:] == ("-o", "json")
        assert namespace is not None
        reads.append((namespace, args[2]))
        return _encoded(secrets[f"{namespace}/{args[2]}"])

    monkeypatch.setattr(remote_alert_env.kubectl, "run_json", run_json)
    return reads


def test_environment_pairs_smtp_audit_and_job_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Copy each SMTP key, give the token to the audit and named settings, then apply jobs."""

    reads = _fake_secrets(
        monkeypatch,
        {"mail/smtp": {**SMTP, "UNUSED": "x"}, "map/token": {"SENSOR_INGESTION_TOKEN": "t0k"}},
    )

    environment = remote_alert_env.alert_environment(
        smtp_secret="mail/smtp",
        token_secret="map/token",
        token_settings=["IHV_ARCHIVE_HEARTBEAT_TOKEN"],
        settings={"SMTP_TIMEOUT_SECONDS": "45", "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0"},
    )

    assert reads == [("mail", "smtp"), ("map", "token")]
    assert "UNUSED" not in environment
    assert {key: environment[key] for key in remote_alert_env.SMTP_KEYS} == SMTP
    assert environment["FAILURE_ALERT_AUDIT_TOKEN"] == "t0k"
    assert environment["IHV_ARCHIVE_HEARTBEAT_TOKEN"] == "t0k"
    assert environment["FAILURE_ALERT_AUDIT_URL"] == remote_alert_env.DEFAULT_AUDIT_URL
    assert environment["FAILURE_ALERT_AUDIT_REQUIRED"] == "1"
    assert environment["FAILURE_ALERT_AUDIT_ATTEMPTS"] == "2"
    assert environment["SMTP_TIMEOUT_SECONDS"] == "45"
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "0"


@pytest.mark.parametrize(
    ("secrets", "message"),
    [
        (
            {"mail/smtp": {"SMTP_HOST": "h"}, "map/token": {"SENSOR_INGESTION_TOKEN": "t"}},
            "Secret mail/smtp is missing required keys: SMTP_PORT, SMTP_SECURITY",
        ),
        (
            {"mail/smtp": SMTP, "map/token": {"OTHER": "t"}},
            "Secret map/token is missing required keys: SENSOR_INGESTION_TOKEN",
        ),
    ],
)
def test_missing_secret_keys_stop_before_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    secrets: dict[str, dict[str, str]],
    message: str,
) -> None:
    """Name the Secret and its missing keys, and print no partial environment."""

    _fake_secrets(monkeypatch, secrets)

    with pytest.raises(SystemExit, match=message):
        remote_alert_env.main(["--smtp-secret", "mail/smtp", "--token-secret", "map/token"])
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("reference", ["smtp", "/smtp", "mail/"])
def test_secret_reference_needs_namespace_and_name(reference: str) -> None:
    """Refuse a Secret reference that would read from the current kubectl namespace."""

    with pytest.raises(ValueError, match="namespace/name"):
        remote_alert_env.referenced_secret_values(reference, ("SMTP_HOST",))


def test_kubectl_failure_becomes_the_exit_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report the kubectl error text instead of a traceback."""

    def run_json(*_: object, **__: object) -> Any:
        raise kubectl.KubectlError(1, ["kubectl"], "", 'secrets "smtp" not found\n')

    monkeypatch.setattr(remote_alert_env.kubectl, "run_json", run_json)

    with pytest.raises(SystemExit, match='secrets "smtp" not found'):
        remote_alert_env.main(["--smtp-secret", "mail/smtp", "--token-secret", "map/token"])


def test_main_prints_sourceable_lines(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Quote every value so that ``source`` restores spaces, quotes, and URL characters."""

    _fake_secrets(
        monkeypatch, {"mail/smtp": SMTP, "map/token": {"SENSOR_INGESTION_TOKEN": "a'b"}}
    )

    assert (
        remote_alert_env.main(
            [
                "--smtp-secret",
                "mail/smtp",
                "--token-secret",
                "map/token",
                "--audit-url",
                "https://example.test/audit?event=a&b=c",
                "IHV_EMPTY=",
                "IHV_PATH=/Volumes/a b",
            ]
        )
        == 0
    )

    output = capsys.readouterr().out
    assert "SMTP_HOST='smtp_host value'\n" in output
    assert "FAILURE_ALERT_AUDIT_TOKEN='a'\"'\"'b'\n" in output
    assert "FAILURE_ALERT_AUDIT_URL='https://example.test/audit?event=a&b=c'\n" in output
    assert "IHV_EMPTY=''\n" in output
    assert output.endswith("IHV_PATH='/Volumes/a b'\n")


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["NOEQUALS"], "expected KEY=VALUE"),
        (["=value"], "expected a shell variable name"),
        (["IHV-NAME=1"], "expected a shell variable name"),
        (["A;rm=1"], "expected a shell variable name"),
        (["9LIVES=1"], "expected a shell variable name"),
        (["--token-setting", "BAD NAME"], "expected a shell variable name"),
    ],
)
def test_settings_need_shell_names(
    arguments: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reject a setting whose name is not a shell name before any Secret read."""

    with pytest.raises(SystemExit) as raised:
        remote_alert_env.main(["--smtp-secret", "a/b", "--token-secret", "c/d", *arguments])
    assert raised.value.code == 2
    assert message in capsys.readouterr().err


def test_render_keeps_a_multiline_value_in_one_assignment() -> None:
    """Keep a value with a newline inside one quoted assignment."""

    rendered = remote_alert_env.render({"A": "1", "B": "two\nlines"})
    assert rendered == "A=1\nB='two\nlines'\n"
