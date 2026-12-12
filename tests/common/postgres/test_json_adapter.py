"""Contract tests for the map-wide psycopg JSON adapter owner."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from common.postgres import json_adapter as postgres_json
from map.field_capture import persistence as field_capture_persistence
from ingestion.catalog import live_catalog_sql_params


def test_json_adapter_requires_the_packaged_psycopg_driver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep all map Postgres JSON writes on one explicit psycopg2 contract."""

    class Json:
        def __init__(self, value: object) -> None:
            self.value = value

    monkeypatch.setitem(sys.modules, "psycopg2.extras", SimpleNamespace(Json=Json))

    adapted = postgres_json.json_adapter({"map": "record"})

    assert isinstance(adapted, Json)
    assert adapted.value == {"map": "record"}
    assert postgres_json.__all__ == ["json_adapter"]
    assert "except ImportError" not in Path(postgres_json.__file__).read_text(encoding="utf-8")
    assert not hasattr(field_capture_persistence, "json_adapter")
    assert not hasattr(live_catalog_sql_params, "json_adapter")
