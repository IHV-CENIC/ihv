"""Dagster asset for approved sorted-media mismatch corrections.

The module owns the Dagster asset and report-publication adapter; correction request and
execution primitives remain private dependencies of that adapter.
"""

from __future__ import annotations

import os as _os
from typing import Any

from ingestion.sorting.mismatch.corrections import (
    DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH as _DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH,
)
from ingestion.sorting.mismatch.corrections import (
    DEFAULT_SORTED_MISMATCH_CSV_PATH as _DEFAULT_SORTED_MISMATCH_CSV_PATH,
)
from ingestion.sorting.mismatch.corrections import (
    DEFAULT_SORTED_MISMATCH_ROOT_URI as _DEFAULT_SORTED_MISMATCH_ROOT_URI,
)
from ingestion.sorting.mismatch.corrections import (
    SortedMismatchCorrectionRequest as _SortedMismatchCorrectionRequest,
)
from ingestion.sorting.mismatch.corrections import (
    apply_sorted_mismatch_corrections as _apply_sorted_mismatch_corrections,
)
from ingestion.storage.s3_report_artifacts import (
    publish_local_artifacts_to_s3 as _publish_local_artifacts_to_s3,
)


def publish_sorted_mismatch_apply_report(
    output_report_path: str,
    final_report_root: str,
) -> dict[str, str]:
    """Publish the completed sorted-mismatch apply report to the S3 report root."""

    return _publish_local_artifacts_to_s3(
        {"sorted_mismatch_apply_report": output_report_path},
        final_report_root,
    )


try:
    from dagster import (  # type: ignore[import-not-found]
        Bool,
        Field,
        MetadataValue,
        Output,
        String,
        asset,
    )
except ImportError:  # pragma: no cover - Dagster remains optional for local tests.
    asset = None


if asset is not None:
    from ingestion.dagster.config.artifact_config import (
        dagster_artifact_root_default as _dagster_artifact_root_default,
    )

    SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA = {
        "mismatch_csv_path": Field(String, default_value=_DEFAULT_SORTED_MISMATCH_CSV_PATH),
        "output_report_path": Field(
            String,
            default_value=_DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH,
        ),
        "root_uri": Field(
            String,
            default_value=_os.environ.get(
                "MAP_SORTED_MEDIA_URI", _DEFAULT_SORTED_MISMATCH_ROOT_URI
            ),
        ),
        "backup_prefix": Field(String, default_value=""),
        "execute": Field(Bool, default_value=False),
        "endpoint_url": Field(String, default_value=""),
        "final_report_root": Field(
            String,
            default_value=_dagster_artifact_root_default("reports"),
        ),
    }

    @asset(
        group_name="operator_review",
        description=(
            "STANDALONE: apply approved sorted-media tag mismatch block corrections."
        ),
        config_schema=SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA,
    )
    def operator_sorted_mismatch_corrections(context) -> Any:
        """Apply approved sorted-media mismatch correction rows."""

        config = dict(context.op_config)
        result = _apply_sorted_mismatch_corrections(
            _SortedMismatchCorrectionRequest(
                mismatch_csv_path=config["mismatch_csv_path"],
                output_report_path=config["output_report_path"],
                root_uri=config["root_uri"],
                backup_prefix=config["backup_prefix"],
                execute=bool(config["execute"]),
                endpoint_url=config["endpoint_url"] or None,
            )
        )
        published_artifacts = publish_sorted_mismatch_apply_report(
            config["output_report_path"],
            config["final_report_root"],
        )
        metadata = {
            "execute": MetadataValue.bool(bool(result.get("execute"))),
            "status": MetadataValue.text(str(result.get("status") or "")),
            "output_report_path": MetadataValue.path(config["output_report_path"]),
            "summary": MetadataValue.json(result.get("summary") or {}),
            "backup_prefix": MetadataValue.text(str(result.get("backup_prefix") or "")),
        }
        if published_artifacts:
            metadata["s3_reports"] = MetadataValue.json(published_artifacts)
        yield Output(
            result,
            metadata=metadata,
        )

else:
    operator_sorted_mismatch_corrections = None
    SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA = {}


__all__ = [
    "SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA",
    "operator_sorted_mismatch_corrections",
    "publish_sorted_mismatch_apply_report",
]
