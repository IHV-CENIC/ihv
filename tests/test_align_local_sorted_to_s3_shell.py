"""Tests for local sorted-storage shell script rendering."""

from __future__ import annotations

from pathlib import Path
import subprocess

import align_local_sorted_to_s3_test_support  # noqa: F401
from align_local_sorted_to_s3_planning import MovePlan
from align_local_sorted_to_s3_shell import write_shell_script


def test_write_shell_script_uses_relative_move_commands(tmp_path: Path) -> None:
    shell_script = tmp_path / "moves.sh"
    plan = MovePlan(
        "move",
        Path("Cd/old/file one.jpg"),
        Path("Ce/new/file one.jpg"),
        "test",
    )

    write_shell_script(shell_script, [plan])

    script = shell_script.read_text(encoding="utf-8")
    assert 'if [ "$(basename "$PWD")" != "BLOCKS" ]; then' in script
    assert ": > \"$CONFLICTS\"" not in script
    assert "folder_structure_before.txt" in script
    assert "folder_structure_after.txt" in script
    assert "missing source: $src -> $dst" in script
    assert "no conflicts logged" in script
    assert "move_path 'Cd/old/file one.jpg' 'Ce/new/file one.jpg'" in script


def test_emitted_shell_script_audits_conflicts_and_clean_runs(
    tmp_path: Path,
) -> None:
    """The emitted shell wrapper should keep useful audit files without empty conflicts."""

    blocks = tmp_path / "BLOCKS"
    blocks.mkdir()
    source = blocks / "Cd/old/file.jpg"
    source.parent.mkdir(parents=True)
    source.write_text("image", encoding="utf-8")
    clean_script = blocks / "clean.sh"
    write_shell_script(
        clean_script,
        [
            MovePlan(
                "move",
                Path("Cd/old/file.jpg"),
                Path("Ce/new/file.jpg"),
                "test",
            )
        ],
    )

    clean = subprocess.run(["bash", clean_script.name], cwd=blocks, check=False)

    assert clean.returncode == 0
    assert not (blocks / "local-sorted-move-conflicts.txt").exists()
    assert (blocks / "folder_structure_before.txt").exists()
    assert (blocks / "folder_structure_after.txt").exists()

    missing_script = blocks / "missing.sh"
    write_shell_script(
        missing_script,
        [
            MovePlan(
                "move",
                Path("missing/file.jpg"),
                Path("Ce/new/missing.jpg"),
                "test",
            )
        ],
    )

    missing = subprocess.run(["bash", missing_script.name], cwd=blocks, check=False)

    conflict_log = blocks / "local-sorted-move-conflicts.txt"
    assert missing.returncode == 1
    assert "missing source: missing/file.jpg -> Ce/new/missing.jpg" in (
        conflict_log.read_text(encoding="utf-8")
    )
