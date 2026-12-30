"""Regression coverage for the manual copy-only folder mirror."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


SCRIPT = Path(__file__).parents[3] / "storage/macos/mirror.sh"


def test_mirror_never_deletes_and_keeps_overwritten_files(tmp_path: Path) -> None:
    """A file only in DEST survives even with the old DELETE=1, and an overwrite is kept.

    macOS openrsync ignores ``--delete-delay``, so only GNU rsync, as in CI, shows a regression
    there.
    """
    if shutil.which("rsync") is None:
        pytest.skip("rsync is not installed")
    source, dest, home = tmp_path / "source", tmp_path / "dest", tmp_path / "home"
    for folder in (source, dest, home):
        folder.mkdir()
    (source / "new.txt").write_text("new\n", encoding="utf-8")
    (source / "changed.txt").write_text("source\n", encoding="utf-8")
    (dest / "changed.txt").write_text("dest\n", encoding="utf-8")
    (dest / "only-here.txt").write_text("keep\n", encoding="utf-8")

    result = subprocess.run(
        ["bash", str(SCRIPT), str(source), str(dest)],
        env={**os.environ, "HOME": str(home), "DELETE": "1"},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert (dest / "only-here.txt").read_text(encoding="utf-8") == "keep\n"
    assert (dest / "new.txt").read_text(encoding="utf-8") == "new\n"
    assert (dest / "changed.txt").read_text(encoding="utf-8") == "source\n"
    assert (home / ".rsync-backups/changed.txt").read_text(encoding="utf-8") == "dest\n"
