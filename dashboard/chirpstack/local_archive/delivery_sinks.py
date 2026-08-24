"""Deliver leased archive events through idempotent external sink adapters."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Mapping
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from dashboard.chirpstack.local_archive.delivery_contracts import (
    DeviceIntegrations,
    ReplayItem,
)
from dashboard.chirpstack.local_archive.payloads import (
    influx_line_protocol,
    thingsboard_attributes,
    thingsboard_telemetry,
)


@dataclass(frozen=True)
class HttpResult:
    """Bounded HTTP response evidence retained by the delivery ledger.

    Attributes:
        status: HTTP response status code.
        body: Response body consumed before the bounded request closes.
    """

    status: int
    body: bytes


class MissingSinkConfiguration(ValueError):
    """Signal a durable ChirpStack configuration gap requiring operator action."""


def deliver(
    item: ReplayItem,
    integrations: DeviceIntegrations,
    *,
    postgres_http_path_suffix: str,
) -> int:
    """Deliver one leased event through its selected idempotent sink.

    Args:
        item: Leased delivery and its exact or reconstructed event envelope.
        integrations: Durable device variables and application sink configuration.
        postgres_http_path_suffix: Required path suffix for the PostgreSQL HTTP sink.

    Returns:
        Successful HTTP response status retained by the delivery ledger.

    Raises:
        MissingSinkConfiguration: If the selected sink has incomplete or unsafe configuration.
        RuntimeError: If an external sink returns a non-success response.
    """

    if item.sink == "thingsboard":
        return _deliver_thingsboard(item, integrations)
    if item.sink == "influxdb":
        return _deliver_influxdb(item, integrations)
    if item.sink == "postgres_http":
        return _deliver_postgres_http(
            item,
            integrations,
            path_suffix=postgres_http_path_suffix,
        )
    raise MissingSinkConfiguration(f"unsupported delivery sink: {item.sink}")


def _deliver_thingsboard(
    item: ReplayItem,
    integrations: DeviceIntegrations,
) -> int:
    config = _integration(integrations, "thingsboard")
    server = _config_text(config, "server")
    token = integrations.variables.get("ThingsBoardAccessToken", "")
    if not token:
        raise MissingSinkConfiguration(
            f"ThingsBoardAccessToken is absent for DevEUI {item.dev_eui}"
        )
    base = f"{server.rstrip('/')}/api/v1/{quote(token, safe='')}"
    attributes = _post_json(f"{base}/attributes", thingsboard_attributes(item))
    _require_success("ThingsBoard attributes", attributes)
    telemetry = _post_json(f"{base}/telemetry", thingsboard_telemetry(item))
    _require_success("ThingsBoard telemetry", telemetry)
    return telemetry.status


def _deliver_influxdb(
    item: ReplayItem,
    integrations: DeviceIntegrations,
) -> int:
    config = _integration(integrations, "influxdb")
    endpoint = _config_text(config, "endpoint")
    token = _config_text(config, "token")
    organization = _config_text(config, "organization")
    bucket = _config_text(config, "bucket")
    url = _with_query(
        endpoint,
        {"org": organization, "bucket": bucket, "precision": "ns"},
    )
    result = _post_bytes(
        url,
        influx_line_protocol(item),
        content_type="text/plain; charset=utf-8",
        headers={"Authorization": f"Token {token}"},
    )
    _require_success("InfluxDB", result)
    return result.status


def _deliver_postgres_http(
    item: ReplayItem,
    integrations: DeviceIntegrations,
    *,
    path_suffix: str,
) -> int:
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
    normalized_expected = _normalized_kind(expected)
    for kind, config in integrations.configurations.items():
        if _normalized_kind(kind) == normalized_expected:
            return config
    raise MissingSinkConfiguration(f"ChirpStack {expected} integration is absent")


def _normalized_kind(value: str) -> str:
    return "".join(character for character in value.lower() if character.isalnum())


def _config_text(config: Mapping[str, Any], *names: str) -> str:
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
) -> HttpResult:
    return _post_bytes(
        url,
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
        headers=headers,
    )


def _post_bytes(
    url: str,
    payload: bytes,
    *,
    content_type: str,
    headers: Mapping[str, str] | None = None,
) -> HttpResult:
    request_headers = {
        "Content-Type": content_type,
        "User-Agent": "ihv-chirpstack-local-replay/1",
        **dict(headers or {}),
    }
    request = Request(url, data=payload, headers=request_headers, method="POST")
    try:
        with urlopen(request, timeout=20) as response:
            return HttpResult(response.status, response.read())
    except HTTPError as error:
        with error:
            return HttpResult(error.code, error.read())


def _require_success(name: str, result: HttpResult) -> None:
    if 200 <= result.status < 300:
        return
    body = result.body.decode("utf-8", errors="replace").replace("\n", " ")[:300]
    error = RuntimeError(f"{name} returned HTTP {result.status}: {body}")
    error.status = result.status  # type: ignore[attr-defined]
    raise error


def _with_query(url: str, values: Mapping[str, str]) -> str:
    parts = urlsplit(url)
    query = "&".join(part for part in (parts.query, urlencode(values)) if part)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


__all__ = ["HttpResult", "MissingSinkConfiguration", "deliver"]
