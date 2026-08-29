#!/usr/bin/env python3
"""Safely synchronize the InfluxDB v2 token across ChirpStack applications."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode

import grpc
from chirpstack_api.api import application_pb2

from dashboard.chirpstack.application_integration_command import (
    add_integration_sync_arguments as _add_integration_sync_arguments,
)
from dashboard.chirpstack.application_integration_command import (
    run_integration_sync_command as _run_integration_sync_command,
)
from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient
from dashboard.influxdb.write_transport import post_line_protocol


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


def _build_influx_sync_parser() -> argparse.ArgumentParser:
    """Build the InfluxDB integration synchronization parser."""

    return _add_integration_sync_arguments(
        argparse.ArgumentParser(),
        default_token_env="CHIRPSTACK_INFLUXDB_TOKEN",
        token_help="Environment variable containing the InfluxDB v2 integration token",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run a dry-run preflight unless ``--apply`` is explicit.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after a successful report, otherwise one for a handled operator error.
    """

    return _run_integration_sync_command(
        _build_influx_sync_parser(),
        lambda synchronizer, token, args: synchronize(
            synchronizer=synchronizer,
            token=token,
            apply=args.apply,
        ),
        failure_label="InfluxDB integration synchronization",
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
