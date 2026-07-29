"""Regression tests for map catalog module ownership boundaries."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path

import pytest

from map.ingestion import catalog_backends
from map.ingestion import cli as ingestion_cli
from map.ingestion import contract_validation, dataset_contracts, note_contracts, validation
from map.ingestion import store as catalog_store_module
from map.ingestion.store import CatalogStore


def test_catalog_regressions_stay_split_by_direct_owner() -> None:
    """Keep the retired mixed suite absent and each focused replacement bounded."""

    focused_modules = (
        Path("tests/test_map_ingestion_catalog_boundaries.py"),
        Path("tests/test_map_ingestion_catalog_contracts.py"),
        Path("tests/test_map_ingestion_catalog_store.py"),
        Path("tests/test_map_ingestion_catalog_cli.py"),
    )

    assert not Path("tests/test_map_ingestion_catalog.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in focused_modules
    )


def test_live_catalog_regressions_stay_split_by_direct_owner() -> None:
    """Keep the retired live-catalog suite absent and focused replacements bounded."""

    focused_modules = (
        Path("tests/test_map_ingestion_live_catalog_store.py"),
        Path("tests/test_map_ingestion_live_catalog_sources.py"),
        Path("tests/test_map_ingestion_stac_serialization.py"),
        Path("tests/test_map_ingestion_catalog_cli.py"),
    )

    assert not Path("tests/test_map_ingestion_live_catalog.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in focused_modules
    )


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
    assert not Path("map/ingestion/contracts.py").exists()
