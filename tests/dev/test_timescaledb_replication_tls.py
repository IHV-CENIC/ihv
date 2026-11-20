"""Exercise the replica startup filter that feeds Patroni its TLS policy."""

from __future__ import annotations

import os
import shlex
from pathlib import Path
import subprocess

import yaml


RUNTIME = Path(__file__).resolve().parents[2] / "sensors/influxdb/runtime"
STARTUP = RUNTIME / "timescaledb-patroni-run.sh"


def _run_startup(
    tmp_path: Path, *, fail_enumeration: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run the actual filter with harmless process controls and a recording Patroni stub."""
    for name in ("chrt", "chpst"):
        tool = tmp_path / name
        tool.write_text("#!/bin/sh\nexit 1\n")
        tool.chmod(0o755)
    if fail_enumeration:
        python = tmp_path / "python3"
        python.write_text("#!/bin/sh\nexit 7\n")
        python.chmod(0o755)
    patroni = tmp_path / "patroni"
    patroni.write_text(
        "#!/bin/sh\nset -eu\n"
        + "touch "
        + shlex.quote(str(tmp_path / "patroni-started"))
        + "\n"
        + 'test "$PATRONI_REPLICATION_SSLMODE" = verify-full\n'
        'test "$PATRONI_REPLICATION_SSLROOTCERT" = /tls/ca.crt\n'
        'test -z "${PATRONI_REPLICATION_CONNECT_TIMEOUT+x}"\n'
        'test -z "${UNRELATED_SECRET+x}"\n'
        'test -z "${PATRONI_SUPERUSER_PASSWORD+x}"\n'
        'printf "TLS policy retained; secrets removed\\n"\n'
    )
    patroni.chmod(0o755)
    return subprocess.run(
        ["/bin/sh", "-e", str(STARTUP)],
        env={
            "PATH": str(tmp_path) + os.pathsep + os.defpath,
            "PATRONI_REPLICATION_SSLMODE": "verify-full",
            "PATRONI_REPLICATION_SSLROOTCERT": "/tls/ca.crt",
            "PATRONI_REPLICATION_CONNECT_TIMEOUT": "5",
            "UNRELATED_SECRET": "must-disappear",
            "PATRONI_SUPERUSER_PASSWORD": "must-disappear",
        },
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_image_startup_matches_retained_configmap() -> None:
    """The image migration must preserve the startup script of the existing replicas."""
    manifest = yaml.safe_load((RUNTIME / "timescaledb-patroni-tls-startup.yaml").read_text())
    assert STARTUP.read_bytes() == manifest["data"]["run"].encode()


def test_startup_preserves_tls_policy_and_discards_secret_environment(tmp_path: Path) -> None:
    """The real startup shell must retain peer validation and remove unrelated secrets."""
    result = _run_startup(tmp_path)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "TLS policy retained; secrets removed" in result.stdout
    assert (tmp_path / "patroni-started").exists()


def test_enumeration_failure_never_launches_patroni(tmp_path: Path) -> None:
    """A failed environment inventory must not start Patroni with unfiltered secrets."""
    result = _run_startup(tmp_path, fail_enumeration=True)
    assert result.returncode == 7, result.stderr + result.stdout
    assert not (tmp_path / "patroni-started").exists()
