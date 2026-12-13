"""Tests for map catalog command-line workflows and live-loader options."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.commands.cli import main as ingestion_main
from ingestion.commands.cli_parser import build_parser


FIXTURES = Path("map/fixtures/datasets")


def test_load_sensors_parser_accepts_influx_device_source() -> None:
    """The sensor loader CLI exposes the Influx device inventory source."""

    args = build_parser().parse_args(
        [
            "load-sensors",
            "--source",
            "gis/data/IHV Sensors.csv",
            "--influx-device-source",
            "metadata/influxdb device query.csv",
        ]
    )

    assert args.influx_device_source == "metadata/influxdb device query.csv"


def test_migrate_gis_reference_parser_accepts_archive_identity() -> None:
    """The complete GIS migration exposes source and stable archive identity."""

    args = build_parser().parse_args(
        [
            "migrate-gis-reference",
            "--source",
            "GIS/archive.kmz",
            "--archive-id",
            "ihv-snapshot",
        ]
    )

    assert args.source == "GIS/archive.kmz"
    assert args.archive_id == "ihv-snapshot"


def test_load_boundaries_parser_does_not_allow_one_type_for_every_polygon() -> None:
    """Boundary typing is derived per feature rather than supplied as a global override."""

    with pytest.raises(SystemExit):
        build_parser().parse_args(
            [
                "load-boundaries",
                "--source",
                "gis/maps/IHV-2026-06-24.kmz",
                "--boundary-type",
                "vineyard_block",
            ]
        )


def test_cli_register_process_publish_roundtrip(tmp_path: Path) -> None:
    """Exercise the register, assets, process, and publish commands end to end."""

    store_root = str(tmp_path)
    fixture = str(FIXTURES / "drone_rgb_p_20260318.json")

    assert ingestion_main(["--store-root", store_root, "register", fixture]) == 0
    assert (
        ingestion_main(
            [
                "--store-root",
                store_root,
                "assets",
                "drone-rgb-20260318-p",
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/P/2026-03-18/M3M/raw/",
                "--role",
                "source",
            ]
        )
        == 0
    )
    assert (
        ingestion_main(["--store-root", store_root, "process", "drone-rgb-20260318-p", "ndvi"])
        == 0
    )
    assert ingestion_main(["--store-root", store_root, "publish", "drone-rgb-20260318-p"]) == 0

    published = json.loads(
        (tmp_path / "catalog" / "datasets" / "drone-rgb-20260318-p.json").read_text(
            encoding="utf-8"
        )
    )
    product = json.loads(
        (tmp_path / "catalog" / "products" / "drone-rgb-20260318-p" / "ndvi.json").read_text(
            encoding="utf-8"
        )
    )

    assert published["processing_state"] == "published"
    assert published["processed_date"] == published["updated_at"]
    assert (
        product["asset_uri"]
        == "IHV/PUBLISHED/BLOCKS/P/2026-03-18/M3M/m3m-flight-20260318-p/derivatives/ndvi/"
    )
    stac_item = json.loads(
        (
            tmp_path
            / "catalog"
            / "stac"
            / "items"
            / "ihv-drone-rgb-imagery"
            / "drone-rgb-20260318-p.json"
        ).read_text(encoding="utf-8")
    )
    assert stac_item["properties"]["ihv:processing_state"] == "published"
    assert stac_item["properties"]["ihv:processed_date"] == published["processed_date"]
    assert stac_item["assets"]["ndvi"]["roles"] == ["derived"]

    history_events = [
        json.loads(line)
        for line in (
            tmp_path / "catalog" / "history" / "dataset" / "drone-rgb-20260318-p.jsonl"
        )
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [event["action"] for event in history_events] == [
        "dataset_registered",
        "dataset_updated",
        "dataset_updated",
        "dataset_published",
    ]
    assert history_events[-1]["previous_state"]["processing_state"] == "derived"
    assert history_events[-1]["new_state"]["processing_state"] == "published"

    stac_history = (
        tmp_path / "catalog" / "history" / "stac_item" / "drone-rgb-20260318-p.jsonl"
    )
    assert stac_history.exists()


def test_cli_search_returns_feature_collection(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI can query registered datasets before frontend wiring exists."""

    store_root = str(tmp_path)
    fixture = str(FIXTURES / "sensor_b_north_202604.json")

    assert ingestion_main(["--store-root", store_root, "register", fixture]) == 0
    capsys.readouterr()
    assert (
        ingestion_main(
            [
                "--store-root",
                store_root,
                "search",
                "--block-id",
                "B North",
                "--modality",
                "sensor",
            ]
        )
        == 0
    )

    output = json.loads(capsys.readouterr().out)
    assert output["type"] == "FeatureCollection"
    assert output["features"][0]["id"] == "sensor-timeseries-b-north-202604"
