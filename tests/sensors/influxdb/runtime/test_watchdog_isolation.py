"""Exercise isolated service checks, regional snapshots, and restore cleanup."""

from __future__ import annotations

import gzip
import os
from pathlib import Path
import runpy
import subprocess
from unittest.mock import Mock

import pytest
import yaml

from tests.support.influx_runtime_test_support import assert_central_backup_placement
from tests.support.influx_runtime_test_support import prepend_image_source_dirs
from tests.support.influx_runtime_test_support import watchdog as watchdog
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


ROOT = Path(__file__).resolve().parents[4]
RUNTIME = ROOT / "sensors/influxdb/runtime"
CHECKS = ("health", "bolt", "replication", "ingest", "bridge", "snapshots")


@pytest.mark.parametrize(
    "mode,token,dirs,expected,fails",
    [
        ("service", "token", [], set(CHECKS) - {"snapshots"}, False),
        ("snapshots", "", ["/snapshot/meta"], {"snapshots"}, False),
        ("", "token", ["/snapshot/meta"], set(), True),
        ("all", "token", ["/snapshot/meta"], set(), True),
        ("typo", "token", ["/snapshot/meta"], set(), True),
        ("service", "", [], set(), True),
        ("snapshots", "", [], set(), True),
    ],
)
def test_mode_selects_only_its_dependencies(
    watchdog, monkeypatch, mode, token, dirs, expected, fails
):
    """Use the deployed main entry point without storage or remote service access."""
    monkeypatch.setattr(watchdog, "MODE", mode)
    monkeypatch.setattr(watchdog, "TOKEN", token)
    monkeypatch.setattr(watchdog, "SNAP_DIRS", dirs)
    checks = {name: Mock() for name in CHECKS}
    for name, check in checks.items():
        monkeypatch.setattr(watchdog, f"check_{name}", check)
    monkeypatch.setattr(watchdog, "emit_event", Mock())
    monkeypatch.setattr(watchdog, "post_webhook", Mock())
    if fails:
        with pytest.raises(SystemExit) as error:
            watchdog.main()
        assert error.value.code == 1
    else:
        watchdog.main()
    assert {name for name, check in checks.items() if check.called} == expected
    assert bool(watchdog.problems) is fails


def test_event_posts_through_the_service_account_client(watchdog, monkeypatch, capsys):
    """A run result reaches the Kubernetes Events API through the shared client."""
    requests = []

    class Client:
        def request(self, path, **options):
            requests.append((path, options))

    monkeypatch.setattr(
        watchdog, "KubernetesServiceAccountClient", Mock(from_environment=Client)
    )
    watchdog.emit_event("InfluxWatchdogFailed", "x" * 1000, "Warning")
    ((path, options),) = requests
    assert path == f"/api/v1/namespaces/{watchdog.NAMESPACE}/events"
    assert options["method"] == "POST"
    assert options["content_type"] == "application/json"
    event = options["payload"]
    assert (event["reason"], event["type"]) == ("InfluxWatchdogFailed", "Warning")
    assert event["message"] == "x" * 900
    assert event["involvedObject"] == {
        "kind": "Service",
        "namespace": watchdog.NAMESPACE,
        "name": "nrp-thingsboard-influxdb-influxdb2",
    }
    assert "k8s event emitted: InfluxWatchdogFailed" in capsys.readouterr().out


def test_event_failure_does_not_fail_the_run(watchdog, monkeypatch, capsys):
    """A missing service-account mount is logged, and the watchdog result stands."""
    missing = Mock(side_effect=OSError("no token"))
    monkeypatch.setattr(
        watchdog, "KubernetesServiceAccountClient", Mock(from_environment=missing)
    )
    watchdog.emit_event("InfluxWatchdogPassed", "all 6 checks passed", "Normal")
    assert "(could not emit k8s event: no token)" in capsys.readouterr().out


def test_snapshot_mode_import_needs_no_secret(monkeypatch):
    """A credential-free regional job can load its real standalone entry point."""
    monkeypatch.delenv("INFLUX_TOKEN", raising=False)
    monkeypatch.setenv("WATCHDOG_MODE", "snapshots")
    prepend_image_source_dirs(monkeypatch)
    namespace = runpy.run_path(str(RUNTIME / "watchdog.py"), run_name="snapshot_test")
    assert namespace["TOKEN"] == ""


def test_mode_has_no_default(monkeypatch):
    """A caller that sets no mode gets no checks, so every Job must name its mode."""
    monkeypatch.delenv("WATCHDOG_MODE", raising=False)
    prepend_image_source_dirs(monkeypatch)
    namespace = runpy.run_path(str(RUNTIME / "watchdog.py"), run_name="mode_default_test")
    assert namespace["MODE"] == ""


@pytest.mark.parametrize("region", ["west", "central"])
def test_regional_jobs_have_only_their_own_readonly_mount(region):
    """An unavailable remote region cannot enter another job's mount dependencies."""
    suffix = "-central" if region == "central" else ""
    for filename in (
        f"influxdb-snapshot-check-{region}.yaml",
        f"influxdb-restore-drill{suffix}.yaml",
    ):
        job = yaml.safe_load((RUNTIME / filename).read_text())
        pod = pod_spec_of(job)
        assert pod["volumes"] == [
            {
                "name": "snapshots",
                "persistentVolumeClaim": {"claimName": f"influx-backup{suffix}"},
            }
        ]
        container = pod["containers"][0]
        assert container["volumeMounts"] == [
            {"name": "snapshots", "mountPath": "/snapshots", "readOnly": True}
        ]
        if region == "west":
            assert pod["nodeSelector"] == {"topology.kubernetes.io/region": "us-west"}
        else:
            assert_central_backup_placement(job)
        env = {item["name"]: item for item in container["env"]}
        if "snapshot-check" in filename:
            if region == "central":
                # A long pause must not leave more than 100 starts in the controller window.
                assert job["spec"]["suspend"] is False
                assert 10 <= job["spec"]["startingDeadlineSeconds"] <= 30 * 60
            assert env["WATCHDOG_MODE"]["value"] == "snapshots"
            assert env["SNAP_DIRS"]["value"] == "/snapshots/meta"
            assert not any("secretKeyRef" in e.get("valueFrom", {}) for e in env.values())
        else:
            assert env["SNAP_POOLS"]["value"] == "/snapshots"


@pytest.mark.parametrize("valid", [True, False])
def test_restore_drill_uses_selected_pool_and_cleans_scratch(tmp_path, valid):
    """Run the actual shell flow with local snapshots and a disposable fake database."""
    pool = tmp_path / "west"
    snapshot = pool / "meta/2026-09-14T230000Z"
    snapshot.mkdir(parents=True)
    (snapshot / "OK").touch()
    (snapshot / "kv.gz").write_bytes(gzip.compress(b"x" * 8192) if valid else b"bad gzip")
    (snapshot / "sql.gz").write_bytes(gzip.compress(b"sqlite"))
    before = {p.name: p.read_bytes() for p in snapshot.iterdir()}
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, script in {
        "influxd": (
            '#!/bin/sh\nmktemp -d "$TMPDIR/gosnowflake-cgo.XXXXXX" >/dev/null\n'
            'echo "msg=Listening"\nexec sleep 60\n'
        ),
        "influx": '#!/bin/sh\nprintf "ID\\nfirst\\nsecond\\n"\n',
    }.items():
        path = bin_dir / name
        write_executable(path, script)
    result = subprocess.run(
        ["bash", str(RUNTIME / "restore_drill.sh")],
        env={
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "SNAP_POOLS": str(pool),
            "TMPDIR": str(scratch),
            "INFLUX_ORG": "test",
            "INFLUX_TOKEN": "test",
        },
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == (0 if valid else 1), result.stdout + result.stderr
    assert "/snap-central" not in result.stdout
    assert not list(scratch.iterdir())
    assert {p.name: p.read_bytes() for p in snapshot.iterdir()} == before
    if valid:
        assert "passed on 1 selected pool(s)" in result.stdout
    else:
        assert "kv.gz unreadable" in result.stdout
