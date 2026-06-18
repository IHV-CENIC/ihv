"""Assign map-ingestion GPS evidence to vineyard boundary polygons.

The ingestion pipeline loads block boundaries from KML or KMZ files, then uses
the sorter-owned geometry helpers to keep point-in-polygon and nearest-block
behavior consistent between standalone sorting and map report enrichment.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points
from scripts.ihv_sorter.kml_blocks import (
    blocks_for_point,
    build_block_bounds,
    nearest_block_across_points,
)

Coordinate = tuple[float, float]
Polygon = Sequence[Coordinate]
BlockPolygons = Mapping[str, Sequence[Polygon]]


@dataclass(frozen=True)
class BlockAssignment:
    """Result payload for one GPS-to-block assignment decision.

    The dataclass keeps the JSON report shape explicit while the assignment
    helper evaluates whether GPS evidence is strong enough to auto-route a media
    set or should remain in operator review.

    Attributes:
        block_id: Auto-assigned block when the evidence is high or medium
            confidence; otherwise ``None``.
        assignment_confidence: Stable confidence label used by sorting and
            review queues.
        assignment_method: Stable method label explaining the branch that
            produced the result.
        point_count: Number of valid longitude/latitude points considered.
        block_counts: Per-block polygon hit counts for valid GPS points.
        unmatched_point_count: Number of valid points outside every loaded
            boundary polygon.
        suggested_block_id: Review suggestion when a block is plausible but not
            safe to auto-route.
        nearest_block: Nearest boundary name when no points intersect a block.
        nearest_block_distance_m: Distance in meters for ``nearest_block``.
        boundary_source: Optional KML/KMZ source path echoed into reports.
        reasons: Operator-facing review reasons.
    """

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
        """Serialize the assignment in the stable report schema.

        Returns:
            JSON-compatible assignment fields with optional boundary and
            nearest-block details included only when they were computed.
        """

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
    """Load block boundary polygons from a KML directory, KML file, or KMZ archive.

    Missing paths, malformed files, KMZ archives without KML members, and KML
    elements without usable polygon rings produce an empty mapping so callers can
    route assignments to review instead of failing the report build.

    Args:
        kml_dir: Boundary source path. Directories are scanned for ``*.kml``
            files, while single ``.kml`` and ``.kmz`` files are parsed directly.

    Returns:
        Mapping of block label to one or more polygon rings as ``(lon, lat)``
        coordinate pairs.
    """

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
    """Extract block polygons from the first KML document in a KMZ archive.

    Args:
        kmz_file: Archive containing the boundary KML payload.

    Returns:
        Parsed block polygons, or an empty mapping when the archive cannot be
        opened or contains no KML document.
    """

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
    """Extract named polygon placemarks from one KML document payload.

    Args:
        payload: Raw KML bytes read from a file or KMZ member.
        source_path: Source path used as the fallback block name.

    Returns:
        Mapping of placemark names to polygon rings. Point-only placemarks and
        malformed XML are ignored.
    """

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


def assign_points_to_block(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons,
    *,
    boundary_source: str | None = None,
) -> dict[str, object]:
    """Assign GPS points to a vineyard block and confidence level.

    Invalid longitude/latitude pairs are filtered out before matching. A single
    winning block is returned as high confidence when all valid points intersect
    it, medium confidence when some valid points miss, and ``needs_review`` when
    boundaries are missing, points tie, points hit multiple blocks, or all
    points fall outside the loaded boundaries.

    Args:
        points: Longitude/latitude pairs from embedded metadata, sidecars, or
            capture geometry.
        block_polygons: Boundary polygons keyed by block label.
        boundary_source: Optional KML/KMZ source path included in the result.

    Returns:
        JSON-compatible assignment payload consumed by sorting candidates,
        review queues, and spatial classification reports.
    """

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


def _block_from_kml(kml_file: Path) -> tuple[str, list[list[Coordinate]]]:
    """Extract a block label and polygon rings from one KML file.

    Args:
        kml_file: Boundary KML file to parse.

    Returns:
        The visible block label with parsed polygon rings, or the file stem and
        no polygons when the XML is malformed.
    """

    try:
        tree = ET.parse(kml_file)
    except ET.ParseError:
        return kml_file.stem, []
    block_id = _block_id_from_kml(tree, kml_file)
    polygons = _polygons_from_element(tree.getroot())
    return block_id, polygons


def _block_id_from_kml(tree: ET.ElementTree, kml_file: Path) -> str:
    """Return the first human block label embedded in a KML tree.

    Args:
        tree: Parsed KML document.
        kml_file: Source file used for fallback naming.

    Returns:
        First non-empty KML ``name`` value, with a trailing ``.kml`` suffix
        removed, or the source file stem.
    """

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
    """Return the direct child name for a KML placemark.

    Args:
        placemark: KML placemark element from a parsed document.

    Returns:
        The stripped direct ``name`` child text, or ``None`` when the placemark
        has no usable name.
    """

    for child in placemark:
        if not child.tag.lower().endswith("name"):
            continue
        name = (child.text or "").strip()
        return name or None
    return None


def _polygons_from_element(element: ET.Element) -> list[list[Coordinate]]:
    """Extract KML coordinate rings large enough to represent polygon boundaries.

    Args:
        element: Parsed KML element to scan recursively.

    Returns:
        Rings with at least three parsed coordinate pairs. Short coordinate
        lists, such as point placemarks, are ignored.
    """

    polygons: list[list[Coordinate]] = []
    for child in element.iter():
        if not child.tag.lower().endswith("coordinates"):
            continue
        points = parse_kml_coordinate_points(child.text or "")
        if len(points) >= 3:
            polygons.append(points)
    return polygons
