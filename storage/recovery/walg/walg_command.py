"""Run one command of a WAL-G Job and return its standard output.

The archive check and the retention step of the ``ihv-wal-g`` image run ``wal-g`` and ``psql``
with ``run``. Each step gives its own time limit and error class, so its own guards catch the
failure.
"""

from __future__ import annotations

from collections.abc import Sequence
import subprocess

# wal-g logs the cause of a failed connection before its localhost fallback and the two
# errors of that fallback, so the tail keeps all of them.
STDERR_TAIL = 2000


def run(
    command: Sequence[str],
    *,
    timeout: int,
    error: type[Exception],
    stdin: str | None = None,
) -> str:
    """Run ``command`` and return its standard output.

    Args:
        command: The program and its arguments. An error names the first two.
        timeout: The time limit of the command in seconds.
        error: The class of the error for a nonzero exit.
        stdin: The text for the standard input of the command, or ``None``.

    Returns:
        The standard output.

    Raises:
        Exception: An ``error`` when the command exits nonzero. Its message names the command
            and the exit status, and ends with the last ``STDERR_TAIL`` characters of
            standard error.
        subprocess.TimeoutExpired: The command ran longer than ``timeout``.
    """
    completed = subprocess.run(
        list(command),
        input=stdin,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        stderr = completed.stderr.strip()[-STDERR_TAIL:]
        raise error(f"{command[0]} {command[1]} exited {completed.returncode}: {stderr}")
    return completed.stdout
