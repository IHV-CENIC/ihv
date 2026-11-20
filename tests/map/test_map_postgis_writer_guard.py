"""Exercise the deployed shell guard's startup, hold, and probe behavior."""

import os
from pathlib import Path
import signal
import subprocess
import time

import pytest
import yaml

MANIFEST = Path(__file__).resolve().parents[2] / "map/k8s/postgis-writer-guard.yaml"
PACKAGED_GUARD = MANIFEST.parents[1] / "postgres/writer_guard"


@pytest.fixture
def guard(tmp_path):
    """Stage the image-owned scripts and substitute only external processes."""
    document = yaml.safe_load(MANIFEST.read_text())
    for name, text in document["data"].items():
        packaged = (PACKAGED_GUARD / name).read_bytes()
        fallback_bytes = (
            packaged.removeprefix(b"#!/bin/sh\n") if name == "common.sh" else packaged
        )
        assert fallback_bytes == text.encode()
        (tmp_path / name).write_bytes(packaged)
    entrypoint = tmp_path / "docker-entrypoint.sh"
    entrypoint.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$ENTRYPOINT_RECORD"\nexit 17\n')
    entrypoint.chmod(0o700)
    ready = tmp_path / "pg_isready"
    ready.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" > "$PROBE_RECORD"\nexit "$PROBE_STATUS"\n'
    )
    ready.chmod(0o700)
    data = tmp_path / "volume"
    data.mkdir()
    env = {
        **os.environ,
        "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "TMPDIR": str(tmp_path),
        "IHV_WRITER_FENCE_PATH": str(data / ".ihv-writer-fenced"),
        "ENTRYPOINT_RECORD": str(tmp_path / "entrypoint-record"),
        "PROBE_RECORD": str(tmp_path / "probe-record"),
        "PROBE_STATUS": "0",
        "POSTGRES_USER": "fixture",
        "POSTGRES_DB": "fixture",
    }
    return tmp_path, env


def test_unfenced_start_preserves_upstream_arguments_and_status(guard):
    """Keep the existing image entrypoint contract when no fence exists."""
    root, env = guard
    args = ["postgres", "-c", "application_name=two words"]
    result = subprocess.run(["sh", str(root / "start.sh"), *args], env=env, timeout=3)
    assert result.returncode == 17
    assert (root / "entrypoint-record").read_text().splitlines() == args


@pytest.mark.parametrize("kind", ["file", "directory", "dangling_symlink"])
def test_fenced_start_stays_held_until_an_explicit_restart(guard, kind):
    """Removing a marker cannot silently release the already-held process."""
    root, env = guard
    fence = Path(env["IHV_WRITER_FENCE_PATH"])
    if kind == "file":
        fence.write_text("fenced")
    elif kind == "directory":
        fence.mkdir()
    else:
        fence.symlink_to(root / "absent")
    process = subprocess.Popen(
        ["sh", str(root / "start.sh"), "postgres"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 3
        while not (root / "ihv-postgres-writer-held").exists():
            assert process.poll() is None
            assert time.monotonic() < deadline
            time.sleep(0.02)
        assert not (root / "entrypoint-record").exists()
        for remove in [False, True]:
            if remove:
                fence.rmdir() if kind == "directory" else fence.unlink()
            for mode, expected in [("readiness", 1), ("liveness", 0)]:
                result = subprocess.run(
                    ["sh", str(root / "probe.sh"), mode], env=env, timeout=3
                )
                assert result.returncode == expected
            assert process.poll() is None
            assert not (root / "entrypoint-record").exists()
        process.terminate()
        assert process.wait(timeout=3) == 0
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=3)
    # A fresh process can start only after the persistent marker was removed.
    result = subprocess.run(["sh", str(root / "start.sh"), "postgres"], env=env, timeout=3)
    assert result.returncode == 17


@pytest.mark.parametrize("mode", ["readiness", "liveness"])
def test_unfenced_probes_check_tcp_and_propagate_database_failure(guard, mode):
    """Avoid treating the image's temporary initialization socket as ready."""
    root, env = guard
    for status in [0, 2]:
        result = subprocess.run(
            ["sh", str(root / "probe.sh"), mode],
            env={**env, "PROBE_STATUS": str(status)},
            timeout=3,
        )
        assert result.returncode == status
        assert (root / "probe-record").read_text().splitlines() == [
            "-h",
            "127.0.0.1",
            "-U",
            "fixture",
            "-d",
            "fixture",
        ]


@pytest.mark.parametrize("path", [None, "relative/fence", "/absent-writer-volume/fence"])
def test_invalid_fence_configuration_never_starts_postgres(guard, path):
    """Fail closed when the persistent fence cannot be checked."""
    root, env = guard
    env.pop("IHV_WRITER_FENCE_PATH")
    if path is not None:
        env["IHV_WRITER_FENCE_PATH"] = path
    result = subprocess.run(
        ["sh", str(root / "start.sh"), "postgres"], env=env, capture_output=True, timeout=3
    )
    assert result.returncode != 0
    assert not (root / "entrypoint-record").exists()


def test_guard_is_mounted_on_the_native_writer_with_a_persistent_fence():
    """Keep the marker on the data claim but outside replicated PostgreSQL contents."""
    objects = list(yaml.safe_load_all((MANIFEST.parent / "postgis-pgstac.yaml").read_text()))
    pod = next(d for d in objects if d["kind"] == "StatefulSet")["spec"]["template"]["spec"]
    writer = next(c for c in pod["containers"] if c["name"] == "postgis")
    assert writer["command"] == ["sh", "/writer-guard/start.sh"]
    env = {e["name"]: e["value"] for e in writer["env"]}
    fence = Path(env["IHV_WRITER_FENCE_PATH"])
    assert fence.parent == Path(env["PGDATA"]).parent
    assert not fence.is_relative_to(env["PGDATA"])
    volume = next(v for v in pod["volumes"] if v["name"] == "writer-guard")
    assert volume["emptyDir"]["sizeLimit"] == "1Mi"
    installer = next(c for c in pod["initContainers"] if c["name"] == "install-writer-guard")
    assert "ihv-operations@sha256:" in installer["image"]
    assert installer["command"] == [
        "cp",
        "/opt/ihv/postgis-writer-guard/common.sh",
        "/opt/ihv/postgis-writer-guard/probe.sh",
        "/opt/ihv/postgis-writer-guard/start.sh",
        "/writer-guard/",
    ]
    for mode in ["readiness", "liveness"]:
        assert writer[mode + "Probe"]["exec"]["command"] == [
            "sh",
            "/writer-guard/probe.sh",
            mode,
        ]
