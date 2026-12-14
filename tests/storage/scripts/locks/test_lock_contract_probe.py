"""Contracts for the standalone installed-lock diagnostic and its shared probe."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

import pytest

from storage.diagnostics.lock_clocks_resume import lock_contract_probe
from storage.scripts.locks.s3_operation_lock import (
    acquire_operation_lock,
    release_operation_lock,
)


ROOT = Path(__file__).resolve().parents[4]
DIAGNOSTICS = ROOT / "storage/diagnostics/lock_clocks_resume"


def test_probe_rejects_report_acquisition_before_release() -> None:
    """A broken lock must not pass when the waiting report acquires ownership."""
    leases: list[Any] = []

    def acquire(*args: Any, **kwargs: Any) -> Any:
        if leases:
            return leases[0]
        lease = acquire_operation_lock(*args, **kwargs)
        leases.append(lease)
        return lease

    with pytest.raises(AssertionError, match="before release"):
        lock_contract_probe.verify_durable_claim(acquire, release_operation_lock)


@pytest.mark.parametrize("broken_installation", [False, True])
def test_copied_diagnostic_uses_selected_installation(
    tmp_path: Path, broken_installation: bool
) -> None:
    """Copying the probe must not redirect imports to a different lock module."""
    diagnostic = tmp_path / "diagnostic"
    diagnostic.mkdir()
    for name in ("verify-installed.py", "lock_contract_probe.py"):
        shutil.copy2(DIAGNOSTICS / name, diagnostic / name)
    installation = ROOT
    if broken_installation:
        installation = tmp_path / "installed"
        scripts = installation / "storage/scripts"
        (scripts / "locks").mkdir(parents=True)
        (scripts.parent / "__init__.py").write_text("")
        (scripts / "__init__.py").write_text("")
        (scripts / "locks/s3_operation_lock.py").write_text(
            "def acquire_operation_lock(*args, **kwargs):\n"
            "    raise RuntimeError('selected installed lock')\n"
            "def release_operation_lock(*args, **kwargs):\n"
            "    raise AssertionError('release must not run')\n"
        )
    result = subprocess.run(
        [sys.executable, str(diagnostic / "verify-installed.py")],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(installation)},
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    if broken_installation:
        assert result.returncode != 0
        assert "selected installed lock" in result.stderr
        assert "PASS" not in result.stdout
    else:
        assert result.returncode == 0, result.stderr
        assert result.stderr == ""
        assert result.stdout == (
            "Installed durable claim: survives three days, blocks report, "
            "releases explicitly: PASS\n"
        )
