"""Run containment storage diagnostics through one SSH report and private-error flow."""

import os
from pathlib import Path
import subprocess


def run_storage_verification(source_path: Path, report_path: Path, error_path: Path) -> int:
    """Send a maintained diagnostic to remote Python and stream its report locally.

    The report is opened before reading the source. A nonzero remote exit writes captured
    stderr to a mode-0600 file, tightening permissions when that file already exists.
    Successful runs and timeouts leave any existing error file untouched.

    Args:
        source_path: Maintained Python diagnostic to send on standard input.
        report_path: Destination for streamed standard output; its parent must exist.
        error_path: Private stderr destination used only after a nonzero exit.

    Returns:
        Remote exit status, after printing the storage-verification exit summary.

    Raises:
        OSError: Opening a file, reading source, starting SSH, or saving stderr fails.
        subprocess.TimeoutExpired: The SSH process exceeds the 600-second timeout.
    """
    ssh = [
        "ssh",
        "-b",
        "192.168.2.6",
        "-i",
        "/Users/josephording/.ssh/id_ed25519_ihv_backup",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "ihv@ihv-mac-studio",
    ]
    command = (
        "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bi"
        "n:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f dock"
        "er-compose.local-archive.yml exec -T chirpstack-local-replay python -"
    )
    with report_path.open("w") as output:
        r = subprocess.run(
            ssh + [command],
            input=source_path.read_text(),
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
            timeout=600,
        )
    print("Storage verification exit:", r.returncode)
    if r.returncode:
        fd = os.open(error_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as error_file:
            error_file.write(r.stderr)
    return r.returncode
