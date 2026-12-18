"""Regression tests for the InfluxDB operator read-token rotation owners."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import ssl

import pytest

from sensors.influxdb.management import influxdb_api, influxdb_auth, rotate_operator_read_token
from sensors.influxdb.management.operator_read_token import (
    OPERATOR_READ_AUTHORIZATION,
    config_with_read_token,
    matching_authorization_ids,
    write_private_config,
)
from tests.support.influxdb_management_support import request_context


def test_operator_read_token_contract_is_exact_and_replaces_stale_session_auth(
    tmp_path: Path,
) -> None:
    """Provision one bucket-read scope and keep the ignored config token-only and private."""

    payload = OPERATOR_READ_AUTHORIZATION.request_payload(org_id="org-1", bucket_id="bucket-1")
    assert payload == {
        "description": "IHV repository operator readback",
        "orgID": "org-1",
        "permissions": [
            {
                "action": "read",
                "resource": {"id": "bucket-1", "type": "buckets"},
            }
        ],
    }
    matches = matching_authorization_ids(
        [
            {
                "description": OPERATOR_READ_AUTHORIZATION.description,
                "id": "auth-1",
                "permissions": payload["permissions"],
                "status": "active",
            },
            {
                "description": "another token",
                "id": "auth-2",
                "permissions": payload["permissions"],
                "status": "active",
            },
        ],
        bucket_id="bucket-1",
    )
    assert matches == ["auth-1"]

    original = {
        "url": "https://influx.example.invalid",
        "org_id": "org-1",
        "auth": {
            "username": "stale-user",
            "password": "stale-password",
            "token_write": "separate-write-token",
        },
    }
    updated = config_with_read_token(original, "new-read-token")
    assert original["auth"]["password"] == "stale-password"
    assert updated["query_path"] == "/primary/api/v2/query"
    assert updated["auth"] == {
        "token_write": "separate-write-token",
        "token_read": "new-read-token",
    }

    config_path = tmp_path / "influx.secret.yaml"
    write_private_config(config_path, updated)
    assert influxdb_auth.load_config(config_path) == updated
    assert config_path.stat().st_mode & 0o077 == 0


def test_operator_read_token_rejects_same_description_with_broader_scope() -> None:
    """Fail closed instead of silently rotating an ambiguously scoped authorization."""

    with pytest.raises(ValueError, match="unexpected permissions"):
        matching_authorization_ids(
            [
                {
                    "description": OPERATOR_READ_AUTHORIZATION.description,
                    "id": "auth-1",
                    "permissions": [
                        {
                            "action": "read",
                            "resource": {"id": "bucket-1", "type": "buckets"},
                        },
                        {
                            "action": "write",
                            "resource": {"id": "bucket-1", "type": "buckets"},
                        },
                    ],
                    "status": "active",
                }
            ],
            bucket_id="bucket-1",
        )


def test_operator_read_token_write_probe_uses_an_empty_exact_bucket_write(
    monkeypatch,
) -> None:
    """Prove read-only scope without creating a measurement or sharing write credentials.

    The probe uses the TLS settings of the run, as every other rotation call does.
    """

    observed: dict[str, object] = {}
    context = replace(request_context(), ssl_context=ssl.create_default_context())

    def post_line_protocol(endpoint: str, **kwargs):
        observed.update(endpoint=endpoint, **kwargs)
        return type("Response", (), {"status": 401})()

    monkeypatch.setattr(
        rotate_operator_read_token,
        "post_line_protocol",
        post_line_protocol,
    )

    status = rotate_operator_read_token._write_probe_status(
        context,
        token="read-token",
        org_id="org-1",
        bucket_name="ihv",
    )

    assert status == 401
    assert observed == {
        "endpoint": (
            "https://influx.example.invalid/api/v2/write?org=org-1&bucket=ihv&precision=ns"
        ),
        "payload": b"",
        "timeout": 20,
        "token": "read-token",
        "ssl_context": context.ssl_context,
    }


def test_operator_read_token_rollout_proves_least_privilege_and_fresh_readback() -> None:
    """Retain credential-free live proof for the installed operator authorization."""

    report = json.loads(
        (
            Path(__file__).parents[4]
            / (
                "tests/fixtures/operational_evidence/sensors/influxdb/evidence/"
                "operator-read-token-rollout.json"
            )
        ).read_text(encoding="utf-8")
    )

    assert report["credentials_in_report"] is False
    assert report["rotated"] is True
    assert report["auth_mode"] == "token"
    assert report["bucket_name"] == "ihv"
    assert report["permission_actions"] == ["read"]
    assert report["permission_resource_types"] == ["buckets"]
    assert report["write_probe_http_status"] in {401, 403}
    assert report["previous_authorizations"] == report["revoked_authorizations"]
    assert report["freshest_device_uplink"].startswith("2026-")
    assert not {"token", "password", "headers"}.intersection(report)


def test_dry_run_rotation_reads_with_the_admin_token_alone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Plan a rotation with no sign-in, through the shared bucket lookup."""

    config = tmp_path / "influx.yaml"
    config.write_text(
        "influxdb:\n  url: https://influx.example.invalid\n  org_id: org-1\n",
        encoding="utf-8",
    )
    calls: list[tuple[str, str, str]] = []

    def request_json(url: str, *, method: str, headers: dict[str, str], **_: object) -> object:
        path = url.removeprefix("https://influx.example.invalid")
        calls.append((method, path, headers["Authorization"]))
        if path.startswith("/api/v2/buckets?"):
            return {"buckets": [{"name": "ihv", "id": "bucket-1"}]}
        return {"authorizations": []}

    monkeypatch.setattr(influxdb_api, "request_json", request_json)

    report = rotate_operator_read_token.rotate(
        config_path=config, admin_token="admin", bucket_name="ihv", apply=False
    )

    assert (report["bucket_id"], report["previous_authorizations"]) == ("bucket-1", 0)
    assert calls == [
        ("GET", "/api/v2/buckets?orgID=org-1&name=ihv", "Token admin"),
        ("GET", "/api/v2/authorizations?orgID=org-1", "Token admin"),
    ]
    with pytest.raises(ValueError, match="INFLUXDB_ADMIN_TOKEN is required"):
        rotate_operator_read_token.rotate(
            config_path=config, admin_token="", bucket_name="ihv", apply=False
        )


def test_private_config_refuses_to_replace_an_open_credentials_file(tmp_path: Path) -> None:
    """Stop, and change nothing, when other users can already read the credentials."""

    config_path = tmp_path / "influx.secret.yaml"
    config_path.write_text("influxdb: {}\n")
    config_path.chmod(0o644)

    with pytest.raises(PermissionError, match="InfluxDB credentials file is not owner-only"):
        write_private_config(config_path, {"url": "https://influx.example.invalid"})

    assert config_path.read_text() == "influxdb: {}\n"
