"""Canonical asset organization for map ingestion reports."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.prefixes import DEFAULT_ROOT, sorted_set_prefix
from map.ingestion.review_queue import build_unsorted_review_queue, review_queue_summary
from map.ingestion.summary_helpers import sorted_string_counts
from scripts.json_helpers import write_json


def organize_unsorted_report_assets(
    report: Mapping[str, Any],
    *,
    root: str = DEFAULT_ROOT,
) -> dict[str, Any]:
    """Rewrite ready intake candidates to the canonical ``IHV/SORTED`` layout."""

    bucket = str(dict(report.get("source") or {}).get("bucket") or "")
    sets: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for item in report.get("sets", []):
        organized, event = _organize_set(item, bucket=bucket, root=root)
        sets.append(organized)
        events.append(event)

    review_queue = build_unsorted_review_queue(sets)
    updated = copy.deepcopy(dict(report))
    summary = dict(updated.get("summary") or {})
    summary["by_sorting_status"] = sorted_string_counts(
        str((item.get("sorting_candidate") or {}).get("status") or "") for item in sets
    )
    summary["review_queue"] = review_queue_summary(review_queue)
    summary["asset_organization"] = _organization_summary(events, root)
    updated["summary"] = summary
    updated["review_queue"] = review_queue
    updated["sets"] = sets
    return updated


def build_asset_organization_report(
    report_path: str | Path,
    *,
    root: str = DEFAULT_ROOT,
) -> dict[str, Any]:
    """Load an intake report and rewrite ready candidates to canonical destinations."""

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return organize_unsorted_report_assets(report, root=root)


def write_asset_organization_report(
    report_path: str | Path,
    output_path: str | Path,
    *,
    root: str = DEFAULT_ROOT,
) -> Path:
    """Write an intake report with canonical ready-set destinations."""

    output = Path(output_path)
    organized = build_asset_organization_report(report_path, root=root)
    write_json(output, organized, create_parents=True, sort_keys=True)
    return output


def _organize_set(
    item: Mapping[str, Any],
    *,
    bucket: str,
    root: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    media_set = copy.deepcopy(dict(item))
    candidate = dict(media_set.get("sorting_candidate") or {})
    if candidate.get("status") != "ready":
        return media_set, _event(media_set, "skipped", "sorting_candidate_not_ready")

    fields = _destination_fields(media_set)
    missing = [name for name, value in fields.items() if not value]
    if missing:
        candidate["status"] = "needs_review"
        candidate.setdefault("reasons", [])
        candidate["reasons"].append(
            f"canonical organization missing fields: {', '.join(missing)}"
        )
        media_set["sorting_candidate"] = candidate
        return media_set, _event(media_set, "skipped", "missing_destination_fields")

    destination_prefix = sorted_set_prefix(
        str(fields["block_id"]),
        str(fields["capture_date"]),
        str(fields["source"]),
        str(fields["set_name"]),
        root=root,
    )
    candidate["destination_prefix"] = destination_prefix
    candidate["destination_uri"] = _destination_uri(bucket, destination_prefix)
    candidate["canonical_layout"] = {
        "layout": f"{root}/SORTED",
        "root": root,
    }
    media_set["sorting_candidate"] = candidate
    metadata = dict(media_set.get("extracted_metadata") or {})
    metadata["asset_organization"] = {
        "destination_prefix": destination_prefix,
        "layout": f"{root}/SORTED",
        "operation_count": len(media_set.get("files") or []),
        "root": root,
    }
    media_set["extracted_metadata"] = metadata
    return media_set, _event(
        media_set,
        "organized",
        None,
        operation_count=len(media_set.get("files") or []),
    )


def _destination_fields(item: Mapping[str, Any]) -> dict[str, str]:
    candidate = dict(item.get("sorting_candidate") or {})
    metadata = dict(item.get("extracted_metadata") or {})
    return {
        "block_id": _text(candidate.get("block_id") or metadata.get("block_id")),
        "capture_date": _text(
            candidate.get("capture_date") or metadata.get("capture_date")
        ),
        "source": _text(candidate.get("source") or metadata.get("source")),
        "set_name": _text(
            candidate.get("set_name")
            or metadata.get("set_name")
            or Path(str(item.get("relative_set_path") or "")).name
        ),
    }


def _organization_summary(
    events: Sequence[Mapping[str, Any]],
    root: str,
) -> dict[str, Any]:
    organized = [event for event in events if event.get("status") == "organized"]
    skipped = [event for event in events if event.get("status") == "skipped"]
    return {
        "layout": f"{root}/SORTED",
        "operation_count": sum(
            int(event.get("operation_count") or 0) for event in organized
        ),
        "organized_set_count": len(organized),
        "root": root,
        "set_count": len(events),
        "skipped_set_count": len(skipped),
        "by_skip_reason": sorted_string_counts(
            str(event.get("reason") or "") for event in skipped
        ),
    }


def _event(
    item: Mapping[str, Any],
    status: str,
    reason: str | None,
    *,
    operation_count: int = 0,
) -> dict[str, Any]:
    return {
        "operation_count": operation_count,
        "reason": reason,
        "set_id": str(item.get("set_id") or ""),
        "status": status,
    }


def _destination_uri(bucket: str, prefix: str) -> str:
    return f"s3://{bucket}/{prefix}" if bucket else prefix


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""
