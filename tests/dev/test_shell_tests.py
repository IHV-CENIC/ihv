"""Run each tracked ``tests/**/test_*.sh`` script with Bash, as one test of the main suite.

pytest-xdist runs the scripts beside the Python tests. Before December 30, ``make test-main``
ran them one after another before pytest started, for about 12 s on our Mac.
"""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_SECONDS = 300


def _shell_tests() -> list[str]:
    """Return the tracked shell tests, less the files that ``.gitattributes`` excludes."""
    output = subprocess.check_output(
        [
            "git",
            "-C",
            str(ROOT),
            "ls-files",
            "-z",
            "--",
            ":(exclude,attr:ihv-lint-exclude)**",
            ":(glob)tests/**/test_*.sh",
        ]
    )
    return sorted(path for path in output.decode().split("\0") if path)


SHELL_TESTS = _shell_tests()


def test_the_suite_has_shell_tests() -> None:
    """An empty list means that the selection broke, not that no script exists."""
    assert SHELL_TESTS


@pytest.mark.parametrize("script", SHELL_TESTS)
def test_shell_script_passes(script: str) -> None:
    """The script exits 0. Its output shows only on a failure."""
    result = subprocess.run(
        ["bash", str(ROOT / script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
