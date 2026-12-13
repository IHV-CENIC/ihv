"""Render Dagster previews for sorted and unsorted media inventory reports.

Both report families expose source, byte-count, category-count, and representative-record
summaries. Catalog registration and full validation previews remain with their direct owners.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from typing import Any as _Any

from common.io.json_helpers import mapping_or_empty as _mapping
from ingestion.contracts.report_sets import report_source as _report_source
from ingestion.contracts.sorting_candidates import (
    sorting_candidate as _sorting_candidate,
)
from ingestion.contracts.sorting_candidates import (
    sorting_candidate_reasons as _sorting_candidate_reasons,
)
from ingestion.contracts.sorting_candidates import (
    sorting_candidate_status as _sorting_candidate_status,
)


def _human_readable_bytes(value: int) -> str:
    """Format a byte count into a compact human-readable string."""

    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0:
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PiB"


def unsorted_media_intake_preview(report: dict[str, _Any], sample_limit: int = 5) -> str:
    """Render a compact preview for unsorted-media intake metadata.

    Args:
        report: Unsorted-media intake report containing ``source``, ``summary``,
            and optional ``sets`` payloads.
        sample_limit: Maximum number of set rows to include in the preview.

    Returns:
        Human-readable preview text with source counts, sorting status counts,
        review queue counts, and sample destination details.
    """

    summary = _mapping(report.get("summary"))
    source = _report_source(report)
    lines = [
        "Unsorted media intake report",
        f"Source: {source.get('uri', 'unknown')}",
        f"Objects: {int(summary.get('object_count', 0)):,}",
        f"Sets: {int(summary.get('set_count', 0)):,}",
        f"Total size: {_human_readable_bytes(int(summary.get('total_size', 0)))}",
        "",
        "By asset class:",
    ]
    _append_counts(lines, _mapping(summary.get("by_asset_class")))
    lines.extend(["", "By sorting status:"])
    _append_counts(lines, _mapping(summary.get("by_sorting_status")))
    review_summary = _mapping(summary.get("review_queue"))
    review_categories = _mapping(review_summary.get("by_category"))
    lines.extend(["", f"Review queue: {int(review_summary.get('review_item_count', 0)):,}"])
    _append_counts(lines, review_categories, empty_label=None)
    sample_sets = list(report.get("sets") or [])[:sample_limit]
    if sample_sets:
        lines.extend(["", f"Sample sets (first {len(sample_sets)}):"])
        for item in sample_sets:
            classification = _mapping(item.get("classification"))
            candidate = _sorting_candidate(item)
            reasons = [str(reason) for reason in _sorting_candidate_reasons(item)]
            lines.append(
                f"- {item.get('relative_set_path', 'unknown')} | "
                f"{classification.get('asset_class', 'unknown')} | "
                f"{_sorting_candidate_status(item) or 'unknown'}"
            )
            lines.append(f"  Destination: {candidate.get('destination_prefix') or 'unknown'}")
            if reasons:
                lines.append(f"  Reasons: {', '.join(reasons)}")
    return "\n".join(lines)


def sorted_media_metadata_preview(report: dict[str, _Any], sample_limit: int = 5) -> str:
    """Render a compact preview for the sorted metadata Dagster run page.

    Args:
        report: Sorted-media metadata report containing ``source``, ``summary``,
            and optional ``files`` payloads.
        sample_limit: Maximum number of file rows to include in the preview.

    Returns:
        Human-readable preview text with role counts, media-kind counts, set
        validation counts, findings, and sample file pairings.
    """

    summary = _mapping(report.get("summary"))
    source = _report_source(report)
    lines = [
        "Sorted media metadata report",
        f"Source: {source.get('uri', 'unknown')}",
        f"Files: {int(summary.get('file_count', 0)):,}",
        f"Total size: {_human_readable_bytes(int(summary.get('total_size', 0)))}",
        "",
        "By role:",
    ]
    _append_counts(lines, _mapping(summary.get("by_role")))
    lines.extend(["", "By media kind:"])
    _append_counts(lines, _mapping(summary.get("by_media_kind")))
    validation = _mapping(summary.get("set_validation"))
    if validation:
        lines.extend(
            [
                "",
                "Set validation:",
                f"Sets: {int(validation.get('set_count', 0)):,}",
                f"Ready: {int(validation.get('ready_set_count', 0)):,}",
                f"Needs review: {int(validation.get('review_needed_set_count', 0)):,}",
            ]
        )
        finding_counts = _mapping(validation.get("by_finding_category"))
        if finding_counts:
            lines.append("Findings:")
            _append_counts(lines, finding_counts)
    sample_files = list(report.get("files") or [])[:sample_limit]
    if sample_files:
        lines.extend(["", f"Sample files (first {len(sample_files)}):"])
        for item in sample_files:
            lines.append(
                f"- {item.get('relative_path', 'unknown')} | "
                f"{item.get('role', 'unknown')} | {item.get('media_kind', 'unknown')}"
            )
            sidecar_keys = [str(key) for key in item.get("sidecar_keys") or []]
            paired_media_keys = [str(key) for key in item.get("paired_media_keys") or []]
            if sidecar_keys:
                lines.append(f"  Sidecars: {', '.join(sidecar_keys[:3])}")
            if paired_media_keys:
                lines.append(f"  Paired media: {', '.join(paired_media_keys[:3])}")
    return "\n".join(lines)


def _append_counts(
    lines: list[str],
    counts: _Mapping[str, _Any],
    *,
    empty_label: str | None = "- none",
) -> None:
    """Append sorted count bullets to a preview line buffer."""

    if counts:
        for label, count in sorted(counts.items()):
            lines.append(f"- {label}: {int(count):,}")
    elif empty_label is not None:
        lines.append(empty_label)


__all__ = ["sorted_media_metadata_preview", "unsorted_media_intake_preview"]
