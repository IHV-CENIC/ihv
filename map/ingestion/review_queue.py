"""Review-queue records for map ingestion edge cases."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from map.ingestion.summary_helpers import sorted_string_counts


def build_unsorted_review_queue(sets: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Build review records for unsorted intake sets that need human decisions.

    Args:
        sets: Serialized unsorted intake set records.

    Returns:
        Review records for sets with unresolved sorting, classification, timestamp, GPS, or
        block-assignment state.
    """

    records = []
    for item in sets:
        record = _review_record(item)
        if record is not None:
            records.append(record)
    return records


def review_queue_summary(review_queue: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize review records for report metadata."""

    return {
        "review_item_count": len(review_queue),
        "by_category": sorted_string_counts(
            category
            for item in review_queue
            for category in item.get("categories", [])
        ),
        "by_priority": sorted_string_counts(
            str(item.get("priority", "normal")) for item in review_queue
        ),
    }


def _review_record(item: Mapping[str, Any]) -> dict[str, Any] | None:
    """Build one review record, or return ``None`` when no review is needed."""

    sorting_candidate = dict(item.get("sorting_candidate") or {})
    classification = dict(item.get("classification") or {})
    extracted = dict(item.get("extracted_metadata") or {})
    reasons = _review_reasons(sorting_candidate, classification, extracted)
    categories = _review_categories(reasons, sorting_candidate, classification, extracted)
    if not reasons and not categories:
        return None

    categories = sorted(set(categories))
    evidence = {
        "capture_date": extracted.get("capture_date"),
        "capture_date_source": extracted.get("capture_date_source"),
        "sidecar_gps_summary": extracted.get("sidecar_gps_summary"),
        "extensions": extracted.get("extensions", []),
        "required_tools": extracted.get("required_tools", []),
        "sample_keys": list(item.get("sample_keys") or []),
    }
    if extracted.get("spatial_assignment") is not None:
        evidence["spatial_assignment"] = extracted.get("spatial_assignment")
    embedded_summary = extracted.get("embedded_gps_summary")
    if (
        isinstance(embedded_summary, Mapping)
        and int(embedded_summary.get("media_file_count") or 0) > 0
    ):
        evidence["embedded_gps_summary"] = embedded_summary
    return {
        "review_id": str(item.get("set_id") or item.get("relative_set_path") or "unknown"),
        "scope": "unsorted_media_set",
        "status": "open",
        "priority": _priority(categories),
        "set_id": item.get("set_id"),
        "relative_set_path": item.get("relative_set_path"),
        "source": extracted.get("source") or classification.get("source"),
        "asset_class": classification.get("asset_class"),
        "modality": classification.get("modality"),
        "categories": categories,
        "reasons": reasons,
        "suggested_actions": _suggested_actions(categories),
        "sorting_candidate": {
            "status": sorting_candidate.get("status"),
            "destination_prefix": sorting_candidate.get("destination_prefix"),
            "destination_uri": sorting_candidate.get("destination_uri"),
            "block_id": sorting_candidate.get("block_id"),
            "capture_date": sorting_candidate.get("capture_date"),
        },
        "evidence": evidence,
    }


def _review_reasons(
    sorting_candidate: Mapping[str, Any],
    classification: Mapping[str, Any],
    extracted: Mapping[str, Any],
) -> list[str]:
    """Collect stable human-facing review reasons."""

    reasons = [str(reason) for reason in sorting_candidate.get("reasons") or []]
    reasons.extend(str(reason) for reason in classification.get("reasons") or [])
    if extracted.get("source") == "unknown":
        reasons.append("source type is unknown")
    if _gps_point_count(extracted) == 0:
        reasons.append("no GPS sidecar or embedded media points were parsed")
    return _dedupe(reasons)


def _review_categories(
    reasons: Sequence[str],
    sorting_candidate: Mapping[str, Any],
    classification: Mapping[str, Any],
    extracted: Mapping[str, Any],
) -> list[str]:
    """Classify review reasons into workflow categories."""

    categories: list[str] = []
    reason_text = " ".join(reason.lower() for reason in reasons)
    if sorting_candidate.get("capture_date") is None or "capture date" in reason_text:
        categories.append("missing_timestamp")
    if _gps_point_count(extracted) == 0 or "missing gps" in reason_text:
        categories.append("missing_gps")
    if sorting_candidate.get("block_id") is None:
        categories.append("block_assignment_pending")
    ambiguous_tokens = ("ambiguous", "tie", "multiple block", "multi-block")
    if any(token in reason_text for token in ambiguous_tokens):
        categories.append("ambiguous_block_assignment")
    if (
        classification.get("confidence") == "needs_review"
        or extracted.get("source") == "unknown"
        or "could not classify" in reason_text
        or "source type is unknown" in reason_text
    ):
        categories.append("unknown_source_type")
    return categories


def _suggested_actions(categories: Iterable[str]) -> list[str]:
    """Return operator actions for review categories."""

    actions_by_category = {
        "ambiguous_block_assignment": (
            "inspect GPS samples against GIS blocks and choose one or more block assignments"
        ),
        "block_assignment_pending": (
            "run spatial classification or manually assign the vineyard block"
        ),
        "missing_gps": (
            "extract embedded GPS or attach a sidecar before automated copy/tagging"
        ),
        "missing_timestamp": (
            "confirm capture date from metadata, folder context, or operator notes"
        ),
        "unknown_source_type": (
            "identify source platform and asset class before catalog registration"
        ),
    }
    return [
        actions_by_category[category]
        for category in sorted(set(categories))
        if category in actions_by_category
    ]


def _priority(categories: Sequence[str]) -> str:
    """Assign a simple queue priority from categories."""

    category_set = set(categories)
    if "unknown_source_type" in category_set or "ambiguous_block_assignment" in category_set:
        return "high"
    if "missing_timestamp" in category_set or "block_assignment_pending" in category_set:
        return "normal"
    return "low"


def _gps_point_count(extracted: Mapping[str, Any]) -> int:
    """Return parsed GPS point count from sidecar and embedded metadata."""

    total = 0
    for key in ("sidecar_gps_summary", "embedded_gps_summary"):
        summary = extracted.get(key)
        if isinstance(summary, Mapping):
            total += int(summary.get("point_count") or 0)
    capture_geometry = extracted.get("capture_geometry")
    if isinstance(capture_geometry, Mapping):
        total += int(capture_geometry.get("point_count") or 0)
    return total


def _dedupe(values: Iterable[str]) -> list[str]:
    """Deduplicate non-empty strings while preserving order."""

    seen: set[str] = set()
    result = []
    for value in values:
        normalized = value.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result
