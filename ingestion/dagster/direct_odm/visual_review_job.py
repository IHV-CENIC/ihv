"""Declare the Dagster job that records our visual review of published orthophotos.

``map_orthophoto_visual_review_job`` writes one record beside the COG of each map in its run
config, as ``orthophoto_visual_review`` explains. An approved map can then be the reference of
later orthophoto reviews, except in the blocks that the approval leaves out. A rejected map
never is. A refused request does not stop the others, and the run fails when any request was
refused, so we see it. The job writes no manifest, so it needs no manifest run tag.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.direct_odm.run_tags import ORTHOPHOTO_REVIEW_RUN_TAGS
from ingestion.odm.direct.orthophoto_visual_review import record_from_catalog

from dagster import (  # type: ignore[import-not-found]
    Bool,
    Failure,
    Field,
    MetadataValue,
    Out,
    Output,
    Shape,
    String,
    job,
    op,
)

_REVIEW = Shape(
    {
        "dataset_id": Field(String, description="Dataset ID of the published orthophoto."),
        "status": Field(String, description="approved or rejected."),
        "exclude_blocks": Field(
            [String],
            is_required=False,
            description="Blocks that an approval leaves out, such as one that looks wrong.",
        ),
        "reviewed_on": Field(
            String, is_required=False, description="Date of the review, YYYY-MM-DD."
        ),
        "note": Field(String, is_required=False, description="What we saw."),
    }
)


@op(
    name="record_orthophoto_visual_reviews",
    config_schema={
        "reviewed_by": Field(String, description="Who looked at the maps."),
        "reviews": Field([_REVIEW], description="One decision for each map."),
        "dry_run": Field(Bool, default_value=False, description="Check, and write nothing."),
    },
    out=Out(dict),
)
def record_orthophoto_visual_reviews(context) -> Output[dict[str, Any]]:
    """Write the visual review record of each map in the run config.

    Args:
        context: Dagster op context with the reviews in its config.

    Returns:
        The recorded and refused requests, also as op metadata.

    Raises:
        Failure: If ``reviewed_by`` is empty, or a request was refused. Each other request is
            recorded.
    """

    config = context.op_config
    try:
        summary = record_from_catalog(
            config["reviews"], reviewed_by=config["reviewed_by"], dry_run=config["dry_run"]
        )
    except ValueError as error:
        raise Failure(description=str(error)) from error
    metadata: dict[str, Any] = {
        name: MetadataValue.json(rows) for name, rows in summary.items()
    }
    metadata["dry_run"] = MetadataValue.bool(bool(config["dry_run"]))
    if summary["refused"]:
        raise Failure(
            description=f"{len(summary['refused'])} of {len(config['reviews'])} refused",
            metadata=metadata,
        )
    return Output(summary, metadata=metadata)


@job(
    name="map_orthophoto_visual_review_job",
    tags=ORTHOPHOTO_REVIEW_RUN_TAGS,
    description="Record our approval or rejection of published orthophotos beside their COGs.",
)
def map_orthophoto_visual_review_job() -> None:
    """Record the visual reviews of the run config."""

    record_orthophoto_visual_reviews()


__all__ = ["map_orthophoto_visual_review_job", "record_orthophoto_visual_reviews"]
