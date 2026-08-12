"""Regression tests for map catalog module ownership boundaries."""

from __future__ import annotations

from argparse import Namespace
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

import pytest

from map.ingestion import catalog_backends
from map.ingestion import (
    catalog_audit,
    local_catalog_dataset_queries,
    local_catalog_dataset_writes,
    local_catalog_related_record_queries,
    local_catalog_related_record_writes,
    local_catalog_stac,
)
from map.ingestion import cli as ingestion_cli
from map.ingestion import (
    cli_catalog_commands,
    cli_derivative_commands,
    cli_intake_workflow_commands,
    cli_reference_commands,
    cli_sorted_media_commands,
    cli_unsorted_intake_commands,
)
from map.ingestion import cli_commands
from map.ingestion import cli_output, cli_parser
from map.ingestion import (
    contract_validation,
    dataset_contracts,
    dataset_review_policy,
    note_contracts,
    source_normalization,
    validation,
)
from map.ingestion import store as catalog_store_module
from map.ingestion.live_catalog import LiveCatalogStore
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
    """Keep process entry and command dispatch on their direct owner modules."""

    for name in (
        "attach_asset",
        "boundary_records_from_source",
        "build_parser",
        "catalog_store_from_settings",
        "register_dataset",
        "run_command",
        "run_with_args",
        "run_asset_organize_command",
        "scan_sorted_media",
        "sensor_records_from_csv",
    ):
        assert name not in ingestion_cli.__dict__
    assert ingestion_cli.__all__ == ["main"]
    assert cli_commands.__all__ == ["run_command"]
    assert "run_with_args" not in cli_commands.__dict__


def test_command_registry_covers_every_ingestion_subcommand_once() -> None:
    """Protect direct parser and dispatcher ownership for every CLI command."""

    command_groups = (
        cli_commands._EARLY_COMMANDS,
        cli_commands._LIVE_SOURCE_COMMANDS,
        cli_commands._CATALOG_COMMANDS,
        cli_commands._POST_CATALOG_COMMANDS,
    )
    registered_commands = set().union(*(set(group) for group in command_groups))
    parser_groups = (
        cli_catalog_commands.COMMAND_PARSERS,
        cli_sorted_media_commands.COMMAND_PARSERS,
        cli_unsorted_intake_commands.COMMAND_PARSERS,
        cli_intake_workflow_commands.COMMAND_PARSERS,
        cli_derivative_commands.COMMAND_PARSERS,
        cli_reference_commands.COMMAND_PARSERS,
    )
    parser_commands = set().union(*(set(group) for group in parser_groups))

    assert sum(len(group) for group in command_groups) == len(registered_commands)
    assert sum(len(group) for group in parser_groups) == len(parser_commands)
    assert registered_commands == {
        "asset-organize",
        "assets",
        "derivative-plan",
        "i360-stitch-jobs",
        "ingest-sorted-s3",
        "load-boundaries",
        "load-sensors",
        "migrate-gis-reference",
        "metadata-report",
        "process",
        "publish",
        "publish-report",
        "register",
        "scan-s3",
        "search",
        "sorting-approval-plan",
        "spatial-classify",
        "stac-register",
        "storage-locations",
        "unsorted-intake",
    }
    assert parser_commands == registered_commands
    assert cli_parser.__all__ == ["build_parser"]
    assert cli_output.__all__ == ["json_command_result", "report_command_result"]
    assert cli_catalog_commands.__all__ == ["CATALOG_COMMANDS", "COMMAND_PARSERS"]
    assert cli_reference_commands.__all__ == ["COMMAND_PARSERS", "LIVE_SOURCE_COMMANDS"]
    direct_intake_owners = (
        (cli_sorted_media_commands, {"metadata-report", "scan-s3"}),
        (cli_unsorted_intake_commands, {"unsorted-intake"}),
        (
            cli_intake_workflow_commands,
            {
                "asset-organize",
                "sorting-approval-plan",
                "spatial-classify",
                "storage-locations",
            },
        ),
    )
    for owner, expected_commands in direct_intake_owners:
        assert owner.__all__ == ["COMMAND_PARSERS", "POST_CATALOG_COMMANDS"]
        assert set(owner.COMMAND_PARSERS) == expected_commands
        assert set(owner.POST_CATALOG_COMMANDS) == expected_commands
        assert all(name not in owner.__dict__ for name in ("Any", "Callable", "argparse"))
    assert "LIVE_SOURCE_COMMANDS" not in cli_catalog_commands.__dict__
    assert not Path("map/ingestion/cli_intake_commands.py").exists()
    assert not Path("map/ingestion/cli_report_commands.py").exists()
    cli_source = Path(ingestion_cli.__file__).read_text(encoding="utf-8")
    parser_source = Path(cli_parser.__file__).read_text(encoding="utf-8")
    assert "if args.command" not in cli_source
    assert "run_with_args" not in cli_source
    assert "add_parser(" not in parser_source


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
        cli_commands._EARLY_COMMANDS,
        "i360-stitch-jobs",
        lambda _args: {"phase": "early"},
    )
    monkeypatch.setitem(
        cli_commands._POST_CATALOG_COMMANDS,
        "scan-s3",
        lambda _args: {"phase": "post-catalog"},
    )
    monkeypatch.setitem(
        cli_commands._CATALOG_COMMANDS,
        "register",
        lambda _args, selected_store: {
            "phase": "catalog",
            "selected_store": selected_store is store,
        },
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
    assert not Path("map/ingestion/local_catalog_records.py").exists()
    assert not Path("map/ingestion/local_catalog_related_records.py").exists()
    assert not Path("map/ingestion/store_support.py").exists()


def test_related_record_owners_have_direct_surfaces() -> None:
    """Keep related-record reads separate from audited mutations in both backends."""

    live_queries = import_module("map.ingestion.live_catalog_related_record_queries")
    live_writes = import_module("map.ingestion.live_catalog_related_record_writes")

    assert find_spec("map.ingestion.live_catalog_related_records") is None
    assert live_queries.__all__ == ["LiveRelatedRecordQuery"]
    assert live_writes.__all__ == ["LiveRelatedRecordWriter"]
    for name in (
        "load_related_records",
        "previous_record",
        "write_audit",
        "json_adapter",
        "load_live_assets",
        "load_live_products",
        "save_live_asset",
        "save_live_product",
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
    assert validation.__all__ == ["ValidationError", "utc_timestamp"]
    assert contract_validation.__all__ == ["validate_enum", "validate_timestamp"]
    assert not Path("map/ingestion/contracts.py").exists()
