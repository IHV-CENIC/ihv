"""Find the published orthophotos and the reference maps of the orthophoto review.

A published orthophoto is a ``derived_raster`` COG of the live PostGIS catalog with
``processing_state`` ``published`` and a public HTTP asset. A quality hold sets the state to
``needs_review``, so a held map is not published here.

The reference of a block is the published orthophoto of the same modality, closest in capture
date to the reviewed map, that covers at least half of the block, from another capture date.
Of two equally close maps the newer comes first. A map of another season can break the
co-registration: on December 24, 2026, a December map of H5 measured a false 4.9° turn against
a September reference, and 0.03° against maps of December and January. A candidate whose
own review flagged it is skipped. So is an unlisted map, such as a map that a promoted rerun
replaced, and a rerun that we have not promoted. A map with no review counts as unflagged, as
do the maps of before the review. Capture dates are the UTC dates of ``capture_start``. Each
review result sits beside its COG, at ``quality_review_location``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
import json
from typing import Any

from common.s3.client import is_missing_object_error
from common.s3.uri import is_s3_uri, parse_s3_uri
from ingestion.catalog.live.catalog import LiveCatalogStore
from ingestion.spatial.spatial_kml import VINEYARD_BLOCK_BOUNDARY_TYPE
from ingestion.storage.s3_clients import MEDIA_READ_PROFILE, s3_client

REFERENCE_COVER_MIN = 0.5
REFERENCE_CANDIDATES_MAX = 5

_PUBLISHED = """
    d.asset_class = 'derived_raster'
    and d.processing_state = 'published'
    and d.capture_start is not null
    and d.storage_uri like 's3://%%.tif'
    and d.record ->> 'media_type' like '%%cloud-optimized%%'
    and coalesce(d.record ->> 'public_asset_uri', '') like 'http%%'
"""
# A rerun registers with stac_listed false and processing_metadata.odm_run.rerun_of until we
# promote it, and promotion gives it supersedes. Promotion unlists each map that it replaced.
_REFERENCE_LISTED = """
    coalesce(d.record ->> 'stac_listed', 'true') <> 'false'
    and (
        d.record #> '{processing_metadata,odm_run,rerun_of}' is null
        or d.record -> 'supersedes' is not null
    )
"""
_MAP_COLUMNS = """
    d.dataset_id, d.storage_uri, to_char(d.capture_start at time zone 'UTC', 'YYYY-MM-DD'),
    d.modality
"""


@dataclass(frozen=True)
class CatalogMap:
    """One published orthophoto: its dataset, COG URI, UTC capture date, and modality."""

    dataset_id: str
    orthophoto: str
    capture_date: str
    modality: str


def quality_review_location(orthophoto: str) -> str:
    """Return the S3 URI of the JSON result beside an orthophoto in S3.

    ``.../odm_orthophoto.cog.tif`` gives ``.../odm_orthophoto.quality-review.json``.

    Raises:
        ValueError: If the orthophoto is not an S3 URI.
    """

    if not is_s3_uri(orthophoto):
        raise ValueError(f"give an S3 output for a map outside S3: {orthophoto}")
    folder, _, name = orthophoto.rpartition("/")
    return f"{folder}/{name.removesuffix('.tif').removesuffix('.cog')}.quality-review.json"


def published_orthophotos(cursor: Any, schema: str) -> list[CatalogMap]:
    """Return every published orthophoto, newest first."""

    cursor.execute(
        f"""
        select {_MAP_COLUMNS}
        from {schema}.map_catalog_datasets d
        where {_PUBLISHED}
        order by d.capture_start desc, d.dataset_id
        """
    )
    return [CatalogMap(*row) for row in cursor.fetchall()]


def reference_candidates(
    cursor: Any, schema: str, *, blocks: Sequence[str], reviewed: CatalogMap
) -> dict[str, list[CatalogMap]]:
    """Return the possible references of each block, closest in capture date first.

    Args:
        cursor: Cursor of the live catalog.
        schema: Trusted schema of the catalog tables.
        blocks: Names of the vineyard blocks that the reviewed map captured.
        reviewed: The reviewed map. Its dataset and its capture date are left out.
    """

    cursor.execute(
        f"""
        select b.boundary_name, {_MAP_COLUMNS}
        from {schema}.map_catalog_boundaries b
        join {schema}.map_catalog_datasets d
          on ST_Intersects(coalesce(d.footprint, d.geom), b.geom)
        where b.boundary_type = %(block_type)s
          and b.boundary_name = any(%(blocks)s)
          and {_PUBLISHED}
          and {_REFERENCE_LISTED}
          and d.modality = %(modality)s
          and d.dataset_id <> %(dataset_id)s
          and to_char(d.capture_start at time zone 'UTC', 'YYYY-MM-DD') <> %(capture_date)s
          and ST_Area(
                ST_Intersection(ST_MakeValid(coalesce(d.footprint, d.geom)), b.geom)::geography
              ) >= %(cover)s * ST_Area(b.geom::geography)
        order by b.boundary_name,
          abs((d.capture_start at time zone 'UTC')::date - %(capture_date)s::date),
          d.capture_start desc, d.dataset_id
        """,
        {
            "block_type": VINEYARD_BLOCK_BOUNDARY_TYPE,
            "blocks": list(blocks),
            "modality": reviewed.modality,
            "dataset_id": reviewed.dataset_id,
            "capture_date": reviewed.capture_date,
            "cover": REFERENCE_COVER_MIN,
        },
    )
    candidates: dict[str, list[CatalogMap]] = {}
    for block, *columns in cursor.fetchall():
        maps = candidates.setdefault(str(block), [])
        if all(found.dataset_id != columns[0] for found in maps):
            maps.append(CatalogMap(*columns))
    return candidates


def read_review(orthophoto: str, client: Any = None) -> dict[str, Any] | None:
    """Return the review result of a map in S3, or None when it has none."""

    bucket, key = parse_s3_uri(quality_review_location(orthophoto))
    client = client or s3_client(MEDIA_READ_PROFILE)
    try:
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
    except Exception as error:
        if is_missing_object_error(error):
            return None
        raise
    review = json.loads(body)
    return review if isinstance(review, dict) else None


def choose_references(
    candidates: Mapping[str, Iterable[CatalogMap]],
    review_of: Callable[[str], Mapping[str, Any] | None],
) -> dict[str, dict[str, Any]]:
    """Pick the reference of each block: the first candidate that its review did not flag.

    Args:
        candidates: Possible references of each block, closest in capture date first.
        review_of: Reads the review result of a map, or None when it has none.

    Returns:
        For each block with a reference, the chosen map and the flagged maps it passed over.
        A block looks at no more than ``REFERENCE_CANDIDATES_MAX`` candidates.
    """

    chosen: dict[str, dict[str, Any]] = {}
    for block, maps in candidates.items():
        flagged: list[str] = []
        for found in list(maps)[:REFERENCE_CANDIDATES_MAX]:
            review = review_of(found.orthophoto)
            if review is not None and review.get("status") == "flagged":
                flagged.append(found.dataset_id)
                continue
            chosen[block] = {"map": found, "skipped_flagged": flagged}
            break
    return chosen


def find_references(blocks: Sequence[str], reviewed: CatalogMap) -> dict[str, dict[str, Any]]:
    """Look up the reference of each captured block in the live catalog and in S3."""

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            candidates = reference_candidates(
                cursor, store.schema, blocks=blocks, reviewed=reviewed
            )
        store.connection.rollback()
    finally:
        store.close()
    client = s3_client(MEDIA_READ_PROFILE)
    reviews: dict[str, Mapping[str, Any] | None] = {}

    def review_of(orthophoto: str) -> Mapping[str, Any] | None:
        if orthophoto not in reviews:
            reviews[orthophoto] = read_review(orthophoto, client)
        return reviews[orthophoto]

    return choose_references(candidates, review_of)


__all__ = [
    "REFERENCE_CANDIDATES_MAX",
    "REFERENCE_COVER_MIN",
    "CatalogMap",
    "choose_references",
    "find_references",
    "published_orthophotos",
    "quality_review_location",
    "read_review",
    "reference_candidates",
]
