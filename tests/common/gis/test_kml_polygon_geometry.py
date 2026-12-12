"""Direct-contract regressions for shared KML polygon geometry."""

from __future__ import annotations

from importlib.util import find_spec
from types import MappingProxyType
import xml.etree.ElementTree as ET

import pytest

from GIS.kmz import kml_tree_mutations, polygon_interior_search
from common.gis import kml_polygon_geometry
from common.gis import kml_tree_queries
from common.gis.kml_polygon_geometry import coordinate_rings_from_element
from common.values.planar_polygon import (
    coordinate_bounds,
    point_in_polygon,
    polygon_centroid,
    polygon_signed_area,
)
from GIS.kmz.kmz_label_geometry import best_interior_point
from GIS.kmz.polygon_interior_search import (
    nearest_inside_to_target,
    point_to_polygon_signed_distance,
    polylabel_point,
)
from ingestion.spatial import block_hit_summaries, block_polygon_lookup
from ingestion.spatial.block_polygon_lookup import blocks_for_point, build_block_bounds
from ingestion.spatial.kml_distance import nearest_block_across_points
from tests.support.kmz_test_support import REPO_ROOT

SQUARE = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0), (0.0, 0.0)]
CONCAVE = [
    (0.0, 0.0),
    (4.0, 0.0),
    (4.0, 4.0),
    (3.0, 4.0),
    (3.0, 1.0),
    (1.0, 1.0),
    (1.0, 4.0),
    (0.0, 4.0),
    (0.0, 0.0),
]


def test_block_geometry_accepts_immutable_inputs() -> None:
    """Accept read-only polygons and bounds through containment, counts, and distance."""
    ring = tuple(SQUARE)
    polygons = MappingProxyType({"B": (ring,), "A": (ring,)})
    bounds = MappingProxyType(
        {name: tuple(values) for name, values in build_block_bounds(polygons).items()}
    )
    points = ((2.0, 2.0), (8.0, 8.0))

    assert point_in_polygon(2.0, 2.0, ring)
    assert blocks_for_point(2.0, 2.0, polygons, bounds) == ["A", "B"]
    assert blocks_for_point(8.0, 8.0, polygons, bounds) == []
    counts = block_hit_summaries.count_point_block_hits(points, polygons, bounds)
    assert counts.block_counts == {"A": 1, "B": 1}
    assert counts.point_blocks == ["A", "UNKNOWN"]
    assert counts.unmatched_point_count == 1
    assert nearest_block_across_points(((0.0, 0.0),), polygons) == ("B", 0.0)
    assert nearest_block_across_points((), polygons) is None
    assert nearest_block_across_points(points, MappingProxyType({})) is None


def test_shared_polygon_owner_supports_block_lookup_and_label_math() -> None:
    """Keep bounds, containment, and interior-anchor calculations on one direct contract."""
    rectangle = [(-2.0, 3.0), (4.0, 3.0), (4.0, -5.0), (-2.0, -5.0)]
    assert coordinate_bounds(rectangle) == (-2.0, -5.0, 4.0, 3.0)
    assert build_block_bounds({"R": [rectangle]}) == {"R": [(-2.0, -5.0, 4.0, 3.0)]}
    assert blocks_for_point(
        0.0,
        0.0,
        {"R": [rectangle]},
        {"R": [(-2.0, -5.0, 4.0, 3.0)]},
    ) == ["R"]
    with pytest.raises(ValueError):
        coordinate_bounds([])
    assert polygon_signed_area(SQUARE) == 16.0
    assert polygon_centroid(SQUARE) == (2.0, 2.0)
    assert point_in_polygon(2.0, 2.0, SQUARE)
    assert not point_in_polygon(5.0, 2.0, SQUARE)
    assert blocks_for_point(2.0, 2.0, {"F": [SQUARE]}) == ["F"]


def test_polygon_owner_extracts_map_ready_coordinate_rings() -> None:
    """Keep usable KML coordinate rings available to map ingestion."""

    element = ET.fromstring(
        "<Document><Polygon><coordinates>0,0 4,0 4,4</coordinates></Polygon>"
        "<Point><coordinates>1,1</coordinates></Point></Document>"
    )

    assert coordinate_rings_from_element(element) == [[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]]


def test_label_anchor_consumers_keep_concave_points_inside() -> None:
    """Keep interior search and label-specific anchors on the same geometry rules."""
    assert point_to_polygon_signed_distance(2.0, 2.0, SQUARE) == 2.0
    polylabel = polylabel_point(CONCAVE)
    assert polylabel is not None
    assert point_in_polygon(*polylabel, CONCAVE)

    clamped = nearest_inside_to_target(CONCAVE, 2.0, 2.0)
    assert point_in_polygon(*clamped, CONCAVE)

    anchor = best_interior_point(CONCAVE)
    assert point_in_polygon(*anchor, CONCAVE)


def test_geometry_consumers_do_not_reintroduce_bounds_or_polygon_facades() -> None:
    """Reject bounds duplication, generic polygon definitions, and retired-owner imports."""
    geometry_source = (REPO_ROOT / "common" / "gis" / "kml_polygon_geometry.py").read_text(
        encoding="utf-8"
    )
    lookup_source = (REPO_ROOT / "ingestion/spatial/block_polygon_lookup.py").read_text(
        encoding="utf-8"
    )
    label_source = (REPO_ROOT / "GIS" / "kmz" / "kmz_label_geometry.py").read_text(
        encoding="utf-8"
    )
    placement_source = (REPO_ROOT / "GIS" / "kmz" / "add_block_labels_to_kmz.py").read_text(
        encoding="utf-8"
    )
    tree_source = (REPO_ROOT / "common" / "gis" / "kml_tree_queries.py").read_text(
        encoding="utf-8"
    )
    map_loader_source = (REPO_ROOT / "ingestion/spatial/spatial_kml.py").read_text(
        encoding="utf-8"
    )
    map_bounds_consumers = [
        REPO_ROOT / "ingestion/spatial/boundaries.py",
        REPO_ROOT / "ingestion/odm/sorted_odm_publication.py",
        REPO_ROOT / "ingestion/spatial/spatial_capture_geometry.py",
    ]

    assert "from common.values.planar_polygon import coordinate_bounds, point_in_polygon" in (
        lookup_source
    )
    assert "def point_in_polygon" not in lookup_source
    assert "def coordinate_bounds" not in lookup_source
    for path in map_bounds_consumers:
        source = path.read_text(encoding="utf-8")
        assert "coordinate_bounds" in source
        assert "def _bbox" not in source
    assert block_polygon_lookup.__all__ == ["blocks_for_point", "build_block_bounds"]
    assert block_hit_summaries.__all__ == [
        "PointBlockHits",
        "UNKNOWN_BLOCK",
        "count_point_block_hits",
        "ordered_block_count_payload",
        "ranked_block_counts",
    ]
    for name in block_hit_summaries.__all__:
        assert name not in block_polygon_lookup.__dict__
    for name in block_polygon_lookup.__all__:
        assert name not in block_hit_summaries.__dict__
    assert find_spec("ingestion.sorter.kml_blocks") is None
    assert "polylabel_point" not in kml_polygon_geometry.__dict__
    assert "nearest_inside_to_target" not in kml_polygon_geometry.__dict__
    assert "point_to_polygon_signed_distance" not in kml_polygon_geometry.__dict__
    assert kml_polygon_geometry.__all__ == [
        "coordinate_rings_from_element",
        "polygon_outer_rings",
    ]
    assert polygon_interior_search.__all__ == [
        "nearest_inside_to_target",
        "point_to_polygon_signed_distance",
        "polylabel_point",
    ]
    assert "def polylabel_point" not in geometry_source
    assert "def nearest_inside_to_target" not in geometry_source
    assert "def polylabel_point" not in label_source
    assert "def nearest_inside_to_target" not in label_source
    assert (
        "from common.gis.kml_polygon_geometry import polygon_outer_rings" in placement_source
    )
    assert "from common.values.planar_polygon import" in placement_source
    assert "from GIS.kmz.polygon_interior_search import nearest_inside_to_target" in (
        placement_source
    )
    assert (
        "from GIS.kmz.polygon_interior_search import nearest_inside_to_target, polylabel_point"
        in label_source
    )
    assert "def coordinate_rings_from_element" not in tree_source
    assert "coordinate_rings_from_element" not in tree_source
    assert "from common.gis.kml_polygon_geometry import coordinate_rings_from_element" in (
        map_loader_source
    )
    assert "def _polygons_from_element" not in map_loader_source


def test_kml_tree_queries_and_mutations_have_disjoint_public_surfaces() -> None:
    """Keep read-only traversal separate from in-place tree mutation."""

    assert set(kml_tree_queries.__all__) == {
        "CONTAINER_TAGS",
        "KML",
        "KML_NS",
        "KML_NS_URI",
        "child_text",
        "document_or_folder_container",
        "find_kml_child_by_name",
        "has_kml_child",
        "has_kml_descendant",
        "has_multi_geometry",
        "has_point_geometry",
        "has_polygon_geometry",
        "iter_kml_children",
        "iter_kml_descendants",
        "iter_placemarks",
        "placemark_style_id",
        "placemark_style_url",
        "referenced_archive_paths",
        "require_document",
        "style_url_id",
        "visible_name",
    }
    assert set(kml_tree_mutations.__all__) == {
        "ensure_kml_child",
        "remove_kml_elements_by_name",
        "set_child_text",
        "set_placemark_name",
        "set_placemark_style_id",
    }
    for name in kml_tree_queries.__all__:
        assert name not in kml_tree_mutations.__dict__
    for name in kml_tree_mutations.__all__:
        assert name not in kml_tree_queries.__dict__
    assert find_spec("GIS.kmz.kml_tree_helpers") is None


def test_named_element_removal_selects_direct_or_recursive_scope() -> None:
    """Preserve scope, tag matching, recursive pruning, and removal counts."""

    def tree() -> ET.Element:
        """Build direct, nested, and wrong-tag matches for one removal pass."""

        root = ET.Element(f"{kml_tree_queries.KML}Document")
        matching_parent = ET.SubElement(root, f"{kml_tree_queries.KML}Folder")
        ET.SubElement(matching_parent, f"{kml_tree_queries.KML}name").text = "Target"
        nested_in_match = ET.SubElement(
            matching_parent,
            f"{kml_tree_queries.KML}Folder",
        )
        ET.SubElement(nested_in_match, f"{kml_tree_queries.KML}name").text = "Target"
        wrapper = ET.SubElement(root, f"{kml_tree_queries.KML}Folder")
        ET.SubElement(wrapper, f"{kml_tree_queries.KML}name").text = "Wrapper"
        nested_match = ET.SubElement(wrapper, f"{kml_tree_queries.KML}Folder")
        ET.SubElement(nested_match, f"{kml_tree_queries.KML}name").text = "Target"
        wrong_tag = ET.SubElement(root, f"{kml_tree_queries.KML}Placemark")
        ET.SubElement(wrong_tag, f"{kml_tree_queries.KML}name").text = "Target"
        return root

    direct_root = tree()
    assert (
        kml_tree_mutations.remove_kml_elements_by_name(
            direct_root,
            "Folder",
            "Target",
            scope="children",
        )
        == 1
    )
    assert [kml_tree_queries.visible_name(child) for child in direct_root] == [
        "Wrapper",
        "Target",
    ]
    assert any(
        kml_tree_queries.visible_name(folder) == "Target"
        for folder in kml_tree_queries.iter_kml_descendants(direct_root, "Folder")
    )

    recursive_root = tree()
    assert (
        kml_tree_mutations.remove_kml_elements_by_name(
            recursive_root,
            "Folder",
            "Target",
            scope="descendants",
        )
        == 2
    )
    assert all(
        kml_tree_queries.visible_name(folder) != "Target"
        for folder in kml_tree_queries.iter_kml_descendants(recursive_root, "Folder")
    )
    assert any(
        kml_tree_queries.visible_name(placemark) == "Target"
        for placemark in kml_tree_queries.iter_kml_descendants(
            recursive_root,
            "Placemark",
        )
    )
