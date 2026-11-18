"""Validate and deliver leased archive events through idempotent external sinks.

This owner retains sink-specific configuration, payload, URL, and success policy while the
dashboard HTTP transport executes bounded requests and captures response evidence.
"""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any, Mapping
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

from sensors.transport import http_transport
from sensors.chirpstack.local_archive.delivery_contracts import (
    DeviceIntegrations,
    ReplayItem,
)
from sensors.chirpstack.local_archive.payloads import (
    influx_line_protocol,
    thingsboard_attributes,
    thingsboard_telemetry,
)
from sensors.chirpstack.sensor_telemetry_safety import sanitize_sensor_object
from sensors.chirpstack.local_archive import thingsboard_verification


class MissingSinkConfiguration(ValueError):
    """Signal a durable ChirpStack configuration gap requiring operator action."""


def deliver(
    item: ReplayItem,
    integrations: DeviceIntegrations,
    *,
    postgres_http_path_suffix: str,
    thingsboard_api_key: str = "",
) -> int | None:
    """Deliver one leased event through its selected idempotent sink.

    Args:
        item: Leased delivery and its exact or reconstructed event envelope.
        integrations: Durable device variables and application sink configuration.
        postgres_http_path_suffix: Required path suffix for the PostgreSQL HTTP sink.
        thingsboard_api_key: Tenant key for required ThingsBoard storage verification.

    Returns:
        Successful HTTP status, or None when existing telemetry passed verification.

    Raises:
        MissingSinkConfiguration: If the selected sink has incomplete or unsafe configuration.
        RuntimeError: If an external sink returns a non-success response.
    """

    item = _sanitized_item(item)
    if item.sink == "thingsboard":
        return _deliver_thingsboard(item, integrations, api_key=thingsboard_api_key)
    if item.sink == "influxdb":
        return _deliver_influxdb(item, integrations)
    if item.sink == "postgres_http":
        return _deliver_postgres_http(
            item,
            integrations,
            path_suffix=postgres_http_path_suffix,
        )
    raise MissingSinkConfiguration(f"unsupported delivery sink: {item.sink}")


def _sanitized_item(item: ReplayItem) -> ReplayItem:
    """Copy one archived item with only its external-sink object sanitized."""

    sanitized = sanitize_sensor_object(
        item.object,
        device_name=item.device_name,
        f_port=item.f_port,
    )
    exact_payload = None
    if item.exact_payload is not None:
        exact_payload = dict(item.exact_payload)
        exact_payload["object"] = sanitized
    return replace(item, object=sanitized, exact_payload=exact_payload)


def _deliver_thingsboard(
    item: ReplayItem,
    integrations: DeviceIntegrations,
    *,
    api_key: str,
) -> int | None:
    """Deliver one event's attributes and telemetry to its ThingsBoard device.

    Args:
        item: Leased delivery containing the exact event envelope.
        integrations: Durable application configuration and device variables.

    Returns:
        Successful telemetry response status.

    Raises:
        MissingSinkConfiguration: If the server or device token is absent.
        RuntimeError: If either ThingsBoard request is rejected.
    """

    config = _integration(integrations, "thingsboard")
    server = _config_text(config, "server")
    token = integrations.variables.get("ThingsBoardAccessToken", "")
    if not token:
        raise MissingSinkConfiguration(
            f"ThingsBoardAccessToken is absent for DevEUI {item.dev_eui}"
        )
    if not api_key:
        raise MissingSinkConfiguration("ARCHIVE_THINGSBOARD_API_KEY is required")
    if thingsboard_verification.is_stored(
        item,
        server=server,
        device_token=token,
        api_key=api_key,
        device_id=integrations.variables.get("ThingsBoardDeviceId", ""),
    ):
        return None
    base = f"{server.rstrip('/')}/api/v1/{quote(token, safe='')}"
    attributes = _post_json(f"{base}/attributes", thingsboard_attributes(item))
    _require_success("ThingsBoard attributes", attributes)
    telemetry = _post_json(f"{base}/telemetry", thingsboard_telemetry(item))
    _require_success("ThingsBoard telemetry", telemetry)
    if not thingsboard_verification.is_stored(
        item,
        server=server,
        device_token=token,
        api_key=api_key,
        device_id=integrations.variables.get("ThingsBoardDeviceId", ""),
        wait_seconds=2,
    ):
        raise RuntimeError("ThingsBoard accepted telemetry but source values are not stored")
    return telemetry.status


def _deliver_influxdb(
    item: ReplayItem,
    integrations: DeviceIntegrations,
) -> int:
    """Deliver one nanosecond-precise line to its configured InfluxDB bucket.

    Args:
        item: Leased delivery containing the exact event envelope.
        integrations: Durable application sink configuration.

    Returns:
        Successful InfluxDB response status.

    Raises:
        MissingSinkConfiguration: If the endpoint, token, organization, or bucket is absent.
        RuntimeError: If InfluxDB rejects the request.
    """

    config = _integration(integrations, "influxdb")
    endpoint = _config_text(config, "endpoint")
    token = _config_text(config, "token")
    organization = _config_text(config, "organization")
    bucket = _config_text(config, "bucket")
    url = _with_query(
        endpoint,
        {"org": organization, "bucket": bucket, "precision": "ns"},
    )
    result = http_transport.post_bytes(
        url,
        payload=influx_line_protocol(item),
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "text/plain; charset=utf-8",
            "User-Agent": "ihv-chirpstack-local-replay/1",
        },
        timeout_seconds=20,
    )
    _require_success("InfluxDB", result)
    return result.status


def _deliver_postgres_http(
    item: ReplayItem,
    integrations: DeviceIntegrations,
    *,
    path_suffix: str,
) -> int:
    """Deliver one event to the guarded sensor-ingestion HTTP integration.

    Args:
        item: Leased delivery containing the exact ChirpStack event.
        integrations: Durable application sink configuration.
        path_suffix: Required endpoint suffix proving the integration targets the sensor sink.

    Returns:
        Successful sensor-ingestion response status.

    Raises:
        MissingSinkConfiguration: If the endpoint, path, or headers are unsafe or incomplete.
        RuntimeError: If the sensor-ingestion endpoint rejects the request.
    """

    config = _integration(integrations, "http")
    endpoint = _config_text(config, "event_endpoint_url", "eventEndpointUrl")
    if not urlsplit(endpoint).path.endswith(path_suffix):
        raise MissingSinkConfiguration(
            f"HTTP integration for application {item.application_id} is not the sensor sink"
        )
    headers_value = config.get("headers", {})
    if not isinstance(headers_value, Mapping):
        raise MissingSinkConfiguration("HTTP integration headers are not an object")
    headers = {str(key): str(value) for key, value in headers_value.items()}
    result = _post_json(
        _with_query(endpoint, {"event": "up"}),
        item.event_payload(),
        headers=headers,
    )
    _require_success("Postgres HTTP", result)
    return result.status


def _integration(
    integrations: DeviceIntegrations,
    expected: str,
) -> Mapping[str, Any]:
    """Return the configured sink matching one normalized integration kind.

    Args:
        integrations: Durable application integration snapshot.
        expected: Sink kind to locate without case or punctuation sensitivity.

    Returns:
        Matching integration configuration.

    Raises:
        MissingSinkConfiguration: If the requested integration is absent.
    """

    normalized_expected = _normalized_kind(expected)
    for kind, config in integrations.configurations.items():
        if _normalized_kind(kind) == normalized_expected:
            return config
    raise MissingSinkConfiguration(f"ChirpStack {expected} integration is absent")


def _normalized_kind(value: str) -> str:
    """Return a lowercase alphanumeric integration-kind identity."""

    return "".join(character for character in value.lower() if character.isalnum())


def _config_text(config: Mapping[str, Any], *names: str) -> str:
    """Return the first configured nonempty text field.

    Args:
        config: Integration configuration mapping.
        *names: Field names in accepted priority order.

    Returns:
        First nonempty string found under ``names``.

    Raises:
        MissingSinkConfiguration: If none of the accepted names contains text.
    """

    for name in names:
        value = config.get(name)
        if isinstance(value, str) and value:
            return value
    raise MissingSinkConfiguration(f"integration configuration is missing {names[0]}")


def _post_json(
    url: str,
    payload: object,
    *,
    headers: Mapping[str, str] | None = None,
) -> http_transport.HttpResponse:
    """Serialize and POST one compact JSON payload with replay identity.

    Args:
        url: Exact sink endpoint.
        payload: JSON-compatible event or telemetry payload.
        headers: Optional sink-specific headers merged over content and client identity.

    Returns:
        Complete success or HTTP-error response evidence.
    """

    return http_transport.post_bytes(
        url,
        payload=json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "ihv-chirpstack-local-replay/1",
            **dict(headers or {}),
        },
        timeout_seconds=20,
    )


def _require_success(name: str, result: http_transport.HttpResponse) -> None:
    """Accept one 2xx response or raise a bounded sink diagnostic.

    Args:
        name: Operator-facing sink or request label.
        result: Captured HTTP response evidence.

    Raises:
        RuntimeError: If ``result`` is outside the 2xx status range.
    """

    if 200 <= result.status < 300:
        return
    body = result.body.decode("utf-8", errors="replace").replace("\n", " ")[:300]
    error = RuntimeError(f"{name} returned HTTP {result.status}: {body}")
    error.status = result.status  # type: ignore[attr-defined]
    raise error


def _with_query(url: str, values: Mapping[str, str]) -> str:
    """Append encoded query values while retaining all existing URL components.

    Args:
        url: Existing absolute endpoint, optionally containing a query and fragment.
        values: Additional query fields to append in mapping order.

    Returns:
        URL with existing and encoded query components joined once.
    """

    parts = urlsplit(url)
    query = "&".join(part for part in (parts.query, urlencode(values)) if part)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


__all__ = ["MissingSinkConfiguration", "deliver"]
