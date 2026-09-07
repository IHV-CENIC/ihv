"""Retain KMZ integrity and embedded resources for a durable GIS snapshot.

The original archive and KML payloads provide byte-for-byte recovery. Direct KML parsing and
feature-record owners provide queryable projections without coupling XML normalization to ZIP
storage.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import mimetypes
from pathlib import Path
import zipfile
from typing import Any

from map.ingestion.gis_reference_feature_records import normalize_kmz_resource_path
from map.ingestion.gis_reference_kml import parse_gis_reference_kml


DEFAULT_GIS_REFERENCE_SOURCE = Path("GIS/IHV-2026-06-24.kmz")
DEFAULT_GIS_REFERENCE_ID = "ihv-2026-06-24"


@dataclass(frozen=True)
class GisReferenceArchive:
    """Complete binary and normalized representation of one KMZ snapshot.

    Attributes:
        archive_id: Stable identity for the retained snapshot.
        source_uri: Source path recorded for reproducibility.
        sha256: SHA-256 digest of the complete KMZ payload.
        archive_payload: Original KMZ bytes retained for byte-parity recovery.
        kml_payload: Original KML entry bytes.
        record: Archive manifest plus normalized KML metadata.
        features: Queryable Placemark records.
        resources: Embedded non-KML entry records and payloads.
    """

    archive_id: str
    source_uri: str
    sha256: str
    archive_payload: bytes
    kml_payload: bytes
    record: dict[str, Any]
    features: tuple[dict[str, Any], ...]
    resources: tuple[dict[str, Any], ...]


def build_gis_reference_archive(
    source: str | Path = DEFAULT_GIS_REFERENCE_SOURCE,
    *,
    archive_id: str = DEFAULT_GIS_REFERENCE_ID,
) -> GisReferenceArchive:
    """Read every KMZ entry and build queryable feature and resource records.

    Args:
        source: KMZ snapshot to retain and normalize.
        archive_id: Stable identity copied into archive, feature, and resource records.

    Returns:
        Complete archive bytes plus normalized KML and embedded-resource records.

    Raises:
        FileNotFoundError: If the source KMZ does not exist.
        ValueError: If the KMZ does not contain exactly one KML entry or contains an invalid
            numeric coordinate.
        zipfile.BadZipFile: If the source is not a readable ZIP archive.
        xml.etree.ElementTree.ParseError: If the KML entry is not well-formed XML.
    """
    source_path = Path(source)
    archive_payload = source_path.read_bytes()
    with zipfile.ZipFile(source_path) as archive:
        infos = archive.infolist()
        kml_info = _kml_entry(infos)
        kml_payload = archive.read(kml_info)
        parsed_kml = parse_gis_reference_kml(kml_payload, archive_id=archive_id)
        features = parsed_kml.features
        resources = tuple(
            _resource_record(archive, info, archive_id, features)
            for info in infos
            if info.filename != kml_info.filename and not info.is_dir()
        )
        manifest = [_entry_manifest(archive, info) for info in infos if not info.is_dir()]

    archive_sha256 = _sha256(archive_payload)
    record = {
        "archive_id": archive_id,
        "source_uri": str(source_path),
        "archive_sha256": archive_sha256,
        "archive_byte_size": len(archive_payload),
        "kml_entry": kml_info.filename,
        "kml_sha256": _sha256(kml_payload),
        "kml_byte_size": len(kml_payload),
        "document_name": parsed_kml.document_name,
        "entry_count": len(manifest),
        "feature_count": len(features),
        "resource_count": len(resources),
        "geometry_counts": parsed_kml.geometry_counts,
        "containers": parsed_kml.containers,
        "styles": parsed_kml.styles,
        "schemas": parsed_kml.schemas,
        "entries": manifest,
    }
    return GisReferenceArchive(
        archive_id=archive_id,
        source_uri=str(source_path),
        sha256=archive_sha256,
        archive_payload=archive_payload,
        kml_payload=kml_payload,
        record=record,
        features=features,
        resources=resources,
    )


def archive_summary(archive: GisReferenceArchive) -> dict[str, Any]:
    """Return content-parity fields suitable for CLI output and audit records.

    Args:
        archive: Retained archive and normalized projections.

    Returns:
        Stable identity, digest, size, entry, feature, resource, and geometry counts.
    """
    return {
        key: archive.record[key]
        for key in (
            "archive_id",
            "source_uri",
            "archive_sha256",
            "archive_byte_size",
            "kml_sha256",
            "kml_byte_size",
            "entry_count",
            "feature_count",
            "resource_count",
            "geometry_counts",
        )
    }


def _kml_entry(infos: list[zipfile.ZipInfo]) -> zipfile.ZipInfo:
    """Select the KMZ archive's sole KML entry.

    Args:
        infos: Complete ZIP entry metadata in source order.

    Returns:
        The only entry whose name ends in ``.kml`` case-insensitively.

    Raises:
        ValueError: If the archive contains zero or multiple KML entries.
    """
    kml_infos = [info for info in infos if info.filename.lower().endswith(".kml")]
    if len(kml_infos) != 1:
        raise ValueError(f"KMZ must contain exactly one KML entry; found {len(kml_infos)}")
    return kml_infos[0]


def _resource_record(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    archive_id: str,
    features: tuple[dict[str, Any], ...],
) -> dict[str, Any]:
    """Retain one embedded resource and its referring feature IDs.

    Args:
        archive: Open source KMZ.
        info: ZIP metadata for the resource entry.
        archive_id: Stable snapshot identity.
        features: Normalized KML features used to resolve references.

    Returns:
        Binary payload, digest, ZIP metadata, media type, and referring feature IDs.
    """
    payload = archive.read(info)
    path = normalize_kmz_resource_path(info.filename)
    return {
        "archive_id": archive_id,
        "resource_path": path,
        "media_type": mimetypes.guess_type(path)[0] or "application/octet-stream",
        "sha256": _sha256(payload),
        "byte_size": len(payload),
        "referenced_by": [
            feature["feature_id"]
            for feature in features
            if path in feature["resource_references"]
        ],
        "payload": payload,
        "zip_entry": _entry_manifest(archive, info),
    }


def _entry_manifest(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> dict[str, Any]:
    """Return byte-parity and ZIP metadata for one non-directory entry.

    Args:
        archive: Open source KMZ.
        info: ZIP metadata for the retained entry.

    Returns:
        Stable entry path, digest, sizes, CRC, compression, timestamp, and attributes.
    """
    payload = archive.read(info)
    return {
        "path": info.filename,
        "sha256": _sha256(payload),
        "byte_size": info.file_size,
        "compressed_byte_size": info.compress_size,
        "crc32": f"{info.CRC:08x}",
        "compression": info.compress_type,
        "timestamp": list(info.date_time),
        "external_attributes": info.external_attr,
    }


def _sha256(payload: bytes) -> str:
    """Return a lowercase SHA-256 digest for retained binary content."""
    return hashlib.sha256(payload).hexdigest()


__all__ = [
    "DEFAULT_GIS_REFERENCE_ID",
    "DEFAULT_GIS_REFERENCE_SOURCE",
    "GisReferenceArchive",
    "archive_summary",
    "build_gis_reference_archive",
]
