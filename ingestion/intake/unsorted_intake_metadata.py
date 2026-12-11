"""File metadata and classification helpers for unsorted intake."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from ingestion.intake.classifier import classify_media_signals
from ingestion.media.extractor_recording_config import ExtractorOutputConfig
from ingestion.media.extractor_requirements import extraction_requirements
from ingestion.contracts.metadata_file_contracts import (
    SidecarLoader,
    file_role as base_file_role,
    media_kind as base_media_kind,
)
from ingestion.media.metadata_report_files import (
    scanned_file_record,
)
from ingestion.intake.unsorted_intake_sidecar_gps import (
    GPS_SIDECAR_EXTENSIONS,
    sidecar_gps_metadata,
)
from ingestion.storage.s3_media_objects import S3MediaObject


UNSORTED_MEDIA_EXTENSIONS = frozenset({".lrf"})
UNSORTED_SIDECAR_EXTENSIONS = frozenset({".lrv", ".scr", ".thm"})


def file_record(
    bucket: str,
    item: S3MediaObject,
    *,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
    extractor_output_config: ExtractorOutputConfig | None = None,
) -> dict[str, Any]:
    """Build the serialized report entry for one unsorted S3 object."""
    extension = Path(item.relative_path).suffix.lower()
    role = file_role(extension)
    requirements = extraction_requirements(extension, role)
    record = scanned_file_record(
        bucket,
        item,
        extension=extension,
        role=role,
        media_kind_name=media_kind(extension),
        requirements=requirements,
        extractor_output_config=extractor_output_config,
    )
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        record["sidecar_gps_metadata"] = sidecar_gps_metadata(
            bucket,
            item.key,
            extension,
            endpoint_url,
            max_sidecar_bytes,
            parse_sidecar_content,
            sidecar_loader,
        )
    if role == "sidecar" and extension == ".xmp" and parse_sidecar_content:
        text = sidecar_loader(bucket, item.key, endpoint_url, max_sidecar_bytes)
        if text is not None:
            record["xmp_capture_metadata"] = _xmp_capture_metadata(text)
    return record


def classification(source: str, files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Classify an unsorted media set from source hints and file extensions."""
    result = classify_media_signals(
        source=source,
        joined_names=" ".join(str(item["file_name"]).lower() for item in files),
        suffixes={str(item["extension"]) for item in files},
        i360_sources={"i360"},
        known_rgb_sources={"a7cr", "glasses", "iphone", "m3m", "mini", "phone"},
        unknown_reason="could not classify unsorted media set from source or file extensions",
    )
    return {
        "asset_class": result.asset_class,
        "modality": result.modality,
        "confidence": result.confidence,
        "reasons": list(result.reasons),
    }


def file_role(extension: str) -> str:
    """Classify an extension as media, sidecar, or other."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return base_file_role(
        extension,
        extra_media_extensions=UNSORTED_MEDIA_EXTENSIONS,
        extra_sidecar_extensions=UNSORTED_SIDECAR_EXTENSIONS,
    )


def media_kind(extension: str) -> str:
    """Map an extension to the broad media kind used in the intake report."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return base_media_kind(
        extension,
        extra_video_extensions=UNSORTED_MEDIA_EXTENSIONS,
    )


def _xmp_capture_metadata(text: str) -> dict[str, str]:
    """Read capture timestamps from namespace-qualified XMP elements or attributes."""

    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return {}
    tags = (
        ("http://ns.adobe.com/exif/1.0/", "DateTimeOriginal"),
        ("http://ns.adobe.com/photoshop/1.0/", "DateCreated"),
        ("http://ns.adobe.com/xap/1.0/", "CreateDate"),
    )
    for namespace, name in tags:
        tag = f"{{{namespace}}}{name}"
        for element in root.iter():
            value = element.attrib.get(tag)
            if element.tag == tag:
                value = element.text
            if value and value.strip():
                return {"capture_datetime": value.strip(), "capture_datetime_source": tag}
    return {}
