#!/usr/bin/env python3
"""Safely synchronize the InfluxDB v2 token across ChirpStack applications."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode

import grpc
from chirpstack_api.api import application_pb2

from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient
from dashboard.chirpstack.client import load_settings
from dashboard.influxdb.write_transport import post_line_protocol
from scripts.json_helpers import emit_json_report


def _required_token(name: str, environ: dict[str, str] | None = None) -> str:
    """Read the dedicated integration token without falling back to operator auth."""

    values = os.environ if environ is None else environ
    token = values.get(name, "")
    if not token:
        raise ValueError(f"{name} is required")
    return token


def probe_v2_token(
    integration: application_pb2.InfluxDbIntegration,
    *,
    token: str,
) -> int:
    """Validate a token on the exact write endpoint without writing a measurement."""

    if integration.version != application_pb2.INFLUXDB_2:
        raise ValueError("Only InfluxDB v2 integrations are supported")
    query = urlencode(
        {
            "org": integration.organization,
            "bucket": integration.bucket,
            "precision": "ns",
        }
    )
    try:
        response = post_line_protocol(
            f"{integration.endpoint.rstrip('/')}?{query}",
            token=token,
            payload=b"",
            timeout=20,
        )
        return response.status
    except URLError:
        return 0


def _update_token(
    client: ChirpStackIntegrationClient,
    integration: application_pb2.InfluxDbIntegration,
    token: str,
) -> None:
    """Preserve an integration's complete contract while changing only its token.

    Args:
        client: Authenticated shared ChirpStack application transport.
        integration: Existing complete integration used as the replacement base.
        token: Proposed or rollback token to store.
    """

    updated = application_pb2.InfluxDbIntegration()
    updated.CopyFrom(integration)
    updated.token = token
    client.update_influxdb_integration(updated)


def synchronize(
    *,
    synchronizer: ChirpStackIntegrationClient,
    token: str,
    apply: bool,
) -> dict[str, Any]:
    """Validate, optionally synchronize, and verify all v2 application integrations.

    Args:
        synchronizer: Authenticated shared ChirpStack application transport.
        token: Proposed InfluxDB v2 token.
        apply: Whether to replace integrations after a successful preflight.

    Returns:
        Credential-free preflight, mutation-count, and post-apply verification evidence.

    Raises:
        grpc.RpcError: If a ChirpStack read, mutation, or rollback request fails.
        ValueError: If integration discovery, version, preflight, or readback validation fails.
    """

    integrations = synchronizer.influxdb_integrations()
    if not integrations:
        raise ValueError("No ChirpStack InfluxDB integrations were found")
    if any(item.version != application_pb2.INFLUXDB_2 for _, item in integrations):
        raise ValueError("Every ChirpStack InfluxDB integration must use version 2")
    preflight = {
        (item.endpoint, item.organization, item.bucket): probe_v2_token(item, token=token)
        for _, item in integrations
    }
    if any(status != 204 for status in preflight.values()):
        statuses = ", ".join(str(status) for status in sorted(set(preflight.values())))
        raise ValueError(f"Proposed token failed the InfluxDB v2 preflight: {statuses}")

    result: dict[str, Any] = {
        "apply": apply,
        "application_count": len(integrations),
        "integration_version": "INFLUXDB_2",
        "preflight_http_statuses": sorted(set(preflight.values())),
        "updated_applications": 0,
        "post_apply_http_statuses": None,
    }
    if not apply:
        return result

    updated: list[application_pb2.InfluxDbIntegration] = []
    try:
        for _, integration in integrations:
            _update_token(synchronizer, integration, token)
            updated.append(integration)
        result["updated_applications"] = len(updated)

        refreshed = synchronizer.influxdb_integrations()
        statuses = [probe_v2_token(item, token=item.token) for _, item in refreshed]
        result["post_apply_http_statuses"] = sorted(set(statuses))
        if len(refreshed) != len(integrations) or any(status != 204 for status in statuses):
            raise ValueError("Post-apply integration verification failed")
    except (grpc.RpcError, ValueError):
        for original in reversed(updated):
            _update_token(synchronizer, original, original.token)
        raise
    return result


def main() -> int:
    """Run a dry-run preflight unless ``--apply`` is explicit.

    Returns:
        Zero after a successful report, otherwise one for a handled operator error.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument(
        "--token-env",
        default="CHIRPSTACK_INFLUXDB_TOKEN",
        help="Environment variable containing the InfluxDB v2 integration token",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        token = _required_token(args.token_env)
        result = synchronize(
            synchronizer=ChirpStackIntegrationClient(load_settings(args.chirpstack_env)),
            token=token,
            apply=args.apply,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"InfluxDB integration synchronization failed: {error}", file=sys.stderr)
        return 1
    emit_json_report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
