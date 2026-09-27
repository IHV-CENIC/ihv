"""Bind source-position evidence before standalone sorted ODM registration."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from common.json_helpers import load_json_object, write_json_object_atomically
from ingestion.direct_odm_rtk_summary import (
    SourceRtkSummaryError,
    bind_published_rtk_summary,
    position_review_hold_reason,
)


def prepare_verified_sorted_odm_plan(
    plan_path: str | Path,
    *,
    position_review_path: str | Path = "",
    bytes_loader: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Bind a source summary and require a current review before catalog registration.

    A plan without an orthomosaic only registers its source set. A planned orthomosaic
    requires the uploaded summary even when its public COG is not yet available.
    """

    path = Path(plan_path)
    plan = load_json_object(path)
    products = plan.get("orthomosaic_products")
    if not isinstance(products, list):
        raise SourceRtkSummaryError("ODM plan has no orthomosaic product list")
    if not products:
        return plan
    bound = bind_published_rtk_summary(plan, bytes_loader=bytes_loader)
    product = bound["orthomosaic_products"][0]
    evidence = product["processing_metadata"]["source_rtk_summary"]
    entry: dict[str, Any] = {}
    if evidence["position_review_required"]:
        review_path = str(position_review_path).strip()
        if review_path:
            try:
                review_doc = load_json_object(Path(review_path))
            except (OSError, ValueError) as error:
                raise SourceRtkSummaryError("source_position_review_required") from error
            if review_doc.get("schema_version") != 1 or review_doc.get(
                "source_set_id"
            ) != product.get("source_set_id"):
                raise SourceRtkSummaryError("source_position_review_stale")
            entry["position_review"] = review_doc.get("position_review")
    reason = position_review_hold_reason(entry, product)
    if reason:
        raise SourceRtkSummaryError(reason)
    if entry:
        bound["source_position_review"] = review_doc
    write_json_object_atomically(path, bound)
    return bound


__all__ = ["prepare_verified_sorted_odm_plan"]
