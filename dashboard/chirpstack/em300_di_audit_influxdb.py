"""Collect redacted InfluxDB integration evidence for the EM300-DI application."""

from __future__ import annotations

from typing import Any

from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient
from dashboard.chirpstack.client import ChirpStackSettings
from dashboard.chirpstack.em300_di_audit_contract import DEVICE_NAME
from dashboard.chirpstack.sync_influxdb_integration_token import probe_v2_token


def collect_influxdb(settings: ChirpStackSettings) -> dict[str, Any]:
    """Read and probe the shared InfluxDB v2 contract without exposing its token.

    Args:
        settings: ChirpStack tenant settings used to read application integrations.

    Returns:
        JSON-compatible fleet contract comparison and target token probe status.

    Raises:
        ValueError: If exactly one EM300-DI integration cannot be identified.
    """

    integrations = ChirpStackIntegrationClient(settings).influxdb_integrations()
    matches = [(name, item) for name, item in integrations if name == DEVICE_NAME]
    if len(matches) != 1:
        raise ValueError(f"Expected one EM300-DI InfluxDB integration, found {len(matches)}")
    _, target = matches[0]
    contracts = {
        (item.endpoint, item.organization, item.bucket, item.version)
        for _, item in integrations
    }
    tokens = {item.token for _, item in integrations}
    version_field = target.DESCRIPTOR.fields_by_name["version"]
    assert version_field.enum_type is not None
    return {
        "application_count": len(integrations),
        "version": version_field.enum_type.values_by_number[target.version].name,
        "organization": target.organization,
        "bucket": target.bucket,
        "same_non_secret_contract_across_fleet": len(contracts) == 1,
        "same_token_across_fleet": len(tokens) == 1,
        "configured_token_probe_http_status": probe_v2_token(target, token=target.token),
        "token_in_report": False,
    }


__all__ = ["collect_influxdb"]
