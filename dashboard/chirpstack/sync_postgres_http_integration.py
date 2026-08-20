#!/usr/bin/env python3
"""Synchronize ChirpStack applications with the Postgres HTTPS ingestion endpoint."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.request import Request, urlopen

import grpc
from chirpstack_api.api import application_pb2, application_pb2_grpc

from dashboard.chirpstack.client import ChirpStackSettings, load_settings


DEFAULT_ENDPOINT = "https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration"


class HttpIntegrationSynchronizer:
    """Own HTTP integration discovery, mutation, verification, and rollback."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        self.settings = settings
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)

    def application_integrations(
        self,
    ) -> list[tuple[str, str, application_pb2.HttpIntegration | None, tuple[str, ...]]]:
        """Return every application, its optional HTTP integration, and all kinds."""

        kind_enum = application_pb2.IntegrationListItem.DESCRIPTOR.fields_by_name[
            "kind"
        ].enum_type
        http_kind = kind_enum.values_by_name["HTTP"].number
        response = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        result: list[
            tuple[str, str, application_pb2.HttpIntegration | None, tuple[str, ...]]
        ] = []
        for application in response.result:
            listed = self.applications.ListIntegrations(
                application_pb2.ListIntegrationsRequest(application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            integration = None
            if any(item.kind == http_kind for item in listed.result):
                integration = self.applications.GetHttpIntegration(
                    application_pb2.GetHttpIntegrationRequest(application_id=application.id),
                    metadata=self.settings.metadata,
                    timeout=20,
                ).integration
            kinds = tuple(
                sorted(kind_enum.values_by_number[item.kind].name for item in listed.result)
            )
            result.append((application.name, application.id, integration, kinds))
        return sorted(result, key=lambda item: item[0])

    def create(self, integration: application_pb2.HttpIntegration) -> None:
        """Create one previously absent application integration."""

        self.applications.CreateHttpIntegration(
            application_pb2.CreateHttpIntegrationRequest(integration=integration),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def update(self, integration: application_pb2.HttpIntegration) -> None:
        """Update one existing application integration."""

        self.applications.UpdateHttpIntegration(
            application_pb2.UpdateHttpIntegrationRequest(integration=integration),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def delete(self, application_id: str) -> None:
        """Delete one application integration during rollback."""

        self.applications.DeleteHttpIntegration(
            application_pb2.DeleteHttpIntegrationRequest(application_id=application_id),
            metadata=self.settings.metadata,
            timeout=20,
        )


def synchronize(
    *,
    synchronizer: HttpIntegrationSynchronizer,
    endpoint: str,
    token: str,
    apply: bool,
) -> dict[str, Any]:
    """Preflight and optionally synchronize every application integration."""

    if not endpoint.startswith("https://"):
        raise ValueError("integration endpoint must use HTTPS")
    preflight_status = _preflight(endpoint, token)
    if preflight_status != 204:
        raise ValueError(f"integration preflight returned HTTP {preflight_status}")
    current = synchronizer.application_integrations()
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
                synchronizer.create(desired)
                created.append(application_id)
                continue
            if _matches(original, desired):
                continue
            preserved = application_pb2.HttpIntegration()
            preserved.CopyFrom(original)
            synchronizer.update(desired)
            updated.append(preserved)
        result["created"] = len(created)
        result["updated"] = len(updated)
        refreshed = synchronizer.application_integrations()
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
            synchronizer.delete(application_id)
        for original in reversed(updated):
            synchronizer.update(original)
        raise
    return result


def _integration(
    application_id: str,
    endpoint: str,
    token: str,
) -> application_pb2.HttpIntegration:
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
    return (
        current.application_id == desired.application_id
        and current.event_endpoint_url == desired.event_endpoint_url
        and current.encoding == desired.encoding
        and dict(current.headers) == dict(desired.headers)
    )


def _preflight(endpoint: str, token: str) -> int:
    request = Request(
        endpoint,
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    with urlopen(request, timeout=20) as response:
        return response.status


def main() -> int:
    """Run a dry-run unless mutation is explicitly requested."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--token-env", default="SENSOR_INGESTION_TOKEN")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        token = os.getenv(args.token_env, "")
        if not token:
            raise ValueError(f"{args.token_env} is required")
        result = synchronize(
            synchronizer=HttpIntegrationSynchronizer(load_settings(args.chirpstack_env)),
            endpoint=args.endpoint,
            token=token,
            apply=args.apply,
        )
    except (grpc.RpcError, OSError, ValueError) as exc:
        print(f"Postgres HTTP integration synchronization failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
