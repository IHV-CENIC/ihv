"""Dagster run-config default, environment, and module-boundary regressions."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

import pytest

from map.ingestion import (
    dagster_artifact_config,
    dagster_direct_odm_batch_run_config,
    dagster_media_environment,
    dagster_operational_config,
    dagster_review_actions,
    dagster_run_config,
    dagster_run_config_helpers,
    dagster_sorted_media_defaults,
    dagster_sorted_extractor_run_config,
    dagster_sorted_odm_run_config,
    dagster_unsorted_media_defaults,
)
from map.ingestion.dagster_artifact_config import (
    DEFAULT_DAGSTER_S3_ARTIFACT_ROOT,
)
from map.ingestion.dagster_production_config import map_production_ingestion_defaults
from map.ingestion.dagster_run_config import (
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
)
from tests.map_ingestion_dagster_test_support import dagster_op_config


def test_dagster_run_config_regressions_remain_split_by_direct_owner() -> None:
    """Prevent default, step, and top-level job coverage from recombining."""

    focused_modules = (
        Path("tests/test_map_ingestion_dagster_config_defaults.py"),
        Path("tests/test_map_ingestion_dagster_step_run_config.py"),
        Path("tests/test_map_ingestion_dagster_job_run_config.py"),
    )
    direct_default_owners = (
        Path("map/ingestion/dagster_media_environment.py"),
        Path("map/ingestion/dagster_sorted_media_defaults.py"),
        Path("map/ingestion/dagster_unsorted_media_defaults.py"),
    )

    assert not Path("tests/test_map_ingestion_dagster_run_config.py").exists()
    assert not Path("map/ingestion/dagster_media_defaults.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in focused_modules
    )
    assert all(owner.exists() for owner in direct_default_owners)
    assert all(
        len(owner.read_text(encoding="utf-8").splitlines()) < 200
        for owner in direct_default_owners
    )


def test_dagster_run_config_modules_expose_only_declared_operations() -> None:
    """Run-config modules should not publish their imported implementation helpers."""

    module_exports = {
        dagster_artifact_config: {
            "DEFAULT_DAGSTER_S3_ARTIFACT_ROOT",
            "dagster_artifact_root_default",
        },
        dagster_media_environment: {
            "DEFAULT_CLUSTER_BOUNDARY_SOURCE",
            "DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES",
            "embedded_gps_defaults",
        },
        dagster_sorted_media_defaults: {
            "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
            "SORTED_MEDIA_REGISTRATION_DEFAULTS",
            "sorted_media_metadata_defaults",
            "sorted_media_registration_defaults",
        },
        dagster_unsorted_media_defaults: {
            "UNSORTED_MEDIA_INTAKE_DEFAULTS",
            "unsorted_media_intake_defaults",
        },
        dagster_operational_config: {
            "MAP_CLUSTER_SMOKE_DEFAULTS",
            "MAP_VALIDATION_REPORTS_DEFAULTS",
            "UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS",
            "map_cluster_smoke_defaults",
            "map_validation_reports_defaults",
            "unsorted_media_review_table_defaults",
        },
        dagster_run_config_helpers: {
            "local_sorted_registration_config",
            "ops_run_config",
            "review_unsorted_intake_config",
        },
        dagster_run_config: {
            "map_cluster_smoke_run_config",
            "map_validation_reports_run_config",
            "sorted_media_metadata_run_config",
            "unsorted_media_review_table_run_config",
            "unsorted_review_intake_defaults",
        },
        dagster_direct_odm_batch_run_config: {"map_direct_odm_batch_run_config"},
        dagster_sorted_extractor_run_config: {"map_sorted_extractor_run_config"},
        dagster_sorted_odm_run_config: {"map_sorted_odm_pipeline_run_config"},
    }
    private_names = {
        "Any",
        "Mapping",
        "DEFAULT_CLUSTER_BOUNDARY_SOURCE",
        "DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES",
        "DEFAULT_SORTED_MEDIA_URI",
        "DEFAULT_SORTED_PREFIX",
        "DEFAULT_UNSORTED_MEDIA_URI",
        "MAP_CLUSTER_SMOKE_DEFAULTS",
        "MAP_VALIDATION_REPORTS_DEFAULTS",
        "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
        "SORTED_MEDIA_REGISTRATION_DEFAULTS",
        "UNSORTED_MEDIA_INTAKE_DEFAULTS",
        "UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS",
        "bool_env",
        "dagster_artifact_root_default",
        "embedded_gps_defaults",
        "int_env",
        "local_sorted_registration_config",
        "ops_run_config",
        "review_unsorted_intake_config",
        "store_root_default",
    }

    for module, exports in module_exports.items():
        assert set(module.__all__) == exports
        assert not (private_names - exports).intersection(module.__dict__)
    assert find_spec("map.ingestion.dagster_config") is None
    assert find_spec("map.ingestion.dagster_media_defaults") is None


def test_dagster_defaults_put_intermediate_artifacts_on_s3() -> None:
    """Write-heavy partial reports and caches should not default back to the PVC."""

    unsorted_run_config = unsorted_media_review_table_run_config()
    unsorted_extract = dagster_op_config(
        unsorted_run_config,
        "unsorted_intake_extract_set",
    )
    sorted_run_config = sorted_media_metadata_run_config()
    sorted_extract = dagster_op_config(sorted_run_config, "sorted_metadata_extract_set")

    assert unsorted_extract["embedded_gps_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert unsorted_extract["set_report_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert unsorted_extract["partial_output_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports/"
    )
    assert sorted_extract["embedded_gps_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert sorted_extract["set_report_cache_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/cache/"
    )
    assert sorted_extract["partial_output_root"].startswith(
        f"{DEFAULT_DAGSTER_S3_ARTIFACT_ROOT}/reports/"
    )
    assert sorted_extract["exclude_derivative_outputs"] is True


def test_sorted_metadata_defaults_exclude_generated_derivative_subtrees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The capture-sorting review must not fan out generated ODM/OpenSfM children."""

    monkeypatch.delenv("MAP_SORTED_MEDIA_INCLUDE_DERIVATIVE_OUTPUTS", raising=False)
    assert (
        dagster_sorted_media_defaults.sorted_media_metadata_defaults()[
            "exclude_derivative_outputs"
        ]
        is True
    )

    monkeypatch.setenv("MAP_SORTED_MEDIA_INCLUDE_DERIVATIVE_OUTPUTS", "true")
    assert (
        dagster_sorted_media_defaults.sorted_media_metadata_defaults()[
            "exclude_derivative_outputs"
        ]
        is False
    )


def test_dagster_boundary_source_overrides_are_scope_specific(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A retired generic boundary setting cannot affect unrelated Dagster jobs."""

    scoped_names = (
        "MAP_UNSORTED_BLOCK_KML_DIR",
        "MAP_SORTED_MEDIA_BLOCK_KML_DIR",
        "MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR",
        "MAP_PRODUCTION_BLOCK_KML_DIR",
    )
    for name in scoped_names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MAP_BLOCK_KML_DIR", "/tmp/legacy-boundaries.kmz")

    assert dagster_unsorted_media_defaults.unsorted_media_intake_defaults()[
        "block_kml_dir"
    ] == ("/var/lib/map-ingestion/gis/IHV-current.kmz")
    assert dagster_sorted_media_defaults.sorted_media_metadata_defaults()["block_kml_dir"] == (
        "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )
    assert (
        dagster_run_config_helpers.review_unsorted_intake_config(
            output_path="/tmp/review.json",
            max_sets=0,
            parse_embedded_gps_content=True,
        )["block_kml_dir"]
        == "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )
    assert map_production_ingestion_defaults()["block_kml_dir"] == (
        "/var/lib/map-ingestion/gis/IHV-current.kmz"
    )

    expected_sources = {
        "MAP_UNSORTED_BLOCK_KML_DIR": "/tmp/unsorted-boundaries.kmz",
        "MAP_SORTED_MEDIA_BLOCK_KML_DIR": "/tmp/sorted-boundaries.kmz",
        "MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR": "/tmp/validation-boundaries.kmz",
        "MAP_PRODUCTION_BLOCK_KML_DIR": "/tmp/production-boundaries.kmz",
    }
    for name, source in expected_sources.items():
        monkeypatch.setenv(name, source)

    assert (
        dagster_unsorted_media_defaults.unsorted_media_intake_defaults()["block_kml_dir"]
        == (expected_sources["MAP_UNSORTED_BLOCK_KML_DIR"])
    )
    assert (
        dagster_sorted_media_defaults.sorted_media_metadata_defaults()["block_kml_dir"]
        == (expected_sources["MAP_SORTED_MEDIA_BLOCK_KML_DIR"])
    )
    assert (
        dagster_run_config_helpers.review_unsorted_intake_config(
            output_path="/tmp/review.json",
            max_sets=0,
            parse_embedded_gps_content=True,
        )["block_kml_dir"]
        == expected_sources["MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR"]
    )
    assert (
        map_production_ingestion_defaults()["block_kml_dir"]
        == expected_sources["MAP_PRODUCTION_BLOCK_KML_DIR"]
    )


def test_dagster_artifact_and_report_overrides_are_scope_specific(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep retired shared artifact aliases out of independent Dagster jobs."""

    artifact_root = "s3://canonical/artifacts"
    monkeypatch.setenv("MAP_DAGSTER_ARTIFACT_ROOT", artifact_root)
    monkeypatch.setenv("MAP_DAGSTER_S3_ARTIFACT_ROOT", "s3://retired/artifacts")
    monkeypatch.setenv(
        "MAP_UNSORTED_EMBEDDED_GPS_CACHE_ROOT",
        "s3://canonical/unsorted-cache",
    )
    monkeypatch.setenv(
        "MAP_SORTED_MEDIA_EMBEDDED_GPS_CACHE_ROOT",
        "s3://retired/sorted-cache",
    )
    monkeypatch.setenv(
        "MAP_UNSORTED_FINAL_REPORT_ROOT",
        "s3://canonical/unsorted-reports",
    )
    monkeypatch.setenv(
        "MAP_SORTED_MEDIA_FINAL_REPORT_ROOT",
        "s3://canonical/sorted-reports",
    )
    monkeypatch.setenv("MAP_DAGSTER_FINAL_REPORT_ROOT", "s3://retired/reports")

    assert dagster_artifact_config.dagster_artifact_root_default() == artifact_root
    assert (
        dagster_unsorted_media_defaults.unsorted_media_intake_defaults()[
            "embedded_gps_cache_root"
        ]
        == "s3://canonical/unsorted-cache"
    )
    assert (
        dagster_sorted_media_defaults.sorted_media_metadata_defaults()["final_report_root"]
        == "s3://canonical/sorted-reports"
    )
    assert (
        dagster_operational_config.unsorted_media_review_table_defaults()["final_report_root"]
        == "s3://canonical/unsorted-reports"
    )

    owners = (
        dagster_artifact_config,
        dagster_media_environment,
        dagster_operational_config,
        dagster_review_actions,
        dagster_sorted_media_defaults,
        dagster_unsorted_media_defaults,
    )
    owner_source = "\n".join(
        Path(module.__file__).read_text(encoding="utf-8") for module in owners
    )
    assert "MAP_DAGSTER_S3_ARTIFACT_ROOT" not in owner_source
    assert "MAP_DAGSTER_FINAL_REPORT_ROOT" not in owner_source
