"""Rewrite ready map-ingestion sets to the canonical sorted asset layout.

The organizer keeps the incoming report structure intact while replacing ready sorting
candidates with the stable ``IHV/SORTED`` destination prefix used by downstream approval,
storage-location, derivative, STAC, and publish stages.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.prefixes import DEFAULT_ROOT as _DEFAULT_ROOT
from map.ingestion.prefixes import sorted_set_prefix as _sorted_set_prefix
from map.ingestion.report_update_helpers import (
    updated_review_queue_report_payload as _updated_review_queue_report_payload,
)
from map.ingestion.report_sets import (
    report_set_id as _report_set_id,
    report_set_name as _report_set_name,
    report_source_bucket as _report_source_bucket,
)
from map.ingestion.s3_paths import s3_uri as _s3_uri
from map.ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON as _SORTING_CANDIDATE_NOT_READY_REASON,
    ready_sorting_candidate as _ready_sorting_candidate,
    sorting_candidate as _sorting_candidate,
)
from map.ingestion.summary_helpers import sorted_string_counts as _sorted_string_counts
from map.ingestion.value_helpers import stripped_text as _stripped_text
from scripts.json_helpers import write_json as _write_json


def organize_unsorted_report_assets(
    report: Mapping[str, Any],
    *,
    root: str = _DEFAULT_ROOT,
) -> dict[str, Any]:
    """Rewrite ready intake candidates to the canonical sorted layout.

    Args:
        report: Unsorted intake report with source metadata, set entries, and sorting
            candidates.
        root: Top-level asset namespace used when building sorted destination prefixes.

    Returns:
        Deep-copied report with ready candidates rewritten to canonical destination fields,
        refreshed review queue details, and an asset-organization summary.

    Examples:
        >>> updated = organize_unsorted_report_assets({"source": {}, "sets": []})
        >>> updated["summary"]["asset_organization"]["organized_set_count"]
        0
    """

    bucket = _report_source_bucket(report)
    sets: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for item in report.get("sets", []):
        organized, event = _organize_set(item, bucket=bucket, root=root)
        sets.append(organized)
        events.append(event)

    return _updated_review_queue_report_payload(
        report,
        sets=sets,
        summary_updates={"asset_organization": _organization_summary(events, root)},
    )


def build_asset_organization_report(
    report_path: str | Path,
    *,
    root: str = _DEFAULT_ROOT,
) -> dict[str, Any]:
    """Load an intake report and rewrite ready candidates to canonical destinations.

    Args:
        report_path: JSON unsorted intake report to organize.
        root: Top-level asset namespace used when building sorted destination prefixes.

    Returns:
        Organized report with canonical ready-set destinations.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
    """

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return organize_unsorted_report_assets(report, root=root)


def write_asset_organization_report(
    report_path: str | Path,
    output_path: str | Path,
    *,
    root: str = _DEFAULT_ROOT,
) -> Path:
    """Write an organized intake report with canonical ready-set destinations.

    Args:
        report_path: JSON unsorted intake report to organize.
        output_path: Destination for the organized report JSON.
        root: Top-level asset namespace used when building sorted destination prefixes.

    Returns:
        Path to the written organized report.

    Raises:
        OSError: If the input cannot be read or the output cannot be written.
        json.JSONDecodeError: If the input report is not valid JSON.
    """

    output = Path(output_path)
    organized = build_asset_organization_report(report_path, root=root)
    _write_json(output, organized, create_parents=True, sort_keys=True)
    return output


def _organize_set(
    item: Mapping[str, Any],
    *,
    bucket: str,
    root: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return one set rewritten for canonical storage plus its organization event."""

    media_set = copy.deepcopy(dict(item))
    candidate = _ready_sorting_candidate(media_set)
    if candidate is None:
        return media_set, _event(media_set, "skipped", _SORTING_CANDIDATE_NOT_READY_REASON)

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

    destination_prefix = _sorted_set_prefix(
        str(fields["block_id"]),
        str(fields["capture_date"]),
        str(fields["source"]),
        str(fields["set_name"]),
        root=root,
    )
    candidate["destination_prefix"] = destination_prefix
    candidate["destination_uri"] = _s3_uri(bucket, destination_prefix)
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
    """Collect the canonical destination fields from candidate and metadata sections."""

    candidate = _sorting_candidate(item)
    metadata = dict(item.get("extracted_metadata") or {})
    return {
        "block_id": _stripped_text(candidate.get("block_id") or metadata.get("block_id")),
        "capture_date": _stripped_text(
            candidate.get("capture_date") or metadata.get("capture_date")
        ),
        "source": _stripped_text(candidate.get("source") or metadata.get("source")),
        "set_name": _stripped_text(
            candidate.get("set_name") or metadata.get("set_name") or _report_set_name(item)
        ),
    }


def _organization_summary(
    events: Sequence[Mapping[str, Any]],
    root: str,
) -> dict[str, Any]:
    """Summarize organized and skipped set events for the report summary."""

    organized = [event for event in events if event.get("status") == "organized"]
    skipped = [event for event in events if event.get("status") == "skipped"]
    return {
        "layout": f"{root}/SORTED",
        "operation_count": sum(int(event.get("operation_count") or 0) for event in organized),
        "organized_set_count": len(organized),
        "root": root,
        "set_count": len(events),
        "skipped_set_count": len(skipped),
        "by_skip_reason": _sorted_string_counts(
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
    """Build an internal organization event row for one set."""

    return {
        "operation_count": operation_count,
        "reason": reason,
        "set_id": _report_set_id(item),
        "status": status,
    }


__all__ = [
    "build_asset_organization_report",
    "organize_unsorted_report_assets",
    "write_asset_organization_report",
]
