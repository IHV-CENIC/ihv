"""Read intake reports and write sorting approval workflow manifests."""

from __future__ import annotations

from collections.abc import Iterable as _Iterable
from pathlib import Path as _Path
from typing import Any as _Any

from ingestion.sorting.approval.manifests import (
    build_sorting_approval_plan as _build_sorting_approval_plan,
    build_sorting_rollback_plan as _build_sorting_rollback_plan,
)
from common.io.json_helpers import load_json_object as _load_json_object
from common.io.json_helpers import write_json as _write_json


def write_sorting_approval_workflow(
    report_path: str | _Path,
    approval_output_path: str | _Path,
    rollback_output_path: str | _Path,
    *,
    approved_set_ids: _Iterable[str] = (),
    approved_by: str | None = None,
) -> dict[str, _Any]:
    """Read an intake report and write approval plus rollback JSON manifests.

    Args:
        report_path: JSON report path containing unsorted or organized intake sets.
        approval_output_path: Destination path for the approval manifest.
        rollback_output_path: Destination path for the rollback manifest.
        approved_set_ids: Set IDs that should be marked approved in the approval manifest.
        approved_by: Operator identity recorded on approved candidates.

    Returns:
        Paths and summary dictionaries for the written approval and rollback manifests.

    Raises:
        json.JSONDecodeError: If ``report_path`` does not contain valid JSON.
        ValueError: If ``report_path`` does not contain an object.
        OSError: If report reading or manifest writing fails.
    """

    _, approval = _approval_plan_from_report_path(
        report_path,
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )
    rollback = _build_sorting_rollback_plan(approval)
    approval_file = _Path(approval_output_path)
    rollback_file = _Path(rollback_output_path)
    _write_json(approval_file, approval, create_parents=True, sort_keys=True)
    _write_json(rollback_file, rollback, create_parents=True, sort_keys=True)
    return {
        "approval_output": str(approval_file),
        "rollback_output": str(rollback_file),
        "summary": approval["summary"],
        "rollback_summary": rollback["summary"],
    }


def write_sorting_approval_manifest(
    report_path: str | _Path,
    approval_output_path: str | _Path,
    *,
    approved_set_ids: _Iterable[str] = (),
    approved_by: str | None = None,
) -> dict[str, _Any]:
    """Read an intake report and write only the approval JSON manifest.

    Review-action workflows use this helper before building execution reports because that path
    writes the rollback manifest together with rollback execution output.

    Args:
        report_path: JSON report path containing unsorted or organized intake sets.
        approval_output_path: Destination path for the approval manifest.
        approved_set_ids: Set IDs that should be marked approved in the approval manifest.
        approved_by: Operator identity recorded on approved candidates.

    Returns:
        Path and summary dictionary for the written approval manifest.

    Raises:
        json.JSONDecodeError: If ``report_path`` does not contain valid JSON.
        ValueError: If ``report_path`` does not contain an object.
        OSError: If report reading or manifest writing fails.
    """

    _, approval = _approval_plan_from_report_path(
        report_path,
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )
    approval_file = _Path(approval_output_path)
    _write_json(approval_file, approval, create_parents=True, sort_keys=True)
    return {
        "approval_output": str(approval_file),
        "summary": approval["summary"],
    }


def _approval_plan_from_report_path(
    report_path: str | _Path,
    *,
    approved_set_ids: _Iterable[str],
    approved_by: str | None,
) -> tuple[_Path, dict[str, _Any]]:
    """Return a sorting approval plan loaded from a report path."""

    report_file = _Path(report_path)
    report = _load_json_object(report_file)
    return report_file, _build_sorting_approval_plan(
        report,
        report_uri=str(report_file),
        approved_set_ids=approved_set_ids,
        approved_by=approved_by,
    )


__all__ = ["write_sorting_approval_manifest", "write_sorting_approval_workflow"]
