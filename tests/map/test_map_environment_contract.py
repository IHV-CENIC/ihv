"""Boundary tests for canonical map runtime environment settings."""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.support.field_capture_settings_test_support import field_capture_settings_values
from map.field_capture.settings import ConfigurationError, FieldCaptureSettings
from map.field_capture.stt_runtime import CanarySettings, SttConfigurationError
from map.field_capture.worker import MediaWorkerError, MediaWorkerSettings
from ingestion.dagster import dagster_sorted_media_defaults
from common.config import environment


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_pgstac_migration_pins_match_the_latest_stable_runtime() -> None:
    """Keep local and cluster migrations on one reviewed pypgstac release."""

    expected_package = "pypgstac[psycopg]==0.10.0"
    for relative_path in ("map/deployment/docker-compose.yml", "map/k8s/postgis-pgstac.yaml"):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert expected_package in source
        assert "pypgstac[psycopg]==0.9.11" not in source


def test_shared_environment_owner_preserves_map_reader_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read boolean, integer, and store-root settings through the direct owner."""

    monkeypatch.delenv("MAP_TEST_FLAG", raising=False)
    monkeypatch.delenv("MAP_TEST_INTEGER", raising=False)
    monkeypatch.delenv("MAP_TEST_POSITIVE_INTEGER", raising=False)
    monkeypatch.delenv("MAP_INGESTION_STORE_ROOT", raising=False)

    assert environment.bool_env("MAP_TEST_FLAG", True) is True
    assert environment.int_env("MAP_TEST_INTEGER", 12) == 12
    assert (
        environment.positive_int_env(
            "MAP_TEST_POSITIVE_INTEGER",
            7,
            invalid_as_default=True,
        )
        == 7
    )
    assert dagster_sorted_media_defaults.sorted_media_store_root_default() == (
        "map/.local-ingestion"
    )

    monkeypatch.setenv("MAP_TEST_FLAG", " YES ")
    monkeypatch.setenv("MAP_TEST_INTEGER", " 42 ")
    monkeypatch.setenv("MAP_TEST_POSITIVE_INTEGER", "9")
    monkeypatch.setenv("MAP_INGESTION_STORE_ROOT", "/tmp/catalog")

    assert environment.bool_env("MAP_TEST_FLAG") is True
    assert environment.int_env("MAP_TEST_INTEGER", 12) == 42
    assert (
        environment.positive_int_env(
            "MAP_TEST_POSITIVE_INTEGER",
            7,
            invalid_as_default=True,
        )
        == 9
    )
    assert dagster_sorted_media_defaults.sorted_media_store_root_default() == "/tmp/catalog"

    monkeypatch.setenv("MAP_TEST_FLAG", "disabled")
    monkeypatch.setenv("MAP_TEST_INTEGER", "invalid")

    assert environment.bool_env("MAP_TEST_FLAG", True) is False
    with pytest.raises(ValueError):
        environment.int_env("MAP_TEST_INTEGER", 12)


@pytest.mark.parametrize("raw_value", ["", "invalid", "0", "-3"])
def test_positive_int_env_falls_back_for_unsafe_overrides(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
) -> None:
    """Keep bounded-client defaults for malformed or nonpositive overrides."""

    monkeypatch.setenv("MAP_TEST_POSITIVE_INTEGER", raw_value)

    assert (
        environment.positive_int_env(
            "MAP_TEST_POSITIVE_INTEGER",
            7,
            invalid_as_default=True,
        )
        == 7
    )


def test_bounded_int_preserves_runtime_specific_configuration_errors(tmp_path: Path) -> None:
    """Share strict bounded parsing without erasing each runtime's public exception."""

    assert (
        environment.bounded_int_env(
            "MAP_TEST_BOUND",
            default=4,
            minimum=1,
            maximum=5,
            environ={},
        )
        == 4
    )

    field_values = field_capture_settings_values()
    field_values["FIELD_CAPTURE_POSTGRES_PORT"] = "invalid"
    with pytest.raises(
        ConfigurationError, match="FIELD_CAPTURE_POSTGRES_PORT must be an integer"
    ):
        FieldCaptureSettings.from_env(field_values)

    with pytest.raises(
        MediaWorkerError,
        match="FIELD_CAPTURE_WORKER_POLL_SECONDS must be between 1 and 60",
    ):
        MediaWorkerSettings.from_env({"FIELD_CAPTURE_WORKER_POLL_SECONDS": "0"})

    with pytest.raises(
        SttConfigurationError,
        match="FIELD_CAPTURE_STT_SEGMENT_SECONDS must be between 1 and 40",
    ):
        CanarySettings.from_env(
            {
                "FIELD_CAPTURE_STT_WORK_DIR": str(tmp_path),
                "FIELD_CAPTURE_STT_SEGMENT_SECONDS": "41",
            }
        )


def test_required_text_preserves_runtime_specific_configuration_errors() -> None:
    """Share required text normalization without erasing public exception types."""

    assert (
        environment.required_text_env(
            "MAP_TEST_TEXT",
            environ={"MAP_TEST_TEXT": " value "},
        )
        == "value"
    )
    with pytest.raises(ValueError, match="MAP_TEST_TEXT is required"):
        environment.required_text_env("MAP_TEST_TEXT", environ={})
    with pytest.raises(ConfigurationError, match="FIELD_CAPTURE_STT_MODEL is required"):
        FieldCaptureSettings.from_env(
            {**field_capture_settings_values(), "FIELD_CAPTURE_STT_MODEL": " "}
        )


def test_map_consumers_use_repository_environment_owner_without_facades() -> None:
    """Keep generic environment parsing in one repository owner without map facades."""

    map_root = REPO_ROOT / "map"
    ingestion_root = REPO_ROOT / "ingestion"

    assert set(environment.__all__) == {
        "bool_env",
        "bounded_int_env",
        "comma_separated_env",
        "int_env",
        "positive_float_env",
        "positive_int_env",
        "required_raw_env",
        "required_text_env",
        "text_env",
    }
    assert not (map_root / "environment.py").exists()
    assert not (ingestion_root / "environment.py").exists()
    assert not (ingestion_root / "dagster_env.py").exists()
    assert all(
        "ingestion.dagster_env" not in path.read_text(encoding="utf-8")
        for path in ingestion_root.glob("*.py")
    )
    assert all(
        "map.environment" not in path.read_text(encoding="utf-8")
        for path in map_root.rglob("*.py")
    )
    for relative_path in (
        "map/field_capture/settings.py",
        "ingestion/sensors/settings.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "from common.config.environment import" in source
        assert "bounded_int_env" in source
        assert "required_text_env" in source
        assert "def _required" not in source
    for relative_path in (
        "map/field_capture/settings.py",
        "map/field_capture/stt_runtime.py",
        "map/field_capture/worker.py",
        "ingestion/dagster/dagster_upload_watcher_settings.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "from common.config.environment import" in source
        assert "bounded_int_env" in source
        assert "def _bounded_int" not in source

    generic_reader_consumers = (
        "ingestion/dagster/dagster_direct_odm_batch_config.py",
        "ingestion/dagster/dagster_media_environment.py",
        "ingestion/dagster/dagster_operational_config.py",
        "ingestion/dagster/dagster_production_config.py",
        "ingestion/dagster/dagster_production_run_config.py",
        "ingestion/dagster/dagster_run_config.py",
        "ingestion/dagster/dagster_run_config_helpers.py",
        "ingestion/dagster/dagster_sorted_extractor_config.py",
        "ingestion/dagster/dagster_sorted_media_defaults.py",
        "ingestion/dagster/dagster_step_config.py",
        "ingestion/dagster/dagster_unsorted_media_defaults.py",
        "ingestion/media/embedded_gps_cache_s3.py",
        "ingestion/review/review_action_s3_config.py",
    )
    for relative_path in generic_reader_consumers:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "from common.config.environment import" in source
        assert "from map.environment import" not in source


def test_live_catalog_uses_only_canonical_postgres_settings(monkeypatch) -> None:
    """Keep live catalog connections independent of libpq compatibility aliases."""

    module = import_module("ingestion.catalog.live_catalog")
    captured: dict[str, object] = {}
    connection = object()
    monkeypatch.setattr(
        module,
        "_connect",
        lambda **kwargs: captured.update(kwargs) or connection,
    )
    for name in (
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "PGHOST",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGPASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("POSTGRES_HOST", "canonical-host")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_DB", "canonical-db")
    monkeypatch.setenv("POSTGRES_USER", "canonical-user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "canonical-password")
    monkeypatch.setenv("PGHOST", "legacy-host")
    monkeypatch.setenv("PGPORT", "7654")
    monkeypatch.setenv("PGDATABASE", "legacy-db")
    monkeypatch.setenv("PGUSER", "legacy-user")
    monkeypatch.setenv("PGPASSWORD", "legacy-password")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    monkeypatch.setenv("KUBERNETES_SERVICE_PORT", "443")

    store = module.LiveCatalogStore.from_env()

    assert store.connection is connection
    assert captured == {
        "host": "canonical-host",
        "port": 6543,
        "dbname": "canonical-db",
        "user": "canonical-user",
        "password": "canonical-password",
    }


def test_sorter_boundary_export_uses_only_canonical_postgres_settings(monkeypatch) -> None:
    """Keep sorter boundary export aligned with the deployed Postgres contract."""

    module = import_module("ingestion.sorter.postgis_boundaries")
    captured: dict[str, object] = {}
    connection = object()
    monkeypatch.setitem(
        sys.modules,
        "psycopg2",
        SimpleNamespace(connect=lambda **kwargs: captured.update(kwargs) or connection),
    )
    for name in (
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "PGHOST",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGPASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("POSTGRES_HOST", "canonical-host")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_DB", "canonical-db")
    monkeypatch.setenv("POSTGRES_USER", "canonical-user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "canonical-password")
    monkeypatch.setenv("PGHOST", "legacy-host")
    monkeypatch.setenv("PGPORT", "7654")
    monkeypatch.setenv("PGDATABASE", "legacy-db")
    monkeypatch.setenv("PGUSER", "legacy-user")
    monkeypatch.setenv("PGPASSWORD", "legacy-password")

    assert module._connect_from_env() is connection
    assert captured == {
        "host": "canonical-host",
        "port": 6543,
        "dbname": "canonical-db",
        "user": "canonical-user",
        "password": "canonical-password",
    }


def test_dagster_artifact_endpoint_ignores_the_retired_aws_alias(monkeypatch) -> None:
    """Retain only the S3 endpoint name mapped by the Dagster manifests."""

    module = import_module("ingestion.dagster.dagster_artifact_s3")
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_ENDPOINT_URL", "https://legacy.example.test")

    assert module._s3_endpoint_url() is None

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://canonical.example.test")

    assert module._s3_endpoint_url() == "https://canonical.example.test"


def test_map_owned_environment_readers_do_not_restore_generic_aliases() -> None:
    """Keep retired aliases out of the direct runtime owners after this migration."""

    sources = {
        "ingestion/catalog/live_catalog.py": (
            "PGHOST",
            "PGPORT",
            "PGDATABASE",
            "PGUSER",
            "PGPASSWORD",
        ),
        "ingestion/sorter/postgis_boundaries.py": (
            "PGHOST",
            "PGPORT",
            "PGDATABASE",
            "PGUSER",
            "PGPASSWORD",
        ),
        "ingestion/dagster/dagster_artifact_s3.py": ("AWS_ENDPOINT_URL",),
    }

    for relative_path, retired_names in sources.items():
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        for retired_name in retired_names:
            assert retired_name not in source, relative_path
