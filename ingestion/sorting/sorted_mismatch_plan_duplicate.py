"""Plan and re-verify approved retirement of duplicate sorted-media prefixes."""

from __future__ import annotations

import hashlib as _hashlib
import json as _json
import re as _re
from typing import Any as _Any

from ingestion.sorting.sorted_mismatch_contracts import (
    ObjectLister as _ObjectLister,
    SortedMismatchPlanningSession as _SortedMismatchPlanningSession,
    SortedMismatchS3Root as _SortedMismatchS3Root,
)


_LINEAGE_MARKER_PREFIXES = (
    "_COMBINED SET - continues ",
    "_SPLIT SET - from set ",
)
_SHA256_PATTERN = _re.compile(r"[0-9a-f]{64}")


def add_duplicate_cleanup_plan(
    row: dict[str, str],
    *,
    state: _SortedMismatchPlanningSession,
) -> None:
    """Re-list reviewed duplicate evidence and add its source retirement plan.

    Args:
        row: Approved source and retained paths with exact inventory and exception evidence.
        state: Build session binding source root, listing capability, and accumulators.

    Raises:
        ValueError: If approval, paths, inventory, or content-backed exceptions are invalid.
    """

    if str(row.get("review_action") or "") != "delete_duplicate_source":
        raise ValueError("duplicate cleanup row is not approved for source retirement")
    relative_path = _relative_set_path(row, "relative_set_path")
    retained_path = _relative_set_path(row, "retained_relative_set_path")
    if relative_path == retained_path:
        raise ValueError(f"duplicate cleanup source equals retained set: {relative_path}")
    source_prefix = f"{state.root.prefix}/{relative_path}/"
    destination_prefix = f"{state.root.prefix}/{retained_path}/"
    source_objects = state.list_objects(source_prefix, state.root)
    destination_objects = state.list_objects(destination_prefix, state.root)
    evidence = _verified_evidence(
        row,
        source_prefix=source_prefix,
        source_objects=source_objects,
        destination_prefix=destination_prefix,
        destination_objects=destination_objects,
    )
    state.source_prefixes.append(
        {
            "source": relative_path,
            "destination": retained_path,
            "source_prefix": source_prefix,
            "destination_prefix": destination_prefix,
            "operation": "verified_duplicate_retirement",
            **evidence,
        }
    )
    state.source_delete_keys.update(str(item.get("Key") or "") for item in source_objects)


def verify_duplicate_cleanup_plans(
    source_prefixes: list[dict[str, str]],
    *,
    root: _SortedMismatchS3Root,
    list_objects: _ObjectLister,
) -> int:
    """Re-list and verify duplicate evidence immediately before source deletion."""

    verified = 0
    for item in source_prefixes:
        if item.get("operation") != "verified_duplicate_retirement":
            continue
        source_prefix = item["source_prefix"]
        destination_prefix = item["destination_prefix"]
        _verified_evidence(
            item,
            source_prefix=source_prefix,
            source_objects=list_objects(source_prefix, root),
            destination_prefix=destination_prefix,
            destination_objects=list_objects(destination_prefix, root),
        )
        verified += 1
    return verified


def inventory_sha256(objects: list[dict[str, _Any]], prefix: str) -> str:
    """Hash a suffix-and-size inventory independently of multipart ETags."""

    inventory = sorted(
        (str(item.get("Key") or "").removeprefix(prefix), _object_size(item))
        for item in objects
    )
    payload = "".join(f"{suffix}\t{size}\n" for suffix, size in inventory)
    return _hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _verified_evidence(
    row: dict[str, str],
    *,
    source_prefix: str,
    source_objects: list[dict[str, _Any]],
    destination_prefix: str,
    destination_objects: list[dict[str, _Any]],
) -> dict[str, str]:
    """Validate immutable inventories and direct-media subset evidence."""

    source_count, source_size, source_digest = _verify_expected_inventory(
        row, "source", source_objects, source_prefix
    )
    destination_count, destination_size, destination_digest = _verify_expected_inventory(
        row, "destination", destination_objects, destination_prefix
    )
    exceptions = _size_exceptions(row)
    source_direct = _direct_inventory(source_objects, source_prefix)
    destination_direct = _direct_inventory(destination_objects, destination_prefix)
    source_only = sorted(set(source_direct) - set(destination_direct))
    if source_only:
        raise ValueError(
            "retained set is missing "
            f"{len(source_only)} direct source objects: {source_only[:5]}"
        )
    size_differences = {
        relative_path: (source_direct[relative_path], destination_direct[relative_path])
        for relative_path in source_direct.keys() & destination_direct.keys()
        if source_direct[relative_path] != destination_direct[relative_path]
    }
    if set(size_differences) != set(exceptions):
        raise ValueError(
            "duplicate cleanup size exceptions do not match direct inventory differences: "
            f"expected={sorted(size_differences)} approved={sorted(exceptions)}"
        )
    for relative_path, sizes in size_differences.items():
        exception = exceptions[relative_path]
        approved_sizes = (
            int(exception.get("source_size") or 0),
            int(exception.get("destination_size") or 0),
        )
        if approved_sizes != sizes:
            raise ValueError(f"duplicate cleanup size evidence changed for {relative_path}")
    return {
        "object_count": str(source_count),
        "total_size": str(source_size),
        "inventory_sha256": source_digest,
        "source_object_count": str(source_count),
        "source_total_size": str(source_size),
        "source_inventory_sha256": source_digest,
        "destination_object_count": str(destination_count),
        "destination_total_size": str(destination_size),
        "destination_inventory_sha256": destination_digest,
        "direct_source_object_count": str(len(source_direct)),
        "direct_destination_object_count": str(len(destination_direct)),
        "direct_size_exception_count": str(len(exceptions)),
        "allowed_destination_size_differences_json": _json.dumps(
            list(exceptions.values()),
            sort_keys=True,
            separators=(",", ":"),
        ),
    }


def _verify_expected_inventory(
    row: dict[str, str],
    label: str,
    objects: list[dict[str, _Any]],
    prefix: str,
) -> tuple[int, int, str]:
    """Return verified count, size, and digest, rejecting changes after review.

    The caller reuses these values for plan evidence. Each call computes a fresh
    inventory, including during the final check before source deletion.

    Raises:
        ValueError: If reviewed evidence is invalid or the inventory changed.
    """

    expected_count = _positive_int(row, f"{label}_object_count")
    expected_size = _positive_int(row, f"{label}_total_size")
    expected_digest = str(row.get(f"{label}_inventory_sha256") or "").strip().lower()
    if not _SHA256_PATTERN.fullmatch(expected_digest):
        raise ValueError(f"invalid {label}_inventory_sha256 for duplicate cleanup")
    actual_count = len(objects)
    actual_size = sum(_object_size(item) for item in objects)
    actual_digest = inventory_sha256(objects, prefix)
    if (actual_count, actual_size, actual_digest) != (
        expected_count,
        expected_size,
        expected_digest,
    ):
        raise ValueError(
            f"{label} inventory changed after duplicate review: "
            f"expected=({expected_count}, {expected_size}, {expected_digest}) "
            f"actual=({actual_count}, {actual_size}, {actual_digest})"
        )

    return actual_count, actual_size, actual_digest


def _size_exceptions(row: dict[str, str]) -> dict[str, dict[str, _Any]]:
    """Load exact, content-hash-backed exceptions for retained supersets."""

    raw = str(row.get("allowed_destination_size_differences_json") or "[]")
    try:
        payload = _json.loads(raw)
    except _json.JSONDecodeError as exc:
        raise ValueError("allowed_destination_size_differences_json is invalid") from exc
    if not isinstance(payload, list):
        raise ValueError("allowed_destination_size_differences_json must be a list")
    exceptions: dict[str, dict[str, _Any]] = {}
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("duplicate cleanup size exception must be an object")
        relative_path = str(item.get("relative_path") or "").strip("/")
        if not relative_path or relative_path in exceptions:
            raise ValueError("duplicate cleanup size exception path is empty or repeated")
        for field in ("source_sha256", "destination_sha256"):
            if not _SHA256_PATTERN.fullmatch(str(item.get(field) or "").lower()):
                raise ValueError(f"duplicate cleanup exception lacks valid {field}")
        if str(item.get("proof_type") or "") != "decoded_frame_prefix":
            raise ValueError("duplicate cleanup exception lacks decoded-frame-prefix proof")
        source_frames = int(item.get("source_frame_count") or 0)
        destination_frames = int(item.get("destination_frame_count") or 0)
        if source_frames <= 0 or destination_frames <= source_frames:
            raise ValueError("retained duplicate exception must contain additional frames")
        exceptions[relative_path] = item
    return exceptions


def _direct_inventory(
    objects: list[dict[str, _Any]],
    prefix: str,
) -> dict[str, int]:
    """Return non-derived, non-lineage objects keyed by set-relative suffix."""

    inventory: dict[str, int] = {}
    for item in objects:
        suffix = str(item.get("Key") or "").removeprefix(prefix)
        if suffix.startswith("derivatives/"):
            continue
        if suffix.startswith(_LINEAGE_MARKER_PREFIXES):
            continue
        inventory[suffix] = _object_size(item)
    return inventory


def _relative_set_path(row: dict[str, str], field: str) -> str:
    """Return one safe path relative to the configured sorted root."""

    value = str(row.get(field) or "").strip("/")
    parts = value.split("/")
    if len(parts) < 2 or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"invalid duplicate cleanup {field}: {value}")
    return value


def _positive_int(row: dict[str, str], field: str) -> int:
    """Return one required positive integer evidence field."""

    value = int(row.get(field) or 0)
    if value <= 0:
        raise ValueError(f"duplicate cleanup {field} must be positive")
    return value


def _object_size(item: dict[str, _Any]) -> int:
    """Return the normalized S3 listing size for one object."""

    return int(item.get("Size") or item.get("ContentLength") or 0)


__all__ = [
    "add_duplicate_cleanup_plan",
    "inventory_sha256",
    "verify_duplicate_cleanup_plans",
]
