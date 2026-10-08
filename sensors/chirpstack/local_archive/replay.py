"""Replay local PostgreSQL uplinks to the three idempotent external sensor sinks."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
import signal
import time
from typing import Any, Mapping

from sensors.chirpstack.local_archive import delivery_sinks
from sensors.chirpstack.local_archive.delivery_contracts import DeviceIntegrations
from sensors.chirpstack.local_archive.delivery_repository import (
    ArchiveDeliveryRepository,
)
from sensors.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)
from sensors.chirpstack.local_archive import schema as archive_schema
from sensors.chirpstack.local_archive.schema import SINKS
from common.environment import comma_separated_env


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
    thingsboard_api_key: str = field(default="", repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ReplaySettings":
        """Load replay policy while defaulting to no external network access."""

        source = os.environ if env is None else env
        selected = comma_separated_env(
            "ARCHIVE_REPLAY_SINKS",
            SINKS,
            source,
        )
        if not selected or not set(selected).issubset(SINKS):
            raise ValueError("ARCHIVE_REPLAY_SINKS contains an unsupported sink")
        batch_size = int(source.get("ARCHIVE_REPLAY_BATCH_SIZE", "100"))
        lease_seconds = int(source.get("ARCHIVE_REPLAY_LEASE_SECONDS", "120"))
        interval_seconds = float(source.get("ARCHIVE_REPLAY_INTERVAL_SECONDS", "30"))
        if batch_size < 1 or lease_seconds < 1 or interval_seconds <= 0:
            raise ValueError("replay batch, lease, and interval values must be positive")
        return cls(
            thingsboard_api_key=source.get("ARCHIVE_THINGSBOARD_API_KEY", ""),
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


def run_once(
    settings: ReplaySettings,
    delivery_repository: ArchiveDeliveryRepository,
    integration_repository: ArchiveIntegrationRepository,
) -> dict[str, Any]:
    """Return batch outcomes and ledger counts while preserving legacy flat fields."""

    refreshed = integration_repository.snapshot_integrations()
    batch = {"claimed": 0, "delivered": 0, "failed": 0, "blocked": 0}
    if not settings.enabled:
        ledger = delivery_repository.summary()
        return {
            "enabled": False,
            "claimed": 0,
            "configuration_snapshots_refreshed": refreshed,
            **ledger,
            "batch": batch,
            "ledger": ledger,
        }
    integration_cache: dict[str, DeviceIntegrations] = {}
    for _ in range(settings.batch_size):
        items = delivery_repository.claim_deliveries(
            1, settings.lease_seconds, sinks=settings.sinks
        )
        if not items:
            break
        item = items[0]
        batch["claimed"] += 1
        try:
            integrations = integration_cache.get(item.dev_eui)
            if integrations is None:
                integrations = integration_repository.device_integrations(item.dev_eui)
                integration_cache[item.dev_eui] = integrations
            status = delivery_sinks.deliver(
                item,
                integrations,
                postgres_http_path_suffix=settings.postgres_http_path_suffix,
                thingsboard_api_key=settings.thingsboard_api_key,
            )
        except delivery_sinks.MissingSinkConfiguration as error:
            delivery_repository.mark_failed(
                item,
                str(error),
                http_status=None,
                blocked=True,
            )
            batch["blocked"] += 1
        except Exception as error:  # noqa: BLE001 - retry ledger owns transport failures.
            error_status = getattr(error, "status", None)
            delivery_repository.mark_failed(
                item,
                f"{type(error).__name__}: {error}",
                http_status=error_status if isinstance(error_status, int) else None,
            )
            batch["failed"] += 1
        else:
            delivery_repository.mark_delivered(item, http_status=status)
            batch["delivered"] += 1
    ledger = delivery_repository.summary()
    return {
        "enabled": True,
        **batch,
        "configuration_snapshots_refreshed": refreshed,
        **ledger,
        "batch": batch,
        "ledger": ledger,
    }


def _required(env: Mapping[str, str], name: str) -> str:
    """Read one required non-empty environment value, naming it in the failure."""

    value = env.get(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _boolean(value: str) -> bool:
    """Parse one environment flag, rejecting any spelling the contract omits.

    An unrecognized value fails rather than defaulting, because a misspelled flag must
    not silently disable replay.

    Raises:
        ValueError: If the value is not a recognized boolean spelling.
    """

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
    archive_schema.initialize_archive_database(settings.archive_dsn)
    delivery_repository = ArchiveDeliveryRepository(settings.archive_dsn)
    integration_repository = ArchiveIntegrationRepository(
        settings.archive_dsn,
        settings.core_dsn,
    )
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        """Ask the replay loop to finish its current item and exit."""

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
    "ReplaySettings",
    "run_once",
]
