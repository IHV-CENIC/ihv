"""Tests for map dataset, operator-note, and storage-prefix contracts."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.contracts import contract_validation
from ingestion.contracts import source_normalization
from ingestion.catalog.dataset_contracts import validate_dataset_record
from ingestion.contracts.note_contracts import validate_note_record
from ingestion.workflows.pipeline import load_metadata
from ingestion.storage.prefixes import (
    dataset_storage_prefix,
    processed_prefix,
    sorted_set_prefix,
)
from ingestion.contracts.validation import ValidationError


FIXTURES = Path("map/fixtures/datasets")


def test_contract_field_validation_has_one_direct_owner() -> None:
    """Keep shared presence, enum, and timestamp checks out of record contracts."""

    contract_validation.validate_required_fields(
        {"note_id": "note-1", "scope": "point"},
        ("note_id", "scope"),
        record_kind="note",
    )
    contract_validation.validate_enum("scope", "point", {"point"})
    contract_validation.validate_timestamp("observed_at", "2026-07-28T12:34:56Z")

    with pytest.raises(
        ValidationError,
        match="missing required note fields: scope, author",
    ):
        contract_validation.validate_required_fields(
            {"note_id": "note-1", "scope": "", "author": None},
            ("note_id", "scope", "author"),
            record_kind="note",
        )
    with pytest.raises(ValidationError, match="scope must be one of: point"):
        contract_validation.validate_enum("scope", "area", {"point"})
    with pytest.raises(ValidationError, match="observed_at must be an ISO-8601 timestamp"):
        contract_validation.validate_timestamp("observed_at", "not-a-timestamp")

    for source_path in (
        "ingestion/catalog/dataset_contracts.py",
        "ingestion/contracts/note_contracts.py",
    ):
        source = Path(source_path).read_text(encoding="utf-8")
        assert "def _validate_required_fields" not in source
        assert "def _validate_enum" not in source
        assert "def _validate_timestamp" not in source


def test_i360_source_alias_stays_absent_from_map_policy_owners() -> None:
    """Only the canonical I360 token should activate map-specific source policy."""

    assert source_normalization.normalize_source("I360") == "i360"
    assert source_normalization.normalize_source("Insta360") == "insta360"
    source_paths = (
        "ingestion/catalog/dataset_contracts.py",
        "ingestion/media/i360_embedded_metadata.py",
        "ingestion/spatial/capture/boundary_policy.py",
        "ingestion/intake/unsorted/extracted_metadata.py",
        "ingestion/intake/unsorted/set_record_analysis.py",
        "ingestion/review/table/rows.py",
        "ingestion/intake/split_candidates/report.py",
    )
    for source_path in source_paths:
        assert "insta360" not in Path(source_path).read_text(encoding="utf-8")


def test_sony_a7cr_source_labels_normalize_to_one_catalog_token() -> None:
    """A7CR folder labels should share one stable source identity."""

    assert source_normalization.normalize_source("a7cr") == "a7cr"
    assert source_normalization.normalize_source("Sony A7CR") == "a7cr"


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
    assert processed_prefix("P", "2026-03-18", "M3M", "ndvi", set_name="flight-001") == (
        "IHV/PUBLISHED/BLOCKS/P/2026-03-18/M3M/flight-001/derivatives/ndvi/"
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


def test_validate_dataset_record_rejects_a_non_boolean_stac_listing() -> None:
    """Accept only true or false as the STAC listing flag, so "false" cannot list a dataset."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["stac_listed"] = "false"

    with pytest.raises(ValidationError, match="stac_listed must be true or false"):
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
