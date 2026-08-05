"""Parse a complete KMZ snapshot for durable PostGIS reference storage.

The normalized feature and resource records make the snapshot queryable. The original archive
and KML payloads retained by :class:`GisReferenceArchive` provide byte-for-byte recovery and
protect information that is not represented by GeoJSON.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import mimetypes
from pathlib import Path, PurePosixPath
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile


DEFAULT_GIS_REFERENCE_SOURCE = Path("GIS/IHV-2026-06-24.kmz")
DEFAULT_GIS_REFERENCE_ID = "ihv-2026-06-24"
_CONTAINER_TAGS = {"Document", "Folder"}
_GEOMETRY_TAGS = {"Point", "LineString", "Polygon", "MultiGeometry"}
_RESOURCE_REFERENCE = re.compile(r"(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", re.I)


@dataclass(frozen=True)
class GisReferenceArchive:
    """Complete binary and normalized representation of one KMZ snapshot."""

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
    """Read every KMZ entry and build queryable feature/resource records."""

    source_path = Path(source)
    archive_payload = source_path.read_bytes()
    with zipfile.ZipFile(source_path) as archive:
        infos = archive.infolist()
        kml_info = _kml_entry(infos)
        kml_payload = archive.read(kml_info)
        root = ET.fromstring(kml_payload)
        features, containers = _feature_records(root, archive_id)
        resources = tuple(
            _resource_record(archive, info, archive_id, features)
            for info in infos
            if info.filename != kml_info.filename and not info.is_dir()
        )
        manifest = [_entry_manifest(archive, info) for info in infos if not info.is_dir()]

    record = {
        "archive_id": archive_id,
        "source_uri": str(source_path),
        "archive_sha256": _sha256(archive_payload),
        "archive_byte_size": len(archive_payload),
        "kml_entry": kml_info.filename,
        "kml_sha256": _sha256(kml_payload),
        "kml_byte_size": len(kml_payload),
        "document_name": _direct_text(_document(root), "name"),
        "entry_count": len(manifest),
        "feature_count": len(features),
        "resource_count": len(resources),
        "geometry_counts": _geometry_counts(features),
        "containers": containers,
        "styles": _serialized_elements(root, {"Style", "StyleMap"}),
        "schemas": _serialized_elements(root, {"Schema"}),
        "entries": manifest,
    }
    return GisReferenceArchive(
        archive_id=archive_id,
        source_uri=str(source_path),
        sha256=record["archive_sha256"],
        archive_payload=archive_payload,
        kml_payload=kml_payload,
        record=record,
        features=features,
        resources=resources,
    )


def archive_summary(archive: GisReferenceArchive) -> dict[str, Any]:
    """Return the content-parity fields suitable for CLI output and audit records."""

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
    kml_infos = [info for info in infos if info.filename.lower().endswith(".kml")]
    if len(kml_infos) != 1:
        raise ValueError(f"KMZ must contain exactly one KML entry; found {len(kml_infos)}")
    return kml_infos[0]


def _feature_records(
    root: ET.Element,
    archive_id: str,
) -> tuple[tuple[dict[str, Any], ...], list[dict[str, Any]]]:
    features: list[dict[str, Any]] = []
    containers: list[dict[str, Any]] = []

    def walk(element: ET.Element, path: tuple[str, ...]) -> None:
        for child in element:
            tag = _local_name(child.tag)
            if tag == "Placemark":
                features.append(_feature_record(child, archive_id, path, len(features) + 1))
            elif tag in _CONTAINER_TAGS:
                name = _direct_text(child, "name") or f"{tag} {len(containers) + 1}"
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
    feature_id = placemark.attrib.get("id") or f"placemark:{position:04d}"
    geometry_element = next(
        (child for child in placemark if _local_name(child.tag) in _GEOMETRY_TAGS),
        None,
    )
    geometry = _geometry(geometry_element) if geometry_element is not None else None
    references = _feature_resource_references(placemark)
    return {
        "archive_id": archive_id,
        "feature_id": feature_id,
        "feature_name": _direct_text(placemark, "name"),
        "feature_kind": geometry["type"] if geometry else "Placemark",
        "container_path": list(container_path),
        "style_url": _direct_text(placemark, "styleUrl"),
        "description": _direct_text(placemark, "description"),
        "geometry": geometry,
        "coordinate_count": _coordinate_count(geometry),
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
    return {
        "kind": kind,
        "path": list(path),
        "id": element.attrib.get("id"),
        "name": _direct_text(element, "name"),
        "description": _direct_text(element, "description"),
        "style_url": _direct_text(element, "styleUrl"),
        "visibility": _direct_text(element, "visibility"),
        "open": _direct_text(element, "open"),
    }


def _geometry(element: ET.Element) -> dict[str, Any] | None:
    tag = _local_name(element.tag)
    if tag == "Point":
        coordinates = _coordinates(element)
        return {"type": "Point", "coordinates": coordinates[0]} if coordinates else None
    if tag == "LineString":
        coordinates = _coordinates(element)
        return (
            {"type": "LineString", "coordinates": coordinates}
            if len(coordinates) >= 2
            else None
        )
    if tag == "Polygon":
        rings = [
            coordinates
            for ring in element.iter()
            if _local_name(ring.tag) == "LinearRing"
            and len(coordinates := _coordinates(ring)) >= 4
        ]
        return {"type": "Polygon", "coordinates": rings} if rings else None
    if tag == "MultiGeometry":
        children = [
            geometry
            for child in element
            if _local_name(child.tag) in _GEOMETRY_TAGS
            and (geometry := _geometry(child)) is not None
        ]
        return _multi_geometry(children)
    return None


def _multi_geometry(children: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not children:
        return None
    child_types = {child["type"] for child in children}
    homogeneous = {
        "Point": "MultiPoint",
        "LineString": "MultiLineString",
        "Polygon": "MultiPolygon",
    }
    if len(child_types) == 1 and next(iter(child_types)) in homogeneous:
        child_type = next(iter(child_types))
        return {
            "type": homogeneous[child_type],
            "coordinates": [child["coordinates"] for child in children],
        }
    return {"type": "GeometryCollection", "geometries": children}


def _coordinates(element: ET.Element) -> list[list[float]]:
    coordinate_element = next(
        (child for child in element.iter() if _local_name(child.tag) == "coordinates"),
        None,
    )
    if coordinate_element is None or not coordinate_element.text:
        return []
    coordinates: list[list[float]] = []
    for token in coordinate_element.text.split():
        values = token.split(",")
        if len(values) < 2:
            continue
        lon, lat = float(values[0]), float(values[1])
        altitude = float(values[2]) if len(values) > 2 and values[2] else 0.0
        coordinates.append([lon, lat, altitude])
    return coordinates


def _coordinate_count(geometry: dict[str, Any] | None) -> int:
    if geometry is None:
        return 0
    if geometry["type"] == "GeometryCollection":
        return sum(_coordinate_count(child) for child in geometry["geometries"])

    def count(value: Any) -> int:
        if (
            isinstance(value, list)
            and value
            and all(isinstance(item, (int, float)) for item in value)
        ):
            return 1
        return sum(count(item) for item in value) if isinstance(value, list) else 0

    return count(geometry.get("coordinates"))


def _extended_data(placemark: ET.Element) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for element in placemark.iter():
        tag = _local_name(element.tag)
        if tag not in {"Data", "SimpleData"}:
            continue
        value = _direct_text(element, "value") if tag == "Data" else (element.text or "")
        records.append(
            {
                "kind": tag,
                "name": element.attrib.get("name"),
                "value": value,
            }
        )
    return records


def _feature_resource_references(placemark: ET.Element) -> set[str]:
    references = {
        (element.text or "").strip()
        for element in placemark.iter()
        if _local_name(element.tag) == "href" and (element.text or "").strip()
    }
    description = _direct_text(placemark, "description") or ""
    references.update(_RESOURCE_REFERENCE.findall(description))
    return {
        _normalized_resource_path(reference)
        for reference in references
        if not _external(reference)
    }


def _resource_record(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    archive_id: str,
    features: tuple[dict[str, Any], ...],
) -> dict[str, Any]:
    payload = archive.read(info)
    path = _normalized_resource_path(info.filename)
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


def _serialized_elements(root: ET.Element, tags: set[str]) -> list[dict[str, Any]]:
    return [
        {
            "kind": _local_name(element.tag),
            "id": element.attrib.get("id"),
            "name": element.attrib.get("name"),
            "xml": ET.tostring(element, encoding="unicode"),
        }
        for element in root.iter()
        if _local_name(element.tag) in tags
    ]


def _geometry_counts(features: tuple[dict[str, Any], ...]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for feature in features:
        kind = str(feature["feature_kind"])
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


def _document(root: ET.Element) -> ET.Element:
    return next(
        (element for element in root.iter() if _local_name(element.tag) == "Document"),
        root,
    )


def _direct_text(element: ET.Element, tag: str) -> str | None:
    child = next((child for child in element if _local_name(child.tag) == tag), None)
    return child.text if child is not None and child.text is not None else None


def _normalized_resource_path(value: str) -> str:
    return str(PurePosixPath(value.removeprefix("./")))


def _external(value: str) -> bool:
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", value, re.I))


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


__all__ = [
    "DEFAULT_GIS_REFERENCE_ID",
    "DEFAULT_GIS_REFERENCE_SOURCE",
    "GisReferenceArchive",
    "archive_summary",
    "build_gis_reference_archive",
]
