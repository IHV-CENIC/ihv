"""Contracts for the archive watchdog checks that read the Compose stack."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.chirpstack.local_archive import watchdog_compose_checks
from tests.support.chirpstack_watchdog_test_support import StaticRunner, watchdog_config


def _snapshot(**overrides: float | int) -> dict[str, float | int]:
    """Build a healthy database snapshot, with overrides for the failing field."""

    values: dict[str, float | int] = {
        "application_age_seconds": 10,
        "gateway_age_seconds": 12,
        "application_qos0_after_cutoff": 0,
        "gateway_qos0_after_cutoff": 0,
        "pending": 0,
        "in_progress": 14,
        "blocked": 0,
        "outstanding": 14,
        "oldest_outstanding_age_seconds": 3,
    }
    values.update(overrides)
    return values


def test_receipt_qos_and_backlog_checks_accept_healthy_snapshot(tmp_path: Path) -> None:
    """Pass every receipt, QoS, and backlog check on a healthy database snapshot."""

    config = watchdog_config(tmp_path)
    snapshot = _snapshot()

    checks = (
        watchdog_compose_checks.receipt_check(snapshot, "application", 180),
        watchdog_compose_checks.receipt_check(snapshot, "gateway", 180),
        watchdog_compose_checks.qos_check(snapshot, config.qos_cutoff),
        watchdog_compose_checks.backlog_check(snapshot, config),
    )

    assert all(check.ok for check in checks)
    assert checks[-1].details["in_progress"] == 14


def test_receipt_freshness_uses_evaluation_clock_for_concurrent_inserts() -> None:
    """A concurrently committed receipt cannot appear newer than the freshness clock."""

    sql = watchdog_compose_checks.DATABASE_SNAPSHOT_SQL

    assert sql.count("clock_timestamp() - max(captured_at)") == 2
    assert "now() - max(captured_at)" not in sql


@pytest.mark.parametrize(
    ("snapshot", "failed_name"),
    [
        (_snapshot(application_age_seconds=181), "application-receipt-freshness"),
        (_snapshot(gateway_age_seconds=181), "gateway-receipt-freshness"),
        (_snapshot(gateway_age_seconds=-1), "gateway-receipt-freshness"),
        (_snapshot(application_qos0_after_cutoff=1), "post-rollout-qos"),
        (_snapshot(gateway_qos0_after_cutoff=1), "post-rollout-qos"),
        (_snapshot(blocked=1), "delivery-backlog"),
        (_snapshot(outstanding=301), "delivery-backlog"),
        (_snapshot(oldest_outstanding_age_seconds=301), "delivery-backlog"),
    ],
)
def test_data_checks_reject_stale_qos0_and_backlog(
    tmp_path: Path,
    snapshot: dict[str, float | int],
    failed_name: str,
) -> None:
    """Name the failed check for each stale receipt, QoS breach, and backlog breach."""

    config = watchdog_config(tmp_path)
    checks = (
        watchdog_compose_checks.receipt_check(snapshot, "application", 180),
        watchdog_compose_checks.receipt_check(snapshot, "gateway", 180),
        watchdog_compose_checks.qos_check(snapshot, config.qos_cutoff),
        watchdog_compose_checks.backlog_check(snapshot, config),
    )

    assert failed_name in {check.name for check in checks if not check.ok}


def test_service_and_bridge_checks_cover_both_brokers(tmp_path: Path) -> None:
    """Report each broker's process state and confirm the archive bridge topic."""

    config = watchdog_config(tmp_path)
    services = {
        "mosquitto": {"State": {"Running": True, "Status": "running"}},
        "mosquitto-archive": {"State": {"Running": False, "Status": "exited"}},
    }

    primary = watchdog_compose_checks.service_check(
        services, "mosquitto", "primary-broker-process"
    )
    private = watchdog_compose_checks.service_check(
        services, "mosquitto-archive", "private-broker-process"
    )
    bridge = watchdog_compose_checks.bridge_check(config, StaticRunner("1"))

    assert primary.ok
    assert not private.ok
    assert bridge.ok
    assert "ihv-archive-bridge/state" in bridge.details["topic"]


def test_database_snapshot_embeds_only_validated_qos_cutoff(tmp_path: Path) -> None:
    """Put the validated cutoff into the snapshot query and leave no placeholder behind."""

    config = watchdog_config(tmp_path)
    runner = StaticRunner('{"application_age_seconds": 1}')

    assert watchdog_compose_checks.database_snapshot(config, runner) == {
        "application_age_seconds": 1
    }
    command = runner.commands[0]
    assert "__QOS_CUTOFF__" not in command[-1]
    assert config.qos_cutoff in command[-1]
