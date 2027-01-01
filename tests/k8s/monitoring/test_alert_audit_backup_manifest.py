"""Require independent regional backup jobs without writer or key ownership changes."""

from pathlib import Path

import shutil
import subprocess

import pytest
import yaml

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    assert_prefers_west_in_north_america,
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


def test_backups_use_separate_regions_application_credentials_and_no_database_claims() -> None:
    """Export each region through verified TLS without privileged storage access.

    The central and East exports run in their own regions. The West export reads no claim, so
    it prefers us-west and can run in another North America region.
    """
    root = Path(__file__).resolve().parents[3]
    docs = manifest_documents(root / "k8s/monitoring/alert-audit-backup.yaml")
    recipient, *jobs = docs
    assert recipient["immutable"] is True
    assert (
        recipient["data"]["recipient.txt"]
        == (
            root / "storage/recovery/protection/chirpstack-archive-backup-recipient.txt"
        ).read_text()
    )
    assert {job["metadata"]["name"] for job in jobs} == {
        "ihv-alert-audit-backup-" + r for r in ("west", "central", "east")
    }
    for job in jobs:
        region = job["metadata"]["name"].removeprefix("ihv-alert-audit-backup-")
        spec = job["spec"]
        assert (
            spec["concurrencyPolicy"] == "Forbid"
            and spec["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 900
        )
        pod = pod_spec_of(job)
        if region == "west":
            assert_prefers_west_in_north_america(pod)
        else:
            assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-" + region
        assert pod["automountServiceAccountToken"] is False
        assert not any("persistentVolumeClaim" in v for v in pod["volumes"])
        secret_names = {v["secret"]["secretName"] for v in pod["volumes"] if "secret" in v}
        assert secret_names == {"map-postgis-native-ca"}
        assert pod["securityContext"]["runAsNonRoot"] is True
        container = pod["containers"][0]
        assert container["securityContext"]["readOnlyRootFilesystem"] is True
        assert (
            container["resources"]["requests"]["cpu"] == "1"
            and container["resources"]["requests"]["memory"] == "2Gi"
        )
        env = {item["name"]: item for item in container["env"]}
        assert env["BACKUP_REGION"]["value"] == region
        for variable, key in {
            "PGHOST": "host",
            "PGPORT": "port",
            "PGSSLMODE": "sslmode",
            "PGSSLROOTCERT": "sslrootcert",
        }.items():
            assert env[variable]["valueFrom"] == {
                "configMapKeyRef": {"name": "ihv-alert-audit-connection", "key": key}
            }
            assert "value" not in env[variable]
        assert (
            env["PGPASSWORD"]["valueFrom"]["secretKeyRef"]["name"]
            == "ihv-alert-audit-postgres-app"
        )
        assert all("identity" not in str(v) for v in pod["volumes"])


@pytest.mark.parametrize("region", ["west", "central", "east"])
@pytest.mark.parametrize(
    "success_time,fires",
    [(None, True), ("0+0x250", True), ("7200+0x250", False), ("3600+0x250", False)],
)
def test_backup_freshness_alert_detects_each_missing_or_stale_region(
    tmp_path: Path, region: str, success_time: str | None, fires: bool
) -> None:
    """Replay absence, stale success, fresh success, and the strict age boundary."""
    root = Path(__file__).resolve().parents[3]
    rule = next(
        item
        for item in manifest_documents(root / "k8s/monitoring/alert-audit-monitoring.yaml")[
            -1
        ]["spec"]["groups"][0]["rules"]
        if item.get("alert") == "IHVAlertAuditBackupStale"
    )
    series = []
    for location in ("west", "central", "east"):
        values = success_time if region == location else "7200+0x250"
        if values is not None:
            series.append(
                {
                    "series": 'kube_cronjob_status_last_successful_time{namespace="ihv-cenic",'
                    f'cronjob="ihv-alert-audit-backup-{location}"}}',
                    "values": values,
                }
            )
    series.append(
        {
            "series": 'kube_cronjob_status_last_successful_time{namespace="other",'
            f'cronjob="ihv-alert-audit-backup-{region}"}}',
            "values": "7200+0x250",
        }
    )
    # kube-state-metrics reports the CronJobs; the rule holds only then.
    series.append(
        {
            "series": 'kube_cronjob_info{namespace="ihv-cenic",'
            'cronjob="ihv-alert-audit-backup-west"}',
            "values": "1+0x250",
        }
    )
    labels = {"namespace": "ihv-cenic", "cronjob": "ihv-alert-audit-backup-" + region}
    annotations = {
        k: v.replace("{{ $labels.cronjob }}", labels["cronjob"])
        for k, v in rule["annotations"].items()
    }
    expected = (
        [{"exp_labels": {**rule["labels"], **labels}, "exp_annotations": annotations}]
        if fires
        else []
    )
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": [{"name": "backup", "rules": [rule]}]}))
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "30s",
                "tests": [
                    {
                        "interval": "1m",
                        "input_series": series,
                        "alert_rule_test": [
                            {
                                "eval_time": "4h",
                                "alertname": rule["alert"],
                                "exp_alerts": expected,
                            }
                        ],
                    }
                ],
            }
        )
    )
    promtool = shutil.which("promtool")
    assert promtool is not None
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_backup_freshness_alert_is_quiet_in_a_kube_state_metrics_gap(tmp_path: Path) -> None:
    """Hold no alert while kube-state-metrics reports no CronJob, as on January 1, 2027."""
    root = Path(__file__).resolve().parents[3]
    rule = next(
        item
        for item in manifest_documents(root / "k8s/monitoring/alert-audit-monitoring.yaml")[
            -1
        ]["spec"]["groups"][0]["rules"]
        if item.get("alert") == "IHVAlertAuditBackupStale"
    )
    # Fresh successes until 30m, then every kube-state-metrics series stops for an hour.
    series = [
        {
            "series": f'{name}{{namespace="ihv-cenic",'
            f'cronjob="ihv-alert-audit-backup-{region}"}}',
            "values": f"{value}+0x30 _x60",
        }
        for region in ("west", "central", "east")
        for name, value in (
            ("kube_cronjob_status_last_successful_time", 0),
            ("kube_cronjob_info", 1),
        )
    ]
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": [{"name": "backup", "rules": [rule]}]}))
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "30s",
                "tests": [
                    {
                        "interval": "1m",
                        "input_series": series,
                        "alert_rule_test": [
                            {"eval_time": when, "alertname": rule["alert"], "exp_alerts": []}
                            for when in ("20m", "50m", "85m")
                        ],
                    }
                ],
            }
        )
    )
    promtool = shutil.which("promtool")
    assert promtool is not None
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_regional_backups_run_one_published_image() -> None:
    """Run the same retry and privacy checks in every region from one CI-published image."""
    root = Path(__file__).resolve().parents[3]
    _, *jobs = manifest_documents(root / "k8s/monitoring/alert-audit-backup.yaml")
    images = {pod_spec_of(job)["containers"][0]["image"] for job in jobs}
    (image,) = images
    assert_pinned(image, OUR_REGISTRY + "ihv-alert-audit-backup")


def test_regional_backups_save_failed_logs_without_messages() -> None:
    """Save a failed backup's redacted output to S3 before NRP removes the finished Pod."""
    root = Path(__file__).resolve().parents[3]
    _, *jobs = manifest_documents(root / "k8s/monitoring/alert-audit-backup.yaml")
    cvat = manifest_resource(
        root / "storage/k8s/cvat-backend-backup.yaml", "CronJob", "cvat-backend-backup-west"
    )
    runtime = pod_spec_of(cvat)["initContainers"][0]
    for job in jobs:
        pod = pod_spec_of(job)
        (install,) = pod["initContainers"]
        assert install["image"] == runtime["image"]
        assert install["command"] == runtime["command"]
        container = pod["containers"][0]
        assert container["command"] == [
            "python3",
            "/failure-code/failure-logging.pyz",
            "--",
            "python3",
            "/workspace/storage/recovery/protection/alert_audit_backup.py",
        ]
        env = {item["name"]: item.get("value") for item in container["env"]}
        assert env["SEND_FAILURE_ALERTS"] == "0"
        assert env["PERSIST_COMMAND_LOGS_ONLY"] == "1"
        redacted = set(env["PERSIST_LOG_REDACT_ENV"].split(","))
        assert {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "PGPASSWORD"} <= redacted
        mounts = {m["name"]: m for m in container["volumeMounts"]}
        assert mounts["failure-code"]["readOnly"] is True
        volumes = {v["name"]: v for v in pod["volumes"]}
        assert "emptyDir" in volumes["failure-code"]
