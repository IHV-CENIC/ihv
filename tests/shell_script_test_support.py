"""Shared shell-script test helpers for executable command doubles."""

from __future__ import annotations

import subprocess
from pathlib import Path


def write_executable(path: Path, content: str) -> None:
    """Write one executable shell test double to disk."""
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def copy_executable(src: Path, dest: Path) -> None:
    """Copy one checked-in shell script into a temp location with execute permissions."""
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    dest.chmod(0o755)


def run_shell(
    script: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one short shell snippet in a clean bash subprocess."""
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
