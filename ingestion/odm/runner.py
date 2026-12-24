"""Coordinate durable direct-ODM approval manifests one scheduler tick at a time.

This module owns batch-level manifest lifecycle and aggregate reports. The
per-entry download-to-registration state machine lives in
:mod:`ingestion.odm.direct.batch_entry`; Kubernetes transport and COG verification remain
with their direct owners. Each tick then advances the recovery publications and the survey
areas and adds their results to the same report, so this module sits above ``direct/`` and
``survey/``. Last, it promotes each completed rerun entry with ``auto_promote: true`` whose
quality review is clean, while ``MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED`` is true.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from common.config.environment import bool_env as _bool_env
from ingestion.catalog.catalog_backends import catalog_store_from_settings as _catalog_store
from ingestion.odm.direct import batch_kubernetes as _kubernetes
from ingestion.odm.direct.batch_approval import (
    build_direct_odm_batch_approval_manifest as _build_approval,
)
from ingestion.odm.direct.batch_entry import (
    DirectOdmBatchEntryContext as _DirectOdmBatchEntryContext,
)
from ingestion.odm.direct.batch_entry import (
    advance_direct_odm_batch_entry as _advance_direct_odm_batch_entry,
)
from ingestion.odm.direct.recovery_publication import advance_recovery_publications
from ingestion.odm.direct.rerun_promotion import AUTO_PROMOTE_ENV, advance_auto_promotions
from ingestion.odm.survey.area_pipeline import advance_survey_areas
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client
from common.io.json_helpers import load_json_object as _load_json_object
from common.io.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from common.s3.uri import parse_s3_uri

DEFAULT_TITILER_URL = "http://map-titiler.ihv-cenic.svc:8000"


def advance_direct_odm_batch(
    *,
    metadata_report_path: str | Path,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    approved_by: str,
    create_approval: bool,
    submit: bool,
    store_kind: str,
    store_root: str | Path,
    titiler_url: str = DEFAULT_TITILER_URL,
    batch_api: Any | None = None,
    native_header_evidence_loader: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Create, advance, and persist all approved direct-ODM batch entries.

    A tick first copies each source set with a low-resource Job. Kubernetes
    schedules the size-tiered ODM processor only after that copy succeeds;
    completed processors then advance to COG publication and registration.

    Args:
        metadata_report_path: Sorted-media metadata report used to create or advance approval.
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root directory for plans, evidence, and batch summaries.
        approved_by: Operator identity stored when creating approval.
        create_approval: Whether a missing approval manifest may be created.
        submit: Whether this tick may create Kubernetes Jobs.
        store_kind: Catalog backend selection for completed product registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used by COG publication verification.
        batch_api: Optional Kubernetes BatchV1 API-compatible client.
        native_header_evidence_loader: Optional review-artifact byte loader for new joint sets.

    Returns:
        Approval path, entry state results, and aggregate batch summary.
    """

    metadata_path = Path(metadata_report_path)
    manifest_path = Path(approval_manifest_path)
    report_directory = Path(report_root)
    metadata = _load_json_object(metadata_path)
    manifest = _load_or_create_manifest(
        manifest_path,
        metadata,
        metadata_report_path=metadata_path,
        approved_by=approved_by,
        create_approval=create_approval,
        native_header_evidence_loader=(
            native_header_evidence_loader or _load_native_header_evidence
        ),
    )
    if manifest is None:
        return {"status": "not_initialized", "approval_manifest": str(manifest_path)}
    client = batch_api or _kubernetes.batch_api()
    context = _DirectOdmBatchEntryContext(
        metadata=metadata,
        report_directory=report_directory,
        batch_id=_batch_id(manifest),
        submit=submit,
        store_kind=store_kind,
        store_root=store_root,
        titiler_url=titiler_url,
        batch_api=client,
    )
    results: list[dict[str, str]] = []
    for entry in manifest.get("candidates", []):
        if not isinstance(entry, dict):
            continue
        results.append(_advance_direct_odm_batch_entry(entry, context=context))
    promotions = advance_auto_promotions(
        manifest,
        report_root=report_directory,
        open_store=lambda: _catalog_store(store_kind=store_kind, store_root=store_root),
        enabled=_bool_env(AUTO_PROMOTE_ENV, False),
        manifest_path=manifest_path,
    )
    manifest["last_tick"] = {"entry_results": results}
    _write_json_object_atomically(manifest_path, manifest)
    summary = _summary(manifest)
    batch_report = {
        "approval_manifest": str(manifest_path),
        "entries": results,
        "summary": summary,
    }
    if promotions:
        batch_report["promotions"] = promotions
    recovery_results = advance_recovery_publications(context)
    if recovery_results:
        batch_report["recovery_publications"] = recovery_results
    survey_results = advance_survey_areas(context)
    if survey_results:
        batch_report["survey_areas"] = survey_results
    _write_json_object_atomically(
        report_directory / "direct-odm-batch-latest.json",
        batch_report,
    )
    return batch_report


def _load_or_create_manifest(
    path: Path,
    metadata: Mapping[str, Any],
    *,
    metadata_report_path: Path,
    approved_by: str,
    create_approval: bool,
    native_header_evidence_loader: Callable[[str], bytes],
) -> dict[str, Any] | None:
    """Load a durable approval manifest or create it from current metadata.

    Args:
        path: Approval manifest location.
        metadata: Sorted-media metadata report used by the approval builder.
        metadata_report_path: Source report path recorded in a new approval manifest.
        approved_by: Operator identity recorded in a new approval manifest.
        create_approval: Whether a missing manifest may be created.
        native_header_evidence_loader: Loader for the reviewed native-header artifact.

    Returns:
        Existing or newly created manifest, or ``None`` when creation is disabled.
    """

    if path.exists():
        return _load_json_object(path)
    if not create_approval:
        return None
    manifest = _build_approval(
        metadata,
        report_uri=str(metadata_report_path),
        approved_by=approved_by,
        native_header_evidence_loader=native_header_evidence_loader,
    )
    _write_json_object_atomically(path, manifest)
    return manifest


def _load_native_header_evidence(uri: str) -> bytes:
    """Load a bounded review artifact from S3 for digest verification."""

    bucket, key = parse_s3_uri(uri)
    if not key:
        raise ValueError("Native-header evidence URI must name an S3 object")
    body = s3_client(DEFAULT_PROFILE).get_object(Bucket=bucket, Key=key)["Body"]
    try:
        raw = body.read(64 * 1024 * 1024 + 1)
    finally:
        body.close()
    if len(raw) > 64 * 1024 * 1024:
        raise ValueError("Native-header evidence exceeds 64 MiB")
    return raw


def _batch_id(manifest: Mapping[str, Any]) -> str:
    """Return a stable short identifier derived from the manifest generation time.

    Args:
        manifest: Durable direct-ODM approval manifest.

    Returns:
        Twelve-character SHA-1-derived batch identifier for Job labels.
    """

    source = str(manifest.get("generated_at") or "direct-odm-batch")
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]


def _summary(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Merge the manifest summary with current candidate states.

    Args:
        manifest: Durable direct-ODM approval manifest.

    Returns:
        Existing summary fields plus stable counts grouped by execution state.
    """

    states: dict[str, int] = {}
    for entry in manifest.get("candidates", []):
        state = str(dict(entry.get("execution") or {}).get("state") or "queued")
        states[state] = states.get(state, 0) + 1
    return {
        "candidate_states": dict(sorted(states.items())),
        **dict(manifest.get("summary") or {}),
    }


__all__ = ["DEFAULT_TITILER_URL", "advance_direct_odm_batch"]
