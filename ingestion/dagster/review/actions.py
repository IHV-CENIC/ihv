"""Declare the optional Dagster asset for operator review actions.

The asset wraps the review-action workflow so operators can apply edited review-table
decisions from Dagster while keeping copy/tagging and rollback side effects gated by explicit
trigger and execute flags. The module leaves ``operator_review_actions`` as ``None`` when
Dagster is unavailable so local tests can import map-ingestion helpers without installing the
Dagster runtime. The asset is the module's only public operation.
"""

from __future__ import annotations

import os as _os
from typing import Any

from ingestion.review.actions.workflow import (
    write_review_action_workflow as _write_review_action_workflow,
)
from ingestion.storage.s3_report_artifacts import (
    publish_local_artifacts_to_s3 as _publish_local_artifacts_to_s3,
)

try:
    from dagster import (  # type: ignore[import-not-found]
        MetadataValue as _MetadataValue,
    )
    from dagster import (
        Output as _Output,
    )
    from dagster import (
        asset as _asset,
    )
except ImportError:  # pragma: no cover - Dagster remains optional for local tests.
    _asset = None


if _asset is not None:
    from ingestion.dagster.config.artifact_config import (
        dagster_artifact_root_default as _dagster_artifact_root_default,
    )
    from ingestion.dagster.review.action_config import (
        OPERATOR_REVIEW_ACTIONS_CONFIG_SCHEMA as _OPERATOR_REVIEW_ACTIONS_CONFIG_SCHEMA,
    )
    from ingestion.dagster.review.action_config import (
        review_action_workflow_request_from_config as _review_request_from_config,
    )

    @_asset(
        group_name="operator_review",
        description="STANDALONE: apply review decisions and optional guarded copy/tagging.",
        config_schema=_OPERATOR_REVIEW_ACTIONS_CONFIG_SCHEMA,
    )
    def operator_review_actions(context) -> Any:
        """Apply operator review decisions from a Dagster asset run.

        The asset writes approval and rollback manifests, optionally builds or executes the
        guarded copy/tagging and rollback reports, and exposes the generated paths plus report
        summaries as materialization metadata.

        Args:
            context: Dagster op context containing the configured review-action fields.

        Yields:
            Output containing the review-action workflow result and metadata for the generated
            approval, rollback, copy/tagging, and rollback-execution artifacts.

        Raises:
            json.JSONDecodeError: If the intake report or JSON block overrides cannot be
                parsed by the review-action workflow.
            OSError: If the workflow cannot read source reports or write generated manifest
                and execution-report files.
        """

        config = dict(context.op_config)
        result = _write_review_action_workflow(_review_request_from_config(config))
        published_artifacts = _publish_local_artifacts_to_s3(
            {
                "sorting_approval_manifest": result["approval_output"],
                "sorting_rollback_manifest": result["rollback_output"],
                "sorting_copy_report": result["copy_report_output"],
                "sorting_rollback_report": result["rollback_report_output"],
                "local_alignment_plan": result["alignment_plan_output"],
                "local_alignment_script": result["alignment_script_output"],
            },
            _os.environ.get(
                "MAP_OPERATOR_REVIEW_ACTIONS_FINAL_REPORT_ROOT",
                _dagster_artifact_root_default("reports"),
            ),
        )
        metadata = {
            "approval_output": _MetadataValue.path(result["approval_output"]),
            "rollback_output": _MetadataValue.path(result["rollback_output"]),
            "copy_report_output": _MetadataValue.path(result["copy_report_output"]),
            "rollback_report_output": _MetadataValue.path(result["rollback_report_output"]),
            "alignment_plan_output": _MetadataValue.path(result["alignment_plan_output"]),
            "alignment_script_output": _MetadataValue.path(result["alignment_script_output"]),
            "review_sheet_path": _MetadataValue.path(
                result["review_actions"]["review_sheet_path"]
            ),
            "approval_summary": _MetadataValue.json(result["summary"]),
            "copy_report_summary": _MetadataValue.json(result["copy_report_summary"]),
            "rollback_report_summary": _MetadataValue.json(result["rollback_report_summary"]),
            "alignment_summary": _MetadataValue.json(result["alignment_summary"]),
        }
        if published_artifacts:
            metadata["s3_reports"] = _MetadataValue.json(published_artifacts)
        yield _Output(
            result,
            metadata=metadata,
        )

else:
    operator_review_actions = None


__all__ = ["operator_review_actions"]
