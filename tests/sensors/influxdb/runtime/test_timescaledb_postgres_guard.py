"""Exercise the PGDATA guard that the TimescaleDB image runs as bin/postgres."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess

import pytest
from tests.support.shell_script_test_support import write_executable


RUNTIME = Path(__file__).resolve().parents[4] / "sensors/influxdb/runtime"
GUARD = RUNTIME / "timescaledb-postgres-guard.sh"


def _install(tmp_path: Path) -> tuple[Path, Path]:
    """Lay out one version folder as the image does, with a recording real binary."""
    version = tmp_path / "usr/lib/postgresql/16"
    (version / "bin").mkdir(parents=True)
    (version / "ihv-real-bin").mkdir()
    wrapper = version / "bin/postgres"
    shutil.copy(GUARD, wrapper)
    wrapper.chmod(0o755)
    record = tmp_path / "record"
    write_executable(
        version / "ihv-real-bin/postgres",
        "#!/bin/sh\n"
        f'{{ echo "pid $$"; for a in "$@"; do echo "arg $a"; done; }} > "{record}"\n',
    )
    return wrapper, record


def _run(wrapper: Path, *args: str, env: dict[str, str] | None = None):
    """Start the wrapper as Patroni does and return the process and its result."""
    process = subprocess.Popen(
        ["/bin/sh", "-c", 'exec "$0" "$@"', str(wrapper), *args],
        env={"PATH": os.defpath, **(env or {})},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stdout, stderr = process.communicate(timeout=10)
    return process, stdout, stderr


def _mode(path: Path) -> int:
    """Return the permission bits PostgreSQL checks."""
    return stat.S_IMODE(path.stat().st_mode) & 0o777


@pytest.mark.parametrize("form", ["separate", "joined"])
def test_invalid_mode_is_repaired_before_the_real_binary_starts(tmp_path, form):
    """A group-writable PGDATA must reach 0700 before exec, with the same PID and arguments."""
    wrapper, record = _install(tmp_path)
    data = tmp_path / "pgdata/pgroot/data"
    data.mkdir(parents=True)
    data.chmod(0o770)
    args = ["-D", str(data)] if form == "separate" else ["-D" + str(data)]
    args.append("--config-file=" + str(data / "postgresql.conf"))

    process, _, stderr = _run(wrapper, *args)

    assert process.returncode == 0, stderr
    assert _mode(data) == 0o700
    assert "ihv-pgdata-guard: changed " + str(data) + " from drwxrwx---" in stderr
    lines = record.read_text().splitlines()
    assert lines[0] == f"pid {process.pid}"
    assert lines[1:] == ["arg " + a for a in args]


@pytest.mark.parametrize("mode", [0o700, 0o750])
def test_valid_mode_stays_unchanged_and_silent(tmp_path, mode):
    """A mode PostgreSQL accepts, including group read, must not change."""
    wrapper, record = _install(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    data.chmod(mode)

    process, _, stderr = _run(wrapper, "-D", str(data))

    assert process.returncode == 0, stderr
    assert _mode(data) == mode
    assert stderr == ""
    assert record.read_text().splitlines()[0] == f"pid {process.pid}"


def test_other_access_is_repaired(tmp_path):
    """Any access for others is invalid for PostgreSQL even without group write."""
    wrapper, _ = _install(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    data.chmod(0o705)

    process, _, stderr = _run(wrapper, "-D", str(data))

    assert process.returncode == 0, stderr
    assert _mode(data) == 0o700


def test_pgdata_environment_is_used_without_a_data_argument(tmp_path):
    """The real binary also reads PGDATA, so the guard checks the same folder."""
    wrapper, _ = _install(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    data.chmod(0o770)

    process, _, stderr = _run(wrapper, "--single", env={"PGDATA": str(data)})

    assert process.returncode == 0, stderr
    assert _mode(data) == 0o700


def test_version_query_and_missing_folder_pass_through_unchanged(tmp_path):
    """pg_ctl's version check and a missing folder must reach the real binary untouched."""
    wrapper, record = _install(tmp_path)

    for args in (["-V"], ["-D", str(tmp_path / "missing")]):
        process, _, stderr = _run(wrapper, *args)
        assert process.returncode == 0, stderr
        assert stderr == ""
        assert record.read_text().splitlines()[1:] == ["arg " + a for a in args]


def test_missing_real_binary_fails_with_a_clear_message(tmp_path):
    """A broken image layout must fail loudly instead of starting nothing silently."""
    wrapper, _ = _install(tmp_path)
    (wrapper.parent.parent / "ihv-real-bin/postgres").unlink()

    process, _, stderr = _run(wrapper, "-V")

    assert process.returncode == 127
    assert "real PostgreSQL binary" in stderr


def test_image_installs_the_guard_for_every_version_and_keeps_the_binary_name():
    """The Dockerfile must wrap bin/postgres and keep the real binary named postgres."""
    dockerfile = (RUNTIME / "Dockerfile.timescaledb-spilo").read_text()
    sources = (RUNTIME / "timescaledb-spilo-sources.list").read_text().split()

    assert "sensors/influxdb/runtime/timescaledb-postgres-guard.sh" in sources
    assert "for bin in /usr/lib/postgresql/*/bin/postgres" in dockerfile
    assert 'mv "$bin" "$real/postgres"' in dockerfile
    assert 'real="${bin%/bin/postgres}/ihv-real-bin"' in dockerfile


def test_writer_and_standbys_run_the_same_guard_image():
    """All three TimescaleDB Pods run one image. The writer Pod is Guaranteed at 12 GiB."""
    import yaml

    images = set()
    for name in ("timescaledb-east.yaml", "timescaledb-pacific.yaml"):
        for document in yaml.safe_load_all((RUNTIME / name).read_text()):
            if document and document["kind"] == "postgresql":
                images.add(document["spec"]["dockerImage"])
    writer = yaml.safe_load((RUNTIME / "timescaledb-writer.patch.yaml").read_text())["spec"]
    images.add(writer["dockerImage"])
    resources = yaml.safe_load((RUNTIME / "timescaledb-resources.patch.yaml").read_text())[
        "spec"
    ]["resources"]

    assert len(images) == 1
    assert images.pop().startswith("gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/")
    # One patch file owns the writer's resources, so a later apply cannot undo the resize.
    assert "resources" not in writer
    assert resources["requests"] == resources["limits"]
    assert resources["limits"] == {"cpu": "750m", "memory": "12Gi"}
