"""Boundary tests for canonical map-ingestion runtime environment settings."""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest

from map.ingestion import environment


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_map_environment_owner_preserves_general_reader_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read boolean, integer, and store-root settings through the direct owner."""

    monkeypatch.delenv("MAP_TEST_FLAG", raising=False)
    monkeypatch.delenv("MAP_TEST_INTEGER", raising=False)
    monkeypatch.delenv("MAP_TEST_POSITIVE_INTEGER", raising=False)
    monkeypatch.delenv("MAP_INGESTION_STORE_ROOT", raising=False)

    assert environment.bool_env("MAP_TEST_FLAG", True) is True
    assert environment.int_env("MAP_TEST_INTEGER", 12) == 12
    assert environment.positive_int_env("MAP_TEST_POSITIVE_INTEGER", 7) == 7
    assert environment.store_root_default() == "map/.local-ingestion"

    monkeypatch.setenv("MAP_TEST_FLAG", " YES ")
    monkeypatch.setenv("MAP_TEST_INTEGER", " 42 ")
    monkeypatch.setenv("MAP_TEST_POSITIVE_INTEGER", "9")
    monkeypatch.setenv("MAP_INGESTION_STORE_ROOT", "/tmp/catalog")

    assert environment.bool_env("MAP_TEST_FLAG") is True
    assert environment.int_env("MAP_TEST_INTEGER", 12) == 42
    assert environment.positive_int_env("MAP_TEST_POSITIVE_INTEGER", 7) == 9
    assert environment.store_root_default() == "/tmp/catalog"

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

    assert environment.positive_int_env("MAP_TEST_POSITIVE_INTEGER", 7) == 7


def test_map_environment_owner_retires_mis_scoped_and_duplicate_helpers() -> None:
    """Keep environment parsing in one owner without restoring the Dagster facade."""

    ingestion_root = REPO_ROOT / "map/ingestion"

    assert set(environment.__all__) == {
        "bool_env",
        "int_env",
        "positive_int_env",
        "store_root_default",
    }
    assert not (ingestion_root / "dagster_env.py").exists()
    assert all(
        "map.ingestion.dagster_env" not in path.read_text(encoding="utf-8")
        for path in ingestion_root.glob("*.py")
    )
    for relative_path in (
        "map/ingestion/review_action_s3_config.py",
        "map/ingestion/unsorted_embedded_gps_cache.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def _positive_int_env" not in source


def test_live_catalog_uses_only_canonical_postgres_settings(monkeypatch) -> None:
    """Keep live catalog connections independent of libpq compatibility aliases."""

    module = import_module("map.ingestion.live_catalog")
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

    module = import_module("scripts.ihv_sorter.postgis_boundaries")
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

    module = import_module("map.ingestion.dagster_artifact_io")
    monkeypatch.delenv("S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_ENDPOINT_URL", "https://legacy.example.test")

    assert module._s3_endpoint_url() is None

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://canonical.example.test")

    assert module._s3_endpoint_url() == "https://canonical.example.test"


def test_map_owned_environment_readers_do_not_restore_generic_aliases() -> None:
    """Keep retired aliases out of the direct runtime owners after this migration."""

    sources = {
        "map/ingestion/live_catalog.py": (
            "PGHOST",
            "PGPORT",
            "PGDATABASE",
            "PGUSER",
            "PGPASSWORD",
        ),
        "scripts/ihv_sorter/postgis_boundaries.py": (
            "PGHOST",
            "PGPORT",
            "PGDATABASE",
            "PGUSER",
            "PGPASSWORD",
        ),
        "map/ingestion/dagster_artifact_io.py": ("AWS_ENDPOINT_URL",),
    }

    for relative_path, retired_names in sources.items():
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        for retired_name in retired_names:
            assert retired_name not in source, relative_path
