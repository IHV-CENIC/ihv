"""Render human-readable Dagster materialization previews for map ingestion.

The functions in this module turn JSON report payloads into short Markdown or
plain-text summaries for Dagster run pages. They intentionally tolerate missing
summary fields so partially materialized reports still produce useful metadata.
"""

from __future__ import annotations

from typing import Any

from map.ingestion.environment import store_root_default as _store_root_default
from map.ingestion.report_sets import report_source as _report_source
from map.ingestion.sorting_candidates import (
    sorting_candidate as _sorting_candidate,
    sorting_candidate_reasons as _sorting_candidate_reasons,
    sorting_candidate_status as _sorting_candidate_status,
)


def human_readable_bytes(value: int) -> str:
    """Format a byte count into a compact human-readable string.

    Args:
        value: Byte count to format.

    Returns:
        Count rendered with binary units from bytes through pebibytes.
    """

    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if size < 1024.0 or unit == "PiB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0


def unsorted_media_intake_preview(report: dict[str, Any], sample_limit: int = 5) -> str:
    """Render a compact preview for unsorted-media intake metadata.

    Args:
        report: Unsorted-media intake report containing ``source``, ``summary``,
            and optional ``sets`` payloads.
        sample_limit: Maximum number of set rows to include in the preview.

    Returns:
        Human-readable preview text with source counts, sorting status counts,
        review queue counts, and sample destination details.
    """

    summary = dict(report.get("summary") or {})
    source = _report_source(report)
    lines = [
        "Unsorted media intake report",
        f"Source: {source.get('uri', 'unknown')}",
        f"Objects: {int(summary.get('object_count', 0)):,}",
        f"Sets: {int(summary.get('set_count', 0)):,}",
        f"Total size: {human_readable_bytes(int(summary.get('total_size', 0)))}",
        "",
        "By asset class:",
    ]
    _append_counts(lines, dict(summary.get("by_asset_class") or {}))
    lines.extend(["", "By sorting status:"])
    _append_counts(lines, dict(summary.get("by_sorting_status") or {}))
    review_summary = dict(summary.get("review_queue") or {})
    review_categories = dict(review_summary.get("by_category") or {})
    lines.extend(["", f"Review queue: {int(review_summary.get('review_item_count', 0)):,}"])
    _append_counts(lines, review_categories, empty_label=None)
    sample_sets = list(report.get("sets") or [])[:sample_limit]
    if sample_sets:
        lines.extend(["", f"Sample sets (first {len(sample_sets)}):"])
        for item in sample_sets:
            classification = dict(item.get("classification") or {})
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


def source_uri(source: dict[str, Any]) -> str:
    """Render an S3 source summary as a URI.

    Args:
        source: Source dictionary with optional ``bucket`` and ``prefix`` fields.

    Returns:
        Normalized S3 URI, bucket-only URI, or ``"unknown"`` when the bucket is
        missing.
    """

    bucket = str(source.get("bucket") or "").strip("/")
    prefix = str(source.get("prefix") or "").strip("/")
    if bucket and prefix:
        return f"s3://{bucket}/{prefix}/"
    if bucket:
        return f"s3://{bucket}/"
    return "unknown"


def sorted_media_registration_preview(summary: dict[str, Any]) -> str:
    """Render a compact Dagster preview for sorted-media registration.

    Args:
        summary: Sorted-registration summary payload with source counts,
            catalog root, registered dataset IDs, and review-needed dataset IDs.

    Returns:
        Human-readable preview text for sorted-registration materialization
        metadata.
    """

    source = dict(summary.get("source") or {})
    registered = [str(item) for item in summary.get("registered_dataset_ids") or []]
    review = [str(item) for item in summary.get("review_needed_dataset_ids") or []]
    lines = [
        "Sorted media registration",
        f"Source: {source_uri(source)}",
        f"Catalog root: {summary.get('store_root', _store_root_default())}",
        f"Objects scanned: {int(source.get('object_count', 0)):,}",
        f"Sets discovered: {int(source.get('set_count', 0)):,}",
        f"Sets selected: {int(summary.get('selected_set_count', 0)):,}",
        f"Registered: {int(summary.get('registered_count', 0)):,}",
        f"Needs review: {int(summary.get('review_needed_count', 0)):,}",
    ]
    if registered:
        lines.extend(["", f"Registered datasets (first {min(len(registered), 5)}):"])
        lines.extend(f"- {item}" for item in registered[:5])
    if review:
        lines.extend(["", f"Review datasets (first {min(len(review), 5)}):"])
        lines.extend(f"- {item}" for item in review[:5])
    return "\n".join(lines)


def map_validation_reports_preview(summary: dict[str, Any]) -> str:
    """Render a Dagster run-page preview for the full validation reports job.

    Args:
        summary: Combined validation summary containing unsorted intake, review
            table, sorted metadata, and sorted-registration payloads.

    Returns:
        Human-readable preview text linking the generated validation reports and
        report-local sorted catalog.
    """

    unsorted = dict(summary.get("unsorted_intake") or {})
    unsorted_summary = dict(unsorted.get("summary") or {})
    review_table = dict(summary.get("unsorted_review_table") or {})
    review_table_summary = dict(review_table.get("summary") or {})
    metadata = dict(summary.get("sorted_metadata") or {})
    metadata_summary = dict(metadata.get("summary") or {})
    registration = dict(summary.get("sorted_registration") or {})
    review_summary = dict(unsorted_summary.get("review_queue") or {})
    return "\n".join(
        [
            "Map validation reports",
            "No S3 copy/tagging is performed by this job.",
            "",
            f"Sorted metadata report: {metadata.get('output_path', 'unknown')}",
            f"Sorted files: {int(metadata_summary.get('file_count', 0)):,}",
            "",
            f"Unsorted dry-run report: {unsorted.get('output_path', 'unknown')}",
            f"Unsorted objects: {int(unsorted_summary.get('object_count', 0)):,}",
            f"Unsorted sets: {int(unsorted_summary.get('set_count', 0)):,}",
            f"Review items: {int(review_summary.get('review_item_count', 0)):,}",
            "",
            f"Review table: {review_table.get('markdown_path', 'unknown')}",
            f"Review rows: {int(review_table_summary.get('row_count', 0)):,}",
            "",
            f"Sorted validation catalog: {registration.get('store_root', 'unknown')}",
            f"Registered sorted sets: {int(registration.get('registered_count', 0)):,}",
            f"Sorted sets needing review: {int(registration.get('review_needed_count', 0)):,}",
        ]
    )


def sorted_media_metadata_preview(report: dict[str, Any], sample_limit: int = 5) -> str:
    """Render a compact preview for the sorted metadata Dagster run page.

    Args:
        report: Sorted-media metadata report containing ``source``, ``summary``,
            and optional ``files`` payloads.
        sample_limit: Maximum number of file rows to include in the preview.

    Returns:
        Human-readable preview text with role counts, media-kind counts, set
        validation counts, findings, and sample file pairings.
    """

    summary = dict(report.get("summary") or {})
    source = _report_source(report)
    lines = [
        "Sorted media metadata report",
        f"Source: {source.get('uri', 'unknown')}",
        f"Files: {int(summary.get('file_count', 0)):,}",
        f"Total size: {human_readable_bytes(int(summary.get('total_size', 0)))}",
        "",
        "By role:",
    ]
    _append_counts(lines, dict(summary.get("by_role") or {}))
    lines.extend(["", "By media kind:"])
    _append_counts(lines, dict(summary.get("by_media_kind") or {}))
    validation = dict(summary.get("set_validation") or {})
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
        finding_counts = dict(validation.get("by_finding_category") or {})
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
    counts: dict[str, Any],
    *,
    empty_label: str | None = "- none",
) -> None:
    """Append sorted count bullets to a preview line buffer.

    Args:
        lines: Mutable preview line buffer to extend.
        counts: Mapping of labels to numeric counts.
        empty_label: Optional fallback line appended when ``counts`` is empty.
    """

    if counts:
        for label, count in sorted(counts.items()):
            lines.append(f"- {label}: {int(count):,}")
    elif empty_label is not None:
        lines.append(empty_label)


__all__ = [
    "human_readable_bytes",
    "map_validation_reports_preview",
    "sorted_media_metadata_preview",
    "sorted_media_registration_preview",
    "source_uri",
    "unsorted_media_intake_preview",
]
