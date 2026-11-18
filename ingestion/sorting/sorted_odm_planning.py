"""Build sorted M3M ODM and public-COG reports for one selected set.

This module owns selected-set validation and report planning. Public COG
verification lives in :mod:`ingestion.sorting.sorted_odm_publication`; catalog
registration lives in :mod:`ingestion.sorting.sorted_odm_registration`.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ingestion.workflows.derivative_planning import plan_derivatives_for_report
from ingestion.sorting import sorted_odm_contracts as _contracts
from common.io.json_helpers import load_json_object
from common.values.text_values import stripped_text as _stripped_text


def build_sorted_odm_pipeline_report(
    metadata_report: Mapping[str, Any],
    *,
    selected_set_id: str,
    public_s3_base_url: str = _contracts.PUBLIC_S3_BASE_URL,
) -> dict[str, Any]:
    """Build an ODM and STAC-ready report for one selected sorted M3M set.

    Args:
        metadata_report: Standard sorted-media metadata report with validated sets.
        selected_set_id: Stable source dataset ID or relative sorted-set path to run.
        public_s3_base_url: Public object-store origin used for published COG URLs.

    Returns:
        A prepared source-set report, planned derivative jobs, and expected COG products.
    """

    source = dict(metadata_report.get("source") or {})
    bucket = _stripped_text(source.get("bucket"))
    selected = _stripped_text(selected_set_id)
    if not selected:
        return _empty_plan(source, "selected_set_id_required")
    if not bucket:
        return _empty_plan(source, "missing_source_bucket", selected_set_id=selected)

    set_record = _selected_set(metadata_report, selected)
    if set_record is None:
        return _empty_plan(source, "selected_set_not_found", selected_set_id=selected)

    prepared_set, reason = _contracts.prepare_sorted_odm_set(set_record, bucket=bucket)
    if prepared_set is None:
        return _empty_plan(
            source,
            reason,
            selected_set_id=selected,
            skipped_set=set_record,
        )

    prepared_report = {
        "schema_version": 1,
        "source": source,
        "summary": {"set_count": 1},
        "sets": [prepared_set],
    }
    planned = plan_derivatives_for_report(prepared_report)
    product = _contracts.build_orthomosaic_product(
        prepared_set,
        bucket=bucket,
        public_s3_base_url=public_s3_base_url,
    )
    summary = dict(planned.get("summary") or {})
    summary["sorted_odm_pipeline"] = {
        "eligible_set_count": 1,
        "expected_cog_count": 1,
        "planned_odm_job_count": sum(
            job.get("product_name") == "odm" for job in planned.get("derivative_jobs", [])
        ),
        "selected_set_count": 1,
        "skipped_set_count": 0,
    }
    planned["summary"] = summary
    planned["orthomosaic_products"] = [product]
    return planned


def build_sorted_odm_pipeline_report_from_path(
    report_path: str | Path,
    *,
    selected_set_id: str,
    public_s3_base_url: str = _contracts.PUBLIC_S3_BASE_URL,
) -> dict[str, Any]:
    """Load a sorted metadata report and build its selected ODM plan.

    Args:
        report_path: JSON sorted-media metadata report to load.
        selected_set_id: Stable source dataset ID or relative sorted-set path to plan.
        public_s3_base_url: Public object-store origin used for published COG URLs.

    Returns:
        The planned report with the source report path included.

    Raises:
        OSError: If the metadata report cannot be read.
        ValueError: If the report JSON is not an object.
    """

    report_file = Path(report_path)
    metadata_report = load_json_object(report_file)
    result = build_sorted_odm_pipeline_report(
        metadata_report,
        selected_set_id=selected_set_id,
        public_s3_base_url=public_s3_base_url,
    )
    result["source_report"] = str(report_file)
    return result


def _selected_set(metadata_report: Mapping[str, Any], selected: str) -> dict[str, Any] | None:
    """Return a set selected by relative path or its deterministic source dataset ID."""

    validation = dict(metadata_report.get("set_validation") or {})
    for value in validation.get("sets", []):
        if not isinstance(value, Mapping):
            continue
        item = dict(value)
        if selected in {
            _stripped_text(item.get("relative_set_path")),
            _stripped_text(item.get("set_prefix")),
            _contracts.source_dataset_id(item),
        }:
            return item
    return None


def _empty_plan(
    source: Mapping[str, Any],
    reason: str,
    *,
    selected_set_id: str = "",
    skipped_set: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a valid no-op plan with explicit selection and eligibility evidence."""

    skipped = []
    if skipped_set is not None:
        skipped.append(
            {
                "reason": reason,
                "relative_set_path": _stripped_text(skipped_set.get("relative_set_path")),
                "set_id": _contracts.source_dataset_id(skipped_set),
            }
        )
    return {
        "schema_version": 1,
        "source": dict(source),
        "selected_set_id": selected_set_id,
        "sets": [],
        "derivative_jobs": [],
        "orthomosaic_products": [],
        "skipped_sets": skipped,
        "summary": {
            "derivative_generation": {
                "planned_product_count": 0,
                "planned_set_count": 0,
                "set_count": 0,
                "skipped_set_count": len(skipped),
            },
            "sorted_odm_pipeline": {
                "eligible_set_count": 0,
                "expected_cog_count": 0,
                "planned_odm_job_count": 0,
                "selected_set_count": 0,
                "skipped_set_count": len(skipped),
                "reason": reason,
            },
        },
    }


__all__ = [
    "build_sorted_odm_pipeline_report",
    "build_sorted_odm_pipeline_report_from_path",
]
