"""Review-queue records for map ingestion edge cases."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from map.ingestion.report_sets import (
    report_relative_set_path,
    report_review_id,
    report_set_id,
)
from map.ingestion.sorting_candidates import (
    sorting_candidate,
    sorting_candidate_review_payload,
)
from scripts.summary_values import sorted_string_counts
from scripts.text_values import unique_stripped_texts as _unique_stripped_texts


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
            category for item in review_queue for category in item.get("categories", [])
        ),
        "by_priority": sorted_string_counts(
            str(item.get("priority", "normal")) for item in review_queue
        ),
    }


def _review_record(item: Mapping[str, Any]) -> dict[str, Any] | None:
    """Build one review record, or return ``None`` when no review is needed."""

    candidate = sorting_candidate(item)
    classification = dict(item.get("classification") or {})
    extracted = dict(item.get("extracted_metadata") or {})
    flags = [str(value) for value in item.get("set_flags") or []]
    reasons = _review_reasons(candidate, classification, extracted)
    categories = _review_categories(reasons, candidate, classification, extracted, flags)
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
        "set_flags": flags,
        "set_quality": item.get("set_quality"),
    }
    if extracted.get("spatial_assignment") is not None:
        evidence["spatial_assignment"] = extracted.get("spatial_assignment")
    if extracted.get("route_continuation_candidates"):
        evidence["route_continuation_candidates"] = extracted.get(
            "route_continuation_candidates"
        )
    embedded_summary = extracted.get("embedded_gps_summary")
    if (
        isinstance(embedded_summary, Mapping)
        and int(embedded_summary.get("media_file_count") or 0) > 0
    ):
        evidence["embedded_gps_summary"] = embedded_summary
    return {
        "review_id": report_review_id(item),
        "scope": "unsorted_media_set",
        "status": "open",
        "priority": _priority(categories),
        "set_id": report_set_id(item),
        "relative_set_path": report_relative_set_path(item),
        "source": extracted.get("source") or classification.get("source"),
        "asset_class": classification.get("asset_class"),
        "modality": classification.get("modality"),
        "categories": categories,
        "reasons": reasons,
        "suggested_actions": _suggested_actions(categories),
        "sorting_candidate": sorting_candidate_review_payload(item),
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
    return _unique_stripped_texts(reasons)


def _review_categories(
    reasons: Sequence[str],
    sorting_candidate: Mapping[str, Any],
    classification: Mapping[str, Any],
    extracted: Mapping[str, Any],
    flags: Sequence[str],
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
    if extracted.get("combination_candidates"):
        categories.append("combination_candidate")
    if extracted.get("route_continuation_candidates"):
        categories.append("route_continuation_candidate")
    if "tiny" in flags:
        categories.append("tiny_capture")
    split_candidate = extracted.get("split_candidate")
    if (
        isinstance(split_candidate, Mapping) and split_candidate.get("candidate")
    ) or extracted.get("mixed_combination_split_candidates"):
        categories.append("split_candidate")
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
        "combination_candidate": (
            "review the time-adjacent set pair and combine the portions covering one block"
        ),
        "missing_gps": (
            "extract embedded GPS or attach a sidecar before automated copy/tagging"
        ),
        "missing_timestamp": (
            "confirm capture date from metadata, folder context, or operator notes"
        ),
        "route_continuation_candidate": (
            "review the time, route, and altitude evidence and combine mission fragments"
        ),
        "split_candidate": (
            "review the nonadjacent contained blocks and split them while preserving any "
            "linked combination candidate"
        ),
        "tiny_capture": "keep the short capture separate from complete mission sets",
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
