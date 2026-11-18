"""Regression tests for the InfluxDB operator read-token rotation owners."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sensors.influxdb import (
    influxdb_authorization_permissions,
    influxdb_auth,
    rotate_operator_read_token,
)
from sensors.influxdb.operator_read_token import (
    AUTHORIZATION_DESCRIPTION,
    authorization_payload,
    config_with_read_token,
    matching_authorization_ids,
    write_private_config,
)
from tests.support.dashboard_probe_influxdb_support import request_context


def test_operator_read_token_contract_is_exact_and_replaces_stale_session_auth(
    tmp_path: Path,
) -> None:
    """Provision one bucket-read scope and keep the ignored config token-only and private."""

    payload = authorization_payload(org_id="org-1", bucket_id="bucket-1")
    assert payload == {
        "description": AUTHORIZATION_DESCRIPTION,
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
                "description": AUTHORIZATION_DESCRIPTION,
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
                    "description": AUTHORIZATION_DESCRIPTION,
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


def test_bucket_permission_matcher_preserves_contained_and_exact_scope_policy() -> None:
    """Share permission traversal without widening exact operator-read authorization."""

    authorization = {
        "permissions": [
            {
                "action": "write",
                "resource": {"id": "bucket-1", "type": "buckets"},
            },
            {
                "action": "read",
                "resource": {"id": "bucket-1", "type": "buckets"},
            },
        ]
    }

    assert influxdb_authorization_permissions.has_bucket_permission(
        authorization,
        action="write",
        bucket_id="bucket-1",
    )
    assert not influxdb_authorization_permissions.has_bucket_permission(
        authorization,
        action="read",
        bucket_id="bucket-1",
        exact=True,
    )
    assert not influxdb_authorization_permissions.has_bucket_permission(
        authorization,
        action="write",
        bucket_id="another-bucket",
    )


def test_operator_read_token_write_probe_uses_an_empty_exact_bucket_write(
    monkeypatch,
) -> None:
    """Prove read-only scope without creating a measurement or sharing write credentials."""

    observed: dict[str, object] = {}

    def post_line_protocol(endpoint: str, **kwargs):
        observed.update(endpoint=endpoint, **kwargs)
        return type("Response", (), {"status": 401})()

    monkeypatch.setattr(
        rotate_operator_read_token,
        "post_line_protocol",
        post_line_protocol,
    )

    status = rotate_operator_read_token._write_probe_status(
        request_context(),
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
    }


def test_operator_read_token_rollout_proves_least_privilege_and_fresh_readback() -> None:
    """Retain credential-free live proof for the installed operator authorization."""

    report = json.loads(
        (
            Path(__file__).parents[2]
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
