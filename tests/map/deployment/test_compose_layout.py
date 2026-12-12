"""Protect local Compose storage and code bindings when deployment files move."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
COMPOSE = ROOT / "map/deployment/docker-compose.yml"


def test_compose_preserves_project_identity_and_existing_database_path() -> None:
    """The moved file must keep the same project and persistent database directory."""
    config = yaml.safe_load(COMPOSE.read_text())
    assert config["name"] == "map"
    source = config["services"]["postgis"]["volumes"][0].split(":", 1)[0]
    assert (COMPOSE.parent / source).resolve() == ROOT / "map/data/postgis"


def test_compose_binds_the_canonical_migration_and_frontend_files() -> None:
    """Relative mounts must still resolve to their original code and build outputs."""
    config = yaml.safe_load(COMPOSE.read_text())
    expected = {
        "pgstac-migrate": [ROOT / "map/scripts/pgstac_migrate.py"],
        "frontend": [ROOT / "map/frontend/dist", ROOT / "map/frontend/nginx.conf"],
    }
    for service, paths in expected.items():
        sources = [
            (COMPOSE.parent / value.split(":", 1)[0]).resolve()
            for value in config["services"][service]["volumes"]
        ]
        assert sources == paths
