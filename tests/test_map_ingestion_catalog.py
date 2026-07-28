"""Tests for the map-ingestion contract, catalog, and CLI flows."""

from __future__ import annotations

from argparse import Namespace
import json
from pathlib import Path

import pytest

from map.ingestion import catalog_backends
from map.ingestion import cli as ingestion_cli
from map.ingestion import contract_validation, dataset_contracts, note_contracts, validation
from map.ingestion import store as catalog_store_module
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dataset_contracts import validate_dataset_record
from map.ingestion.note_contracts import validate_note_record
from map.ingestion.pipeline import load_metadata, register_dataset, search_datasets
from map.ingestion.prefixes import dataset_storage_prefix, processed_prefix, sorted_set_prefix
from map.ingestion.store import CatalogStore
from map.ingestion.validation import ValidationError


FIXTURES = Path("map/fixtures/datasets")


def test_cli_exposes_only_entrypoint_operations() -> None:
    """The CLI owner should not re-export command implementation helpers."""

    for name in (
        "attach_asset",
        "boundary_records_from_source",
        "build_parser",
        "catalog_store_from_settings",
        "register_dataset",
        "run_asset_organize_command",
        "scan_sorted_media",
        "sensor_records_from_csv",
    ):
        assert name not in ingestion_cli.__dict__
    assert set(ingestion_cli.__all__) == {"main", "run_with_args"}


def test_catalog_backend_selection_has_a_dedicated_owner(tmp_path: Path) -> None:
    """Keep backend selection separate from the filesystem store implementation."""

    for name in ("CatalogStore", "LiveCatalogStore"):
        assert name not in catalog_backends.__dict__
    assert set(catalog_backends.__all__) == {
        "catalog_store_from_config",
        "catalog_store_from_settings",
        "live_catalog_store_from_settings",
    }
    assert catalog_store_module.__all__ == ["CatalogStore"]
    for name in ("catalog_store_from_config", "catalog_store_from_settings"):
        assert name not in catalog_store_module.__dict__

    store = catalog_backends.catalog_store_from_config(
        {"store_kind": "local", "store_root": str(tmp_path)},
        tmp_path / "default",
    )

    assert isinstance(store, CatalogStore)
    assert store.root == tmp_path
    with pytest.raises(ValueError, match="requires --store-kind live"):
        catalog_backends.live_catalog_store_from_settings(store_kind="local")


def test_live_only_cli_loaders_use_the_explicit_live_store_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep boundary and sensor commands out of generic-store capability dispatch."""

    with pytest.raises(ValueError, match="requires --store-kind live"):
        ingestion_cli.run_with_args(
            Namespace(
                command="load-boundaries",
                store_kind="local",
                source="ignored.kmz",
                boundary_type="vineyard_block",
            )
        )

    saved: list[tuple[str, dict[str, str]]] = []
    store_kinds: list[str | None] = []

    class FakeLiveStore:
        """Capture live-only loader persistence calls without PostGIS."""

        def save_boundary(self, record: dict[str, str]) -> str:
            """Record one boundary payload and return its synthetic destination."""

            saved.append(("boundary", record))
            return "live://boundary"

        def save_sensor(self, record: dict[str, str]) -> str:
            """Record one sensor payload and return its synthetic destination."""

            saved.append(("sensor", record))
            return "live://sensor"

    def live_store(*, store_kind: str | None) -> FakeLiveStore:
        """Return the fake live store while recording its requested backend."""

        store_kinds.append(store_kind)
        return FakeLiveStore()

    def unexpected_generic_store(**_kwargs: object) -> None:
        """Fail if a live-only loader returns to generic backend selection."""

        raise AssertionError("live-only loader selected a generic catalog backend")

    monkeypatch.setattr(
        ingestion_cli._catalog_backends,
        "live_catalog_store_from_settings",
        live_store,
    )
    monkeypatch.setattr(
        ingestion_cli._catalog_backends,
        "catalog_store_from_settings",
        unexpected_generic_store,
    )
    monkeypatch.setattr(
        ingestion_cli._boundaries,
        "boundary_records_from_source",
        lambda source, *, boundary_type: [{"source": source, "type": boundary_type}],
    )
    monkeypatch.setattr(
        ingestion_cli._sensors,
        "sensor_records_from_csv",
        lambda source, *, influx_source: [{"source": source, "influx": influx_source}],
    )

    boundaries = ingestion_cli.run_with_args(
        Namespace(
            command="load-boundaries",
            store_kind="live",
            source="canonical.kmz",
            boundary_type="vineyard_block",
        )
    )
    sensors = ingestion_cli.run_with_args(
        Namespace(
            command="load-sensors",
            store_kind="live",
            source="sensors.csv",
            influx_device_source="influx.csv",
        )
    )

    assert boundaries["paths"] == ["live://boundary"]
    assert sensors["paths"] == ["live://sensor"]
    assert saved == [
        ("boundary", {"source": "canonical.kmz", "type": "vineyard_block"}),
        ("sensor", {"source": "sensors.csv", "influx": "influx.csv"}),
    ]
    assert store_kinds == ["live", "live"]
    assert "hasattr" not in Path(ingestion_cli.__file__).read_text(encoding="utf-8")


def test_dataset_and_note_contracts_have_direct_owner_surfaces() -> None:
    """Keep catalog dataset and operator-note validation out of a shared facade."""

    assert set(dataset_contracts.__all__) == {
        "ALLOWED_ASSET_CLASSES",
        "ALLOWED_PROCESSING_STATES",
        "DatasetRecord",
        "normalize_source",
        "validate_dataset_record",
    }
    assert "NoteRecord" not in dataset_contracts.__dict__
    assert "validate_note_record" not in dataset_contracts.__dict__
    assert set(note_contracts.__all__) == {
        "ALLOWED_NOTE_SCOPES",
        "ALLOWED_NOTE_SEVERITIES",
        "NoteRecord",
        "validate_note_record",
    }
    assert "DatasetRecord" not in note_contracts.__dict__
    assert "validate_dataset_record" not in note_contracts.__dict__
    assert validation.__all__ == ["ValidationError", "utc_timestamp"]
    assert contract_validation.__all__ == ["validate_enum", "validate_timestamp"]
    assert not (Path("map/ingestion/contracts.py")).exists()


def test_contract_scalar_validation_has_one_direct_owner() -> None:
    """Keep shared enum and timestamp checks out of the independent record contracts."""

    contract_validation.validate_enum("scope", "point", {"point"})
    contract_validation.validate_timestamp("observed_at", "2026-07-28T12:34:56Z")

    with pytest.raises(ValidationError, match="scope must be one of: point"):
        contract_validation.validate_enum("scope", "area", {"point"})
    with pytest.raises(ValidationError, match="observed_at must be an ISO-8601 timestamp"):
        contract_validation.validate_timestamp("observed_at", "not-a-timestamp")

    for source_path in (
        "map/ingestion/dataset_contracts.py",
        "map/ingestion/note_contracts.py",
    ):
        source = Path(source_path).read_text(encoding="utf-8")
        assert "def _validate_enum" not in source
        assert "def _validate_timestamp" not in source


def test_i360_source_alias_stays_absent_from_map_policy_owners() -> None:
    """Only the canonical I360 token should activate map-specific source policy."""

    assert dataset_contracts.normalize_source("I360") == "i360"
    assert dataset_contracts.normalize_source("Insta360") == "insta360"
    source_paths = (
        "map/ingestion/dataset_contracts.py",
        "map/ingestion/i360_embedded_metadata.py",
        "map/ingestion/spatial_route_boundaries.py",
        "map/ingestion/unsorted_intake_extracted_metadata.py",
        "map/ingestion/unsorted_intake_set_record_analysis.py",
        "map/ingestion/review_table_split_rows.py",
        "map/ingestion/split_candidates.py",
    )
    for source_path in source_paths:
        assert "insta360" not in Path(source_path).read_text(encoding="utf-8")


def test_validate_dataset_record_and_prefixes() -> None:
    """Validate a fixture and derive the expected IHV S3 prefixes."""

    record = validate_dataset_record(load_metadata(FIXTURES / "i360_h4_20260107.json"))

    assert record.dataset_id == "i360-20260107-h4-vid-022"
    assert record.data["processed_date"] == record.data["updated_at"]
    assert dataset_storage_prefix(record) == (
        "IHV/SORTED/BLOCKS/H4/2026-01-07/I360/VID_20260107_120100_00_022/"
    )
    assert sorted_set_prefix("P", "2026-03-18", "M3M", "flight-001") == (
        "IHV/SORTED/BLOCKS/P/2026-03-18/M3M/flight-001/"
    )
    assert sorted_set_prefix("Cd", "2025-12-17", "m3m", "sparse/0") == (
        "IHV/SORTED/BLOCKS/Cd/2025-12-17/m3m/sparse/0/"
    )
    assert processed_prefix("P", "2026-03-18", "M3M", "ndvi") == (
        "IHV/SORTED/BLOCKS/P/2026-03-18/M3M/ndvi/"
    )


def test_all_map_dataset_fixtures_match_contract() -> None:
    """Keep development fixtures aligned with the documented dataset contract."""

    fixture_paths = sorted(FIXTURES.glob("*.json"))

    assert fixture_paths
    for fixture_path in fixture_paths:
        assert validate_dataset_record(load_metadata(fixture_path)).dataset_id


def test_validate_dataset_record_rejects_unknown_asset_class() -> None:
    """Reject metadata that falls outside the declared map data contract."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["asset_class"] = "unknown"

    with pytest.raises(ValidationError, match="asset_class must be one of"):
        validate_dataset_record(payload)


def test_validate_note_record_supports_point_area_and_global_scopes() -> None:
    """Notes have first-class point, area, and global schema validation."""

    point = validate_note_record(
        {
            "note_id": "note-point-001",
            "scope": "point",
            "text": "Standing water near row edge.",
            "observed_at": "2026-03-18T10:00:00Z",
            "author": "field-team",
            "geometry": {"type": "Point", "coordinates": [-122.9, 38.45]},
            "category": "irrigation",
            "severity": "medium",
            "media_uris": ["s3://ihv-cenic/notes/photo.jpg"],
        }
    )
    area = validate_note_record(
        {
            "note_id": "note-area-001",
            "scope": "area",
            "text": "Sparse canopy section.",
            "observed_at": "2026-03-18T11:00:00Z",
            "author": "field-team",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[-122.9, 38.45], [-122.89, 38.45], [-122.9, 38.46]]],
            },
        }
    )
    global_note = validate_note_record(
        {
            "note_id": "note-global-001",
            "scope": "global",
            "text": "Wind advisory affected drone captures.",
            "observed_at": "2026-03-18T12:00:00Z",
            "author": "operator",
        }
    )

    assert point.scope == "point"
    assert point.data["search_text"] == "Standing water near row edge. irrigation field-team"
    assert area.data["severity"] == "info"
    assert global_note.data["media_uris"] == []


def test_validate_note_record_requires_scope_appropriate_geometry() -> None:
    """Point and area notes require matching GeoJSON geometry types."""

    with pytest.raises(ValidationError, match="point notes require Point geometry"):
        validate_note_record(
            {
                "note_id": "note-bad-001",
                "scope": "point",
                "text": "Bad point.",
                "observed_at": "2026-03-18T10:00:00Z",
                "author": "field-team",
                "geometry": {"type": "Polygon", "coordinates": []},
            }
        )


def test_register_dataset_writes_catalog_log_and_review_queue(tmp_path: Path) -> None:
    """Registering a review-needed fixture writes catalog, log, and review records."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(
        load_metadata(FIXTURES / "needs_review_unknown_block.json"),
        store,
    )

    catalog_path = tmp_path / "catalog" / "datasets" / f"{record.dataset_id}.json"
    review_path = tmp_path / "review_queue" / f"{record.dataset_id}.json"

    assert catalog_path.exists()
    assert review_path.exists()
    assert (tmp_path / "logs" / "catalog_audit.jsonl").exists()
    assert (
        tmp_path / "catalog" / "history" / "dataset" / "drone-video-20260320-unknown.jsonl"
    ).exists()
    assert (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-drone-rgb-video"
        / f"{record.dataset_id}.json"
    ).exists()
    assert json.loads(review_path.read_text(encoding="utf-8"))["reasons"] == [
        "processing_state is needs_review",
        "missing block_id for spatial media",
        "missing bbox for spatial media",
        "review_notes present",
    ]
    assert "review_queued" in (tmp_path / "logs" / "ingestion_events.jsonl").read_text(
        encoding="utf-8"
    )
    audit_events = [
        json.loads(line)
        for line in (tmp_path / "logs" / "catalog_audit.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert audit_events[0]["action"] == "dataset_registered"
    assert audit_events[0]["previous_state"] is None
    assert audit_events[0]["record_type"] == "dataset"
    assert audit_events[0]["source"] == "local_catalog_store"


def test_register_dataset_writes_stac_collections_and_item(tmp_path: Path) -> None:
    """Registering a valid fixture creates local STAC collection and item JSON."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)

    collection_path = tmp_path / "catalog" / "stac" / "collections" / "ihv-i360-row-video.json"
    item_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-i360-row-video"
        / "i360-20260107-h4-vid-022.json"
    )
    item = json.loads(item_path.read_text(encoding="utf-8"))

    assert collection_path.exists()
    assert record.data["stac_collection_id"] == "ihv-i360-row-video"
    assert record.data["stac_item_id"] == "i360-20260107-h4-vid-022"
    assert item["type"] == "Feature"
    assert item["collection"] == "ihv-i360-row-video"
    assert item["bbox"] == [-122.906, 38.45, -122.899, 38.456]
    assert item["geometry"]["type"] == "Polygon"
    assert item["properties"]["ihv:block_id"] == "H4"


def test_register_sensor_dataset_writes_stac_point_geometry(tmp_path: Path) -> None:
    """Sensor time-series references keep their point geometry in STAC."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "sensor_b_north_202604.json"), store)

    item_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-sensor-timeseries"
        / "sensor-timeseries-b-north-202604.json"
    )
    item = json.loads(item_path.read_text(encoding="utf-8"))

    assert item["bbox"] == [
        -122.894511299,
        38.461896796,
        -122.894511299,
        38.461896796,
    ]
    assert item["geometry"] == {
        "type": "Point",
        "coordinates": [-122.894511299, 38.461896796],
    }


def test_search_datasets_filters_by_space_time_and_modality(tmp_path: Path) -> None:
    """Local catalog search supports the same core filters planned for stac-fastapi."""

    store = CatalogStore.from_path(tmp_path)
    for fixture_name in (
        "i360_h4_20260107.json",
        "drone_rgb_p_20260318.json",
        "sensor_b_north_202604.json",
    ):
        register_dataset(load_metadata(FIXTURES / fixture_name), store)

    result = search_datasets(
        store,
        {
            "block_id": "P",
            "start_time": "2026-03-18T00:00:00Z",
            "end_time": "2026-03-18T23:59:59Z",
            "modality": "rgb",
            "processing_state": "registered",
        },
    )

    assert result["numberMatched"] == 1
    assert result["features"][0]["id"] == "drone-rgb-20260318-p"
    assert result["query"] == {
        "start_time": "2026-03-18T00:00:00Z",
        "end_time": "2026-03-18T23:59:59Z",
        "block_id": "P",
        "modality": "rgb",
        "processing_state": "registered",
    }


def test_search_datasets_filters_by_bbox(tmp_path: Path) -> None:
    """Bounding-box catalog searches only return records with intersecting extents."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)
    register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)

    result = search_datasets(store, {"bbox": [-122.912, 38.439, -122.908, 38.451]})

    assert result["numberMatched"] == 1
    assert result["features"][0]["id"] == "drone-rgb-20260318-p"


def test_search_datasets_rejects_inverted_bbox(tmp_path: Path) -> None:
    """Catalog search keeps rejecting invalid bbox bounds after helper consolidation."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)

    with pytest.raises(
        ValidationError,
        match="bbox min values must be less than or equal to max values",
    ):
        search_datasets(store, {"bbox": [-122.899, 38.456, -122.906, 38.45]})


def test_cli_register_process_publish_roundtrip(tmp_path: Path) -> None:
    """Exercise the CLI-equivalent register, assets, process, and publish commands."""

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
    assert product["asset_uri"] == "IHV/SORTED/BLOCKS/P/2026-03-18/M3M/ndvi/"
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
