"""Exercise the exact standalone failure package without the checkout on Python's path."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from k8s.failure_logging.failure_logging_runtime import build_runtime_archive

from tests.support.failure_log_s3_test_support import recording_s3_puts
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of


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

    root = Path(__file__).resolve().parents[3]
    targets = {
        "vision/cvat/k8s/cvat-import-worker-autoscaler.yaml": [
            "python3",
            "/opt/ihv/autoscaler.py",
        ],
        "vision/cvat/k8s/cvat-postgres-tls-health.yaml": [
            "python",
            "-m",
            "map.postgres.postgres_tls_probe",
        ],
        "sensors/thingsboard/k8s/weather-gov-observation-sync.yaml": [
            "python",
            "-m",
            "sensors.thingsboard.weather_gov.observation_sync",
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
        "sensors/thingsboard/k8s/thingsboard-mirror-refresh.yaml": [
            "python3",
            "-m",
            "sensors.thingsboard.mirror_refresh",
        ],
    }
    for name, command in targets.items():
        job = manifest_resource(root / name, "CronJob")
        pod = pod_spec_of(job)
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
        if name.endswith(
            ("chirpstack-archive-backup-deadman.yaml", "thingsboard-mirror-refresh.yaml")
        ):
            assert archive_path == "/opt/ihv-runtime/failure-logging.pyz"
            assert_pinned(child["image"], OUR_REGISTRY + "ihv-failure-runtime")
        elif name.endswith("prometheus-email-bridge.yaml"):
            assert archive_path == "/app/scripts/failure-logging.pyz"
            assert env["PYTHONPATH"]["value"] == f"{archive_path}:/app/scripts"
            assert pod["initContainers"][0]["args"] == ["cp -R /opt/ihv-runtime/. /runtime/"]
        else:
            assert archive_path == "/failure-code/failure-logging.pyz"
            installer = pod["initContainers"][0]
            assert_pinned(installer["image"], OUR_REGISTRY + "ihv-failure-runtime")
            assert installer["securityContext"]["runAsNonRoot"] is True
            assert installer["command"] == [
                "cp",
                "/opt/ihv-runtime/failure-logging.pyz",
                archive_path,
            ]
            assert any(
                m.get("readOnly") for m in child["volumeMounts"] if m["name"] == "failure-code"
            )


def test_zip_runtime_imports_its_helpers_without_shadowing_the_application(tmp_path):
    """Archive a packaged failure while the application keeps its own common module."""
    archive = tmp_path / "failure-logging.pyz"
    archive.write_bytes(build_runtime_archive())
    app = tmp_path / "app"
    (app / "common").mkdir(parents=True)
    (app / "common" / "__init__.py").write_text("VALUE='original application'\n")
    with recording_s3_puts() as (endpoint, uploads):
        result = subprocess.run(
            [
                sys.executable,
                str(archive),
                "--",
                sys.executable,
                "-c",
                "import common; print(common.VALUE); raise SystemExit(13)",
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(app),
                "SEND_FAILURE_ALERTS": "0",
                "PERSIST_COMMAND_LOGS_ONLY": "1",
                "PERSIST_LOG_MAX_BYTES": "128",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "POD_NAME": "zip-fixture",
                "POD_NAMESPACE": "fixture-ns",
            },
            cwd=app,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == 13 and "original application" in result.stdout
    artifacts = {Path(key).name: value for key, value in uploads.items()}
    assert set(artifacts) == {
        "stdout.log",
        "stderr.log",
        "wrapped-command.env",
        "metadata.env",
    }, result.stderr
    assert artifacts["stdout.log"] == b"original application\n"
