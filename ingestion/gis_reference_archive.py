"""Build complete retained KMZ archives and queryable KML projections.

Own binary parity, ZIP manifests, KML hierarchy, feature identity, resource paths
and joins. Shared XML names, document queries, recursive geometry and catalog
persistence keep their independent contracts."""

from __future__ import annotations
from dataclasses import dataclass
import hashlib
import mimetypes
from pathlib import Path, PurePosixPath
import zipfile
from typing import Any
import xml.etree.ElementTree as ET
from ingestion import (
    gis_reference_kml_queries as _query_owner,
    gis_reference_geometry as _geometry_owner,
)
import re
from GIS.scripts.xml_namespaces import local_name as _local_name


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
        parsed_kml = _parse_gis_reference_kml(kml_payload, archive_id=archive_id)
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
    path = _normalize_kmz_resource_path(info.filename)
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


@dataclass(frozen=True)
class _GisReferenceKml:
    """Normalized records extracted from one retained KML payload.

    Attributes:
        document_name: Direct name of the root KML document, when present.
        features: Placemark records in source traversal order.
        containers: Document and Folder metadata in source traversal order.
        styles: Serialized Style and StyleMap definitions.
        schemas: Serialized KML Schema definitions.
        geometry_counts: Feature counts keyed by normalized geometry kind.
    """

    document_name: str | None
    features: tuple[dict[str, Any], ...]
    containers: list[dict[str, Any]]
    styles: list[dict[str, Any]]
    schemas: list[dict[str, Any]]
    geometry_counts: dict[str, int]


def _parse_gis_reference_kml(payload: bytes, *, archive_id: str) -> _GisReferenceKml:
    """Parse a retained KML payload into queryable GIS reference records.

    Args:
        payload: Complete KML document bytes from the source archive.
        archive_id: Stable identity copied into every feature record.

    Returns:
        Normalized document metadata, features, containers, styles, schemas, and geometry
        counts.

    Raises:
        ET.ParseError: If the payload is not well-formed XML.
        ValueError: If a KML coordinate contains a nonnumeric value.
    """
    root = ET.fromstring(payload)
    features, containers = _feature_records(root, archive_id)
    return _GisReferenceKml(
        document_name=_query_owner.direct_text(_query_owner.document(root), "name"),
        features=features,
        containers=containers,
        styles=_query_owner.serialized_elements(root, {"Style", "StyleMap"}),
        schemas=_query_owner.serialized_elements(root, {"Schema"}),
        geometry_counts=_geometry_counts(features),
    )


def _geometry_counts(features: tuple[dict[str, Any], ...]) -> dict[str, int]:
    """Count features by normalized geometry kind in stable key order.

    Args:
        features: Normalized feature records.

    Returns:
        Alphabetically keyed geometry counts.
    """
    counts: dict[str, int] = {}
    for feature in features:
        kind = str(feature["feature_kind"])
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


_CONTAINER_TAGS = {"Document", "Folder"}


_RESOURCE_REFERENCE = re.compile(r"(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", re.I)


def _normalize_kmz_resource_path(value: str) -> str:
    """Return the stable POSIX path used to join KML references to KMZ entries.

    Args:
        value: Relative KML resource reference or ZIP entry name.

    Returns:
        A POSIX path without a leading ``./`` segment.
    """
    return str(PurePosixPath(value.removeprefix("./")))


def _feature_records(
    root: ET.Element,
    archive_id: str,
) -> tuple[tuple[dict[str, Any], ...], list[dict[str, Any]]]:
    """Walk KML containers and return ordered feature and container records.

    Args:
        root: Parsed KML root element.
        archive_id: Stable identity copied into feature records.

    Returns:
        A tuple of feature dictionaries in traversal order and a list of container
        dictionaries.
    """
    features: list[dict[str, Any]] = []
    containers: list[dict[str, Any]] = []

    def walk(element: ET.Element, path: tuple[str, ...]) -> None:
        """Append records beneath one KML element while retaining its named path."""
        for child in element:
            tag = _local_name(child.tag)
            if tag == "Placemark":
                features.append(_feature_record(child, archive_id, path, len(features) + 1))
            elif tag in _CONTAINER_TAGS:
                name = (
                    _query_owner.direct_text(child, "name") or f"{tag} {len(containers) + 1}"
                )
                child_path = (*path, name)
                containers.append(_container_record(child, tag, child_path))
                walk(child, child_path)

    walk(root, ())
    return tuple(features), containers


def _feature_record(
    placemark: ET.Element,
    archive_id: str,
    container_path: tuple[str, ...],
    position: int,
) -> dict[str, Any]:
    """Normalize one KML Placemark and its retained source XML.

    Args:
        placemark: Source Placemark element.
        archive_id: Snapshot identity copied into the feature.
        container_path: Named document and folder hierarchy.
        position: One-based traversal position used when no source ID exists.

    Returns:
        Feature metadata, geometry, resource references, and original XML.

    Raises:
        ValueError: If a coordinate contains a nonnumeric value.
    """
    feature_id = placemark.attrib.get("id") or f"placemark:{position:04d}"
    geometry_element = next(
        (child for child in placemark if _geometry_owner.is_kml_geometry(child)),
        None,
    )
    geometry = (
        _geometry_owner.parse_kml_geometry(geometry_element)
        if geometry_element is not None
        else None
    )
    references = _feature_resource_references(placemark)
    return {
        "archive_id": archive_id,
        "feature_id": feature_id,
        "feature_name": _query_owner.direct_text(placemark, "name"),
        "feature_kind": geometry["type"] if geometry else "Placemark",
        "container_path": list(container_path),
        "style_url": _query_owner.direct_text(placemark, "styleUrl"),
        "description": _query_owner.direct_text(placemark, "description"),
        "geometry": geometry,
        "coordinate_count": _geometry_owner.count_geometry_coordinates(geometry),
        "resource_references": sorted(references),
        "extended_data": _extended_data(placemark),
        "kml_attributes": dict(placemark.attrib),
        "kml_xml": ET.tostring(placemark, encoding="unicode"),
    }


def _container_record(
    element: ET.Element,
    kind: str,
    path: tuple[str, ...],
) -> dict[str, Any]:
    """Return retained metadata for one KML Document or Folder."""
    return {
        "kind": kind,
        "path": list(path),
        "id": element.attrib.get("id"),
        "name": _query_owner.direct_text(element, "name"),
        "description": _query_owner.direct_text(element, "description"),
        "style_url": _query_owner.direct_text(element, "styleUrl"),
        "visibility": _query_owner.direct_text(element, "visibility"),
        "open": _query_owner.direct_text(element, "open"),
    }


def _extended_data(placemark: ET.Element) -> list[dict[str, Any]]:
    """Retain KML Data and SimpleData values from one Placemark."""
    records: list[dict[str, Any]] = []
    for element in placemark.iter():
        tag = _local_name(element.tag)
        if tag not in {"Data", "SimpleData"}:
            continue
        value = (
            _query_owner.direct_text(element, "value")
            if tag == "Data"
            else (element.text or "")
        )
        records.append({"kind": tag, "name": element.attrib.get("name"), "value": value})
    return records


def _feature_resource_references(placemark: ET.Element) -> set[str]:
    """Return normalized local resource paths referenced by one Placemark."""
    references = {
        (element.text or "").strip()
        for element in placemark.iter()
        if _local_name(element.tag) == "href" and (element.text or "").strip()
    }
    description = _query_owner.direct_text(placemark, "description") or ""
    references.update(_RESOURCE_REFERENCE.findall(description))
    return {
        _normalize_kmz_resource_path(reference)
        for reference in references
        if not _external(reference)
    }


def _external(value: str) -> bool:
    """Return whether a resource reference uses an external URI scheme."""
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", value, re.I))


__all__ = [
    "DEFAULT_GIS_REFERENCE_ID",
    "DEFAULT_GIS_REFERENCE_SOURCE",
    "GisReferenceArchive",
    "archive_summary",
    "build_gis_reference_archive",
]
