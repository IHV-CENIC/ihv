"""Contracts for recovered InfluxDB runtime code and image deployment."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
import yaml

from tests.support.influx_runtime_test_support import prepend_image_source_dirs


ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "sensors/influxdb/runtime"


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch):
    """Import standalone programs without starting their deployed main loops."""
    monkeypatch.setenv("INFLUX_TOKEN", "test-token")
    prepend_image_source_dirs(monkeypatch)
    return {
        name: runpy.run_path(str(RUNTIME / f"{name}.py"), run_name="test_runtime")
        for name in ("bridge", "snapshot_metadata", "reconcile_standby", "watchdog")
    }


@pytest.mark.parametrize(
    "value,number,text", [(True, 1.0, None), (12, 12.0, None), ("text", None, "text")]
)
def test_bridge_preserves_identity_and_values(runtime, value, number, text) -> None:
    """Keep the deployed device, measurement, value and timestamp mapping."""
    stamp = datetime(2026, 9, 7, tzinfo=timezone.utc)
    record = SimpleNamespace(
        values={"device_name": "sensor-a", "_field": "temperature", "_value": value},
        get_measurement=lambda: "weather",
        get_field=lambda: "temperature",
        get_value=lambda: value,
        get_time=lambda: stamp,
    )
    row = runtime["bridge"]["bridge_mapping"].record_to_row(
        record, runtime["bridge"]["bridge_store"].BucketTarget("org-a", "ihv")
    )
    assert row[:5] == (stamp, "sensor-a", "weather.temperature", number, text)
    assert row[5].adapted == {"device_name": "sensor-a"}
    assert row[6:] == ("ihv", "org-a")


def test_snapshot_rejects_empty_small_and_zeroed_bolt(runtime) -> None:
    """Never accept a corrupted metadata payload as a recoverable snapshot."""
    module = runtime["snapshot_metadata"]
    for data in (b"", b"a" * 20, b"\0" * 8192, module["BOLT_MAGIC"] + b"\0" * 8192):
        with pytest.raises(RuntimeError):
            module["verify_bolt"](data)
    assert module["verify_bolt"](module["BOLT_MAGIC"] + b"a" * 8192)


def test_runtime_manifests_use_images_and_preserve_storage() -> None:
    """Code mounts disappear while backup PVCs and credential references remain."""
    for path in RUNTIME.glob("influxdb-*.yaml"):
        manifest = yaml.safe_load(path.read_text())
        spec = manifest["spec"]
        if manifest["kind"] == "Deployment":
            assert spec["strategy"] == {"type": "Recreate", "rollingUpdate": None}
            assert spec["replicas"] == 1
            pod = spec["template"]["spec"]
            assert pod["containers"][0]["command"] == ["python", "/app/bridge.py"]
        else:
            pod = spec["jobTemplate"]["spec"]["template"]["spec"]
        container = pod["containers"][0]
        assert "@sha256:" in container["image"]
        assert not any("configMap" in volume for volume in pod.get("volumes", []))
        assert not any(m["mountPath"] == "/app" for m in container.get("volumeMounts", []))
        if "snapshot-check" not in path.name:
            assert any(
                "secretKeyRef" in item.get("valueFrom", {}) for item in container["env"]
            )
        if any(word in path.name for word in ("snapshot", "drill", "watchdog")):
            claims = {
                volume["persistentVolumeClaim"]["claimName"]
                for volume in pod.get("volumes", [])
            }
            if "watchdog" in path.name:
                assert not claims
                assert not container.get("volumeMounts")
                assert {e["name"]: e.get("value") for e in container["env"]}[
                    "WATCHDOG_MODE"
                ] == "service"
            else:
                assert len(claims) == 1
                assert claims <= {"influx-backup", "influx-backup-central"}


def test_build_archive_excludes_macos_metadata(tmp_path: Path) -> None:
    """Exercise the builder archive command with source files and AppleDouble metadata."""
    import os
    import subprocess
    import sys
    import tarfile

    context = tmp_path / "context"
    context.mkdir()
    source = context / "bridge.py"
    source.write_text("print('runtime')\n")
    (context / "._bridge.py").write_bytes(b"\0metadata")
    if sys.platform == "darwin":
        subprocess.run(
            ["xattr", "-w", "com.apple.metadata:test", "metadata", str(source)], check=True
        )
    builder = (ROOT / "k8s/images/build_runtime_image_in_k8s.sh").read_text()
    command = next(
        line for line in builder.splitlines() if "tar " in line and '"${archive_path}"' in line
    )
    archive = tmp_path / "context.tgz"
    subprocess.run(
        ["bash", "-c", command],
        env={**os.environ, "tmpdir": str(tmp_path), "archive_path": str(archive)},
        check=True,
    )
    with tarfile.open(archive) as packed:
        assert not any(Path(name).name.startswith("._") for name in packed.getnames())
        member = packed.extractfile("./bridge.py")
        assert member is not None
        assert member.read() == source.read_bytes()


def test_builder_freezes_script_before_waiting(tmp_path: Path) -> None:
    """Edits to a waiting builder cannot change the rest of its running invocation."""
    import subprocess

    source = (ROOT / "k8s/images/build_runtime_image_in_k8s.sh").read_text()
    prefix = source.split('here="', 1)[0]
    script = tmp_path / "builder.sh"
    script.write_text(
        prefix
        + 'printf "ready\\n"\nread -r signal\n'
        + "# padding to cross the shell read buffer\n" * 10000
        + 'printf "original\\n"\n'
    )
    process = subprocess.Popen(
        ["bash", str(script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    assert process.stdout.readline().strip() == "ready"
    script.write_text(prefix + 'printf "changed script with different offsets\\n"\nexit 7\n')
    stdout, stderr = process.communicate("continue\n", timeout=10)
    assert process.returncode == 0, stderr
    assert stdout.strip() == "original"


@pytest.mark.parametrize("fails", [False, True])
def test_timescale_connection_closes_after_transaction(runtime, monkeypatch, fails) -> None:
    """Close each connection after transaction exit, including failed operations."""
    from unittest.mock import MagicMock

    connect = MagicMock()
    connection = connect.return_value
    connection.__exit__.return_value = False
    monkeypatch.setattr(runtime["bridge"]["bridge_store"].psycopg2, "connect", connect)
    if fails:
        with pytest.raises(RuntimeError, match="query failed"):
            with runtime["bridge"]["bridge_store"].timescale_connection() as opened:
                assert opened is connection
                raise RuntimeError("query failed")
    else:
        with runtime["bridge"]["bridge_store"].timescale_connection() as opened:
            assert opened is connection
    assert connection.__exit__.call_args.args[0] is (RuntimeError if fails else None)
    connection.close.assert_called_once_with()
    assert [call[0] for call in connection.mock_calls] == ["__enter__", "__exit__", "close"]


def test_bridge_target_discovery_pages_and_filters(runtime, monkeypatch) -> None:
    """Keep organization identity when bucket names repeat across paginated results."""
    from unittest.mock import MagicMock

    module = runtime["bridge"]
    discover = module["discover_targets"]
    monkeypatch.setitem(discover.__globals__, "BUCKETS", ["ihv"])
    client = MagicMock()
    client.organizations_api().find_organizations.return_value = [
        SimpleNamespace(name="org-a"),
        SimpleNamespace(name="org-b"),
    ]
    client.buckets_api().find_buckets.side_effect = [
        SimpleNamespace(
            buckets=[SimpleNamespace(name="_internal")] * 99 + [SimpleNamespace(name="ihv")]
        ),
        SimpleNamespace(buckets=[SimpleNamespace(name="other")]),
        SimpleNamespace(buckets=[SimpleNamespace(name="ihv")]),
    ]
    targets = discover(client)
    assert [target.label for target in targets] == ["org-a/ihv", "org-b/ihv"]
    assert targets[0].organization == "org-a"
    assert targets[0].bucket == "ihv"
    assert [
        call.kwargs["offset"] for call in client.buckets_api().find_buckets.call_args_list
    ] == [0, 100, 0]
    with pytest.raises(AttributeError):
        targets[0].bucket = "changed"


def test_forward_empty_window_retains_target_and_advances_watermark(
    runtime, monkeypatch
) -> None:
    """A quiet target must advance its own watermark while querying its organization."""
    from datetime import timedelta
    from unittest.mock import MagicMock

    module = runtime["bridge"]
    sync = module["sync_forward"]
    stamp = datetime.now(timezone.utc) - timedelta(hours=2)
    target = module["bridge_store"].BucketTarget("org-a", "bucket-a")
    watermark = MagicMock(return_value=stamp)
    save = MagicMock()
    monkeypatch.setattr(module["bridge_store"], "get_watermark", watermark)
    monkeypatch.setattr(module["bridge_store"], "set_watermark", save)
    monkeypatch.setitem(sync.__globals__, "MAX_WINDOWS_PER_CYCLE", 1)
    monkeypatch.setattr(module["bridge_store"].psycopg2, "connect", MagicMock())
    client = MagicMock()
    client.query_api().query.return_value = []
    assert sync(client, target) == 0
    watermark.assert_called_once_with(target)
    query = client.query_api().query.call_args
    assert query.kwargs == {"org": "org-a"}
    assert 'from(bucket: "bucket-a")' in query.args[0]
    expected_stop = (
        stamp
        - timedelta(seconds=module["FORWARD_OVERLAP_S"])
        + timedelta(minutes=module["FORWARD_WINDOW_MIN"])
    )
    save.assert_called_once_with(target, expected_stop)
