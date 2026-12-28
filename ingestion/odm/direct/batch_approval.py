"""Build an explicit, resumable approval manifest for direct ODM batches."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections import Counter
from typing import Any, Callable, Mapping, Sequence

from ingestion.odm.sorted.contracts import (
    SUPPORTED_ASSET_CLASSES as _SUPPORTED_ASSET_CLASSES,
)
from ingestion.odm.sorted.contracts import source_dataset_id as _source_dataset_id
from common.values.text_values import stripped_text as _stripped_text
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset
from ingestion.odm.direct.processor_stages import default_workspace_mode
from ingestion.odm.direct.source_selection import (
    m3m_four_band_fields,
    selected_source_inventory,
)

_VIDEO_ONLY_ASSET_CLASS = "drone_rgb_video"
# Capture-level processing holds survive source-prefix and inventory reconciliation.
_HELD_JOINT_SOURCES = frozenset(
    {
        "DJI_202606051257_004",
        "DJI_202510021649_002",
        "DJI_202606221324_003",
        "DJI_202606221353_004",
    }
)


def build_direct_odm_batch_approval_manifest(
    report: Mapping[str, Any],
    *,
    report_uri: str | None = None,
    approved_by: str,
    generated_at: str | None = None,
    native_header_evidence_loader: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Approve every ready still-image M3M set and exclude video-only sets.

    The manifest is the durable operator decision for a direct ODM batch. It
    intentionally keeps video-only M3M source paths out of the ODM queue: the
    direct Job accepts still images and TIFFs, not video files.

    A new joint source also needs a loaded, SHA-256-verified native-header
    review. The existing durable approval manifest is not rebuilt on each tick. A
    multispectral set takes the four-band selection of its report file rows, and a set
    whose rows the report does not list in full is skipped.
    """

    timestamp = generated_at or _utc_now_iso_offset(timespec="seconds")
    files = _files_by_set(report)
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
            joint_review_reason = _joint_native_header_review_reason(
                set_record, evidence_loader=native_header_evidence_loader
            )
            if joint_review_reason:
                skipped.append({**summary, "reason": joint_review_reason})
                continue
            path = _stripped_text(set_record.get("relative_set_path")).strip("/")
            try:
                selection = m3m_four_band_fields(set_record, files.get(path, []))
            except ValueError:
                skipped.append({**summary, "reason": "report_file_rows_incomplete"})
                continue
            candidates.append(
                {
                    **summary,
                    **selection,
                    "workspace_mode": set_record.get("workspace_mode")
                    or default_workspace_mode(asset_class),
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


def approval_entry_for_prefix(report: Mapping[str, Any], set_prefix: str) -> dict[str, Any]:
    """Return the entry fields of the ready single-source M3M set in one sorted folder.

    A rerun of a published set starts from these fields, as a new approval has them, so its
    Jobs read the folder that holds the set now and check its current counts.

    Args:
        report: Sorted-media metadata report.
        set_prefix: Key of the sorted set folder, such as ``IHV/SORTED/BLOCKS/Cd/...``.

    Returns:
        The set summary, the four-band selection of a multispectral set, and the workspace
        mode, with no approval or execution.

    Raises:
        ValueError: If the report has no single set record in that folder, the set is not a
            ready still-image M3M set, it is a joint set, which needs its reviewed
            native-header evidence, or the report does not list each file of the set.
    """

    set_record = ready_set_record(report, set_prefix)
    path = _stripped_text(set_record.get("relative_set_path")).strip("/")
    return {
        **_set_summary(set_record),
        **m3m_four_band_fields(set_record, _files_by_set(report).get(path, [])),
        "workspace_mode": set_record.get("workspace_mode")
        or default_workspace_mode(_stripped_text(set_record.get("asset_class"))),
    }


def ready_set_record(report: Mapping[str, Any], set_prefix: str) -> Mapping[str, Any]:
    """Return the set record of the ready single-source M3M set in one sorted folder.

    Args:
        report: Sorted-media metadata report.
        set_prefix: Key of the sorted set folder.

    Returns:
        The set record of the report.

    Raises:
        ValueError: If the report has no single set record in that folder, the set is not a
            ready still-image M3M set, or it is a joint set.
    """

    folder = set_prefix.strip("/")
    matches = [
        item
        for item in _validated_sets(report)
        if _stripped_text(item.get("set_prefix")).strip("/") == folder
    ]
    if len(matches) != 1:
        raise ValueError(
            f"the metadata report has {len(matches)} set records at {folder}; it needs one"
        )
    set_record = matches[0]
    asset_class = _m3m_classification(set_record)
    if asset_class not in _SUPPORTED_ASSET_CLASSES:
        raise ValueError(f"the set is not a still-image M3M set: {folder}")
    if _stripped_text(set_record.get("status")) != "ready":
        raise ValueError(f"the set is not ready: {folder}")
    reason = _joint_native_header_review_reason(set_record, evidence_loader=None)
    if reason:
        raise ValueError(f"a joint set needs its reviewed manifest entry ({reason}): {folder}")
    return set_record


def _files_by_set(report: Mapping[str, Any]) -> dict[str, list[Mapping[str, Any]]]:
    """Group the report's file rows by their set path."""

    files: dict[str, list[Mapping[str, Any]]] = {}
    for row in report.get("files") or []:
        if isinstance(row, Mapping):
            parent = _stripped_text(row.get("relative_parent")).strip("/")
            files.setdefault(parent, []).append(row)
    return files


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
        **{
            field: copy.deepcopy(set_record[field])
            for field in (
                "source_family_selection",
                "source_image_selection",
                "source_image_scope",
                "processing_file_count",
            )
            if field in set_record
        },
        **(
            {"native_header_review": copy.deepcopy(set_record["native_header_review"])}
            if set_record.get("native_header_review")
            else {}
        ),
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


def _joint_native_header_review_reason(
    set_record: Mapping[str, Any], *, evidence_loader: Callable[[str], bytes] | None
) -> str:
    """Require complete, inventory-bound native review before new joint approval."""

    members = set_record.get("source_inputs") or []
    if not isinstance(members, list):
        return "joint_native_header_sources_incomplete"
    path = dict(set_record.get("path_metadata") or {})
    extracted = dict(set_record.get("extracted_metadata") or {})
    coverage = dict(extracted.get("coverage_evidence") or {})
    contributing = coverage.get("contributing_sources") or []
    group_review = coverage.get("processing_group_evidence") or {}
    is_joint = (
        len(members) > 1
        or "source_family_selection" in set_record
        or _stripped_text(path.get("set_name")).startswith("mission-")
        or "/MISSIONS/" in _stripped_text(set_record.get("set_prefix"))
        or bool(group_review)
        or isinstance(contributing, list)
        and len(contributing) > 1
    )
    if not is_joint:
        return ""
    if len(members) < 2 and not (
        len(members) == 1 and "source_family_selection" in set_record
    ):
        return "joint_native_header_sources_incomplete"
    if set_record.get("excluded_native_image_names"):
        return "joint_native_image_exclusions_forbidden"
    review = set_record.get("native_header_review")
    if not isinstance(review, Mapping):
        return "joint_native_header_review_required"
    digest = _stripped_text(review.get("evidence_sha256"))
    if not _stripped_text(review.get("evidence_uri")) or not re.fullmatch(
        r"[0-9a-f]{64}", digest
    ):
        return "joint_native_header_evidence_required"
    if evidence_loader is None:
        return "joint_native_header_evidence_unavailable"
    try:
        raw = evidence_loader(_stripped_text(review["evidence_uri"]))
        evidence = json.loads(raw) if hashlib.sha256(raw).hexdigest() == digest else None
    except Exception:
        return "joint_native_header_evidence_unavailable"
    if not isinstance(evidence, Mapping):
        return "joint_native_header_evidence_unavailable"
    selected_inventory = None
    if "source_family_selection" in set_record:
        try:
            selected_inventory = selected_source_inventory(set_record)
        except (ValueError, TypeError, KeyError):
            return "joint_source_family_selection_invalid"
        if (
            selected_inventory is None
            or evidence.get("source_family_selection_sha256") != selected_inventory.digest
        ):
            return "joint_source_family_selection_evidence_mismatch"
    sources = evidence.get("sources")
    if not isinstance(sources, Mapping):
        return "joint_native_header_sources_incomplete"
    names = [
        _stripped_text(member.get("source"))
        for member in members
        if isinstance(member, Mapping)
    ]
    if (
        len(names) != len(members)
        or not all(names)
        or len(set(names)) != len(names)
        or set(names) != set(sources)
    ):
        return "joint_native_header_sources_incomplete"
    if _HELD_JOINT_SOURCES.intersection(names):
        return "joint_trial_excluded"
    if isinstance(contributing, list) and contributing and set(names) != set(contributing):
        return "joint_native_header_sources_incomplete"
    if isinstance(group_review, Mapping) and isinstance(group_review.get("members"), list):
        if set(names) != set(group_review["members"]):
            return "joint_native_header_sources_incomplete"
    capture_date = _stripped_text(
        dict(set_record.get("path_metadata") or {}).get("capture_date")
    )
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", capture_date) or any(
        not name.startswith("DJI_" + capture_date.replace("-", "")) for name in names
    ):
        return "joint_native_header_inventory_mismatch"
    total_selected = 0
    for member in members:
        name = _stripped_text(member.get("source"))
        quality = sources[name]
        selected = member.get("selected_native_images")
        reviewed_count = (
            member.get("source_native_image_count")
            if selected_inventory is not None
            else selected
        )
        expected_rgb = selected if set_record.get("asset_class") == "drone_rgb_image" else None
        if not isinstance(selected, int) or isinstance(selected, bool) or selected <= 0:
            return "joint_native_header_count_mismatch"
        total_selected += selected
        if expected_rgb is None:
            if (
                type(reviewed_count) is not int
                or reviewed_count < selected
                or reviewed_count % 5
            ):
                return "joint_native_header_count_mismatch"
            expected_rgb = reviewed_count // 5
        if not isinstance(quality, Mapping):
            return "joint_native_header_sources_incomplete"
        if (
            _stripped_text(quality.get("source_manifest_sha256"))
            != _stripped_text(member.get("source_manifest_sha256"))
            or not re.fullmatch(
                r"[0-9a-f]{64}", _stripped_text(member.get("source_manifest_sha256"))
            )
            or _stripped_text(member.get("capture_date")) != capture_date
        ):
            return "joint_native_header_inventory_mismatch"
        if any(
            type(quality.get(field)) is not int
            for field in (
                "native_headers_checked",
                "rgb_headers",
                "missing_pitch",
                "incomplete_families",
                "mrk_registration_samples",
            )
        ):
            return "joint_native_header_count_mismatch"
        if (
            quality.get("native_headers_checked") != reviewed_count
            or quality.get("rgb_headers") != expected_rgb
            or quality.get("missing_pitch") != 0
        ):
            return "joint_native_header_count_mismatch"
        if (
            quality.get("incomplete_families") != 0
            or quality.get("non_nadir") != []
            or quality.get("models") != ["M3M"]
            or quality.get("dimensions") != [[5280, 3956]]
            or quality.get("all_photo_clocks_match_names") is not True
            or quality.get("capture_uuid_present") is not True
            or quality.get("capture_uuids_unique") is not True
            or quality.get("mrk_registration_samples") != expected_rgb
            or quality.get("mrk_match_method") != "capture_id_timestamp"
            or type(quality.get("mrk_max_delta_m")) not in (int, float)
            or not math.isfinite(quality["mrk_max_delta_m"])
            or not 0 <= quality["mrk_max_delta_m"] < 2
        ):
            return "joint_native_header_quality_failed"
    if (
        type(set_record.get("file_count")) is not int
        or total_selected != set_record["file_count"]
    ):
        return "joint_native_header_count_mismatch"
    return ""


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


__all__ = [
    "approval_entry_for_prefix",
    "build_direct_odm_batch_approval_manifest",
    "ready_set_record",
]
