"""Operator review actions for unsorted media sorting candidates."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.review_action_s3 import (
    CommandRunner,
    run_copy_tagging_request,
    run_rollback_request,
)
from map.ingestion.sorting_approval import (
    build_sorting_rollback_plan,
    write_sorting_approval_workflow,
)


def parse_set_id_list(value: str | Sequence[str] | None) -> list[str]:
    """Parse newline, comma, or sequence based set-id form input."""

    if value is None:
        return []
    if isinstance(value, str):
        raw_items = value.replace(",", "\n").splitlines()
    else:
        raw_items = [str(item) for item in value]
    return [item.strip() for item in raw_items if item.strip()]


def parse_block_overrides(value: str | Mapping[str, Any] | None) -> dict[str, str]:
    """Parse set-id to block-id overrides from Dagster form input."""

    if value is None or value == "":
        return {}
    payload = json.loads(value) if isinstance(value, str) else dict(value)
    return {
        str(set_id).strip(): str(block_id).strip()
        for set_id, block_id in payload.items()
        if str(set_id).strip() and str(block_id).strip()
    }


def write_review_action_workflow(
    report_path: str | Path,
    approval_output_path: str | Path,
    rollback_output_path: str | Path,
    copy_report_output_path: str | Path,
    *,
    rollback_report_output_path: str | Path | None = None,
    review_sheet_path: str | Path | None = None,
    approve_set_ids: str | Sequence[str] | None = None,
    reject_set_ids: str | Sequence[str] | None = None,
    block_overrides: str | Mapping[str, Any] | None = None,
    reviewed_by: str | None = None,
    trigger_copy_tagging: bool = False,
    execute_copy_tagging: bool = False,
    trigger_rollback: bool = False,
    execute_rollback: bool = False,
    max_copy_operations: int = 0,
    max_rollback_operations: int = 0,
    endpoint_url: str | None = None,
    aws_cli: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Write review manifests and optionally execute approved copy/tagging operations."""

    report_file = _resolve_report_path(Path(report_path))
    report = json.loads(report_file.read_text(encoding="utf-8"))
    sheet_actions = parse_review_sheet(review_sheet_path)
    approved_ids = [
        *sheet_actions["approve_set_ids"],
        *parse_set_id_list(approve_set_ids),
    ]
    rejected_ids = [
        *sheet_actions["reject_set_ids"],
        *parse_set_id_list(reject_set_ids),
    ]
    overrides = {
        **sheet_actions["block_overrides"],
        **parse_block_overrides(block_overrides),
    }
    reviewer = reviewed_by or sheet_actions["reviewed_by"] or None
    amended_report = apply_review_actions(
        report,
        rejected_set_ids=rejected_ids,
        block_overrides=overrides,
        split_block_overrides=sheet_actions["split_block_overrides"],
        review_notes=sheet_actions["review_notes"],
        reviewed_by=reviewer,
    )
    result = write_sorting_approval_workflow(
        _write_temp_report(report_file, amended_report),
        approval_output_path,
        rollback_output_path,
        approved_set_ids=approved_ids,
        approved_by=reviewer,
    )
    approval = json.loads(Path(approval_output_path).read_text(encoding="utf-8"))
    rollback = build_sorting_rollback_plan(approval)
    rollback_file = Path(rollback_output_path)
    rollback_file.write_text(
        json.dumps(rollback, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    copy_report = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=trigger_copy_tagging,
        execute_copy_tagging=execute_copy_tagging,
        max_copy_operations=max_copy_operations,
        endpoint_url=endpoint_url,
        aws_cli=aws_cli,
        runner=runner,
    )
    copy_report_file = Path(copy_report_output_path)
    copy_report_file.parent.mkdir(parents=True, exist_ok=True)
    copy_report_file.write_text(
        json.dumps(copy_report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    rollback_report = run_rollback_request(
        rollback,
        trigger_rollback=trigger_rollback,
        execute_rollback=execute_rollback,
        max_rollback_operations=max_rollback_operations,
        endpoint_url=endpoint_url,
        aws_cli=aws_cli,
        runner=runner,
    )
    rollback_report_file = Path(
        rollback_report_output_path
        or copy_report_file.with_name("sorting-rollback-report.json")
    )
    rollback_report_file.parent.mkdir(parents=True, exist_ok=True)
    rollback_report_file.write_text(
        json.dumps(rollback_report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {
        **result,
        "copy_report_output": str(copy_report_file),
        "copy_report_summary": copy_report["summary"],
        "rollback_report_output": str(rollback_report_file),
        "rollback_report_summary": rollback_report["summary"],
        "review_actions": {
            "approved_set_ids": approved_ids,
            "rejected_set_ids": rejected_ids,
            "block_overrides": overrides,
            "review_sheet_path": str(review_sheet_path or ""),
        },
    }


def apply_review_actions(
    report: Mapping[str, Any],
    *,
    rejected_set_ids: Sequence[str] = (),
    block_overrides: Mapping[str, str] | None = None,
    split_block_overrides: Mapping[str, Sequence[str]] | None = None,
    review_notes: Mapping[str, str] | None = None,
    reviewed_by: str | None = None,
) -> dict[str, Any]:
    """Return an intake report amended with operator review decisions."""

    rejected = set(rejected_set_ids)
    overrides = dict(block_overrides or {})
    splits = {set_id: list(blocks) for set_id, blocks in (split_block_overrides or {}).items()}
    notes = dict(review_notes or {})
    amended = json.loads(json.dumps(report))
    amended_sets = []
    for item in amended.get("sets", []):
        set_id = str(item.get("set_id") or "")
        candidate = item.get("sorting_candidate") or {}
        if set_id in splits:
            amended_sets.extend(
                _split_set_candidates(
                    item,
                    splits[set_id],
                    reviewed_by,
                    notes.get(set_id),
                )
            )
            continue
        if set_id in overrides:
            _apply_block_override(
                item,
                candidate,
                overrides[set_id],
                reviewed_by,
                notes.get(set_id),
            )
        if set_id in rejected:
            candidate["status"] = "rejected"
            reasons = list(candidate.get("reasons") or [])
            reasons.append("operator rejected this sorting candidate")
            candidate["reasons"] = sorted(set(str(reason) for reason in reasons))
            candidate["operator_review"] = {
                "action": "reject",
                "reviewed_by": reviewed_by,
                "notes": notes.get(set_id, ""),
            }
        amended_sets.append(item)
    amended["sets"] = amended_sets
    return amended


def parse_review_sheet(path: str | Path | None) -> dict[str, Any]:
    """Parse editable review CSV decisions generated from the review table."""

    if not path:
        return _empty_review_sheet_actions()
    review_path = Path(path)
    if not review_path.exists():
        return _empty_review_sheet_actions()
    approve: list[str] = []
    reject: list[str] = []
    overrides: dict[str, str] = {}
    split_overrides: dict[str, list[str]] = {}
    notes: dict[str, str] = {}
    reviewers: list[str] = []
    with review_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            set_id = str(row.get("set_id") or "").strip()
            if not set_id:
                continue
            action = str(row.get("review_action") or "").strip().lower()
            block_id = str(row.get("reviewed_block_id") or "").strip()
            note = str(row.get("review_notes") or "").strip()
            reviewer = str(row.get("reviewed_by") or "").strip()
            if action in {"approve", "approved", "reviewed"}:
                approve.append(set_id)
                if block_id:
                    overrides[set_id] = block_id
            elif action in {"reject", "rejected"}:
                reject.append(set_id)
            elif (
                action in {"", "set_block", "block_override", "override_block"}
                and block_id
            ):
                overrides[set_id] = block_id
            elif action in {"split", "split_blocks", "split_block"} and block_id:
                split_blocks = parse_set_id_list(block_id)
                if split_blocks:
                    split_overrides[set_id] = split_blocks
                    approve.extend(
                        _split_set_id(set_id, split_block) for split_block in split_blocks
                    )
            if note:
                notes[set_id] = note
            if reviewer:
                reviewers.append(reviewer)
    return {
        "approve_set_ids": approve,
        "reject_set_ids": reject,
        "block_overrides": overrides,
        "split_block_overrides": split_overrides,
        "review_notes": notes,
        "reviewed_by": reviewers[0] if reviewers else "",
    }


def _write_temp_report(report_file: Path, report: Mapping[str, Any]) -> Path:
    path = report_file.with_name(
        f"{_review_action_report_stem(report_file)}.review-actions.json"
    )
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _resolve_report_path(report_path: Path) -> Path:
    if report_path.exists():
        return report_path
    if report_path.name != "unsorted-media-intake-full.json":
        return report_path
    candidates = sorted(
        (
            path
            for path in report_path.parent.glob("unsorted-media-intake-full-*.json")
            if ".review-actions" not in path.name and ".tmp" not in path.name
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else report_path


def _review_action_report_stem(report_file: Path) -> str:
    stem = report_file.name.removesuffix(".json")
    while ".review-actions" in stem:
        stem = stem.split(".review-actions", 1)[0]
    return stem


def _apply_block_override(
    item: dict[str, Any],
    candidate: dict[str, Any],
    block_id: str,
    reviewed_by: str | None,
    notes: str | None,
) -> None:
    candidate["block_id"] = block_id
    candidate["destination_prefix"] = _destination_prefix_with_block(candidate, block_id)
    bucket = str(item.get("bucket") or (item.get("source") or {}).get("bucket") or "")
    candidate["destination_uri"] = f"s3://{bucket}/{candidate['destination_prefix']}"
    candidate["status"] = "ready"
    candidate["reasons"] = []
    candidate["operator_review"] = {
        "action": "set_block",
        "block_id": block_id,
        "reviewed_by": reviewed_by,
        "notes": notes or "",
    }


def _split_set_candidates(
    item: Mapping[str, Any],
    block_ids: Sequence[str],
    reviewed_by: str | None,
    notes: str | None,
) -> list[dict[str, Any]]:
    """Create one ready copy/tagging candidate per reviewed block assignment."""

    split_items = []
    for block_id in block_ids:
        block = str(block_id).strip()
        if not block:
            continue
        split_item = json.loads(json.dumps(item))
        original_set_id = str(item.get("set_id") or "")
        split_item["set_id"] = _split_set_id(original_set_id, block)
        split_item["split_from_set_id"] = original_set_id
        split_item["split_block_id"] = block
        candidate = split_item.get("sorting_candidate") or {}
        _apply_block_override(split_item, candidate, block, reviewed_by, notes)
        candidate["operator_review"] = {
            "action": "split_block",
            "block_id": block,
            "reviewed_by": reviewed_by,
            "notes": notes or "",
            "split_from_set_id": original_set_id,
        }
        split_items.append(split_item)
    return split_items


def _split_set_id(set_id: str, block_id: str) -> str:
    return f"{set_id}-split-{_segment(block_id).lower()}"


def _destination_prefix_with_block(candidate: Mapping[str, Any], block_id: str) -> str:
    prefix = str(candidate.get("destination_prefix") or "").strip("/")
    capture_date = str(candidate.get("capture_date") or "").strip()
    source = str(candidate.get("source") or "").strip()
    set_name = str(candidate.get("set_name") or "").strip()
    parts = prefix.split("/") if prefix else []
    if capture_date in parts:
        date_index = parts.index(capture_date)
        root_parts = parts[: max(0, date_index - 1)]
    else:
        root_parts = ["IHV_UPLOAD", "_sorted_data", "BLOCKS"]
    return "/".join([
        *root_parts,
        _segment(block_id),
        _segment(capture_date or "unknown-date"),
        _segment(source or "unknown-source"),
        _segment(set_name or "unknown-set"),
    ]) + "/"


def _empty_review_sheet_actions() -> dict[str, Any]:
    return {
        "approve_set_ids": [],
        "reject_set_ids": [],
        "block_overrides": {},
        "split_block_overrides": {},
        "review_notes": {},
        "reviewed_by": "",
    }


def _segment(value: str) -> str:
    return str(value).strip().strip("/").replace("/", "-") or "unknown"
