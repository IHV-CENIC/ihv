"""Replay the per-check Mac watchdog alerts and the dead-man suppression with promtool."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource

ROOT = Path(__file__).parents[3]
ALERTS = ROOT / "k8s/monitoring/mac-watchdog-alerts.yaml"
CRONJOB_ALERTS = ROOT / "k8s/monitoring/ihv-cronjob-alerts.yaml"
DEADMAN = "IHVChirpStackArchiveDeadmanStale"
POD = 'namespace="ihv-cenic",pod="map-sensor-ingestion-a"'
SOURCE = f'{POD},watchdog_id="chirpstack-archive"'
BACKUP = f'{POD},watchdog_id="chirpstack-archive-backup"'


def _rules() -> list[dict[str, Any]]:
    """Return the watchdog rules and the archive dead-man rule as one rule group."""

    watchdog = manifest_resource(
        manifest_documents(ALERTS), "PrometheusRule", "ihv-mac-watchdog"
    )
    cronjob = manifest_resource(manifest_documents(CRONJOB_ALERTS), "PrometheusRule")
    deadman = [
        rule
        for group in cronjob["spec"]["groups"]
        for rule in group["rules"]
        if rule.get("alert") == DEADMAN
    ]
    (group,) = watchdog["spec"]["groups"]
    return [{**group, "rules": [*group["rules"], *deadman]}]


def _replay(tmp_path: Path, series: list[dict[str, str]], tests: list[dict[str, Any]]) -> None:
    """Run promtool over the series and the expected alert states."""

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for the watchdog alert replay"
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": _rules()}))
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "30s",
                "tests": [
                    {"interval": "1m", "input_series": series, **test} for test in tests
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _firing(alert: str, eval_time: str, count: int) -> dict[str, Any]:
    """Expect a number of firing series for one alert at one time."""

    return {
        "expr": f'count(ALERTS{{alertname="{alert}",alertstate="firing"}}) or vector(0)',
        "eval_time": eval_time,
        "exp_samples": [{"labels": "{}", "value": count}],
    }


def _expect(*samples: dict[str, Any]) -> dict[str, Any]:
    """Build one promtool test from alert counts."""

    return {"promql_expr_test": list(samples)}


def _deadman_failing() -> list[dict[str, str]]:
    """The dead-man has not succeeded for an hour."""

    labels = 'namespace="nrp-thingsboard",cronjob="ihv-chirpstack-archive-deadman"'
    return [
        {
            "series": f"ihv:cronjob_last_success_age_seconds:max{{{labels}}}",
            "values": "3600+60x20",
        },
        {"series": f"ihv:cronjob_last_success_time_seconds:max{{{labels}}}", "values": "0x20"},
    ]


def test_each_failed_check_alerts_once_with_its_own_identity(tmp_path: Path) -> None:
    """A delivery check and a backup check fire two separate alerts after two minutes."""

    series = [
        {"series": f"ihv_watchdog_heartbeat_age_seconds{{{SOURCE}}}", "values": "30x20"},
        {
            "series": f'ihv_watchdog_check_failing{{{SOURCE},check="delivery-thingsboard"}}',
            "values": "1x20",
        },
        {
            "series": f'ihv_watchdog_check_failing{{{SOURCE},check="archive-backup"}}',
            "values": "1x20",
        },
        {
            "series": f'ihv_watchdog_check_exit_code{{{SOURCE},check="archive-backup"}}',
            "values": "3x20",
        },
        *_deadman_failing(),
    ]
    description = (
        "The Mac archive watchdog check archive-backup failed in its newest heartbeat. "
        "Exit code 3. If an archive dead-man alert also fires, the heartbeat is stale and "
        "this is the last reported state. The authorized "
        "/chirpstack-integration/watchdog-heartbeat route returns the summary of each failed "
        "check for watchdog_id chirpstack-archive or chirpstack-archive-backup."
    )
    labels = {"namespace": "ihv-cenic", "team": "ihv", "severity": "critical"}
    _replay(
        tmp_path,
        series,
        [
            _expect(
                _firing("IHVLoRaWANDeliveryFailing", "1m", 0),
                _firing("IHVLoRaWANDeliveryFailing", "3m", 1),
                _firing("IHVMacWatchdogCheckFailing", "3m", 1),
                # The heartbeat is fresh, so the per-check alerts replace the dead-man alert.
                _firing(DEADMAN, "10m", 0),
            ),
            {
                "alert_rule_test": [
                    {
                        "eval_time": "5m",
                        "alertname": "IHVMacWatchdogCheckFailing",
                        "exp_alerts": [
                            {
                                "exp_labels": {
                                    **labels,
                                    "check": "archive-backup",
                                    "runbook": "ihv-monitoring",
                                },
                                "exp_annotations": {
                                    "summary": "Mac archive check archive-backup is failing",
                                    "description": description,
                                },
                            }
                        ],
                    }
                ]
            },
        ],
    )


@pytest.mark.parametrize(
    ("exported", "delivery_alerts", "metrics_missing"),
    [
        # The watchdog stopped: its last failed check stays, so no recovery email goes out.
        pytest.param(True, 1, 0, id="stale-heartbeat"),
        # The sensor API is down: every watchdog series is absent.
        pytest.param(False, 0, 1, id="metrics-missing"),
    ],
)
def test_dead_man_alerts_when_the_heartbeat_is_stale_or_missing(
    tmp_path: Path, exported: bool, delivery_alerts: int, metrics_missing: int
) -> None:
    """Without a fresh heartbeat the dead-man fires, and a failed check keeps its state."""

    series = _deadman_failing()
    if exported:
        age = f"ihv_watchdog_heartbeat_age_seconds{{{SOURCE}}}"
        failing = f'ihv_watchdog_check_failing{{{SOURCE},check="delivery-thingsboard"}}'
        series += [
            {"series": age, "values": "400+60x20"},
            {"series": failing, "values": "1x20"},
        ]
    _replay(
        tmp_path,
        series,
        [
            _expect(
                _firing("IHVLoRaWANDeliveryFailing", "5m", delivery_alerts),
                _firing(DEADMAN, "5m", 1),
                _firing("IHVMacWatchdogMetricsMissing", "11m", metrics_missing),
            )
        ],
    )


@pytest.mark.parametrize(
    "archive_names_it",
    [
        pytest.param(True, id="both-heartbeats"),
        # The aggregate post failed, so only the backup heartbeat names the failure.
        pytest.param(False, id="backup-heartbeat-only"),
    ],
)
def test_backup_check_alerts_once_from_either_heartbeat(
    tmp_path: Path, archive_names_it: bool
) -> None:
    """A backup check fails in one or both heartbeats and sends one alert."""

    series = [
        {"series": f"ihv_watchdog_heartbeat_age_seconds{{{BACKUP}}}", "values": "30x20"},
        {
            "series": f'ihv_watchdog_check_failing{{{BACKUP},check="archive-backup"}}',
            "values": "1x20",
        },
    ]
    if archive_names_it:
        series.append(
            {
                "series": f'ihv_watchdog_check_failing{{{SOURCE},check="archive-backup"}}',
                "values": "1x20",
            }
        )
    _replay(tmp_path, series, [_expect(_firing("IHVMacWatchdogCheckFailing", "5m", 1))])


def test_recovered_check_clears_its_alert(tmp_path: Path) -> None:
    """The failing series ends when the check passes, and its alert clears."""

    series = [
        {"series": f"ihv_watchdog_heartbeat_age_seconds{{{SOURCE}}}", "values": "30x20"},
        {
            "series": f'ihv_watchdog_check_failing{{{SOURCE},check="delivery-influxdb"}}',
            "values": "1x5 _x15",
        },
    ]
    _replay(
        tmp_path,
        series,
        [
            _expect(
                _firing("IHVLoRaWANDeliveryFailing", "4m", 1),
                _firing("IHVLoRaWANDeliveryFailing", "12m", 0),
            )
        ],
    )
