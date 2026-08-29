#!/usr/bin/env python3
"""Synchronize ChirpStack applications with the Postgres HTTPS ingestion endpoint."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Any
from urllib.request import Request, urlopen

import grpc
from chirpstack_api.api import application_pb2

from dashboard.chirpstack.application_integration_command import (
    add_integration_sync_arguments as _add_integration_sync_arguments,
)
from dashboard.chirpstack.application_integration_command import (
    run_integration_sync_command as _run_integration_sync_command,
)
from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient


DEFAULT_ENDPOINT = "https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration"


def synchronize(
    *,
    synchronizer: ChirpStackIntegrationClient,
    endpoint: str,
    token: str,
    apply: bool,
) -> dict[str, Any]:
    """Preflight and optionally synchronize every application integration.

    Args:
        synchronizer: Authenticated shared ChirpStack application transport.
        endpoint: HTTPS sensor-ingestion endpoint to configure.
        token: Dedicated Bearer token to store only in ChirpStack.
        apply: Whether to create or replace integrations after preflight.

    Returns:
        Credential-free preflight, mutation-count, kind, and verification evidence.

    Raises:
        grpc.RpcError: If a ChirpStack read, mutation, or rollback request fails.
        ValueError: If transport, preflight, discovery, readback, or kind validation fails.
    """

    if not endpoint.startswith("https://"):
        raise ValueError("integration endpoint must use HTTPS")
    preflight_status = _preflight(endpoint, token)
    if preflight_status != 204:
        raise ValueError(f"integration preflight returned HTTP {preflight_status}")
    current = synchronizer.http_integrations()
    if not current:
        raise ValueError("no ChirpStack applications were found")
    result: dict[str, Any] = {
        "apply": apply,
        "application_count": len(current),
        "endpoint": endpoint,
        "preflight_http_status": preflight_status,
        "created": 0,
        "updated": 0,
        "verified": 0,
        "integration_kinds_before": {
            name: list(kinds) for name, _application_id, _integration, kinds in current
        },
        "token_in_report": False,
    }
    if not apply:
        return result

    created: list[str] = []
    updated: list[application_pb2.HttpIntegration] = []
    try:
        for _name, application_id, original, _kinds in current:
            desired = _integration(application_id, endpoint, token)
            if original is None:
                synchronizer.create_http_integration(desired)
                created.append(application_id)
                continue
            if _matches(original, desired):
                continue
            preserved = application_pb2.HttpIntegration()
            preserved.CopyFrom(original)
            synchronizer.update_http_integration(desired)
            updated.append(preserved)
        result["created"] = len(created)
        result["updated"] = len(updated)
        refreshed = synchronizer.http_integrations()
        result["verified"] = sum(
            integration is not None
            and _matches(integration, _integration(application_id, endpoint, token))
            for _name, application_id, integration, _kinds in refreshed
        )
        if result["verified"] != len(current):
            raise ValueError("post-apply integration verification failed")
        result["integration_kinds_after"] = {
            name: list(kinds) for name, _application_id, _integration_value, kinds in refreshed
        }
        before_non_http = {
            name: tuple(kind for kind in kinds if kind != "HTTP")
            for name, _application_id, _integration_value, kinds in current
        }
        after_non_http = {
            name: tuple(kind for kind in kinds if kind != "HTTP")
            for name, _application_id, _integration_value, kinds in refreshed
        }
        if after_non_http != before_non_http:
            raise ValueError("a non-HTTP application integration changed during apply")
    except (grpc.RpcError, ValueError):
        for application_id in reversed(created):
            synchronizer.delete_http_integration(application_id)
        for original in reversed(updated):
            synchronizer.update_http_integration(original)
        raise
    return result


def _integration(
    application_id: str,
    endpoint: str,
    token: str,
) -> application_pb2.HttpIntegration:
    """Build the exact JSON HTTP integration desired for one application.

    Args:
        application_id: Stable ChirpStack application identifier.
        endpoint: HTTPS sensor-ingestion endpoint.
        token: Dedicated Bearer token stored in the integration headers.

    Returns:
        Complete desired ChirpStack HTTP integration.
    """

    return application_pb2.HttpIntegration(
        application_id=application_id,
        headers={"Authorization": f"Bearer {token}"},
        encoding=application_pb2.JSON,
        event_endpoint_url=endpoint,
    )


def _matches(
    current: application_pb2.HttpIntegration,
    desired: application_pb2.HttpIntegration,
) -> bool:
    """Return whether an HTTP integration matches the complete desired contract.

    Args:
        current: Integration read from ChirpStack.
        desired: Complete integration expected after synchronization.

    Returns:
        True when identity, endpoint, encoding, and headers all match.
    """

    return (
        current.application_id == desired.application_id
        and current.event_endpoint_url == desired.event_endpoint_url
        and current.encoding == desired.encoding
        and dict(current.headers) == dict(desired.headers)
    )


def _preflight(endpoint: str, token: str) -> int:
    """Probe the authenticated ingestion endpoint without mutating ChirpStack.

    Args:
        endpoint: HTTPS sensor-ingestion endpoint to probe.
        token: Dedicated Bearer token to validate.

    Returns:
        HTTP response status from the bounded probe.
    """

    request = Request(
        endpoint,
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    with urlopen(request, timeout=20) as response:
        return response.status


def _build_http_sync_parser() -> argparse.ArgumentParser:
    """Build the Postgres HTTP integration synchronization parser."""

    parser = _add_integration_sync_arguments(
        argparse.ArgumentParser(),
        default_token_env="SENSOR_INGESTION_TOKEN",
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a dry-run unless mutation is explicitly requested.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after a successful report, otherwise one for a handled operator error.
    """

    return _run_integration_sync_command(
        _build_http_sync_parser(),
        lambda synchronizer, token, args: synchronize(
            synchronizer=synchronizer,
            endpoint=args.endpoint,
            token=token,
            apply=args.apply,
        ),
        failure_label="Postgres HTTP integration synchronization",
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
