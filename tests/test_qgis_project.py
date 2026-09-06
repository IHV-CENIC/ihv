"""Regression coverage for the checked-in live PostGIS QGIS project."""

from pathlib import Path
import re
import xml.etree.ElementTree as ElementTree
from zipfile import ZipFile


PROJECT_PATH = Path("GIS/qgis/ihv-qgis.qgz")
EXPECTED_POSTGIS_TABLES = {
    "map_catalog_boundaries",
    "map_catalog_capture_paths",
    "map_catalog_datasets",
    "map_catalog_gis_features",
    "map_catalog_sensors",
}
EXPECTED_BLOCK_ORDER = [
    "1",
    "2",
    "B North",
    "B South",
    "C1",
    "C3",
    "C4",
    "C5",
    "C8",
    "Ca",
    "Cb",
    "Cc",
    "Cd",
    "Ce",
    "Cf",
    "E",
    "F",
    "G",
    "H1",
    "H2",
    "H3",
    "H4",
    "H5",
    "H6",
    "I",
    "J1",
    "J2",
    "L",
    "M",
    "N",
    "O",
    "P",
    "P2",
    "P6",
    "P7",
    "P9",
    "Q",
    "Train Barn",
    "Triangle A",
]
EXPECTED_SENSOR_COUNTS = {
    "B North": 9,
    "Ca": 6,
    "Cc": 3,
    "F": 9,
    "I": 2,
    "Office": 3,
    "P": 9,
}
EXPECTED_LABEL_STYLE_DEFAULTS = {
    "font_size": "10",
    "text_color": "50,50,50,255",
    "buffer_size": "1",
    "buffer_color": "250,250,250,255",
}
EXPECTED_LABEL_PROPERTY_VARIABLES = {
    "Size": "font_size",
    "Color": "text_color",
    "BufferSize": "buffer_size",
    "BufferColor": "buffer_color",
}


def _project_xml() -> tuple[ElementTree.Element, str]:
    """Read the one project file from the QGIS archive as a tree and its text."""

    with ZipFile(PROJECT_PATH) as archive:
        project_names = [name for name in archive.namelist() if name.endswith(".qgs")]
        assert project_names == ["ihv-qgis.qgs"]
        xml = archive.read(project_names[0]).decode("utf-8")
    return ElementTree.fromstring(xml), xml


def test_qgis_project_uses_only_postgis_vectors_and_web_basemaps() -> None:
    """Keep local files and memory layers out of the operational project."""
    root, xml = _project_xml()
    project_layers = root.find("projectlayers")
    assert project_layers is not None

    layers = project_layers.findall("maplayer")
    providers = [layer.findtext("provider") for layer in layers]
    assert providers.count("postgres") == 113
    assert providers.count("wms") == 3
    assert set(providers) == {"postgres", "wms"}

    assert ".gpkg" not in xml
    assert 'providerKey="ogr"' not in xml
    assert 'providerKey="memory"' not in xml
    assert "/Users/" not in xml
    assert "password=" not in xml.lower()


def test_qgis_postgis_layers_use_the_encrypted_loopback_connection() -> None:
    """Bind every live layer to one encrypted, read-only local tunnel configuration."""
    root, _ = _project_xml()
    project_layers = root.find("projectlayers")
    assert project_layers is not None

    postgis_layers = [
        layer
        for layer in project_layers.findall("maplayer")
        if layer.findtext("provider") == "postgres"
    ]
    sources = [layer.findtext("datasource", "") for layer in postgis_layers]
    assert all(layer.get("readOnly") == "1" for layer in postgis_layers)
    assert all("dbname='ihv-cenic'" in source for source in sources)
    assert all("host=127.0.0.1" in source for source in sources)
    assert all("port=15432" in source for source in sources)

    auth_config_ids = {
        match.group(1)
        for source in sources
        if (match := re.search(r"\bauthcfg=([A-Za-z0-9]{7})\b", source))
    }
    assert len(auth_config_ids) == 1

    table_names = {
        match.group(1)
        for source in sources
        if (match := re.search(r'table="gis"\."([^"]+)"', source))
    }
    assert table_names == EXPECTED_POSTGIS_TABLES

    table_counts = {
        table_name: sum(f'table="gis"."{table_name}"' in source for source in sources)
        for table_name in EXPECTED_POSTGIS_TABLES
    }
    assert table_counts == {
        "map_catalog_boundaries": 44,
        "map_catalog_capture_paths": 1,
        "map_catalog_datasets": 2,
        "map_catalog_gis_features": 25,
        "map_catalog_sensors": 41,
    }


def test_qgis_layer_tree_exposes_live_data_before_basemaps() -> None:
    """Preserve fine-grained live layer toggles and predictable drawing order."""
    root, _ = _project_xml()
    tree = root.find("layer-tree-group")
    assert tree is not None
    groups = tree.findall("layer-tree-group")
    assert [group.get("name") for group in groups] == [
        "IHV PostGIS",
        "Dataset Catalog",
        "Basemaps",
    ]

    ihv_groups = groups[0].findall("layer-tree-group")
    assert [group.get("name") for group in ihv_groups] == [
        "Sensors",
        "Markers",
        "Photos",
        "Blocks",
    ]
    sensors, markers, photos, blocks = ihv_groups
    sensor_groups = sensors.findall("layer-tree-group")
    assert [group.get("name") for group in sensor_groups] == list(EXPECTED_SENSOR_COUNTS)
    assert {
        group.get("name"): len(group.findall("layer-tree-layer")) for group in sensor_groups
    } == EXPECTED_SENSOR_COUNTS
    sensor_layers = sensors.findall(".//layer-tree-layer")
    assert len(sensor_layers) == 41
    assert len({layer.get("name") for layer in sensor_layers}) == 41
    assert all('sql="sensor_id" = ' in layer.get("source", "") for layer in sensor_layers)
    assert len(markers.findall("layer-tree-layer")) == 10
    assert len(photos.findall("layer-tree-layer")) == 15
    assert len(blocks.findall("layer-tree-layer")) == 39
    assert [
        layer.get("name") for layer in blocks.findall("layer-tree-layer")
    ] == EXPECTED_BLOCK_ORDER

    block_children = [child for child in blocks if child.tag.startswith("layer-tree-")]
    ugcs = block_children[-1]
    assert ugcs.tag == "layer-tree-group"
    assert ugcs.get("name") == "UGCS"
    assert [layer.get("name") for layer in ugcs.findall("layer-tree-layer")] == [
        "Big 1",
        "Big 2",
        "Big 3",
        "Big 4",
        "Ca/Cb/Cc",
    ]

    layer_order = root.find("layerorder")
    assert layer_order is not None
    ordered_ids = [layer.get("id") for layer in layer_order.findall("layer")]
    block_ids = [layer.get("id") for layer in blocks.findall("layer-tree-layer")]
    ugcs_ids = [layer.get("id") for layer in ugcs.findall("layer-tree-layer")]
    assert max(ordered_ids.index(node_id) for node_id in block_ids) < min(
        ordered_ids.index(node_id) for node_id in ugcs_ids
    )

    gps = root.find("ProjectGpsSettings")
    assert gps is not None
    assert "destinationLayerSource" not in gps.attrib
    assert "destinationLayerProvider" not in gps.attrib


def test_qgis_filtered_layers_keep_the_original_color_distinctions() -> None:
    """Prevent a single-symbol renderer from flattening the block and sensor presentation."""
    root, _ = _project_xml()
    tree = root.find("layer-tree-group")
    project_layers = root.find("projectlayers")
    assert tree is not None
    assert project_layers is not None

    ihv = next(
        group
        for group in tree.findall("layer-tree-group")
        if group.get("name") == "IHV PostGIS"
    )
    sensors = next(
        group for group in ihv.findall("layer-tree-group") if group.get("name") == "Sensors"
    )
    blocks = next(
        group for group in ihv.findall("layer-tree-group") if group.get("name") == "Blocks"
    )
    layers_by_id = {
        layer.findtext("id", ""): layer for layer in project_layers.findall("maplayer")
    }

    def renderer_colors(group: ElementTree.Element) -> set[str]:
        colors: set[str] = set()
        for tree_layer in group.findall(".//layer-tree-layer"):
            map_layer = layers_by_id[tree_layer.get("id", "")]
            color = map_layer.find('.//renderer-v2//Option[@name="color"]')
            assert color is not None
            colors.add(color.get("value", ""))
        return colors

    assert len(renderer_colors(sensors)) == 7
    assert len(renderer_colors(blocks)) >= 8


def test_qgis_live_layers_use_shared_group_label_styles() -> None:
    """Bind live label values to independently configurable group profiles."""
    root, _ = _project_xml()
    tree = root.find("layer-tree-group")
    project_layers = root.find("projectlayers")
    assert tree is not None
    assert project_layers is not None

    ihv = next(
        group
        for group in tree.findall("layer-tree-group")
        if group.get("name") == "IHV PostGIS"
    )
    sensors = next(
        group for group in ihv.findall("layer-tree-group") if group.get("name") == "Sensors"
    )
    blocks = next(
        group for group in ihv.findall("layer-tree-group") if group.get("name") == "Blocks"
    )
    ugcs = next(
        group for group in blocks.findall("layer-tree-group") if group.get("name") == "UGCS"
    )
    layers_by_id = {
        layer.findtext("id", ""): layer for layer in project_layers.findall("maplayer")
    }

    def assert_labels(
        tree_layers: list[ElementTree.Element],
        label_value: str,
        *,
        is_expression: bool,
        style_group: str,
    ) -> None:
        expected_properties = {
            property_name: f"@ihv_{style_group}_label_{variable_suffix}"
            for property_name, variable_suffix in EXPECTED_LABEL_PROPERTY_VARIABLES.items()
        }
        for tree_layer in tree_layers:
            map_layer = layers_by_id[tree_layer.get("id", "")]
            assert map_layer.get("labelsEnabled") == "1"
            text_style = map_layer.find("./labeling/settings/text-style")
            assert text_style is not None
            assert text_style.get("fieldName") == label_value
            assert text_style.get("isExpression") == ("1" if is_expression else "0")
            text_buffer = text_style.find("text-buffer")
            assert text_buffer is not None
            assert text_buffer.get("bufferDraw") == "1"
            properties = map_layer.find(
                "./labeling/settings/dd_properties/Option/Option[@name='properties']"
            )
            assert properties is not None
            expressions = {
                option.get("name", ""): option.find("./Option[@name='expression']").get(
                    "value", ""
                )
                for option in properties.findall("Option")
            }
            assert expressions == expected_properties

    assert_labels(
        sensors.findall(".//layer-tree-layer"),
        "map_get(\"record\", 'label')",
        is_expression=True,
        style_group="sensor",
    )
    assert_labels(
        blocks.findall("layer-tree-layer"),
        "boundary_name",
        is_expression=False,
        style_group="block",
    )
    assert_labels(
        ugcs.findall("layer-tree-layer"),
        "boundary_name",
        is_expression=False,
        style_group="ugcs",
    )

    variables = root.find("./properties/Variables")
    assert variables is not None
    names = [value.text for value in variables.findall("./variableNames/value")]
    values = [value.text for value in variables.findall("./variableValues/value")]
    assert dict(zip(names, values, strict=True)) == {
        f"ihv_{style_group}_label_{suffix}": value
        for style_group in ("sensor", "block", "ugcs")
        for suffix, value in EXPECTED_LABEL_STYLE_DEFAULTS.items()
    }
