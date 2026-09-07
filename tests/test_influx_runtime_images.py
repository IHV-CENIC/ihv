"""Contracts for recovered InfluxDB runtime code and image deployment."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "dashboard/influxdb/runtime"


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch):
    """Import standalone programs without starting their deployed main loops."""
    monkeypatch.setenv("INFLUX_TOKEN", "test-token")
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
    row = runtime["bridge"]["record_to_row"](record, "ihv")
    assert row[:5] == (stamp, "sensor-a", "weather.temperature", number, text)
    assert row[5].adapted == {"device_name": "sensor-a"}
    assert row[6] == "ihv"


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
        assert any("secretKeyRef" in item.get("valueFrom", {}) for item in container["env"])
        if any(word in path.name for word in ("snapshot", "drill", "watchdog")):
            claims = {
                volume["persistentVolumeClaim"]["claimName"] for volume in pod["volumes"]
            }
            assert claims == {"influx-backup", "influx-backup-central"}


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
    builder = (ROOT / "map/scripts/build_field_capture_image_in_k8s.sh").read_text()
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

    source = (ROOT / "map/scripts/build_field_capture_image_in_k8s.sh").read_text()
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
