from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "storage"
    / "scripts"
    / "align_local_sorted_to_s3.py"
)
SPEC = importlib.util.spec_from_file_location("align_local_sorted_to_s3", MODULE_PATH)
assert SPEC is not None
align = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = align
assert SPEC.loader is not None
SPEC.loader.exec_module(align)


def object_entry(relative_path: str, size: int = 10) -> align.ObjectEntry:
    return align.ObjectEntry(relative_path, size)


def test_case_normalized_exact_match_moves_to_canonical_path(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/2025-08-28/M3M/DJI_0001.JPG")
    s3 = object_entry("H2/2025-08-28/m3m/DJI_0001.JPG")

    [plan] = align.plan_local_alignment(local_root, [local], [s3])

    assert plan.action == "move"
    assert plan.destination == local_root / "H2/2025-08-28/m3m/DJI_0001.JPG"
    assert plan.s3_relative_path == "H2/2025-08-28/m3m/DJI_0001.JPG"


def test_unique_filename_size_match_moves_to_s3_block(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/2025-08-28/m3m/images/DJI_0001.JPG", 12)
    s3 = object_entry("H4/2025-08-28/m3m/images/DJI_0001.JPG", 12)

    [plan] = align.plan_local_alignment(local_root, [local], [s3])

    assert plan.action == "move"
    assert plan.destination == local_root / "H4/2025-08-28/m3m/images/DJI_0001.JPG"
    assert plan.reason == "matched by S3 filename and size"


def test_ambiguous_filename_size_match_is_left_for_review(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    local = object_entry("H2/old/DJI_0001.JPG", 12)
    s3_entries = [
        object_entry("H4/new-a/DJI_0001.JPG", 12),
        object_entry("H5/new-b/DJI_0001.JPG", 12),
    ]

    [plan] = align.plan_local_alignment(local_root, [local], s3_entries)

    assert plan.action == "unmatched"
    assert plan.destination is None


def test_duplicate_destination_can_remove_old_source(tmp_path: Path) -> None:
    local_root = tmp_path / "BLOCKS"
    source = local_root / "H2/old/DJI_0001.JPG"
    destination = local_root / "H4/new/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"same-size")
    destination.write_bytes(b"same-size")

    [plan] = align.plan_local_alignment(
        local_root,
        [object_entry("H2/old/DJI_0001.JPG", 9)],
        [object_entry("H4/new/DJI_0001.JPG", 9)],
    )
    assert plan.action == "duplicate"

    align.apply_plans([plan], remove_duplicates=True)

    assert not source.exists()
    assert destination.read_bytes() == b"same-size"


def test_folder_structure_and_sync_report_emit_prefix_moves(tmp_path: Path) -> None:
    folder_structure = tmp_path / "folder_structure.txt"
    folder_structure.write_text(
        "\n".join(
            [
                ".",
                "|____Cd",
                "| |____2025-12-15",
                "| | |____mini",
                "| | | |____images",
                "| | | | |____DJI_0001.JPG",
                "|____.DS_Store",
            ]
        ),
        encoding="utf-8",
    )
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Ce/2025-12-15/mini/images/"
                        ),
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    entries = align.list_folder_structure_entries(folder_structure, include_hidden=False)
    prefix_moves = align.load_prefix_moves_from_report(
        report,
        bucket="ihv-cenic",
        root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
    )

    [plan] = align.plan_prefix_alignment(Path("."), entries, prefix_moves)

    assert plan.action == "move"
    assert plan.source.as_posix() == "Cd/2025-12-15/mini/images/DJI_0001.JPG"
    assert plan.destination.as_posix() == "Ce/2025-12-15/mini/images/DJI_0001.JPG"


def test_write_shell_script_uses_relative_move_commands(tmp_path: Path) -> None:
    shell_script = tmp_path / "moves.sh"
    plan = align.MovePlan(
        "move",
        Path("Cd/old/file one.jpg"),
        Path("Ce/new/file one.jpg"),
        "test",
    )

    align.write_shell_script(shell_script, [plan])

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
    align.write_shell_script(
        clean_script,
        [
            align.MovePlan(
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
    align.write_shell_script(
        missing_script,
        [
            align.MovePlan(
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
