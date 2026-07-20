"""Export live PostGIS vineyard boundaries as one transient KMZ source.

The sorter still consumes the established KML polygon parser, but the launch path obtains the
geometry from the live ``gis.map_catalog_boundaries`` table instead of downloading a KMZ
export.
The generated KMZ is written inside the sorter pod and is never copied to the developer machine
or used as a media staging area.
"""

from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

KML_NS_URI = "http://www.opengis.net/kml/2.2"
KML = f"{{{KML_NS_URI}}}"
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

Coordinate = tuple[float, float]
Geometry = dict[str, object]


def _geometry_rings(geometry: Geometry) -> Iterator[list[list[Coordinate]]]:
    """Yield polygon rings grouped by polygon from one GeoJSON geometry."""
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if geometry_type == "Polygon":
        if not isinstance(coordinates, list):
            return
        yield _normalize_polygon(coordinates)
        return
    if geometry_type == "MultiPolygon":
        if not isinstance(coordinates, list):
            return
        for polygon in coordinates:
            if isinstance(polygon, list):
                yield _normalize_polygon(polygon)
        return
    if geometry_type == "GeometryCollection":
        geometries = geometry.get("geometries")
        if not isinstance(geometries, list):
            return
        for child in geometries:
            if isinstance(child, dict):
                yield from _geometry_rings(child)
        return
    raise ValueError(f"Unsupported PostGIS geometry type: {geometry_type!r}")


def _normalize_polygon(rings: list[object]) -> list[list[Coordinate]]:
    """Convert one GeoJSON polygon coordinate payload to KML coordinate pairs."""
    normalized: list[list[Coordinate]] = []
    for ring in rings:
        if not isinstance(ring, list):
            continue
        points: list[Coordinate] = []
        for point in ring:
            if not isinstance(point, list) or len(point) < 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
        if len(points) >= 3:
            normalized.append(points)
    return normalized


def _parse_geometry(value: str | Geometry) -> Geometry:
    """Decode a GeoJSON geometry returned by ``ST_AsGeoJSON``."""
    if isinstance(value, str):
        parsed = json.loads(value)
    else:
        parsed = value
    if not isinstance(parsed, dict):
        raise ValueError("PostGIS returned a non-object GeoJSON geometry")
    return parsed


def _coordinate_text(ring: Iterable[Coordinate]) -> str:
    """Render a longitude/latitude ring in KML coordinate syntax."""
    return " ".join(f"{longitude:.9f},{latitude:.9f},0" for longitude, latitude in ring)


def _append_boundary_placemark(
    document: ET.Element,
    boundary_name: str,
    geometry: str | Geometry,
) -> None:
    """Append one named PostGIS boundary to a KMZ KML document."""
    placemark = ET.SubElement(document, f"{KML}Placemark")
    ET.SubElement(placemark, f"{KML}name").text = boundary_name
    multi_geometry = ET.SubElement(placemark, f"{KML}MultiGeometry")

    polygon_count = 0
    for rings in _geometry_rings(_parse_geometry(geometry)):
        if not rings:
            continue
        polygon_count += 1
        polygon = ET.SubElement(multi_geometry, f"{KML}Polygon")
        for ring_index, ring in enumerate(rings):
            boundary_tag = "outerBoundaryIs" if ring_index == 0 else "innerBoundaryIs"
            boundary = ET.SubElement(polygon, f"{KML}{boundary_tag}")
            linear_ring = ET.SubElement(boundary, f"{KML}LinearRing")
            ET.SubElement(linear_ring, f"{KML}coordinates").text = _coordinate_text(ring)

    if polygon_count == 0:
        raise ValueError(f"PostGIS boundary has no usable polygon rings: {boundary_name!r}")


def export_boundary_rows(
    rows: Iterable[tuple[str, str | Geometry]],
    output_kmz: str | Path,
) -> int:
    """Write named PostGIS boundaries to one KMZ and return the exported row count."""
    ET.register_namespace("", KML_NS_URI)
    destination = Path(output_kmz)
    if destination.suffix.lower() != ".kmz":
        raise ValueError(f"PostGIS boundary output must be a .kmz file: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    root = ET.Element(f"{KML}kml")
    document = ET.SubElement(root, f"{KML}Document")

    count = 0
    for count, row in enumerate(rows, start=1):
        if len(row) != 2:
            raise ValueError(f"Unexpected PostGIS boundary row: {row!r}")
        boundary_name, geometry = row
        name = str(boundary_name).strip()
        if not name:
            raise ValueError("PostGIS returned a boundary without a name")
        _append_boundary_placemark(document, name, geometry)

    payload = BytesIO()
    ET.ElementTree(root).write(payload, encoding="utf-8", xml_declaration=True)
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("doc.kml", payload.getvalue())
    return count


def _connect_from_env() -> object:
    """Connect to PostGIS using the canonical IHV ``POSTGRES_*`` environment variables."""
    try:
        import psycopg2
    except ImportError as exc:
        raise RuntimeError("psycopg2 is required for the PostGIS sorter source") from exc

    database = os.environ.get("POSTGRES_DB")
    user = os.environ.get("POSTGRES_USER")
    password = os.environ.get("POSTGRES_PASSWORD")
    if not database or not user or not password:
        raise RuntimeError("POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD are required")
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=database,
        user=user,
        password=password,
    )


def export_from_postgis(output_kmz: str | Path) -> int:
    """Query the live boundary table and export its polygon rows to a KMZ."""
    schema = os.environ.get("POSTGIS_SCHEMA", "gis")
    boundary_type = os.environ.get("POSTGIS_BOUNDARY_TYPE", "vineyard_block")
    if not _IDENTIFIER_RE.fullmatch(schema):
        raise ValueError(f"Invalid POSTGIS_SCHEMA: {schema!r}")

    connection = _connect_from_env()
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    select boundary_name, ST_AsGeoJSON(geom)
                    from {schema}.map_catalog_boundaries
                    where boundary_type = %s and geom is not null
                    order by boundary_name, boundary_id
                    """,
                    (boundary_type,),
                )
                rows = cursor.fetchall()
        return export_boundary_rows(rows, output_kmz)
    finally:
        connection.close()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    export_parser = subparsers.add_parser("export", help="export PostGIS blocks as one KMZ")
    export_parser.add_argument("--output-kmz", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the PostGIS boundary export CLI."""
    args = _build_parser().parse_args(argv)
    if args.command == "export":
        count = export_from_postgis(args.output_kmz)
        print(f"Exported {count} PostGIS boundaries to {args.output_kmz}")
        return 0
    raise AssertionError(f"Unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "export_boundary_rows",
    "export_from_postgis",
    "main",
]
