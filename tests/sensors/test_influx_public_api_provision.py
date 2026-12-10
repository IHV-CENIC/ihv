"""Tests for the Secret reads of the InfluxDB public API provisioner."""

from __future__ import annotations

from typing import Any

import pytest

from sensors.influxdb.public_api import provision


def _fake_secret_read(
    monkeypatch: pytest.MonkeyPatch, secret: dict[str, Any] | None
) -> list[tuple[Any, ...]]:
    """Answer the provisioner's optional Secret read and record its arguments.

    Args:
        monkeypatch: Pytest fixture that replaces the kubectl owner's JSON reader.
        secret: The Secret document kubectl returns, or ``None`` for an absent Secret.

    Returns:
        The recorded positional arguments and namespace of each read.
    """

    reads: list[tuple[Any, ...]] = []

    def run_json(*args: str, namespace: str | None = None, **_: object) -> Any:
        reads.append((*args, namespace))
        return secret

    monkeypatch.setattr(provision.kubectl, "run_json", run_json)
    return reads


def test_existing_alias_key_keeps_the_current_secret_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the alias key so public sensor aliases stay stable across a token rotation."""

    reads = _fake_secret_read(monkeypatch, {"data": {"SENSOR_ALIAS_KEY": "YWxpYXMta2V5"}})

    assert provision._existing_alias_key() == "alias-key"
    assert reads == [
        (
            "get",
            "secret",
            provision.SECRET,
            "--ignore-not-found",
            "-o",
            "json",
            provision.NAMESPACE,
        )
    ]


def test_existing_alias_key_is_none_for_an_absent_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Let the first provision generate a new key."""

    _fake_secret_read(monkeypatch, None)

    assert provision._existing_alias_key() is None


def test_existing_alias_key_refuses_a_secret_without_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stop instead of replacing a key that an operator may have removed by mistake."""

    _fake_secret_read(monkeypatch, {"data": {"INFLUX_PUBLIC_TOKEN": "dG9rZW4="}})

    with pytest.raises(ValueError, match="missing required keys: SENSOR_ALIAS_KEY"):
        provision._existing_alias_key()
