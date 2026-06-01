"""Tests for the optional Dagster entrypoint in the map-ingestion package."""

from __future__ import annotations

from map.ingestion.dagster_defs import load_definitions


def test_dagster_definitions_are_available_when_dagster_is_installed() -> None:
    """Keep Dagster optional for tests while validating the definitions entrypoint."""

    try:
        definitions = load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
    else:
        assert definitions is not None
