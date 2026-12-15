"""Tests for review-action local sorted-alignment artifacts."""

from __future__ import annotations

import json
import os

import pytest
from pathlib import Path
import subprocess

import ingestion.review.review_action_alignment as alignment
from ingestion.review.review_actions import write_review_action_workflow
from tests.support.map_ingestion_review_action_support import (
    review_action_workflow_request,
    review_workflow_paths,
    write_intake_report,
    write_review_sheet,
)


def test_write_review_action_workflow_can_import_editable_review_sheet(
    tmp_path: Path,
) -> None:
    """The action workflow should consume edited decision-sheet rows."""

    paths = review_workflow_paths(tmp_path)
    write_intake_report(paths.report)
    write_review_sheet(
        paths.sheet,
        [
            "approve,H5,operator@example.com,checked GIS,m3m-2026-03-25-dji-001",
        ],
    )

    result = write_review_action_workflow(
        review_action_workflow_request(
            paths,
            review_sheet_path=paths.sheet,
            trigger_copy_tagging=True,
        )
    )

    approval = json.loads(paths.approval.read_text(encoding="utf-8"))
    candidate = approval["approval_candidates"][0]
    assert result["summary"]["approved_candidate_count"] == 1
    assert candidate["destination"]["prefix"].startswith("IHV/SORTED/BLOCKS/H5/")
    assert candidate["approval"]["approved_by"] == "operator@example.com"
    script = Path(result["alignment_script_output"])
    script_text = script.read_text(encoding="utf-8")
    assert script.exists()
    assert script.stat().st_mode & 0o111
    assert (
        "# Purpose: Align approved local unsorted media with canonical "
        "sorted paths." in script_text
    )
    assert (
        "# Environment: DRY_RUN=0 applies moves; CONFLICTS selects the "
        "report path." in script_text
    )
    assert 'case "$(basename "$PWD")" in' in script_text
    assert (
        'IHV-UPLOAD|IHV_UPLOAD) SRC_BASE="."; '
        'DST_BASE="../IHV/SORTED/BLOCKS" ;;' in script_text
    )
    assert 'IHV) SRC_BASE="../IHV-UPLOAD"; DST_BASE="SORTED/BLOCKS" ;;' in script_text
    assert 'SORTED) SRC_BASE="../../IHV-UPLOAD"; DST_BASE="BLOCKS" ;;' in script_text
    assert 'BLOCKS) SRC_BASE="../../../IHV-UPLOAD"; DST_BASE="." ;;' in script_text
    assert "_sorted_data" not in script_text
    assert ': > "$CONFLICTS"' not in script_text
    assert "folder_structure_before.txt" in script_text
    assert "folder_structure_after.txt" in script_text
    assert 'echo "missing source: $src -> $dst" | tee -a "$CONFLICTS" >&2' in script_text
    assert 'echo "no conflicts logged"' in script_text
    assert "$SRC_BASE/_unsorted/M3M/DJI_202603251450_001" in script_text
    assert "$DST_BASE/H5/2026-03-25/m3m/DJI_202603251450_001" in script_text
    subprocess.run(["bash", "-n", str(script)], check=True, capture_output=True, text=True)


def test_paired_alignment_artifacts_keep_rendering_private() -> None:
    """Keep the complete artifact operation public after removing stage modules."""

    assert alignment.__all__ == ["write_review_action_alignment_artifacts"]
    assert not hasattr(alignment, "write_alignment_shell_script")
    assert not hasattr(alignment, "render_alignment_shell_script")
    assert not hasattr(alignment, "_alignment_artifact_timestamp")
    assert not Path("ingestion/review_action_alignment_script.py").exists()
    assert not Path("ingestion/review_action_alignment_shell.py").exists()


def test_alignment_artifact_escapes_moves_and_reports_count(tmp_path: Path) -> None:
    """Complete artifacts retain escaped move arguments and completion metadata."""

    approval = tmp_path / "approval.json"
    approval.write_text(
        json.dumps(
            {
                "approval_candidates": [
                    {
                        "approval": {"status": "approved"},
                        "set_id": "quoted",
                        "copy_operations": [
                            {
                                "source_key": "IHV_UPLOAD/_unsorted/folder/$capture",
                                "destination_key": 'IHV/SORTED/BLOCKS/H4/2026-08-10/"capture"',
                            }
                        ],
                    }
                ]
            }
        )
    )
    artifacts = alignment.write_review_action_alignment_artifacts(approval)
    script_text = Path(artifacts["alignment_script_output"]).read_text()

    assert (
        'move_path "$SRC_BASE/_unsorted/folder/\\$capture" '
        '"$DST_BASE/H4/2026-08-10/\\"capture\\""' in script_text
    )
    assert 'echo "done: planned moves=1"' in script_text


def test_write_review_action_workflow_sequences_alignment_artifacts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Repeated review-action runs should not overwrite local alignment scripts."""

    monkeypatch.setattr(
        alignment,
        "utc_now_compact",
        lambda: "20260624T153000Z",
    )
    paths = review_workflow_paths(tmp_path)
    write_intake_report(paths.report)
    request = review_action_workflow_request(
        paths,
        approve_set_ids="m3m-2026-03-25-dji-001",
        reviewed_by="operator@example.com",
        trigger_copy_tagging=True,
    )

    first = write_review_action_workflow(request)
    first_plan = Path(first["alignment_plan_output"])
    first_script = Path(first["alignment_script_output"])
    first_script.write_text("sentinel\n", encoding="utf-8")
    second = write_review_action_workflow(request)

    assert first_plan.name == "align_local_sorted_to_s3_plan-20260624T153000Z-001.json"
    assert first_script.name == "align_local_sorted_to_s3_moves-20260624T153000Z-001.sh"
    assert json.loads(first_plan.read_text(encoding="utf-8"))["generated_at"] == (
        "20260624T153000Z"
    )
    assert first_script.read_text(encoding="utf-8") == "sentinel\n"
    assert Path(second["alignment_plan_output"]).name == (
        "align_local_sorted_to_s3_plan-20260624T153000Z-002.json"
    )
    assert Path(second["alignment_script_output"]).name == (
        "align_local_sorted_to_s3_moves-20260624T153000Z-002.sh"
    )


@pytest.mark.parametrize("quoted_side", ["source", "destination"])
@pytest.mark.parametrize("destination_kind", ["BLOCKS/H4", "UGCS/route"])
def test_alignment_dry_run_keeps_backtick_filenames_literal(
    tmp_path: Path, quoted_side: str, destination_kind: str
) -> None:
    """Backticks in approved paths must stay literal in both destination layouts."""

    quoted = "frame`printf EVALUATED`.JPG"
    source_name = quoted if quoted_side == "source" else "frame.JPG"
    destination_name = quoted if quoted_side == "destination" else "frame.JPG"
    source_key = "IHV_UPLOAD/_unsorted/" + source_name
    destination_key = "IHV/SORTED/" + destination_kind + "/" + destination_name
    root = tmp_path / "IHV-UPLOAD"
    root.mkdir()
    source = root / "_unsorted" / source_name
    source.parent.mkdir()
    source.write_text("original source")
    approval = tmp_path / "approval.json"
    approval.write_text(
        json.dumps(
            {
                "approval_candidates": [
                    {
                        "approval": {"status": "approved"},
                        "set_id": "quoted",
                        "copy_operations": [
                            {"source_key": source_key, "destination_key": destination_key}
                        ],
                    }
                ]
            }
        )
    )
    artifacts = alignment.write_review_action_alignment_artifacts(approval)
    result = subprocess.run(
        ["bash", artifacts["alignment_script_output"]],
        cwd=root,
        env={**os.environ, "DRY_RUN": "1"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert quoted in result.stdout
    assert source.read_text() == "original source"
    assert not (tmp_path / destination_key).exists()


@pytest.mark.parametrize("run_from", ["IHV-UPLOAD", "IHV"])
def test_applied_alignment_holds_a_byte_identical_source(
    tmp_path: Path, run_from: str
) -> None:
    """Move a duplicate source into the hold folder next to its tree, and never delete it."""

    upload = tmp_path / "IHV-UPLOAD"
    duplicate = upload / "_unsorted" / "frame.JPG"
    moved = upload / "_unsorted" / "other.JPG"
    sorted_copy = tmp_path / "IHV/SORTED/BLOCKS/H4/2026-08-10/frame.JPG"
    for path, text in ((duplicate, "same bytes"), (moved, "new"), (sorted_copy, "same bytes")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    approval = tmp_path / "approval.json"
    operations = [
        {
            "source_key": f"IHV_UPLOAD/_unsorted/{name}",
            "destination_key": f"IHV/SORTED/BLOCKS/H4/2026-08-10/{name}",
        }
        for name in ("frame.JPG", "other.JPG")
    ]
    approval.write_text(
        json.dumps(
            {
                "approval_candidates": [
                    {
                        "approval": {"status": "approved"},
                        "set_id": "duplicate",
                        "copy_operations": operations,
                    }
                ]
            }
        )
    )
    artifacts = alignment.write_review_action_alignment_artifacts(approval)

    result = subprocess.run(
        ["bash", artifacts["alignment_script_output"]],
        cwd=tmp_path / run_from,
        env={**os.environ, "DRY_RUN": "0"},
        capture_output=True,
        text=True,
        check=False,
    )

    held = list((tmp_path / "IHV-UPLOAD-HOLD/align").glob("*/_unsorted/frame.JPG"))
    assert result.returncode == 0, result.stderr
    assert "hold duplicate: " in result.stdout
    assert not duplicate.exists()
    assert [path.read_text() for path in held] == ["same bytes"]
    assert sorted_copy.read_text() == "same bytes"
    assert (sorted_copy.parent / "other.JPG").read_text() == "new"
