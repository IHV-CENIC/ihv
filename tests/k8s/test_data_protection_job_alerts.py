"""Replay standalone data-protection Job failures through the namespace alert rules."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "k8s/monitoring/batch-job-alerts.yaml"
ALERT = "IHVDataProtectionJobFailed"
PART_OF = "app.kubernetes.io/part-of"
SEED = "ihv-pacific-seed-copy-20261129-b31405d2"
DATA_SEED = "ihv-data-east-seed-node-retry-1124"
OWNED_READBACK = "chirpstack-archive-backup-east-readback-29936000"
# A failed Pod attempt without the Job's terminal Failed condition.
FAILED_ATTEMPT = f'kube_job_status_failed{{namespace="ihv-cenic",job_name="{SEED}"}}'
# The bridge selects IHV alerts by team, and the runbook label names the coverage table.
ROUTING = {"severity": "warning", "team": "ihv", "runbook": "ihv-monitoring"}


def _groups() -> list[dict[str, Any]]:
    """Return the rule groups of the namespace-owned batch PrometheusRule."""
    documents = yaml.safe_load_all(MANIFEST.read_text())
    rule = next(item for item in documents if item and item["kind"] == "PrometheusRule")
    return rule["spec"]["groups"]


def _alert() -> dict[str, Any]:
    return next(
        rule for group in _groups() for rule in group["rules"] if rule.get("alert") == ALERT
    )


def _job_names() -> re.Pattern[str]:
    """Return the Job-name selector of the failed-Job term."""
    (selector,) = re.findall(r'job_name=~"([^"]+)"', _alert()["expr"])
    return re.compile(selector)


def _failed_series(job: str, values: str) -> dict[str, str]:
    labels = f'namespace="ihv-cenic",job_name="{job}",condition="true"'
    return {"series": f"kube_job_failed{{{labels}}}", "values": values}


def _owner_series(job: str, kind: str, values: str) -> dict[str, str]:
    owner, controller = (
        ("<none>", "<none>") if kind == "<none>" else (job.rsplit("-", 1)[0], "true")
    )
    labels = (
        f'namespace="ihv-cenic",job_name="{job}",owner_kind="{kind}",'
        f'owner_name="{owner}",owner_is_controller="{controller}"'
    )
    return {"series": f"kube_job_owner{{{labels}}}", "values": values}


def _expected(job: str) -> list[dict[str, Any]]:
    """Return the firing alert with its routing labels and rendered annotations."""
    annotations = {
        key: value.replace("{{ $labels.namespace }}", "ihv-cenic").replace(
            "{{ $labels.job_name }}", job
        )
        for key, value in _alert()["annotations"].items()
    }
    labels = {**ROUTING, "namespace": "ihv-cenic", "job_name": job}
    return [{"exp_labels": labels, "exp_annotations": annotations}]


@pytest.mark.parametrize(
    ("name", "job", "series", "firing"),
    [
        (
            "standalone_seed",
            SEED,
            [_failed_series(SEED, "1+0x40"), _owner_series(SEED, "<none>", "1+0x40")],
            {"5m": True},
        ),
        (
            "standalone_data_seed",
            DATA_SEED,
            [_failed_series(DATA_SEED, "1+0x40")],
            {"5m": True},
        ),
        (
            "observer_readback",
            "ihv-data-mirror-east-readback-1202-29936773",
            [_failed_series("ihv-data-mirror-east-readback-1202-29936773", "1+0x40")],
            {"5m": True},
        ),
        (
            "regional_report_copy",
            "regional-s3-report-copy-east-20261009",
            [_failed_series("regional-s3-report-copy-east-20261009", "1+0x40")],
            {"5m": True},
        ),
        (
            "cronjob_owned",
            OWNED_READBACK,
            [
                _failed_series(OWNED_READBACK, "1+0x40"),
                _owner_series(OWNED_READBACK, "CronJob", "1+0x40"),
            ],
            {"5m": False},
        ),
        (
            "cronjob_owner_scrape_gap",
            OWNED_READBACK,
            [
                _failed_series(OWNED_READBACK, "1+0x40"),
                _owner_series(OWNED_READBACK, "CronJob", "1 1 stale"),
            ],
            {"10m": False},
        ),
        (
            "failed_attempt_awaiting_retry",
            SEED,
            [{"series": FAILED_ATTEMPT, "values": "1+0x40"}],
            {"5m": False},
        ),
        (
            "deleted_after_failure",
            SEED,
            [_failed_series(SEED, "1 1 1 1 1 stale")],
            {"20m": True, "40m": False},
        ),
        (
            "splat_failure",
            "video-splat-test",
            [_failed_series("video-splat-test", "1+0x40")],
            {"5m": False},
        ),
        (
            "cronjob_run_name",
            "ihv-data-mirror-east-29936773",
            [_failed_series("ihv-data-mirror-east-29936773", "1+0x40")],
            {"5m": False},
        ),
    ],
)
def test_standalone_data_protection_failure_with_prometheus(
    tmp_path: Path,
    name: str,
    job: str,
    series: list[dict[str, str]],
    firing: dict[str, bool],
) -> None:
    """Fire for a failed standalone Job and never for CronJob runs or other batch Jobs."""
    executable = shutil.which("promtool")
    assert executable, "promtool is required for data-protection rule verification"
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": _groups()}))
    tests = [
        {"eval_time": at, "alertname": ALERT, "exp_alerts": _expected(job) if fires else []}
        for at, fires in firing.items()
    ]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rule_file)],
                "evaluation_interval": "1m",
                "tests": [
                    {
                        "name": name,
                        "interval": "1m",
                        "input_series": series,
                        "alert_rule_test": tests,
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        [executable, "test", "rules", str(replay)], text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_rule_covers_each_labeled_standalone_job_manifest() -> None:
    """Keep the name selector in step with the labeled standalone Job manifests."""
    names = [
        document["metadata"]["name"]
        for path in sorted((ROOT / "storage/k8s").glob("*.yaml"))
        for document in yaml.safe_load_all(path.read_text())
        if document
        and document.get("kind") == "Job"
        and document["metadata"].get("labels", {}).get(PART_OF) == "ihv-data-protection"
    ]
    assert "ihv-data-mirror-east-readback" in names
    selector = _job_names()
    assert [name for name in names if not selector.fullmatch(name)] == []


@pytest.mark.parametrize(
    ("job", "matched"),
    [
        ("ihv-east-seed-copy-20261127-207a185e", True),
        ("ihv-east-seed-independent-1127-207a185e", True),
        ("ihv-south-east-seed-copy-20261203-0a1b2c3d", True),
        ("map-dagster-artifacts-east-readback-1202-29936413", True),
        ("regional-s3-report-ranges-east-20261011", True),
        ("ihv-seed-copy-20261203", False),
        ("ihv-data-mirror-pacific-29936773", False),
        ("ihv-reference-ingest-nightly-29936880", False),
        ("export-splat-test", False),
    ],
)
def test_selector_names_the_standalone_job_families(job: str, matched: bool) -> None:
    """Match seed, readback, and regional report Jobs, not CronJob runs or Splat Jobs."""
    assert bool(_job_names().fullmatch(job)) is matched
