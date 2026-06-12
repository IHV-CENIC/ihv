"""Fresh sorted-media metadata reporting from S3 object inventory."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion import metadata_report_files
from map.ingestion.classifier import classify_sorted_media_set
from map.ingestion.grouping_helpers import group_items_by_key, latest_timestamp

from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    ObjectLister,
    SortedMediaObject,
    SortedMediaSet,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import _aws_cli_base, list_s3_objects
from map.ingestion.sorted_paths import parse_sorted_set_path
from map.ingestion.summary_helpers import sorted_string_counts


@dataclass(frozen=True)
class MetadataReportOptions:
    """Options for generating a sorted-media metadata report."""

    uri: str = DEFAULT_SORTED_MEDIA_URI
    endpoint_url: str | None = None
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = True


def build_sorted_media_metadata_report(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: metadata_report_files.SidecarLoader | None = None,
) -> dict[str, Any]:
    """Build a fresh report from sorted S3 files without reusing sorter reports.

    Args:
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        sidecar_loader: Injectable text-sidecar loader for tests.

    Returns:
        A report payload containing source metadata, summary counts, and per-file records.
    """

    config = options or MetadataReportOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    sorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    objects = [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, sorted_prefix, config.endpoint_url)
        if str(payload.get("Key") or "").strip("/")
    ]
    files = _file_records(
        bucket,
        objects,
        sorted_prefix=sorted_prefix,
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        sidecar_loader=sidecar_loader or load_s3_text_object,
    )
    set_validation = _set_validation(
        bucket,
        files,
        sorted_prefix=sorted_prefix,
    )
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": sorted_prefix,
            "uri": config.uri,
        },
        "summary": _summary(files, set_validation),
        "set_validation": set_validation,
        "files": files,
    }


def write_sorted_media_metadata_report(
    output_path: str | Path,
    options: MetadataReportOptions | None = None,
) -> Path:
    """Generate and write the fresh sorted-media metadata report to JSON.

    Args:
        output_path: Destination JSON file path.
        options: Optional report configuration.

    Returns:
        The resolved output path written to disk.
    """

    path = Path(output_path)
    report = build_sorted_media_metadata_report(options)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def load_s3_text_object(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_bytes: int,
) -> str | None:
    """Load a bounded text sidecar object from S3.

    Args:
        bucket: Bucket containing the sidecar object.
        key: Object key to load.
        endpoint_url: Optional S3 endpoint override.
        max_bytes: Maximum byte count to accept before abandoning the load.

    Returns:
        The decoded text payload, or ``None`` when the object cannot be loaded or is too large.
    """

    command = _aws_cli_base(endpoint_url)
    command.extend(["s3", "cp", f"s3://{bucket}/{key}", "-"])
    proc = subprocess.run(command, check=False, capture_output=True)
    if proc.returncode != 0 or len(proc.stdout) > max_bytes:
        return None
    return proc.stdout.decode("utf-8", errors="replace")


def _file_records(
    bucket: str,
    objects: list[SortedMediaObject],
    *,
    sorted_prefix: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: metadata_report_files.SidecarLoader,
) -> list[dict[str, Any]]:
    """Build normalized report records for all discovered S3 objects.

    Args:
        bucket: Bucket that owns the scanned objects.
        objects: Normalized scanned objects.
        sorted_prefix: Root sorted-media prefix.
        endpoint_url: Optional S3 endpoint override.
        max_sidecar_bytes: Maximum sidecar payload size to parse.
        parse_sidecar_content: Whether textual sidecar content should be inspected.
        sidecar_loader: Loader used to fetch text-sidecar payloads.

    Returns:
        Sorted per-file report records.
    """

    sidecar_keys = {
        item.key
        for item in objects
        if metadata_report_files.extension(item.relative_path)
        in metadata_report_files.SIDECAR_EXTENSIONS
    }
    media_keys = {
        item.key
        for item in objects
        if metadata_report_files.extension(item.relative_path)
        in metadata_report_files.MEDIA_EXTENSIONS
    }
    return [
        _file_record(
            bucket,
            item,
            sorted_prefix=sorted_prefix,
            media_keys=media_keys,
            sidecar_keys=sidecar_keys,
            endpoint_url=endpoint_url,
            max_sidecar_bytes=max_sidecar_bytes,
            parse_sidecar_content=parse_sidecar_content,
            sidecar_loader=sidecar_loader,
        )
        for item in sorted(objects, key=lambda candidate: candidate.key)
    ]


def _file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    sorted_prefix: str,
    media_keys: set[str],
    sidecar_keys: set[str],
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: metadata_report_files.SidecarLoader,
) -> dict[str, Any]:
    """Build one normalized metadata record for a scanned object.

    Args:
        bucket: Bucket that owns the scanned object.
        item: Scanned object to describe.
        sorted_prefix: Root sorted-media prefix.
        media_keys: Known media-object keys used for sidecar pairing.
        sidecar_keys: Known sidecar-object keys used for media pairing.
        endpoint_url: Optional S3 endpoint override.
        max_sidecar_bytes: Maximum sidecar payload size to parse.
        parse_sidecar_content: Whether textual sidecar content should be inspected.
        sidecar_loader: Loader used to fetch text-sidecar payloads.

    Returns:
        The normalized metadata record for the object.
    """

    relative_parent = metadata_report_files.relative_parent(item.relative_path)
    path_parts = parse_sorted_set_path(relative_parent)
    extension = metadata_report_files.extension(item.relative_path)
    role = metadata_report_files.file_role(extension)
    record = {
        "bucket": item.bucket,
        "key": item.key,
        "uri": f"s3://{bucket}/{item.key}",
        "relative_path": item.relative_path,
        "relative_parent": relative_parent,
        "file_name": Path(item.relative_path).name,
        "stem": Path(item.relative_path).stem,
        "extension": extension,
        "role": role,
        "media_kind": metadata_report_files.media_kind(extension),
        "size": item.size,
        "last_modified": item.last_modified,
        "etag": item.etag,
        "path_metadata": {
            "block_id": path_parts.block_id,
            "capture_date": path_parts.capture_date,
            "source": path_parts.source,
            "set_name": path_parts.set_name,
            "review_notes": list(path_parts.review_notes),
        },
        "filename_metadata": metadata_report_files.filename_metadata(
            Path(item.relative_path).name
        ),
    }
    if role == "media":
        record["sidecar_keys"] = metadata_report_files.sidecars_for_media(
            item.relative_path,
            sorted_prefix=sorted_prefix,
            sidecar_keys=sidecar_keys,
        )
    elif role == "sidecar":
        record["paired_media_keys"] = metadata_report_files.media_for_sidecar(
            item.relative_path,
            sorted_prefix=sorted_prefix,
            media_keys=media_keys,
        )
        if (
            parse_sidecar_content
            and extension in metadata_report_files.TEXT_SIDECAR_EXTENSIONS
        ):
            record["sidecar_content_metadata"] = (
                metadata_report_files.sidecar_content_metadata(
                    bucket=bucket,
                    key=item.key,
                    endpoint_url=endpoint_url,
                    max_sidecar_bytes=max_sidecar_bytes,
                    sidecar_loader=sidecar_loader,
                    extension=extension,
                )
            )
    return record


def _set_validation(
    bucket: str,
    files: Sequence[Mapping[str, Any]],
    *,
    sorted_prefix: str,
) -> dict[str, Any]:
    """Validate sorted-media set grouping, path metadata, and classification confidence."""

    sets = [
        _validate_sorted_set(bucket, relative_parent, members, sorted_prefix=sorted_prefix)
        for relative_parent, members in group_items_by_key(
            files, lambda item: str(item["relative_parent"])
        )
    ]
    review_sets = [item for item in sets if item["status"] == "needs_review"]
    categories = [
        str(finding["category"])
        for item in review_sets
        for finding in item.get("findings", [])
    ]
    priorities = [
        str(finding["priority"])
        for item in review_sets
        for finding in item.get("findings", [])
    ]
    return {
        "set_count": len(sets),
        "ready_set_count": len(sets) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": sorted_string_counts(categories),
        "by_priority": sorted_string_counts(priorities),
        "sets": sets,
    }


def _validate_sorted_set(
    bucket: str,
    relative_parent: str,
    members: Sequence[Mapping[str, Any]],
    *,
    sorted_prefix: str,
) -> dict[str, Any]:
    """Build one set-level validation record for the sorted metadata report."""

    members = sorted(members, key=lambda item: str(item["key"]))
    set_prefix = "/".join(
        part for part in (sorted_prefix.strip("/"), relative_parent.strip("/")) if part
    )
    media_set = SortedMediaSet(
        bucket=bucket,
        set_prefix=set_prefix,
        relative_set_path=relative_parent,
        object_count=len(members),
        total_size=sum(int(item["size"]) for item in members),
        latest_modified=latest_timestamp(
            members,
            lambda item: _optional_str(item.get("last_modified")),
        ),
        sample_keys=tuple(str(item["key"]) for item in members[:25]),
    )
    path_metadata = dict(members[0].get("path_metadata") or {})
    classification = classify_sorted_media_set(media_set)
    findings = _sorted_set_findings(
        path_metadata,
        classification.confidence,
        classification.reasons,
    )
    role_counts = sorted_string_counts(str(item["role"]) for item in members)
    return {
        "relative_set_path": relative_parent,
        "set_prefix": set_prefix,
        "status": "needs_review" if findings else "ready",
        "asset_class": classification.asset_class,
        "modality": classification.modality,
        "classification_confidence": classification.confidence,
        "file_count": len(members),
        "total_size": media_set.total_size,
        "by_role": role_counts,
        "path_metadata": path_metadata,
        "findings": findings,
    }


def _sorted_set_findings(
    path_metadata: Mapping[str, Any],
    classification_confidence: str,
    classification_reasons: Sequence[str],
) -> list[dict[str, Any]]:
    """Return review findings for one sorted set."""

    findings = [
        {
            "category": "path_metadata",
            "priority": "high",
            "message": str(note),
        }
        for note in path_metadata.get("review_notes", [])
        if str(note).strip()
    ]
    path_messages = {str(finding["message"]) for finding in findings}
    if classification_confidence == "needs_review":
        messages = [
            str(reason)
            for reason in classification_reasons
            if str(reason).strip() and str(reason) not in path_messages
        ]
        findings.append(
            {
                "category": "classification",
                "priority": "high",
                "message": "; ".join(messages) or "classification needs review",
            }
        )
    return findings


def _optional_str(value: Any) -> str | None:
    """Return a non-empty string or None for set-validation timestamp aggregation."""

    text = str(value).strip() if value is not None else ""
    return text or None


def _summary(
    files: Sequence[Mapping[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate high-level counts across the per-file metadata records.

    Args:
        files: Normalized per-file metadata records.

    Returns:
        A summary block with counts by role, extension, media kind, and linked sidecars.
    """

    sidecar_link_count = sum(len(item.get("sidecar_keys", [])) for item in files)
    return {
        "file_count": len(files),
        "total_size": sum(int(item["size"]) for item in files),
        "by_role": sorted_string_counts(item["role"] for item in files),
        "by_extension": sorted_string_counts(item["extension"] for item in files),
        "by_media_kind": sorted_string_counts(item["media_kind"] for item in files),
        "media_sidecar_link_count": sidecar_link_count,
        "set_validation": {
            "set_count": int(set_validation.get("set_count", 0)),
            "ready_set_count": int(set_validation.get("ready_set_count", 0)),
            "review_needed_set_count": int(
                set_validation.get("review_needed_set_count", 0)
            ),
            "by_finding_category": dict(
                set_validation.get("by_finding_category") or {}
            ),
            "by_priority": dict(set_validation.get("by_priority") or {}),
        },
    }
