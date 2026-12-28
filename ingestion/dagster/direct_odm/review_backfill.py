"""Declare the Dagster asset that backfills orthophoto reviews, one pass a run.

Each run lists the published orthophotos that have no review result, which includes the maps
whose review the batch marked ``not_submitted``. It submits review Jobs until ``limit`` are
active, and returns without waiting for them. The hourly schedule repeats it, so a missed
review heals itself, and the first runs clear the backlog a few Jobs at a time. A run with
``retry_errors`` also submits the maps whose review ended with the status ``error``, such as
after a broken S3 read. The schedule leaves it off. The run reads
the review image from ``MAP_ORTHOPHOTO_REVIEW_IMAGE``, which the run launcher sets. The counts
of the pass are the output metadata of the run.
"""

from __future__ import annotations

import os
from typing import Any

from ingestion.dagster.config.run_config_helpers import ops_run_config as _ops_run_config
from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.odm.direct.orthophoto_quality_backfill import (
    DEFAULT_LIMIT as _DEFAULT_LIMIT,
)
from ingestion.odm.direct.orthophoto_quality_backfill import backfill_pass as _backfill_pass
from ingestion.odm.direct.orthophoto_quality_job import (
    ORTHOPHOTO_REVIEW_IMAGE_ENV as _IMAGE_ENV,
)

from dagster import Bool, Int, MetadataValue, Output, asset  # type: ignore[import-not-found]

ORTHOPHOTO_REVIEW_BACKFILL_DEFAULTS: dict[str, Any] = {
    "limit": _DEFAULT_LIMIT,
    "dry_run": False,
    "retry_errors": False,
}
_COUNTS = ("published", "clean", "flagged", "error", "unreadable", "pending", "active")
_LISTS = ("submitted", "existing", "refused")


def orthophoto_review_backfill_run_config(
    *,
    limit: int | None = None,
    dry_run: bool | None = None,
    retry_errors: bool | None = None,
) -> dict[str, Any]:
    """Return the run config of one backfill pass, with the defaults for unset values."""

    overrides = {"limit": limit, "dry_run": dry_run, "retry_errors": retry_errors}
    config = ORTHOPHOTO_REVIEW_BACKFILL_DEFAULTS | {
        key: value for key, value in overrides.items() if value is not None
    }
    return _ops_run_config({"map_orthophoto_review_backfill": config})


@asset(
    group_name="orthophoto_review",
    description=(
        "Submit review Jobs for published orthophotos without a review result, up to "
        "`limit` active Jobs, and return. With `retry_errors`, maps whose review ended "
        "with the status `error` count too. The hourly schedule repeats it without."
    ),
    config_schema=_config_schema_from_defaults(
        ORTHOPHOTO_REVIEW_BACKFILL_DEFAULTS,
        {"limit": Int, "dry_run": Bool, "retry_errors": Bool},
    ),
)
def map_orthophoto_review_backfill(context) -> Any:
    """Run one backfill pass and report its counts as metadata.

    Args:
        context: Dagster execution context with the ``limit``, ``dry_run``, and
            ``retry_errors`` config.

    Yields:
        One output with the pass summary. Its metadata holds each count, and the datasets
        submitted, found existing, or refused.

    Raises:
        ValueError: If ``limit`` is below 1.
        RuntimeError: If the run Pod has no review image.
    """

    config = _runtime_config_from_defaults(
        ORTHOPHOTO_REVIEW_BACKFILL_DEFAULTS, context.op_execution_context.op_config
    )
    if config["limit"] < 1:
        raise ValueError("limit must be at least 1")
    image = os.environ.get(_IMAGE_ENV, "").strip()
    if not image:
        raise RuntimeError(f"{_IMAGE_ENV} is not set in the run Pod")
    summary = _backfill_pass(
        image=image,
        limit=config["limit"],
        dry_run=config["dry_run"],
        retry_errors=config["retry_errors"],
    )
    metadata: dict[str, Any] = {
        name: MetadataValue.int(int(summary[name])) for name in _COUNTS
    }
    metadata.update({name: MetadataValue.json(list(summary[name])) for name in _LISTS})
    metadata["dry_run"] = MetadataValue.bool(bool(config["dry_run"]))
    metadata["retry_errors"] = MetadataValue.bool(bool(config["retry_errors"]))
    yield Output(summary, metadata=metadata)


ORTHOPHOTO_REVIEW_BACKFILL_ASSETS = (map_orthophoto_review_backfill,)

__all__ = [
    "ORTHOPHOTO_REVIEW_BACKFILL_ASSETS",
    "ORTHOPHOTO_REVIEW_BACKFILL_DEFAULTS",
    "orthophoto_review_backfill_run_config",
]
