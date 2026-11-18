"""Shared generic helpers for shell-script regression tests."""

from __future__ import annotations

import subprocess
from pathlib import Path


def write_executable(path: Path, content: str) -> None:
    """Write one executable test double to disk.

    Args:
        path: Destination path for the generated executable.
        content: Script or program source written as UTF-8 text.
    """
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def copy_executable(src: Path, dest: Path) -> None:
    """Copy one checked-in script into a temp location with execute permissions.

    Args:
        src: Existing script to copy.
        dest: Destination path for the executable copy.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    dest.chmod(0o755)


def read_lines(path: Path) -> list[str]:
    """Return a UTF-8 text file split into lines.

    Args:
        path: Text file to read.

    Returns:
        File contents split on line boundaries without trailing newline characters.
    """
    return path.read_text(encoding="utf-8").splitlines()


def write_arg_logger_executable(path: Path, log_env_var: str) -> None:
    """Write a shell command double that appends its argv string to a log file.

    Args:
        path: Destination executable path.
        log_env_var: Environment variable whose value points at the log file.
    """
    write_executable(
        path,
        f'#!/bin/bash\nset -euo pipefail\nprintf \'%s\\n\' "$*" >>"${{{log_env_var}}}"\n',
    )


def run_shell(
    script: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one short shell snippet in a clean bash subprocess.

    Args:
        script: Bash source passed to ``bash -lc``.
        env: Optional subprocess environment. Defaults to the current process environment.

    Returns:
        Completed subprocess result with captured text stdout and stderr.
    """
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
