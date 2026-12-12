"""Check the HTTPS helper against a Git command double with separate read and write access."""

from pathlib import Path
import os
import subprocess

import pytest

from tests.support.shell_script_test_support import copy_executable, write_executable


SCRIPT = Path(__file__).resolve().parents[3] / "dev/scripts/gitlab_push_https.sh"
FAKE_TOKEN = "fixture-token"
FAKE_GIT = """#!/bin/bash
set -euo pipefail
while [[ "$1" == "-c" ]]; do shift 2; done
case "$1" in
  remote|ls-remote) exit 0 ;;
  push)
    printf '%s\\n' "$*" >> "$PUSH_LOG"
    [[ "$GIT_TERMINAL_PROMPT" == 0 ]]
    [[ "$("$GIT_ASKPASS" 'Username for test:')" == fixture-user ]]
    [[ "$("$GIT_ASKPASS" 'Password for test:')" == fixture-token ]]
    if [[ "$ALLOW_WRITE" == 0 ]]; then
      echo 'receive-pack denied' >&2
      exit 19
    fi
    ;;
  *) exit 99 ;;
esac
"""


@pytest.mark.parametrize(
    ("verify_only", "allow_write", "expected_status", "expected_push"),
    [
        ("1", "0", 19, "push --dry-run --no-verify gitlab release-check"),
        ("1", "1", 0, "push --dry-run --no-verify gitlab release-check"),
        ("0", "1", 0, "push gitlab release-check"),
    ],
)
def test_gitlab_https_helper_exercises_write_transport(
    tmp_path: Path,
    verify_only: str,
    allow_write: str,
    expected_status: int,
    expected_push: str,
) -> None:
    """A public read cannot satisfy write verification, and a dry run sends no update."""

    script = tmp_path / "dev/scripts" / SCRIPT.name
    copy_executable(SCRIPT, script)
    (tmp_path / ".env").write_text(
        f"GITLAB_URL=https://gitlab.example.invalid\nGITLAB_USER=fixture-user\nGITLAB_TOKEN={FAKE_TOKEN}\n",
        encoding="utf-8",
    )
    git = tmp_path / "git"
    write_executable(git, FAKE_GIT)
    push_log = tmp_path / "push.log"

    result = subprocess.run(
        ["/bin/bash", str(script)],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "BRANCH": "release-check",
            "VERIFY_ONLY": verify_only,
            "ALLOW_WRITE": allow_write,
            "PUSH_LOG": str(push_log),
            "ENV_FILE": ".env",
            "PROJECT_NAME": "ihv",
            "TMPDIR": str(tmp_path),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )

    assert result.returncode == expected_status, result.stderr
    assert push_log.read_text(encoding="utf-8").splitlines() == [expected_push]
    assert FAKE_TOKEN not in result.stdout + result.stderr
