#!/usr/bin/env python3
"""Rotate the ignored repository credential to a dedicated InfluxDB read token."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from dashboard.influxdb.influxdb_api import (
    api_empty_request,
    api_get_json,
    api_json_request,
)
from dashboard.influxdb.influxdb_authorization_permissions import has_bucket_permission
from dashboard.influxdb.influxdb_auth import (
    INFLUXDB_CREDENTIALS_PATH,
    InfluxRequestContext,
    load_config,
    load_request_context,
)
from dashboard.influxdb.influxdb_flux import (
    api_flux_query,
    parse_annotated_csv_values,
)
from dashboard.influxdb.operator_read_token import (
    AUTHORIZATION_DESCRIPTION,
    authorization_payload,
    config_with_read_token,
    matching_authorization_ids,
    write_private_config,
)
from dashboard.influxdb.write_transport import post_line_protocol
from scripts import config_loading
from scripts.json_helpers import emit_json_report, required_json_text as _required_json_text
from scripts.service_urls import normalize_influxdb_base_url
from scripts.time_helpers import utc_now_iso


def _admin_context(config: dict[str, Any], token: str) -> InfluxRequestContext:
    """Build an owner-authorized context without adding its token to local config."""

    if not token:
        raise ValueError("INFLUXDB_ADMIN_TOKEN is required")
    return InfluxRequestContext(
        base_url=normalize_influxdb_base_url(
            _required_json_text(
                config.get("url"),
                "url",
                error_message="url is required",
            )
        ),
        config=config,
        headers={"Authorization": f"Token {token}"},
        auth_mode="operator-token",
        ssl_context=config_loading.build_ssl_context(config),
    )


def _bucket(
    request_context: InfluxRequestContext,
    *,
    org_id: str,
    bucket_name: str,
) -> dict[str, Any]:
    """Return the one exact bucket selected for repository readback."""

    query = urlencode({"orgID": org_id, "name": bucket_name})
    payload = api_get_json(request_context, f"/api/v2/buckets?{query}")
    buckets = payload.get("buckets")
    if not isinstance(buckets, list) or len(buckets) != 1 or not isinstance(buckets[0], dict):
        raise ValueError(f"Expected one InfluxDB bucket named {bucket_name!r}")
    return buckets[0]


def _freshest_device_timestamp(
    request_context: InfluxRequestContext,
    *,
    bucket_name: str,
) -> str:
    """Read the freshest device-uplink timestamp through the proposed token."""

    query = f"""
from(bucket: {json.dumps(bucket_name)})
  |> range(start: -2h)
  |> filter(fn: (r) => r._measurement == "device_uplink")
  |> keep(columns: ["_time"])
  |> group()
  |> sort(columns: ["_time"], desc: true)
  |> limit(n: 1)
""".strip()
    timestamps = parse_annotated_csv_values(
        api_flux_query(request_context, query),
        ["_time"],
    )
    if len(timestamps) != 1:
        raise ValueError("Read token did not return one recent device-uplink timestamp")
    return timestamps[0]


def _delete_authorization(
    request_context: InfluxRequestContext,
    authorization_id: str,
) -> None:
    """Delete one superseded authorization and require InfluxDB's empty success response."""

    status = api_empty_request(
        request_context,
        f"/api/v2/authorizations/{authorization_id}",
        method="DELETE",
    )
    if status != 204:
        raise ValueError(f"InfluxDB authorization deletion returned HTTP {status}")


def _write_probe_status(
    request_context: InfluxRequestContext,
    *,
    token: str,
    org_id: str,
    bucket_name: str,
) -> int:
    """Return the empty-write status used to prove the read token cannot mutate data."""

    query = urlencode({"org": org_id, "bucket": bucket_name, "precision": "ns"})
    return post_line_protocol(
        f"{request_context.base_url}/api/v2/write?{query}",
        token=token,
        payload=b"",
        timeout=20,
    ).status


def rotate(
    *,
    config_path: Path,
    admin_token: str,
    bucket_name: str,
    apply: bool,
) -> dict[str, Any]:
    """Plan or perform an atomic least-privilege operator-read token rotation."""

    original_config = load_config(config_path)
    org_id = _required_json_text(
        original_config.get("org_id"),
        "org_id",
        error_message="org_id is required",
    )
    admin_context = _admin_context(original_config, admin_token)
    bucket = _bucket(admin_context, org_id=org_id, bucket_name=bucket_name)
    bucket_id = _required_json_text(
        bucket.get("id"),
        "bucket ID",
        error_message="bucket ID is required",
    )
    authorizations = api_get_json(
        admin_context,
        f"/api/v2/authorizations?{urlencode({'orgID': org_id})}",
    ).get("authorizations")
    previous_ids = matching_authorization_ids(authorizations, bucket_id=bucket_id)
    report: dict[str, Any] = {
        "apply": apply,
        "authorization_description": AUTHORIZATION_DESCRIPTION,
        "bucket_id": bucket_id,
        "bucket_name": bucket_name,
        "credentials_in_report": False,
        "org_id": org_id,
        "permission_actions": ["read"],
        "permission_resource_types": ["buckets"],
        "previous_authorizations": len(previous_ids),
        "recorded_at": utc_now_iso(),
        "rotated": False,
    }
    if not apply:
        return report

    created_id: str | None = None
    config_replaced = False
    try:
        created = api_json_request(
            admin_context,
            "/api/v2/authorizations",
            method="POST",
            payload=authorization_payload(org_id=org_id, bucket_id=bucket_id),
        )
        created_id = _required_json_text(
            created.get("id"),
            "created authorization ID",
            error_message="created authorization ID is required",
        )
        token = _required_json_text(
            created.get("token"),
            "created authorization token",
            error_message="created authorization token is required",
        )
        if not has_bucket_permission(
            created,
            action="read",
            bucket_id=bucket_id,
            exact=True,
        ):
            raise ValueError("Created operator-read authorization has unexpected permissions")
        proposed_config = config_with_read_token(original_config, token)
        proposed_context = InfluxRequestContext(
            base_url=admin_context.base_url,
            config=proposed_config,
            headers={"Authorization": f"Token {token}"},
            auth_mode="token",
            ssl_context=admin_context.ssl_context,
        )
        proposed_timestamp = _freshest_device_timestamp(
            proposed_context,
            bucket_name=bucket_name,
        )
        write_probe_status = _write_probe_status(
            proposed_context,
            token=token,
            org_id=org_id,
            bucket_name=bucket_name,
        )
        if write_probe_status not in {401, 403}:
            raise ValueError(
                "Created operator-read authorization unexpectedly accepted an empty write: "
                f"HTTP {write_probe_status}"
            )
        write_private_config(config_path, proposed_config)
        config_replaced = True
        installed_context = load_request_context(config_path)
        installed_timestamp = _freshest_device_timestamp(
            installed_context,
            bucket_name=bucket_name,
        )
        if installed_context.auth_mode != "token" or installed_timestamp != proposed_timestamp:
            raise ValueError("Installed read token did not reproduce its preflight readback")
        for authorization_id in previous_ids:
            _delete_authorization(admin_context, authorization_id)
        report.update(
            {
                "authorization_id": created_id,
                "auth_mode": installed_context.auth_mode,
                "freshest_device_uplink": installed_timestamp,
                "revoked_authorizations": len(previous_ids),
                "rotated": True,
                "write_probe_http_status": write_probe_status,
            }
        )
        return report
    except Exception:
        if config_replaced:
            write_private_config(config_path, original_config)
        if created_id is not None:
            _delete_authorization(admin_context, created_id)
        raise


def main() -> int:
    """Run the dry-run-first operator-read token rotation command.

    Returns:
        Zero after successful rotation planning or application and report emission; one for a
        handled HTTP, filesystem, or contract failure.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=INFLUXDB_CREDENTIALS_PATH)
    parser.add_argument("--bucket", default="ihv")
    parser.add_argument("--admin-token-env", default="INFLUXDB_ADMIN_TOKEN")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        report = rotate(
            config_path=args.config,
            admin_token=os.getenv(args.admin_token_env, ""),
            bucket_name=args.bucket,
            apply=args.apply,
        )
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f"InfluxDB operator-read token rotation failed: {error}", file=sys.stderr)
        return 1
    emit_json_report(report, output_path=args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "rotate"]
