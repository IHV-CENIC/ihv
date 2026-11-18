"""Validate failed-stage identities, exact manifest selection, and durable retry history."""

from __future__ import annotations

from collections.abc import Mapping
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


__all__ = ["failed_retry_stage", "manifest_entry", "retry_token_was_used", "slug_label"]
