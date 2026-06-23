"""Dagster asset for approved sorted-media mismatch corrections."""

from __future__ import annotations

from typing import Any

from map.ingestion.sorted_mismatch_corrections import (
    DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH,
    DEFAULT_SORTED_MISMATCH_CSV_PATH,
    DEFAULT_SORTED_MISMATCH_ROOT_URI,
    SortedMismatchCorrectionRequest,
    apply_sorted_mismatch_corrections,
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
    SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA = {
        "mismatch_csv_path": Field(String, default_value=DEFAULT_SORTED_MISMATCH_CSV_PATH),
        "output_report_path": Field(
            String,
            default_value=DEFAULT_SORTED_MISMATCH_APPLY_REPORT_PATH,
        ),
        "root_uri": Field(String, default_value=DEFAULT_SORTED_MISMATCH_ROOT_URI),
        "backup_prefix": Field(String, default_value=""),
        "execute": Field(Bool, default_value=False),
        "endpoint_url": Field(String, default_value=""),
        "aws_cli": Field(String, default_value="/opt/map-dagster-venv/bin/aws"),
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
        result = apply_sorted_mismatch_corrections(
            SortedMismatchCorrectionRequest(
                mismatch_csv_path=config["mismatch_csv_path"],
                output_report_path=config["output_report_path"],
                root_uri=config["root_uri"],
                backup_prefix=config["backup_prefix"],
                execute=bool(config["execute"]),
                endpoint_url=config["endpoint_url"] or None,
                aws_cli=config["aws_cli"] or None,
            )
        )
        yield Output(
            result,
            metadata={
                "execute": MetadataValue.bool(bool(result.get("execute"))),
                "status": MetadataValue.text(str(result.get("status") or "")),
                "output_report_path": MetadataValue.path(config["output_report_path"]),
                "summary": MetadataValue.json(result.get("summary") or {}),
                "backup_prefix": MetadataValue.text(str(result.get("backup_prefix") or "")),
            },
        )

else:
    operator_sorted_mismatch_corrections = None
    SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA = {}


__all__ = [
    "SORTED_MISMATCH_CORRECTIONS_CONFIG_SCHEMA",
    "operator_sorted_mismatch_corrections",
]
