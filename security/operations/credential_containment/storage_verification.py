"""Run containment storage diagnostics through one SSH report and private-error flow."""

from pathlib import Path
import subprocess
import shlex
from typing import Literal

from security.operations.credential_containment.private_error_file import write_private_error
from security.operations.credential_containment.ssh_arguments import (
    SSH_ARGUMENTS as _SSH_ARGUMENTS,
)


def run_storage_verification(
    selection: Literal["fixed-frames", "latest", "assurance"],
    report_path: Path,
    error_path: Path,
) -> int:
    """Send a maintained diagnostic to remote Python and stream its report locally.

    The report is opened before reading the source. A nonzero remote exit writes captured
    stderr to a mode-0600 file, tightening permissions when that file already exists.
    Successful runs and timeouts leave any existing error file untouched.

    Args:
        selection: Archive query selected by the standalone remote payload.
        report_path: Destination for streamed standard output; its parent must exist.
        error_path: Private stderr destination used only after a nonzero exit.

    Returns:
        Remote exit status, after printing the storage-verification exit summary.

    Raises:
        OSError: Opening a file, reading source, starting SSH, or saving stderr fails.
        subprocess.TimeoutExpired: The SSH process exceeds the 600-second timeout.
    """
    ssh = list(_SSH_ARGUMENTS)
    command = (
        "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bi"
        "n:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f dock"
        "er-compose.local-archive.yml exec -T chirpstack-local-replay python -"
    )
    command += " " + shlex.quote(selection)
    with report_path.open("w") as output:
        r = subprocess.run(
            ssh + [command],
            input=Path(__file__).with_name("storage_verification_payload.py").read_text(),
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
            timeout=600,
        )
    print("Storage verification exit:", r.returncode)
    if r.returncode:
        write_private_error(error_path, r.stderr)
    return r.returncode
