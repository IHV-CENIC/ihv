"""Validate failed-stage identities, exact manifest selection, and durable retry history.

The three operator actions on a failed approval entry share this policy: the orientation
preflight, the processor retry, and the isolated node-local diagnostic. Each opens with the
same entry, token, and reason checks, and each writes its audit under one naming rule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ingestion.odm.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
)


def failed_retry_stage(
    execution: Mapping[str, Any], dataset_id: str
) -> Literal["direct_odm", "odm_metadata"]:
    """Select the recorded failed stage without inventing a processor identity.

    Args:
        execution: Failed candidate execution record with original Job identities.
        dataset_id: Durable candidate ID used in failure messages.

    Returns:
        The recorded processor stage or the qualified metadata stage.

    Raises:
        ValueError: If no processor exists and the metadata failure, version, or Job
            identity does not match the supported metadata-stage retry contract.
    """

    if execution.get("direct_odm_job_name"):
        return "direct_odm"
    if execution.get("reason") not in {
        "odm_metadata_job_failed",
        "odm_metadata_job_missing",
    }:
        raise ValueError(f"failed entry has no direct ODM Job: {dataset_id}")
    if execution.get(
        "odm_metadata_orientation_version"
    ) != ORIENTATION_PREFLIGHT_VERSION or execution.get(
        "odm_metadata_job_name"
    ) != odm_metadata_job_name(dataset_id):
        raise ValueError("metadata-stage retry requires its versioned metadata Job")
    return "odm_metadata"


def manifest_entry(manifest: Mapping[str, Any], dataset_id: str) -> dict[str, Any]:
    """Return exactly one mutable manifest candidate selected by durable dataset ID.

    Args:
        manifest: Direct-ODM approval manifest with candidate entries.
        dataset_id: Durable candidate identifier selected for retry.

    Returns:
        Exactly one mutable matching candidate.

    Raises:
        ValueError: If the manifest does not contain exactly one matching candidate.
    """

    entries = [
        entry
        for entry in manifest.get("candidates", [])
        if isinstance(entry, dict) and entry.get("dataset_id") == dataset_id
    ]
    if len(entries) != 1:
        raise ValueError(f"direct ODM retry needs exactly one matching entry: {dataset_id}")
    return entries[0]


def slug_label(value: str) -> str:
    """Return a non-empty retry label and audit-name component.

    Args:
        value: Dataset ID, source Job name, or operator retry token.

    Returns:
        Lowercase alphanumeric-and-hyphen label capped at 63 characters.
    """

    normalized = "".join(char if char.isalnum() else "-" for char in value.lower()).strip("-")
    return normalized[:63] or "retry"


def retry_token_was_used(execution: Mapping[str, Any], retry_token: str) -> bool:
    """Report whether durable processor retry history already uses the token.

    Args:
        execution: Candidate execution record with optional retry history.
        retry_token: Exact operator token to compare with history mappings.

    Returns:
        True if any history mapping contains the same retry token.
    """

    return any(
        isinstance(item, Mapping) and item.get("retry_token") == retry_token
        for item in execution.get("retry_history") or []
    )


@dataclass(frozen=True)
class FailedEntryAction:
    """Hold the checked request for one operator action on a failed approval entry.

    Attributes:
        entry: The selected mutable manifest candidate.
        execution: The candidate's own execution record, in failed state.
        retry_token: Stripped operator token that no processor retry has used.
        reason: Stripped operator reason.
    """

    entry: dict[str, Any]
    execution: dict[str, Any]
    retry_token: str
    reason: str


def open_failed_entry_action(
    manifest: Mapping[str, Any],
    dataset_id: str,
    *,
    retry_token: str,
    reason: str,
    action: str,
) -> FailedEntryAction:
    """Select one failed entry and check the operator token and reason for an action.

    Args:
        manifest: Direct-ODM approval manifest with candidate entries.
        dataset_id: Durable ID of the failed candidate.
        retry_token: Operator token, compared with the processor retry history.
        reason: Operator explanation for the action.
        action: Operator action name for errors, such as ``"direct ODM retry"``.

    Returns:
        The entry, its execution record, and the stripped token and reason.

    Raises:
        ValueError: If the manifest has no single matching entry, the entry has not failed,
            the token or reason is empty, or a processor retry already used the token.
    """

    entry = manifest_entry(manifest, dataset_id)
    execution = entry.get("execution")
    if not isinstance(execution, dict) or str(execution.get("state") or "") != "failed":
        raise ValueError(f"{action} requires a failed entry: {dataset_id}")
    retry_token = retry_token.strip()
    reason = reason.strip()
    if not retry_token or not reason:
        raise ValueError(f"{action} requires a retry token and reason")
    if retry_token_was_used(execution, retry_token):
        raise ValueError(f"{action} token was already used by a processor retry")
    return FailedEntryAction(entry, execution, retry_token, reason)


def operator_audit_path(report_root: str | Path, kind: str, at: str, *labels: str) -> Path:
    """Return the durable audit path for one operator action.

    Args:
        report_root: Root for direct-ODM reports.
        kind: Audit directory, such as ``"retry-audits"``.
        at: UTC ISO timestamp of the action. The name keeps it without colons.
        *labels: Dataset ID, retry token, or both, in name order.

    Returns:
        ``<report_root>/direct-odm-batch/<kind>/<timestamp>-<labels>.json``.
    """

    name = "-".join([at.replace(":", ""), *(slug_label(label) for label in labels)])
    return Path(report_root) / "direct-odm-batch" / kind / f"{name}.json"


__all__ = [
    "FailedEntryAction",
    "failed_retry_stage",
    "manifest_entry",
    "open_failed_entry_action",
    "operator_audit_path",
    "retry_token_was_used",
    "slug_label",
]
