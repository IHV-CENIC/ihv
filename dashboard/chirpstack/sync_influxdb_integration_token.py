#!/usr/bin/env python3
"""Safely synchronize the InfluxDB v2 token across ChirpStack applications."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import grpc
from chirpstack_api.api import application_pb2, application_pb2_grpc

from dashboard.chirpstack.client import ChirpStackSettings, load_settings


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
    request = Request(
        f"{integration.endpoint.rstrip('/')}?{query}",
        data=b"",
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "text/plain; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            return response.status
    except HTTPError as error:
        return error.code
    except URLError:
        return 0


class InfluxIntegrationSynchronizer:
    """Own ChirpStack integration discovery, mutation, verification, and rollback."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        self.settings = settings
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)

    def integrations(
        self,
    ) -> list[tuple[str, application_pb2.InfluxDbIntegration]]:
        """Return every configured InfluxDB integration with its application name."""

        influx_kind = (
            application_pb2.IntegrationListItem.DESCRIPTOR.fields_by_name["kind"]
            .enum_type.values_by_name["INFLUX_DB"]
            .number
        )
        applications = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        result: list[tuple[str, application_pb2.InfluxDbIntegration]] = []
        for application in applications.result:
            listed = self.applications.ListIntegrations(
                application_pb2.ListIntegrationsRequest(application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            if not any(item.kind == influx_kind for item in listed.result):
                continue
            integration = self.applications.GetInfluxDbIntegration(
                application_pb2.GetInfluxDbIntegrationRequest(application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            ).integration
            result.append((application.name, integration))
        return result

    def update_token(
        self,
        integration: application_pb2.InfluxDbIntegration,
        token: str,
    ) -> None:
        """Preserve an integration's complete contract while changing only its token."""

        updated = application_pb2.InfluxDbIntegration()
        updated.CopyFrom(integration)
        updated.token = token
        self.applications.UpdateInfluxDbIntegration(
            application_pb2.UpdateInfluxDbIntegrationRequest(integration=updated),
            metadata=self.settings.metadata,
            timeout=20,
        )


def synchronize(
    *,
    synchronizer: InfluxIntegrationSynchronizer,
    token: str,
    apply: bool,
) -> dict[str, Any]:
    """Validate, optionally synchronize, and verify all v2 application integrations."""

    integrations = synchronizer.integrations()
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
            synchronizer.update_token(integration, token)
            updated.append(integration)
        result["updated_applications"] = len(updated)

        refreshed = synchronizer.integrations()
        statuses = [probe_v2_token(item, token=item.token) for _, item in refreshed]
        result["post_apply_http_statuses"] = sorted(set(statuses))
        if len(refreshed) != len(integrations) or any(status != 204 for status in statuses):
            raise ValueError("Post-apply integration verification failed")
    except (grpc.RpcError, ValueError):
        for original in reversed(updated):
            synchronizer.update_token(original, original.token)
        raise
    return result


def main() -> int:
    """Run a dry-run preflight unless ``--apply`` is explicit."""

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
            synchronizer=InfluxIntegrationSynchronizer(load_settings(args.chirpstack_env)),
            token=token,
            apply=args.apply,
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"InfluxDB integration synchronization failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
