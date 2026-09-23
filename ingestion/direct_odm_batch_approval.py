"""Build an explicit, resumable approval manifest for direct ODM batches."""

from __future__ import annotations

import copy
from collections import Counter
from typing import Any, Mapping, Sequence

from ingestion.sorted_odm_contracts import (
    SUPPORTED_ASSET_CLASSES as _SUPPORTED_ASSET_CLASSES,
)
from ingestion.sorted_odm_contracts import source_dataset_id as _source_dataset_id
from common.text_values import stripped_text as _stripped_text
from common.time_helpers import utc_now_iso_offset as _utc_now_iso_offset

_VIDEO_ONLY_ASSET_CLASS = "drone_rgb_video"


def build_direct_odm_batch_approval_manifest(
    report: Mapping[str, Any],
    *,
    report_uri: str | None = None,
    approved_by: str,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Approve every ready still-image M3M set and exclude video-only sets.

    The manifest is the durable operator decision for a direct ODM batch. It
    intentionally keeps video-only M3M source paths out of the ODM queue: the
    direct Job accepts still images and TIFFs, not video files.
    """

    timestamp = generated_at or _utc_now_iso_offset(timespec="seconds")
    candidates: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for set_record in _validated_sets(report):
        asset_class = _m3m_classification(set_record)
        if asset_class is None:
            continue
        status = _stripped_text(set_record.get("status"))
        summary = _set_summary(set_record)
        if status != "ready":
            skipped.append({**summary, "reason": f"status_{status or 'missing'}"})
            continue
        if asset_class in _SUPPORTED_ASSET_CLASSES:
            candidates.append(
                {
                    **summary,
                    "workspace_mode": set_record.get("workspace_mode", "node_local"),
                    "approval": {
                        "approved_at": timestamp,
                        "approved_by": approved_by,
                        "status": "approved",
                    },
                    "execution": {
                        "cog_job_name": None,
                        "direct_odm_job_name": None,
                        "report_paths": {},
                        "state": "queued",
                    },
                }
            )
            continue
        if asset_class == _VIDEO_ONLY_ASSET_CLASS:
            excluded.append(
                {
                    **summary,
                    "reason": "video_only_not_odm_source",
                    "required_follow_up": "frame_extraction_policy",
                }
            )
            continue
        skipped.append({**summary, "reason": "unsupported_odm_asset_class"})

    candidates.sort(key=lambda item: item["relative_set_path"])
    excluded.sort(key=lambda item: item["relative_set_path"])
    skipped.sort(key=lambda item: item["relative_set_path"])
    _ensure_unique_dataset_ids(candidates)
    return {
        "schema_version": 1,
        "generated_at": timestamp,
        "source_report": report_uri,
        "policy": {
            "dispatch_mode": "capacity_driven",
            "mode": "full_resolution_direct_odm",
            "video_only_m3m": "excluded",
        },
        "summary": {
            "approved_candidate_count": len(candidates),
            "excluded_video_only_count": len(excluded),
            "skipped_candidate_count": len(skipped),
            "ready_m3m_group_count": len(candidates) + len(excluded),
        },
        "candidates": candidates,
        "excluded_sets": excluded,
        "skipped_sets": skipped,
    }


def _validated_sets(report: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Read the validated set records, treating a malformed report as none."""

    validation = report.get("set_validation")
    if not isinstance(validation, Mapping):
        return []
    sets = validation.get("sets")
    return [item for item in sets or [] if isinstance(item, Mapping)]


def _m3m_classification(set_record: Mapping[str, Any]) -> str | None:
    """Return one M3M source set's asset class, or None when it is not a candidate.

    A derivative path is excluded, because a derivative is already the output of an
    earlier run and reprocessing it would compound the processing.

    Args:
        set_record: One validated set record.

    Returns:
        The asset class, or None when the set is not an M3M source set.
    """

    path = dict(set_record.get("path_metadata") or {})
    if _stripped_text(path.get("source")).lower() != "m3m":
        return None
    relative_path = _stripped_text(set_record.get("relative_set_path"))
    if "/derivatives/" in f"/{relative_path.strip('/')}".lower():
        return None
    return _stripped_text(set_record.get("asset_class"))


def _set_summary(set_record: Mapping[str, Any]) -> dict[str, Any]:
    """Project one set into the fields the approval report shows.

    The path metadata is copied deeply, so an approval report cannot be changed by a
    later edit to the source record.
    """

    path = copy.deepcopy(dict(set_record.get("path_metadata") or {}))
    return {
        "asset_class": _stripped_text(set_record.get("asset_class")),
        "dataset_id": _source_dataset_id(set_record),
        "file_count": set_record.get("file_count"),
        "modality": _stripped_text(set_record.get("modality")),
        "path_metadata": path,
        "relative_set_path": _stripped_text(set_record.get("relative_set_path")),
        "set_prefix": _stripped_text(set_record.get("set_prefix")),
        "total_size": set_record.get("total_size"),
        "source_inputs": copy.deepcopy(set_record.get("source_inputs") or []),
        **(
            {
                "excluded_native_image_names": copy.deepcopy(
                    set_record["excluded_native_image_names"]
                )
            }
            if set_record.get("excluded_native_image_names")
            else {}
        ),
    }


def _ensure_unique_dataset_ids(candidates: Sequence[Mapping[str, Any]]) -> None:
    """Require every batch candidate to carry its own dataset ID.

    Two candidates sharing an ID would overwrite each other downstream, so the batch is
    refused rather than partially processed.

    Raises:
        ValueError: Naming every repeated dataset ID.
    """

    dataset_counts = Counter(_stripped_text(item.get("dataset_id")) for item in candidates)
    duplicates = sorted(item for item, count in dataset_counts.items() if count > 1)
    if duplicates:
        joined = ", ".join(duplicates)
        raise ValueError(f"direct ODM batch has duplicate dataset IDs: {joined}")


__all__ = ["build_direct_odm_batch_approval_manifest"]
