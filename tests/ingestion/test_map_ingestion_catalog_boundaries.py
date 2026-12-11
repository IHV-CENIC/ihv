"""Regression tests for map catalog module ownership boundaries."""

from __future__ import annotations

from argparse import Namespace
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from dataclasses import replace
from ingestion.commands import cli_command_registry

import pytest

from ingestion.catalog import catalog_backends
from ingestion.catalog import catalog_audit
from ingestion.catalog import local_catalog_dataset_queries
from ingestion.catalog import local_catalog_dataset_writes
from ingestion.catalog import local_catalog_layout
from ingestion.catalog import local_catalog_related_record_queries
from ingestion.catalog import local_catalog_related_record_writes
from ingestion.catalog import local_catalog_stac
from ingestion.contracts import related_record_contracts
from ingestion.commands import cli_reference_commands
from ingestion.commands import cli_commands
from ingestion.contracts import contract_validation
from ingestion.catalog import dataset_contracts
from ingestion.catalog import dataset_review_policy
from ingestion.contracts import note_contracts
from ingestion.contracts import source_normalization
from ingestion.contracts import validation
from ingestion.catalog import store as catalog_store_module
from ingestion.catalog.live_catalog import LiveCatalogStore
from ingestion.catalog.store import CatalogStore


def test_catalog_regressions_stay_split_by_direct_owner() -> None:
    """Keep the retired mixed suite absent and each focused replacement bounded."""

    focused_modules = (
        Path("tests/ingestion/test_map_ingestion_catalog_boundaries.py"),
        Path("tests/ingestion/test_map_ingestion_catalog_contracts.py"),
        Path("tests/ingestion/test_map_ingestion_catalog_store.py"),
        Path("tests/ingestion/test_map_ingestion_catalog_cli.py"),
        Path("tests/ingestion/test_map_ingestion_cli_owners.py"),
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
        Path("tests/ingestion/test_map_ingestion_live_catalog_store.py"),
        Path("tests/ingestion/test_map_ingestion_live_catalog_sources.py"),
        Path("tests/ingestion/test_map_ingestion_stac_items.py"),
        Path("tests/ingestion/test_map_ingestion_catalog_cli.py"),
    )

    assert not Path("tests/test_map_ingestion_live_catalog.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in focused_modules
    )


def test_command_dispatch_preserves_catalog_initialization_boundaries(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep early commands store-free and initialize the catalog before later groups."""

    catalog_selections: list[tuple[str | None, object]] = []
    store = object()

    def catalog_store_from_settings(
        *,
        store_kind: str | None,
        store_root: object,
    ) -> object:
        """Record one generic catalog selection and return the sentinel store."""

        catalog_selections.append((store_kind, store_root))
        return store

    monkeypatch.setattr(
        cli_commands._catalog_backends,
        "catalog_store_from_settings",
        catalog_store_from_settings,
    )
    monkeypatch.setitem(
        cli_command_registry.COMMANDS,
        "i360-stitch-jobs",
        replace(
            cli_command_registry.COMMANDS["i360-stitch-jobs"],
            run=lambda _args: {"phase": "early"},
        ),
    )
    monkeypatch.setitem(
        cli_command_registry.COMMANDS,
        "scan-s3",
        replace(
            cli_command_registry.COMMANDS["scan-s3"],
            run=lambda _args: {"phase": "post-catalog"},
        ),
    )
    monkeypatch.setitem(
        cli_command_registry.COMMANDS,
        "register",
        replace(
            cli_command_registry.COMMANDS["register"],
            run=lambda _args, selected_store: {
                "phase": "catalog",
                "selected_store": selected_store is store,
            },
        ),
    )

    assert cli_commands.run_command(Namespace(command="i360-stitch-jobs")) == {
        "phase": "early"
    }
    assert catalog_selections == []
    assert cli_commands.run_command(
        Namespace(command="scan-s3", store_kind="local", store_root=tmp_path)
    ) == {"phase": "post-catalog"}
    assert cli_commands.run_command(
        Namespace(command="register", store_kind="live", store_root=tmp_path)
    ) == {"phase": "catalog", "selected_store": True}
    assert catalog_selections == [
        ("local", tmp_path),
        ("live", tmp_path),
    ]


def test_catalog_backend_selection_has_a_dedicated_owner(tmp_path: Path) -> None:
    """Keep backend selection separate from the filesystem store implementation."""

    for name in ("CatalogStore", "LiveCatalogStore"):
        assert name not in catalog_backends.__dict__
    assert set(catalog_backends.__all__) == {
        "CatalogBackend",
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


def test_catalog_composition_roots_expose_only_direct_persistence_components() -> None:
    """Prevent the retired aggregate catalog method surface from returning."""

    aggregate_methods = {
        "save_dataset",
        "update_dataset",
        "load_dataset",
        "list_datasets",
        "save_asset",
        "load_assets",
        "save_product",
        "load_products",
        "save_stac_collections",
        "save_stac_item",
        "write_event",
        "write_audit_record",
    }
    assert aggregate_methods.isdisjoint(CatalogStore.__dict__)
    assert aggregate_methods.isdisjoint(LiveCatalogStore.__dict__)
    assert "datasets" not in CatalogStore.__dict__
    assert "datasets" not in LiveCatalogStore.__dict__
    assert "related_records" not in CatalogStore.__dict__
    assert "related_records" not in LiveCatalogStore.__dict__
    assert local_catalog_dataset_queries.__all__ == ["LocalDatasetQuery"]
    assert local_catalog_dataset_writes.__all__ == ["LocalDatasetWriter"]
    assert local_catalog_related_record_queries.__all__ == ["LocalRelatedRecordQuery"]
    assert local_catalog_related_record_writes.__all__ == ["LocalRelatedRecordWriter"]
    assert local_catalog_stac.__all__ == ["LocalStacCatalog"]
    assert set(catalog_audit.__all__) == {
        "LocalCatalogAudit",
        "catalog_change_source",
    }
    assert not Path("ingestion/local_catalog_records.py").exists()
    assert not Path("ingestion/local_catalog_related_records.py").exists()
    assert not Path("ingestion/store_support.py").exists()


def test_related_record_owners_have_direct_surfaces() -> None:
    """Keep related-record reads separate from audited mutations in both backends."""

    live_queries = import_module("ingestion.catalog.live_catalog_related_record_queries")
    live_writes = import_module("ingestion.catalog.live_catalog_related_record_writes")

    assert find_spec("ingestion.live_catalog_related_records") is None
    assert live_queries.__all__ == ["LiveRelatedRecordQuery"]
    assert live_writes.__all__ == ["LiveRelatedRecordWriter"]
    assert related_record_contracts.__all__ == [
        "RelatedRecordKind",
        "RelatedRecordSpec",
        "related_record_spec",
    ]
    assert related_record_contracts.related_record_spec("asset").identifier_field == "asset_id"
    assert (
        related_record_contracts.related_record_spec("product").identifier_field
        == "product_name"
    )
    with pytest.raises(ValueError, match="unsupported related-record kind: observation"):
        related_record_contracts.related_record_spec("observation")  # type: ignore[arg-type]

    query_owners = (
        local_catalog_related_record_queries.LocalRelatedRecordQuery,
        live_queries.LiveRelatedRecordQuery,
    )
    writer_owners = (
        local_catalog_related_record_writes.LocalRelatedRecordWriter,
        live_writes.LiveRelatedRecordWriter,
    )
    for owner in query_owners:
        assert "load" in owner.__dict__
        assert {"load_assets", "load_products"}.isdisjoint(owner.__dict__)
    for owner in writer_owners:
        assert "save" in owner.__dict__
        assert {"save_asset", "save_product"}.isdisjoint(owner.__dict__)

    for name in (
        "load_related_records",
        "previous_record",
        "write_audit",
        "json_adapter",
        "load_live_assets",
        "load_live_products",
        "save_live_asset",
        "save_live_product",
        "_LiveRelatedRecordWrite",
        "_save_live_asset",
        "_save_live_product",
        "_save_live_related_record",
    ):
        assert not hasattr(live_queries, name)
        assert not hasattr(live_writes, name)


def test_live_only_cli_loaders_use_the_explicit_live_store_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep boundary and sensor commands out of generic-store capability dispatch."""

    with pytest.raises(ValueError, match="requires --store-kind live"):
        cli_commands.run_command(
            Namespace(
                command="load-boundaries",
                store_kind="local",
                source="ignored.kmz",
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

        def reconcile_boundary_taxonomy(
            self,
            records: list[dict[str, str]],
        ) -> list[str]:
            """Record that typed boundaries reached the reconciliation gate."""

            assert records == [
                {
                    "source": "canonical.kmz",
                    "boundary_type": "vineyard_block",
                }
            ]
            return ["vineyard_block:old-route"]

        def save_sensor(self, record: dict[str, str]) -> str:
            """Record one sensor payload and return its synthetic destination."""

            saved.append(("sensor", record))
            return "live://sensor"

        @property
        def gis_reference(self) -> "FakeLiveStore":
            """Return the fake archive persistence component."""

            return self

        def save(self, record: object) -> str:
            """Record one GIS archive payload and return its synthetic destination."""

            saved.append(("gis_reference", {"record": str(record)}))
            return "live://gis-reference"

    def live_store(*, store_kind: str | None) -> FakeLiveStore:
        """Return the fake live store while recording its requested backend."""

        store_kinds.append(store_kind)
        return FakeLiveStore()

    def unexpected_generic_store(**_kwargs: object) -> None:
        """Fail if a live-only loader returns to generic backend selection."""

        raise AssertionError("live-only loader selected a generic catalog backend")

    monkeypatch.setattr(
        cli_reference_commands._catalog_backends,
        "live_catalog_store_from_settings",
        live_store,
    )
    monkeypatch.setattr(
        cli_commands._catalog_backends,
        "catalog_store_from_settings",
        unexpected_generic_store,
    )
    monkeypatch.setattr(
        cli_reference_commands._boundaries,
        "boundary_records_from_source",
        lambda source: [
            {
                "source": source,
                "boundary_type": "vineyard_block",
            }
        ],
    )
    monkeypatch.setattr(
        cli_reference_commands._sensors,
        "sensor_records_from_csv",
        lambda source, *, influx_source: [{"source": source, "influx": influx_source}],
    )
    archive = object()
    monkeypatch.setattr(
        cli_reference_commands._gis_reference_archive,
        "build_gis_reference_archive",
        lambda source, *, archive_id: archive,
    )
    monkeypatch.setattr(
        cli_reference_commands._gis_reference_archive,
        "archive_summary",
        lambda value: {"archive_id": "ihv"} if value is archive else {},
    )

    boundaries = cli_commands.run_command(
        Namespace(
            command="load-boundaries",
            store_kind="live",
            source="canonical.kmz",
        )
    )
    sensors = cli_commands.run_command(
        Namespace(
            command="load-sensors",
            store_kind="live",
            source="sensors.csv",
            influx_device_source="influx.csv",
        )
    )
    gis_reference = cli_commands.run_command(
        Namespace(
            command="migrate-gis-reference",
            store_kind="live",
            source="canonical.kmz",
            archive_id="ihv",
        )
    )

    assert boundaries["paths"] == ["live://boundary"]
    assert boundaries["removed_misclassified_boundary_ids"] == ["vineyard_block:old-route"]
    assert sensors["paths"] == ["live://sensor"]
    assert gis_reference == {"archive_id": "ihv", "path": "live://gis-reference"}
    assert saved == [
        (
            "boundary",
            {"source": "canonical.kmz", "boundary_type": "vineyard_block"},
        ),
        ("sensor", {"source": "sensors.csv", "influx": "influx.csv"}),
        ("gis_reference", {"record": str(archive)}),
    ]
    assert store_kinds == ["live", "live", "live"]
    assert "hasattr" not in Path(cli_commands.__file__).read_text(encoding="utf-8")


def test_dataset_and_note_contracts_have_direct_owner_surfaces() -> None:
    """Keep catalog dataset and operator-note validation out of a shared facade."""

    assert set(dataset_contracts.__all__) == {
        "ALLOWED_ASSET_CLASSES",
        "ALLOWED_PROCESSING_STATES",
        "DatasetRecord",
        "validate_dataset_record",
    }
    assert dataset_review_policy.__all__ == ["dataset_review_reasons"]
    assert source_normalization.__all__ == ["normalize_source"]
    assert "dataset_review_reasons" not in dataset_contracts.__dict__
    assert "normalize_source" not in dataset_contracts.__dict__
    assert "DatasetRecord" not in dataset_review_policy.__dict__
    assert "DatasetRecord" not in source_normalization.__dict__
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
    assert validation.__all__ == ["ValidationError"]
    assert contract_validation.__all__ == [
        "validate_enum",
        "validate_required_fields",
        "validate_timestamp",
    ]
    assert not Path("ingestion/contracts.py").exists()


def test_local_catalog_directory_layout_has_exactly_one_declaration() -> None:
    """Keep the on-disk record layout in one owner so reads and writes cannot diverge."""

    assert local_catalog_layout.__all__ == ["LocalCatalogLayout"]

    layout = local_catalog_layout.LocalCatalogLayout(Path("/catalog-root"))
    assert layout.datasets_dir == Path("/catalog-root/catalog/datasets")
    assert layout.review_dir == Path("/catalog-root/review_queue")
    assert layout.related_records_dir(kind="asset") == Path("/catalog-root/catalog/assets")
    assert layout.related_records_dir(kind="product") == Path("/catalog-root/catalog/products")
    assert layout.stac_collections_dir == Path("/catalog-root/catalog/stac/collections")
    assert layout.stac_items_dir == Path("/catalog-root/catalog/stac/items")
    assert layout.history_dir == Path("/catalog-root/catalog/history")
    assert layout.event_log_path == Path("/catalog-root/logs/ingestion_events.jsonl")
    assert layout.audit_log_path == Path("/catalog-root/logs/catalog_audit.jsonl")

    # Any other module spelling these out again reintroduces the divergence this owner removed.
    declaring_sources = sorted(
        source.name
        for source in Path("ingestion").rglob("*.py")
        if '"catalog" / "' in source.read_text(encoding="utf-8")
        or '/ "review_queue"' in source.read_text(encoding="utf-8")
        or '"logs" / "' in source.read_text(encoding="utf-8")
    )
    assert declaring_sources == ["local_catalog_layout.py"]


def test_local_catalog_components_share_one_layout_instance() -> None:
    """Every filesystem component resolves paths through the store's single layout."""

    store = CatalogStore.from_path("/catalog-root")

    assert store.layout == local_catalog_layout.LocalCatalogLayout(Path("/catalog-root"))
    for component in (
        store.audit,
        store.dataset_queries,
        store.dataset_writes,
        store.related_record_queries,
        store.related_record_writes,
        store.stac,
    ):
        assert component.layout == store.layout
