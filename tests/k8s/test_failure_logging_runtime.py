"""Exercise the exact standalone failure package without the checkout on Python's path."""

from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from k8s.failure_logging.failure_logging_runtime import build_runtime_archive


def test_runtime_archive_is_reproducible_and_keeps_the_application_path(tmp_path):
    """The ZIP supplies helpers while the original child keeps its own Python path."""
    payload = build_runtime_archive()
    assert payload == build_runtime_archive()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert all(name.endswith(".py") for name in archive.namelist())
        assert "k8s/failure_logging/persist_k8s_failure_logs.py" in archive.namelist()
        assert "common/values/time_helpers.py" in archive.namelist()
    path = tmp_path / "runtime.pyz"
    path.write_bytes(payload)
    # A different application package catches accidental PYTHONPATH overrides.
    app = tmp_path / "application"
    app.mkdir()
    (app / "common.py").write_text("VALUE = 'original application'\n")
    result = subprocess.run(
        [
            sys.executable,
            str(path),
            "--",
            sys.executable,
            "-c",
            "import common,os; print(common.VALUE); print(os.environ['PYTHONPATH'])",
        ],
        env={**os.environ, "PYTHONPATH": str(app), "SEND_FAILURE_ALERTS": "0"},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["original application", str(app)]


def test_all_direct_monitoring_owners_use_bounded_command_only_capture():
    """Keep application commands, helper limits, and notification ownership."""
    import yaml

    root = Path(__file__).resolve().parents[2]
    targets = {
        "sensors/purpleair/k8s/purpleair-sync.yaml": [
            "python",
            "-m",
            "sensors.purpleair.sync",
        ],
        "yolo/k8s/cvat-import-worker-autoscaler.yaml": ["python3", "/opt/ihv/autoscaler.py"],
        "yolo/k8s/cvat-postgres-tls-health.yaml": [
            "python",
            "-m",
            "map.postgres.postgres_tls_probe",
        ],
        "sensors/thingsboard/k8s/weather-gov-observation-sync.yaml": [
            "python",
            "-m",
            "sensors.thingsboard.weather_gov_observation_sync",
        ],
        "k8s/monitoring/chirpstack-archive-backup-deadman.yaml": [
            "python3",
            "-m",
            "sensors.chirpstack.chirpstack_archive_deadman",
        ],
        "k8s/monitoring/prometheus-email-bridge.yaml": [
            "python3",
            "-m",
            "k8s.monitoring.prometheus_alert_email_bridge",
        ],
    }
    for name, command in targets.items():
        job = next(
            d
            for d in yaml.safe_load_all((root / name).read_text())
            if d.get("kind") == "CronJob"
        )
        pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        child = pod["containers"][0]
        archive_path = child["command"][1]
        assert child["command"][:3] == [command[0], archive_path, "--"]
        assert child["command"][3 : 3 + len(command)] == command
        env = {e["name"]: e for e in child["env"]}
        assert env["PERSIST_COMMAND_LOGS_ONLY"]["value"] == "1"
        assert env["SEND_FAILURE_ALERTS"]["value"] == "0"
        assert env["PERSIST_LOG_MAX_BYTES"]["value"] == "1048576"
        assert env["PERSIST_HELPER_TIMEOUT_SECONDS"]["value"] == "30"
        assert "AWS_SECRET_ACCESS_KEY" in env["PERSIST_LOG_REDACT_ENV"]["value"].split(",")
        assert not any(
            "persistentVolumeClaim" in v or "configMap" in v for v in pod["volumes"]
        )
        if name.endswith("chirpstack-archive-backup-deadman.yaml"):
            assert archive_path == "/opt/ihv-runtime/failure-logging.pyz"
            assert "/ihv-failure-runtime@sha256:" in child["image"]
        elif name.endswith("prometheus-email-bridge.yaml"):
            assert archive_path == "/app/scripts/failure-logging.pyz"
            assert env["PYTHONPATH"]["value"] == f"{archive_path}:/app/scripts"
            assert pod["initContainers"][0]["args"] == ["cp -R /opt/ihv-runtime/. /runtime/"]
        else:
            assert archive_path == "/failure-code/failure-logging.pyz"
            installer = pod["initContainers"][0]
            assert "/ihv-failure-runtime@sha256:" in installer["image"]
            assert installer["securityContext"]["runAsNonRoot"] is True
            assert installer["command"] == [
                "cp",
                "/opt/ihv-runtime/failure-logging.pyz",
                archive_path,
            ]
            assert any(
                m.get("readOnly") for m in child["volumeMounts"] if m["name"] == "failure-code"
            )
