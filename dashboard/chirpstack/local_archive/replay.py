"""Replay local PostgreSQL uplinks to the three idempotent external sensor sinks."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
import signal
import time
from typing import Any, Mapping
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from dashboard.chirpstack.local_archive.payloads import (
    influx_line_protocol,
    thingsboard_attributes,
    thingsboard_telemetry,
)
from dashboard.chirpstack.local_archive.delivery_contracts import (
    DeviceIntegrations,
    ReplayItem,
)
from dashboard.chirpstack.local_archive.delivery_repository import (
    ArchiveDeliveryRepository,
)
from dashboard.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)
from dashboard.chirpstack.local_archive import schema as archive_schema
from dashboard.chirpstack.local_archive.schema import SINKS


@dataclass(frozen=True)
class ReplaySettings:
    """Validated local database and replay-loop settings."""

    archive_dsn: str
    core_dsn: str
    enabled: bool
    sinks: tuple[str, ...]
    batch_size: int
    lease_seconds: int
    interval_seconds: float
    postgres_http_path_suffix: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ReplaySettings":
        """Load replay policy while defaulting to no external network access."""

        source = os.environ if env is None else env
        selected = tuple(
            part.strip()
            for part in source.get("ARCHIVE_REPLAY_SINKS", ",".join(SINKS)).split(",")
            if part.strip()
        )
        if not selected or not set(selected).issubset(SINKS):
            raise ValueError("ARCHIVE_REPLAY_SINKS contains an unsupported sink")
        batch_size = int(source.get("ARCHIVE_REPLAY_BATCH_SIZE", "100"))
        lease_seconds = int(source.get("ARCHIVE_REPLAY_LEASE_SECONDS", "120"))
        interval_seconds = float(source.get("ARCHIVE_REPLAY_INTERVAL_SECONDS", "30"))
        if batch_size < 1 or lease_seconds < 1 or interval_seconds <= 0:
            raise ValueError("replay batch, lease, and interval values must be positive")
        return cls(
            archive_dsn=_required(source, "ARCHIVE_POSTGRES_DSN"),
            core_dsn=_required(source, "CHIRPSTACK_CORE_POSTGRES_DSN"),
            enabled=_boolean(source.get("ARCHIVE_REPLAY_ENABLED", "false")),
            sinks=selected,
            batch_size=batch_size,
            lease_seconds=lease_seconds,
            interval_seconds=interval_seconds,
            postgres_http_path_suffix=source.get(
                "ARCHIVE_POSTGRES_HTTP_PATH_SUFFIX", "/chirpstack-integration"
            ),
        )


@dataclass(frozen=True)
class HttpResult:
    """Bounded HTTP response evidence retained by the delivery ledger."""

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
    """Deliver one leased event through its selected idempotent sink."""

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


def run_once(
    settings: ReplaySettings,
    delivery_repository: ArchiveDeliveryRepository,
    integration_repository: ArchiveIntegrationRepository,
) -> dict[str, Any]:
    """Process one bounded delivery batch using separate ledger and integration owners."""

    archive_schema.initialize_archive_database(settings.archive_dsn)
    refreshed = integration_repository.snapshot_integrations()
    if not settings.enabled:
        return {
            "enabled": False,
            "claimed": 0,
            "configuration_snapshots_refreshed": refreshed,
            **delivery_repository.summary(),
        }
    items = delivery_repository.claim_deliveries(
        settings.batch_size,
        settings.lease_seconds,
        sinks=settings.sinks,
    )
    delivered_count = 0
    failed_count = 0
    blocked_count = 0
    integration_cache: dict[str, DeviceIntegrations] = {}
    for item in items:
        try:
            integrations = integration_cache.get(item.dev_eui)
            if integrations is None:
                integrations = integration_repository.device_integrations(item.dev_eui)
                integration_cache[item.dev_eui] = integrations
            status = deliver(
                item,
                integrations,
                postgres_http_path_suffix=settings.postgres_http_path_suffix,
            )
        except MissingSinkConfiguration as error:
            delivery_repository.mark_failed(
                item,
                str(error),
                http_status=None,
                blocked=True,
            )
            blocked_count += 1
        except Exception as error:  # noqa: BLE001 - retry ledger owns transport failures.
            status = getattr(error, "status", None)
            delivery_repository.mark_failed(
                item,
                f"{type(error).__name__}: {error}",
                http_status=status if isinstance(status, int) else None,
            )
            failed_count += 1
        else:
            delivery_repository.mark_delivered(item, http_status=status)
            delivered_count += 1
    return {
        "enabled": True,
        "claimed": len(items),
        "delivered": delivered_count,
        "failed": failed_count,
        "blocked": blocked_count,
        "configuration_snapshots_refreshed": refreshed,
        **delivery_repository.summary(),
    }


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


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _boolean(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"invalid boolean value: {value!r}")


def main() -> int:
    """Run one batch or continuously maintain the replay ledger."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    settings = ReplaySettings.from_env()
    delivery_repository = ArchiveDeliveryRepository(settings.archive_dsn)
    integration_repository = ArchiveIntegrationRepository(
        settings.archive_dsn,
        settings.core_dsn,
    )
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while not stopping:
        print(
            json.dumps(
                run_once(settings, delivery_repository, integration_repository),
                sort_keys=True,
            ),
            flush=True,
        )
        if args.once:
            break
        deadline = time.monotonic() + settings.interval_seconds
        while not stopping and time.monotonic() < deadline:
            time.sleep(min(1.0, deadline - time.monotonic()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "HttpResult",
    "MissingSinkConfiguration",
    "ReplaySettings",
    "deliver",
    "run_once",
]
