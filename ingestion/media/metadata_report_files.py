"""File metadata and sidecar pairing helpers for sorted-media metadata reports."""

from __future__ import annotations

from collections.abc import Iterable as _Iterable
from collections.abc import Mapping as _Mapping
from collections.abc import Sequence as _Sequence
from pathlib import Path as _Path
from typing import Any as _Any

from ingestion.media.extractor.object_recording import (
    extractor_outputs_for_key as _extractor_outputs_for_key,
)
from ingestion.media.extractor.recording_config import (
    ExtractorOutputConfig as _ExtractorOutputConfig,
)
from ingestion.contracts.filename_metadata import (
    parse_filename_metadata as _parse_filename_metadata,
)
from ingestion.contracts.metadata_file_contracts import (
    MEDIA_EXTENSIONS as _MEDIA_EXTENSIONS,
    SIDECAR_EXTENSIONS as _SIDECAR_EXTENSIONS,
    SidecarLoader as _SidecarLoader,
)
from ingestion.storage.object_grouping import relative_parent_path as _relative_parent_path
from storage.s3.s3_uri import s3_uri as _s3_uri


def scanned_file_record(
    bucket: str,
    item: _Any,
    *,
    extension: str,
    role: str,
    media_kind_name: str,
    requirements: _Sequence[_Mapping[str, _Any]],
    extractor_output_config: _ExtractorOutputConfig | None = None,
) -> dict[str, _Any]:
    """Build the common metadata report fields for one scanned object.

    Args:
        bucket: S3 bucket containing the object.
        item: Scanned object with key, path, size, modification time, and ETag fields.
        extension: Normalized filename extension.
        role: Report role such as ``media`` or ``sidecar``.
        media_kind_name: Higher-level media classification.
        requirements: Extractor requirements selected for the file.
        extractor_output_config: Optional bounded extractor-output recording configuration.

    Returns:
        A report file record with parsed filename metadata and any configured extractor output.
    """

    relative_path = str(item.relative_path)
    record = {
        "key": item.key,
        "uri": _s3_uri(bucket, item.key),
        "relative_path": relative_path,
        "file_name": _Path(relative_path).name,
        "extension": extension,
        "role": role,
        "media_kind": media_kind_name,
        "size": item.size,
        "last_modified": item.last_modified,
        "etag": item.etag,
        "filename_metadata": _parse_filename_metadata(_Path(relative_path).name),
        "extraction_requirements": [dict(requirement) for requirement in requirements],
    }
    outputs = _extractor_outputs_for_key(
        item.key,
        requirements,
        extractor_output_config,
        bucket=bucket,
        size=item.size,
    )
    if outputs:
        record["extractor_outputs"] = outputs
    return record


def sidecars_for_media(
    relative_path: str,
    *,
    sorted_prefix: str,
    sidecar_keys: set[str],
) -> list[str]:
    """Collect matching sidecar keys for one media object."""
    return _matching_stem_keys(
        relative_path,
        sorted_prefix=sorted_prefix,
        candidate_keys=sidecar_keys,
        extensions=_SIDECAR_EXTENSIONS,
    )


def media_for_sidecar(
    relative_path: str,
    *,
    sorted_prefix: str,
    media_keys: set[str],
) -> list[str]:
    """Collect matching media keys for one sidecar object."""
    return _matching_stem_keys(
        relative_path,
        sorted_prefix=sorted_prefix,
        candidate_keys=media_keys,
        extensions=_MEDIA_EXTENSIONS,
    )


def _matching_stem_keys(
    relative_path: str,
    *,
    sorted_prefix: str,
    candidate_keys: set[str],
    extensions: _Iterable[str],
) -> list[str]:
    """Collect candidate keys sharing one relative parent and filename stem."""

    parent = _relative_parent_path(relative_path)
    stem = _Path(relative_path).stem
    keys = []
    for ext in sorted(extensions):
        for suffix in (ext, ext.upper()):
            key = f"{sorted_prefix}/{parent}/{stem}{suffix}".strip("/")
            if key in candidate_keys:
                keys.append(key)
    return keys


def sidecar_content_metadata(
    *,
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    sidecar_loader: _SidecarLoader,
    extension: str,
) -> dict[str, _Any]:
    """Load and summarize parseable text-sidecar content."""
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {"parsed": False, "reason": "not loaded or exceeded max_sidecar_bytes"}
    lines = text.splitlines()
    metadata: dict[str, _Any] = {
        "parsed": True,
        "line_count": len(lines),
        "byte_count": len(text.encode("utf-8")),
    }
    if extension == ".srt":
        metadata.update(_srt_metadata(lines))
    return metadata


def _srt_metadata(lines: list[str]) -> dict[str, _Any]:
    """Summarize timestamp markers from SRT subtitle lines."""
    timing_lines = [line for line in lines if "-->" in line]
    return {
        "srt_timing_count": len(timing_lines),
        "first_timing": timing_lines[0] if timing_lines else None,
        "last_timing": timing_lines[-1] if timing_lines else None,
    }


__all__ = [
    "media_for_sidecar",
    "scanned_file_record",
    "sidecar_content_metadata",
    "sidecars_for_media",
]
