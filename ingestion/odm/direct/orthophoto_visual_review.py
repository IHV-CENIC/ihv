"""Record our visual review of published orthophotos beside their COGs.

We look at a map in the viewer and approve or reject it. An approval can leave out blocks that
look wrong, such as Q of the Big map of July 27, 2026. ``record_visual_reviews`` writes one
JSON record beside each COG, at ``visual_review_location``. The reference lookup of the
orthophoto review reads it, as ``orthophoto_quality_catalog`` explains, so an approved map can
be the baseline of later reviews, and a rejected map never is. The review Job writes only the
quality review, so it never overwrites our decision. A later decision on the same map replaces
the record, and the versioned bucket keeps the old one.

The Dagster job ``map_orthophoto_visual_review_job`` calls ``record_from_catalog``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from common.values.time_helpers import utc_now_iso
from ingestion.catalog.live.catalog import LiveCatalogStore
from ingestion.odm.direct.orthophoto_quality_catalog import (
    VISUAL_REVIEW_STATUSES,
    CatalogMap,
    published_orthophotos,
    visual_review_location,
)
from ingestion.storage.report_artifacts import write_json_report

SCHEMA_VERSION = 1


def _refusal(
    request: Mapping[str, Any], maps: Mapping[str, CatalogMap], seen: set[str]
) -> str:
    """Return why one review request is refused, or an empty string."""

    dataset_id = str(request.get("dataset_id", ""))
    if dataset_id not in maps:
        return "not a published orthophoto"
    if request.get("status") not in VISUAL_REVIEW_STATUSES:
        return "status must be approved or rejected"
    if request.get("exclude_blocks") and request["status"] != "approved":
        return "only an approval leaves out blocks"
    if dataset_id in seen:
        return "named twice in one run"
    return ""


def record_visual_reviews(
    reviews: Iterable[Mapping[str, Any]],
    *,
    reviewed_by: str,
    maps: Sequence[CatalogMap],
    write: Callable[[str, Mapping[str, Any]], None] | None = None,
    now: Callable[[], str] = utc_now_iso,
    dry_run: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Write the visual review record of each requested map beside its COG.

    Args:
        reviews: One request for each map: ``dataset_id``, ``status`` ``approved`` or
            ``rejected``, and optional ``exclude_blocks``, ``reviewed_on`` (YYYY-MM-DD,
            default the UTC date of the run), and ``note``.
        reviewed_by: Who looked at the maps.
        maps: The published orthophotos.
        write: Writes one JSON record to an S3 URI. The default is ``write_json_report``.
        now: Returns the UTC time of the run in ISO 8601.
        dry_run: Check and list the records, and write nothing.

    Returns:
        ``recorded``, the dataset ID, status, left-out blocks, and location of each record,
        and ``refused``, the dataset ID and reason of each refused request. A refused request
        does not stop the others.

    Raises:
        ValueError: If ``reviewed_by`` is empty.
    """

    if not reviewed_by.strip():
        raise ValueError("give reviewed_by: who looked at the maps")
    write = write or write_json_report
    by_id = {found.dataset_id: found for found in maps}
    recorded_at = now()
    summary: dict[str, list[dict[str, Any]]] = {"recorded": [], "refused": []}
    seen: set[str] = set()
    for request in reviews:
        dataset_id = str(request.get("dataset_id", ""))
        reason = _refusal(request, by_id, seen)
        if reason:
            summary["refused"].append({"dataset_id": dataset_id, "reason": reason})
            continue
        seen.add(dataset_id)
        found = by_id[dataset_id]
        exclude_blocks = [str(block) for block in request.get("exclude_blocks") or ()]
        location = visual_review_location(found.orthophoto)
        record = {
            "schema_version": SCHEMA_VERSION,
            "kind": "visual_review",
            "dataset_id": dataset_id,
            "orthophoto": found.orthophoto,
            "capture_date": found.capture_date,
            "status": request["status"],
            "exclude_blocks": exclude_blocks,
            "reviewed_by": reviewed_by,
            "reviewed_on": str(request.get("reviewed_on") or recorded_at[:10]),
            "note": str(request.get("note") or ""),
            "recorded_at": recorded_at,
        }
        if not dry_run:
            write(location, record)
        summary["recorded"].append(
            {
                "dataset_id": dataset_id,
                "status": request["status"],
                "exclude_blocks": exclude_blocks,
                "location": location,
            }
        )
    return summary


def record_from_catalog(
    reviews: Iterable[Mapping[str, Any]], *, reviewed_by: str, dry_run: bool = False
) -> dict[str, list[dict[str, Any]]]:
    """Read the published orthophotos from the live catalog, then record the reviews.

    The catalog transaction ends before the first write.
    """

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            maps = published_orthophotos(cursor, store.schema)
        store.connection.rollback()
    finally:
        store.close()
    return record_visual_reviews(
        reviews,
        reviewed_by=reviewed_by,
        maps=maps,
        write=write_json_report,
        dry_run=dry_run,
    )


__all__ = ["SCHEMA_VERSION", "record_from_catalog", "record_visual_reviews"]
