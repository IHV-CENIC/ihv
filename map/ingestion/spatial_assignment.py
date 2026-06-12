"""Spatial block-assignment helpers for map ingestion."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

Coordinate = tuple[float, float]
Polygon = Sequence[Coordinate]
BlockPolygons = Mapping[str, Sequence[Polygon]]
BlockBounds = Mapping[str, Sequence[tuple[float, float, float, float]]]

EARTH_RADIUS_M = 6_371_000.0


@dataclass(frozen=True)
class BlockAssignment:
    """Block assignment result derived from GPS points and GIS polygons."""

    block_id: str | None
    assignment_confidence: str
    assignment_method: str
    point_count: int
    block_counts: dict[str, int]
    unmatched_point_count: int
    suggested_block_id: str | None = None
    nearest_block: str | None = None
    nearest_block_distance_m: float | None = None
    boundary_source: str | None = None
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize the assignment for JSON reports."""

        payload: dict[str, object] = {
            "assignment_confidence": self.assignment_confidence,
            "assignment_method": self.assignment_method,
            "block_counts": self.block_counts,
            "block_id": self.block_id,
            "point_count": self.point_count,
            "reasons": list(self.reasons),
            "suggested_block_id": self.suggested_block_id,
            "unmatched_point_count": self.unmatched_point_count,
        }
        if self.boundary_source is not None:
            payload["boundary_source"] = self.boundary_source
        if self.nearest_block is not None:
            payload["nearest_block"] = self.nearest_block
        if self.nearest_block_distance_m is not None:
            payload["nearest_block_distance_m"] = round(self.nearest_block_distance_m, 3)
        return payload


def parse_kml_polygons(kml_dir: str | Path) -> dict[str, list[list[Coordinate]]]:
    """Parse block polygons from a KML directory, a single KML file, or a KMZ archive."""

    root = Path(kml_dir)
    if not root.exists():
        return {}
    if root.is_file() and root.suffix.lower() == ".kmz":
        return _blocks_from_kmz(root)
    if root.is_file() and root.suffix.lower() == ".kml":
        block_id, polygons = _block_from_kml(root)
        return {block_id: polygons} if polygons else {}
    blocks: dict[str, list[list[Coordinate]]] = {}
    for kml_file in sorted(root.glob("*.kml")):
        block_id, polygons = _block_from_kml(kml_file)
        if polygons:
            blocks[block_id] = polygons
    return blocks


def _blocks_from_kmz(kmz_file: Path) -> dict[str, list[list[Coordinate]]]:
    """Extract block polygons from the first KML document in a KMZ archive."""

    try:
        with ZipFile(kmz_file) as archive:
            kml_names = sorted(
                name for name in archive.namelist() if name.lower().endswith(".kml")
            )
            if not kml_names:
                return {}
            return _blocks_from_kml_document(archive.read(kml_names[0]), kmz_file)
    except (OSError, KeyError):
        return {}


def _blocks_from_kml_document(
    payload: bytes,
    source_path: Path,
) -> dict[str, list[list[Coordinate]]]:
    """Extract polygon placemarks from one KML document payload."""

    try:
        tree = ET.parse(BytesIO(payload))
    except ET.ParseError:
        return {}
    blocks: dict[str, list[list[Coordinate]]] = {}
    for placemark in tree.iter():
        if not placemark.tag.lower().endswith("placemark"):
            continue
        block_id = _placemark_name(placemark) or source_path.stem
        polygons = _polygons_from_element(placemark)
        if polygons:
            blocks.setdefault(block_id, []).extend(polygons)
    return blocks


def build_block_bounds(
    block_polygons: BlockPolygons,
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Precompute ``(min_lon, max_lon, min_lat, max_lat)`` bounds for block polygons."""

    return {
        block_id: [polygon_bounds(polygon) for polygon in polygons]
        for block_id, polygons in block_polygons.items()
    }


def polygon_bounds(polygon: Polygon) -> tuple[float, float, float, float]:
    """Return the bounding box for one polygon."""

    lons = [point[0] for point in polygon]
    lats = [point[1] for point in polygon]
    return min(lons), max(lons), min(lats), max(lats)


def blocks_for_point(
    lon: float,
    lat: float,
    block_polygons: BlockPolygons,
    block_bounds: BlockBounds | None = None,
) -> list[str]:
    """Return block IDs containing a GPS point."""

    hits: list[str] = []
    for block_id, polygons in block_polygons.items():
        bounds = block_bounds.get(block_id, ()) if block_bounds is not None else ()
        for index, polygon in enumerate(polygons):
            if block_bounds is not None and index < len(bounds):
                min_lon, max_lon, min_lat, max_lat = bounds[index]
                if lon < min_lon or lon > max_lon or lat < min_lat or lat > max_lat:
                    continue
            if point_in_polygon(lon, lat, polygon):
                hits.append(block_id)
                break
    return hits


def point_in_polygon(lon: float, lat: float, polygon: Polygon) -> bool:
    """Return whether a WGS-84 point is inside a polygon."""

    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) if (yj - yi) else 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def assign_points_to_block(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons,
    *,
    boundary_source: str | None = None,
) -> dict[str, object]:
    """Assign GPS points to a vineyard block and confidence level."""

    valid_points = [
        (float(lon), float(lat))
        for lon, lat in points
        if abs(float(lon)) <= 180 and abs(float(lat)) <= 90
    ]
    if not valid_points:
        return BlockAssignment(
            block_id=None,
            assignment_confidence="needs_review",
            assignment_method="no_gps_points",
            point_count=0,
            block_counts={},
            unmatched_point_count=0,
            boundary_source=boundary_source,
            reasons=("no GPS points available for block assignment",),
        ).to_dict()
    if not block_polygons:
        return BlockAssignment(
            block_id=None,
            assignment_confidence="needs_review",
            assignment_method="missing_block_boundaries",
            point_count=len(valid_points),
            block_counts={},
            unmatched_point_count=len(valid_points),
            boundary_source=boundary_source,
            reasons=("block boundaries were not loaded",),
        ).to_dict()

    block_bounds = build_block_bounds(block_polygons)
    block_counts: Counter[str] = Counter()
    unmatched_count = 0
    for lon, lat in valid_points:
        hits = sorted(blocks_for_point(lon, lat, block_polygons, block_bounds))
        if not hits:
            unmatched_count += 1
            continue
        for block_id in hits:
            block_counts[block_id] += 1

    if not block_counts:
        nearest = nearest_block_across_points(valid_points, block_polygons)
        return BlockAssignment(
            block_id=None,
            assignment_confidence="needs_review",
            assignment_method="nearest_block_review",
            point_count=len(valid_points),
            block_counts={},
            unmatched_point_count=unmatched_count,
            suggested_block_id=nearest[0] if nearest else None,
            nearest_block=nearest[0] if nearest else None,
            nearest_block_distance_m=nearest[1] if nearest else None,
            boundary_source=boundary_source,
            reasons=("GPS points do not intersect any block polygons",),
        ).to_dict()

    ranked = sorted(block_counts.items(), key=lambda item: (-item[1], item[0]))
    top_block, top_count = ranked[0]
    if len(ranked) > 1 and ranked[1][1] == top_count:
        return BlockAssignment(
            block_id=None,
            assignment_confidence="needs_review",
            assignment_method="tied_gps_block_counts",
            point_count=len(valid_points),
            block_counts=dict(sorted(block_counts.items())),
            unmatched_point_count=unmatched_count,
            suggested_block_id=top_block,
            boundary_source=boundary_source,
            reasons=("GPS points tie across multiple block assignments",),
        ).to_dict()
    if len(ranked) > 1:
        return BlockAssignment(
            block_id=None,
            assignment_confidence="needs_review",
            assignment_method="multi_block_gps_intersection",
            point_count=len(valid_points),
            block_counts=dict(sorted(block_counts.items())),
            unmatched_point_count=unmatched_count,
            suggested_block_id=top_block,
            boundary_source=boundary_source,
            reasons=("GPS points intersect multiple blocks",),
        ).to_dict()

    return BlockAssignment(
        block_id=top_block,
        suggested_block_id=top_block,
        assignment_confidence="high" if unmatched_count == 0 else "medium",
        assignment_method="gps_polygon_intersection",
        point_count=len(valid_points),
        block_counts={top_block: top_count},
        unmatched_point_count=unmatched_count,
        boundary_source=boundary_source,
    ).to_dict()


def nearest_block_for_point(
    lon: float,
    lat: float,
    block_polygons: BlockPolygons,
) -> tuple[str, float] | None:
    """Return the closest block polygon vertex to a GPS point."""

    best_block: str | None = None
    best_distance = math.inf
    for block_id, polygons in block_polygons.items():
        for polygon in polygons:
            for point_lon, point_lat in polygon:
                distance = haversine_dist_m(lon, lat, point_lon, point_lat)
                if distance < best_distance:
                    best_block = block_id
                    best_distance = distance
    if best_block is None:
        return None
    return best_block, best_distance


def nearest_block_across_points(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons,
) -> tuple[str, float] | None:
    """Return the nearest block across a collection of GPS points."""

    best: tuple[str, float] | None = None
    for lon, lat in points:
        result = nearest_block_for_point(lon, lat, block_polygons)
        if result is not None and (best is None or result[1] < best[1]):
            best = result
    return best


def haversine_dist_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Compute great-circle distance in metres between two WGS-84 points."""

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    return EARTH_RADIUS_M * 2 * math.asin(math.sqrt(a))


def _block_from_kml(kml_file: Path) -> tuple[str, list[list[Coordinate]]]:
    """Extract block ID and polygons from one KML file."""

    try:
        tree = ET.parse(kml_file)
    except ET.ParseError:
        return kml_file.stem, []
    block_id = _block_id_from_kml(tree, kml_file)
    polygons = _polygons_from_element(tree.getroot())
    return block_id, polygons


def _block_id_from_kml(tree: ET.ElementTree, kml_file: Path) -> str:
    """Return the human block label embedded in a KML file."""

    for element in tree.iter():
        if not element.tag.lower().endswith("name"):
            continue
        name = (element.text or "").strip()
        if not name:
            continue
        if name.lower().endswith(".kml"):
            name = name[:-4]
        return name
    return kml_file.stem


def _placemark_name(placemark: ET.Element) -> str | None:
    """Return the first name directly under a KML placemark."""

    for child in placemark:
        if not child.tag.lower().endswith("name"):
            continue
        name = (child.text or "").strip()
        return name or None
    return None


def _polygons_from_element(element: ET.Element) -> list[list[Coordinate]]:
    """Extract coordinate rings that are large enough to be polygon boundaries."""

    polygons: list[list[Coordinate]] = []
    for child in element.iter():
        if not child.tag.lower().endswith("coordinates"):
            continue
        points = _coordinates_text_to_points(child.text or "")
        if len(points) >= 3:
            polygons.append(points)
    return polygons


def _coordinates_text_to_points(text: str) -> list[Coordinate]:
    """Parse a KML coordinate string into longitude/latitude points."""

    points: list[Coordinate] = []
    for chunk in text.replace("\n", " ").split():
        fields = chunk.split(",")
        if len(fields) < 2:
            continue
        try:
            points.append((float(fields[0]), float(fields[1])))
        except ValueError:
            continue
    return points
