"""Run the Mac Studio ChirpStack backup runners in a temporary, stubbed home."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from tests.support.shell_script_test_support import write_executable

__all__ = ["ROOT", "Studio"]

ROOT = Path(__file__).resolve().parents[2]
RECIPIENT = ROOT / "storage/recovery/protection/chirpstack-archive-backup-recipient.txt"

# The runners put Homebrew and Docker ahead of the inherited PATH, so PATH stubs
# would lose to installed tools. BASH_ENV defines these functions in every
# non-interactive bash, including the lockf re-exec.
STUBS = r"""
docker() {
    printf 'docker %s\n' "$*" >>"$STUB_CALLS"
    while [[ $# -gt 0 && "$1" != sh ]]; do shift; done
    POSTGRES_USER=ihv PATH="$STUB_BIN:$PATH" "$@"
}
age() {
    printf 'age %s\n' "$*" >>"$STUB_CALLS"
    local out="${@: -1}"
    { printf 'age:'; cat; } >"$out"
}
rclone() {
    printf 'rclone %s\n' "$*" >>"$STUB_CALLS"
    local remote="${@: -1}"
    case "$1" in
    copyto)
        local src="${@: -2:1}" dst="$STUB_BUCKET/${remote#nrp:}"
        mkdir -p "${dst%/*}"
        if [[ -e "$dst" ]]; then cmp -s "$src" "$dst"; else cp "$src" "$dst"; fi
        ;;
    cat)
        if [[ -n "${STUB_READBACK:-}" ]]; then printf '%s' "$STUB_READBACK"
        else cat "$STUB_BUCKET/${remote#nrp:}"; fi
        ;;
    esac
}
curl() { printf 'curl %s\n' "$*" >>"$STUB_CALLS"; printf '%s' "${STUB_HTTP_STATUS:-403}"; }
lockf() { printf 'lockf %s\n' "$*" >>"$STUB_CALLS"; shift 3; "$@"; }
stat() { wc -c <"${@: -1}" | tr -d ' '; }
date() {
    if [[ -n "${STUB_TODAY:-}" && "$*" == "-u +%Y%m%d" ]]; then printf '%s\n' "$STUB_TODAY"
    else command date "$@"; fi
}
python3() {
    case "${1:-}" in
    */prune-chirpstack-*.py) printf 'python3 %s\n' "${1##*/} ${*:2}" >>"$STUB_CALLS" ;;
    *) command python3 "$@" ;;
    esac
}
"""


class Studio:
    """One temporary Studio home with stubbed Docker, age, rclone, curl, lockf, and stat.

    The ``date`` stub returns ``STUB_TODAY`` as the UTC day when a test sets it. The
    ``python3`` stub records the two prune scripts and runs every other call.
    """

    def __init__(self, root: Path, script: Path) -> None:
        self.script = script
        self.home = root / "home"
        self.calls = root / "calls.log"
        self.bucket = root / "bucket"
        self.support = self.home / "Library/Application Support/IHV"
        recipient = self.home / ".config/ihv/archive-backup/recipient.txt"
        recipient.parent.mkdir(parents=True)
        shutil.copyfile(RECIPIENT, recipient)
        (self.home / "chirpstack-docker").mkdir()
        stub_bin = root / "bin"
        stub_bin.mkdir()
        pg_dump = stub_bin / "pg_dump"
        write_executable(
            pg_dump, '#!/bin/sh\nprintf "dump:%s" "$*"\nexit "${STUB_PG_DUMP_EXIT:-0}"\n'
        )
        (root / "stubs.bash").write_text(STUBS)
        self.calls.write_text("")
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.home),
            "BASH_ENV": str(root / "stubs.bash"),
            "STUB_CALLS": str(self.calls),
            "STUB_BIN": str(stub_bin),
            "STUB_BUCKET": str(self.bucket),
            "RCLONE_CONFIG": os.devnull,
            "DOCKER_HOST": "unix:///nonexistent",
        }

    def run(self, *args: str, **stub_env: str) -> subprocess.CompletedProcess[str]:
        """Run the runner once with optional stub settings.

        Args:
            *args: Command-line arguments for the runner.
            **stub_env: Stub settings such as ``STUB_HTTP_STATUS``.

        Returns:
            The completed runner process with captured text output.
        """

        return subprocess.run(
            ["/bin/bash", str(self.script), *args],
            env={**self.env, **stub_env},
            capture_output=True,
            text=True,
            check=False,
        )

    def state(self, name: str) -> dict[str, object]:
        """Return one private state receipt after a check that no temporary file stays.

        Args:
            name: Receipt name, such as ``archive``, ``core``, or ``service-state``.

        Returns:
            The decoded state receipt.
        """

        path = self.support / f"chirpstack-{name}-backup-state.json"
        assert path.stat().st_mode & 0o777 == 0o600
        assert not path.with_name(path.name + ".tmp").exists()
        return json.loads(path.read_text())
