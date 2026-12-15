"""Operator-review Dagster assets for map ingestion.

The module exposes only the two asset declarations; report builders, schemas, previews, and
output adapters remain private implementation dependencies.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.reports.asset_payloads import (
    unsorted_intake_report_output as _unsorted_intake_report_output,
)
from ingestion.dagster.reports.media_report_previews import (
    unsorted_media_intake_preview as _unsorted_media_intake_preview,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA as _UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_INTAKE_DEFAULTS as _UNSORTED_REVIEW_INTAKE_DEFAULTS,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA as _UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA,
)
from ingestion.dagster.standalone.outputs import (
    standalone_report_output as _standalone_report_output,
)
from ingestion.review.table.artifacts import (
    write_unsorted_review_table_artifacts as _write_unsorted_review_table_artifacts,
)

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]


@asset(
    group_name="operator_review",
    description="STANDALONE: scan unsorted uploads for review and validation jobs.",
    config_schema=_UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
)
def operator_review_unsorted_intake(context) -> Any:
    """Scan unsorted uploads and write sorting candidates.

    Args:
        context: Dagster execution context providing intake configuration overrides.

    Yields:
        One standalone report output with the intake path, summary, and Markdown preview.
    """

    config = _runtime_config_from_defaults(
        _UNSORTED_REVIEW_INTAKE_DEFAULTS,
        context.op_config,
    )
    path, report = _unsorted_intake_report_output(config)
    yield _standalone_report_output(
        path,
        report,
        _unsorted_media_intake_preview(report),
    )


@asset(
    group_name="operator_review",
    description="STANDALONE: convert the unsorted intake report into review tables.",
    config_schema=_UNSORTED_REVIEW_TABLE_CONFIG_SCHEMA,
)
def operator_review_table(
    context,
    operator_review_unsorted_intake: dict[str, Any],
) -> Any:
    """Write compact operator-review artifacts for the unsorted intake report.

    Args:
        context: Dagster execution context providing the review-table output base path.
        operator_review_unsorted_intake: Intake-stage output containing its report path.

    Yields:
        One output containing review artifacts and their materialization metadata.
    """

    output_base_path = str(context.op_config["output_base_path"])
    artifacts = _write_unsorted_review_table_artifacts(
        operator_review_unsorted_intake["output_path"],
        output_base_path,
    )
    yield Output(
        artifacts,
        metadata={
            "markdown_path": MetadataValue.path(artifacts["markdown_path"]),
            "csv_path": MetadataValue.path(artifacts["csv_path"]),
            "review_csv_path": MetadataValue.path(artifacts["review_csv_path"]),
            "json_path": MetadataValue.path(artifacts["json_path"]),
            "summary": MetadataValue.json(artifacts["summary"]),
            "preview": MetadataValue.md(artifacts["preview"]),
            "review_table": MetadataValue.md(artifacts["preview"]),
        },
    )


__all__ = [
    "operator_review_table",
    "operator_review_unsorted_intake",
]
