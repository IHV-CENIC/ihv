"""Static boundary and sensor GeoJSON export ownership and serialized output."""

from __future__ import annotations

from pathlib import Path

import pytest

from common.io.json_helpers import write_json
from map.scripts import export_boundary_geojson, export_sensor_geojson, frontend_geojson


def test_static_geojson_exporters_share_collection_and_write_owners(tmp_path: Path) -> None:
    """Keep extent aggregation and canonical JSON persistence on direct shared owners."""

    first = {"type": "Feature", "id": "first"}
    second = {"type": "Feature", "id": "second"}
    payload = frontend_geojson.build_feature_collection(
        [
            (first, (-121.9, 38.4, -121.7, 38.6)),
            (second, (-122.1, 38.3, -121.8, 38.7)),
        ]
    )
    output = tmp_path / "nested" / "features.geojson"
    write_json(output, payload, create_parents=True, compact=True)

    assert payload == {
        "type": "FeatureCollection",
        "bbox": [-122.1, 38.3, -121.7, 38.7],
        "features": [first, second],
    }
    assert output.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","bbox":[-122.1,38.3,-121.7,38.7],'
        '"features":[{"type":"Feature","id":"first"},'
        '{"type":"Feature","id":"second"}]}\n'
    )
    for exporter in (export_boundary_geojson, export_sensor_geojson):
        assert not hasattr(exporter, "_collection")
        assert exporter.write_json is write_json
    assert not hasattr(frontend_geojson, "write_feature_collection")
    assert frontend_geojson.__all__ == ["build_feature_collection"]

    with pytest.raises(ValueError):
        frontend_geojson.build_feature_collection([])


def test_boundary_geojson_exporter_writes_compact_collection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep the boundary command on the shared compact JSON writer contract."""
    output = tmp_path / "nested" / "boundaries.geojson"
    monkeypatch.setattr(
        export_boundary_geojson,
        "load_postgis_boundary_records",
        lambda: [
            {
                "boundary_id": "block-a",
                "boundary_name": "A",
                "boundary_type": "vineyard_block",
                "bbox": [-122.1, 38.3, -121.8, 38.7],
                "geometry": {"type": "Polygon", "coordinates": []},
            }
        ],
    )
    monkeypatch.setattr(
        "sys.argv",
        ["export_boundary_geojson", "--output", str(output)],
    )

    export_boundary_geojson.main()

    assert output.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","bbox":[-122.1,38.3,-121.8,38.7],'
        '"features":[{"type":"Feature","id":"block-a",'
        '"bbox":[-122.1,38.3,-121.8,38.7],"properties":{"boundary_id":"block-a",'
        '"boundary_name":"A","boundary_type":"vineyard_block"},'
        '"geometry":{"type":"Polygon","coordinates":[]}}]}\n'
    )
    assert capsys.readouterr().out == f"wrote 1 boundaries to {output}\n"


def test_sensor_geojson_exporter_writes_compact_collection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep the sensor command on the shared compact JSON writer contract."""
    output = tmp_path / "nested" / "sensors.geojson"
    monkeypatch.setattr(
        export_sensor_geojson,
        "sensor_records_from_csv",
        lambda *_args, **_kwargs: [
            {
                "sensor_id": "sensor-1",
                "sensor_name": "Sensor 1",
                "block_id": "block-a",
                "label": "Sensor 1",
                "description": "Probe",
                "influx_device_id": None,
                "geometry": {"type": "Point", "coordinates": [-122.0, 38.5]},
            }
        ],
    )
    monkeypatch.setattr(
        "sys.argv",
        ["export_sensor_geojson", "--output", str(output)],
    )

    export_sensor_geojson.main()

    assert output.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","bbox":[-122.0,38.5,-122.0,38.5],'
        '"features":[{"type":"Feature","id":"sensor-1",'
        '"properties":{"sensor_id":"sensor-1","sensor_name":"Sensor 1",'
        '"block_id":"block-a","label":"Sensor 1","description":"Probe",'
        '"influx_device_id":null},"geometry":{"type":"Point",'
        '"coordinates":[-122.0,38.5]}}]}\n'
    )
    assert capsys.readouterr().out == f"wrote 1 sensors to {output}\n"
