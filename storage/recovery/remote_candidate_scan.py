"""Parse remote candidate scan inputs and transfer their reports over SSH."""

from __future__ import annotations

import argparse
from pathlib import Path
import shlex
import subprocess
import sys


def parse_candidate_scan_args(description: str | None) -> argparse.Namespace:
    """Read the common candidate, output, summary, and SSH command arguments.

    Args:
        description: Calling command's description for its help output.

    Returns:
        Parsed arguments, with paths converted to Path objects.
    """

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    return parser.parse_args()


def transfer_candidate_report(
    *,
    candidates: Path,
    output: Path,
    host: str,
    identity: Path,
    program: str,
    capture_stderr: bool,
) -> int:
    """Stream candidates to SSH and replace the report after a successful scan.

    Args:
        candidates: CSV input streamed to the remote program.
        output: Report path replaced only after a successful scan.
        host: SSH destination.
        identity: SSH identity file.
        program: Python source to run remotely, quoted as one shell argument.
        capture_stderr: Buffer stderr and emit it only on a failed scan. False
            leaves stderr attached to the caller throughout the scan.

    Returns:
        The SSH exit code. A nonzero exit removes the adjacent temporary report
        and preserves the previous output.

    Raises:
        OSError: File access, process launch, cleanup, or replacement failed.
            Launch errors retain any temporary file already created. The caller
            must create the output directory if its command permits that.
    """

    temporary = output.with_suffix(output.suffix + ".tmp")
    command = [
        "ssh",
        "-i",
        str(identity),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=8",
        host,
        f"python3 -c {shlex.quote(program)}",
    ]
    with candidates.open("rb") as source, temporary.open("wb") as destination:
        completed = subprocess.run(
            command,
            stdin=source,
            stdout=destination,
            stderr=subprocess.PIPE if capture_stderr else None,
            check=False,
        )
    if completed.returncode != 0:
        temporary.unlink(missing_ok=True)
        if capture_stderr:
            sys.stderr.buffer.write(completed.stderr)
        return completed.returncode
    temporary.replace(output)
    return 0
