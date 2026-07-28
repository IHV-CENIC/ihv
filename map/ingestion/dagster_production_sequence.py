"""Canonical eight-stage production Dagster pipeline sequence for map ingestion."""

from __future__ import annotations

PRODUCTION_PIPELINE_STAGES: tuple[dict[str, str], ...] = (
    {
        "asset": "map_ingestion_01_unsorted_intake",
        "kind": "pipeline",
        "label": "Unsorted intake",
        "output": "production-unsorted-intake.json",
        "purpose": "Scan unsorted uploads and build sorting candidates.",
        "stage": "1",
    },
    {
        "asset": "map_ingestion_02_spatial_classification",
        "kind": "pipeline",
        "label": "Spatial classification",
        "output": "production-unsorted-spatial.json",
        "purpose": "Assign blocks, routes, and spatial records from capture geometry.",
        "stage": "2",
    },
    {
        "asset": "map_ingestion_03_asset_organization",
        "kind": "pipeline",
        "label": "Asset organization",
        "output": "production-unsorted-organized.json",
        "purpose": "Rewrite ready candidates to the canonical sorted S3 layout.",
        "stage": "3",
    },
    {
        "asset": "map_ingestion_04_derivative_planning",
        "kind": "pipeline",
        "label": "Derivative planning",
        "output": "production-unsorted-derivatives.json",
        "purpose": "Plan COGs, thumbnails, proxies, panoramas, and ODM outputs.",
        "stage": "4",
    },
    {
        "asset": "map_ingestion_05_storage_locations",
        "kind": "pipeline",
        "label": "Storage locations",
        "output": "production-storage-locations.json",
        "purpose": "Report raw, sorted-copy, and processed-output storage paths.",
        "stage": "5",
    },
    {
        "asset": "map_ingestion_06_stac_registration",
        "kind": "pipeline",
        "label": "STAC registration",
        "output": "production-stac-registration.json",
        "purpose": "Register ready report sets into the selected catalog store.",
        "stage": "6",
    },
    {
        "asset": "map_ingestion_07_publish_decision",
        "kind": "pipeline",
        "label": "Publish decision",
        "output": "production-publish-report.json",
        "purpose": "Publish registered datasets or record catalog-only audit decisions.",
        "stage": "7",
    },
    {
        "asset": "map_ingestion_08_pipeline_summary",
        "kind": "pipeline",
        "label": "Pipeline summary",
        "output": "Dagster summary materialization",
        "purpose": "Summarize all production stage outputs and report paths.",
        "stage": "8",
    },
)


def production_pipeline_sequence() -> list[dict[str, str]]:
    """Return detached descriptions of the ordered production pipeline stages.

    Returns:
        One dictionary per numbered production asset, ordered from intake through
        the final pipeline summary.
    """

    return [dict(stage) for stage in PRODUCTION_PIPELINE_STAGES]


def production_pipeline_stage(asset_name: str) -> dict[str, str]:
    """Return a detached configured production stage for one Dagster asset.

    Args:
        asset_name: Name of the numbered production asset.

    Returns:
        The stage description for ``asset_name``.

    Raises:
        KeyError: If ``asset_name`` is not part of the production pipeline.
    """

    for stage in PRODUCTION_PIPELINE_STAGES:
        if stage["asset"] == asset_name:
            return dict(stage)
    raise KeyError(f"Unknown production pipeline asset: {asset_name}")


__all__ = [
    "PRODUCTION_PIPELINE_STAGES",
    "production_pipeline_sequence",
    "production_pipeline_stage",
]
