"""Boundary tests for canonical map-ingestion runtime environment settings."""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace


REPO_ROOT = Path(__file__).resolve().parents[1]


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
