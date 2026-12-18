"""Tests for the Secret reads of the InfluxDB public API provisioner."""

from __future__ import annotations

import json
from typing import Any

import pytest

from sensors.influxdb.management import influxdb_api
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


def test_provision_creates_one_read_authorization_through_the_api_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Find the org and bucket with server filters, and apply the Secret with the new token."""

    monkeypatch.setattr(
        provision.kubectl, "secret_values", lambda *_a, **_k: {"admin-token": "admin"}
    )
    _fake_secret_read(monkeypatch, None)
    applied: list[str] = []
    monkeypatch.setattr(provision.kubectl, "apply_manifest", applied.append)
    calls: list[tuple[str, str, str]] = []

    def request_json(
        url: str, *, method: str, headers: dict[str, str], payload: Any = None, **_: object
    ) -> object:
        path = url.removeprefix("http://127.0.0.1:18086")
        calls.append((method, path, headers["Authorization"]))
        if path.startswith("/api/v2/orgs?"):
            return {"orgs": [{"name": "Iron Horse Vineyards", "id": "org-1"}]}
        if path.startswith("/api/v2/buckets?"):
            return {"buckets": [{"name": "ihv", "id": "bucket-1"}]}
        if method == "GET":
            return {"authorizations": []}
        return {**payload, "token": "public-token"}

    monkeypatch.setattr(influxdb_api, "request_json", request_json)

    provision.provision()

    assert calls == [
        ("GET", "/api/v2/orgs?org=Iron+Horse+Vineyards", "Token admin"),
        ("GET", "/api/v2/buckets?orgID=org-1&name=ihv", "Token admin"),
        ("GET", "/api/v2/authorizations?orgID=org-1", "Token admin"),
        ("POST", "/api/v2/authorizations", "Token admin"),
    ]
    (manifest,) = applied
    assert json.loads(manifest)["stringData"]["INFLUX_PUBLIC_TOKEN"] == "public-token"
