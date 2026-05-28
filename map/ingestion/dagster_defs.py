"""Optional Dagster definitions for map ingestion."""

from __future__ import annotations

import os
import json
from pathlib import Path
from typing import Any

from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)
from map.ingestion.pipeline import (
    load_metadata,
    process_dataset,
    publish_dataset,
    register_dataset,
    register_sorted_media_scan,
)
from map.ingestion.store import CatalogStore
from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)

try:
    from dagster import Definitions, asset  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - exercised by callers when Dagster is absent.
    Definitions = None
    asset = None


def _store(config: dict[str, Any]) -> CatalogStore:
    """Build a catalog store from Dagster asset config.

    Args:
        config: Dagster asset config that may override the default store root.

    Returns:
        Catalog store rooted at the configured or environment-default path.
    """

    default_root = os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")
    return CatalogStore.from_path(Path(config.get("store_root", default_root)))


if asset is not None:

    @asset(config_schema={"metadata_json": str, "store_root": str})
    def map_register_dataset(context) -> dict[str, Any]:
        """Validate and register one dataset metadata JSON file.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Serialized dataset record written to the local catalog store.
        """

        config = dict(context.op_config)
        record = register_dataset(load_metadata(config["metadata_json"]), _store(config))
        return record.to_dict()

    @asset(config_schema={"dataset_id": str, "product_name": str, "store_root": str})
    def map_process_dataset(context) -> dict[str, Any]:
        """Record a processed product for one registered dataset.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Serialized processed-product record stored for the dataset.
        """

        config = dict(context.op_config)
        return process_dataset(
            _store(config),
            config["dataset_id"],
            product_name=config["product_name"],
        )

    @asset(config_schema={"dataset_id": str, "store_root": str})
    def map_publish_dataset(context) -> dict[str, Any]:
        """Publish one registered dataset.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Serialized published dataset record.
        """

        config = dict(context.op_config)
        return publish_dataset(_store(config), config["dataset_id"]).to_dict()

    @asset(
        config_schema={
            "s3_uri": str,
            "endpoint_url": str,
            "max_sets": int,
            "sample_limit": int,
            "store_root": str,
        }
    )
    def map_register_sorted_media_scan(context) -> dict[str, Any]:
        """Batch-register discovered sorted S3 media sets.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Summary payload describing the registered sorted-media sets.
        """

        config = dict(context.op_config)
        return register_sorted_media_scan(
            _store(config),
            uri=config["s3_uri"],
            endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
            max_sets=config.get("max_sets"),
            sample_limit=config.get("sample_limit", 25),
        )

    @asset(
        config_schema={
            "s3_uri": str,
            "endpoint_url": str,
            "output_path": str,
            "max_sidecar_bytes": int,
            "parse_sidecar_content": bool,
        }
    )
    def map_sorted_media_metadata_report(context) -> dict[str, Any]:
        """Write a fresh all-file sorted-media metadata report.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Output-path and summary payload for the generated report.
        """

        config = dict(context.op_config)
        report = build_sorted_media_metadata_report(
            MetadataReportOptions(
                uri=config["s3_uri"],
                endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
                max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
                parse_sidecar_content=config.get("parse_sidecar_content", True),
            )
        )
        path = Path(config["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return {"output_path": str(path), "summary": report["summary"]}

    @asset(
        config_schema={
            "s3_uri": str,
            "endpoint_url": str,
            "output_path": str,
            "sorted_prefix": str,
            "sample_limit": int,
            "max_sidecar_bytes": int,
            "parse_sidecar_content": bool,
        }
    )
    def map_unsorted_media_intake(context) -> dict[str, Any]:
        """Scan unsorted uploads and write sorting candidates.

        Args:
            context: Dagster asset execution context containing the asset config.

        Returns:
            Output-path and summary payload for the generated intake report.
        """

        config = dict(context.op_config)
        report = build_unsorted_media_intake_report(
            UnsortedIntakeOptions(
                uri=config["s3_uri"],
                endpoint_url=config.get("endpoint_url") or os.environ.get("S3_ENDPOINT_URL"),
                sorted_prefix=config.get("sorted_prefix", "IHV_UPLOAD/_sorted_data/BLOCKS"),
                sample_limit=config.get("sample_limit", 25),
                max_sidecar_bytes=config.get("max_sidecar_bytes", 64_000),
                parse_sidecar_content=config.get("parse_sidecar_content", False),
            )
        )
        path = Path(config["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return {"output_path": str(path), "summary": report["summary"]}

    defs = Definitions(
        assets=[
            map_register_dataset,
            map_process_dataset,
            map_publish_dataset,
            map_register_sorted_media_scan,
            map_sorted_media_metadata_report,
            map_unsorted_media_intake,
        ]
    )
else:
    defs = None


def load_definitions() -> Any:
    """Return Dagster definitions or raise a clear install error.

    Returns:
        Dagster definitions bundle for the map ingestion assets.

    Raises:
        RuntimeError: If Dagster is not installed in the current environment.
    """

    if defs is None:
        raise RuntimeError(
            "Dagster is not installed. Install requirements.txt to load definitions."
        )
    return defs
