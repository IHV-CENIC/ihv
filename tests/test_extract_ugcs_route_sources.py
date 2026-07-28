"""Regression tests for shared UgCS route JSON source helpers."""

from __future__ import annotations

import json
from pathlib import Path

from GIS.scripts.ugcs_route_sources import (
    load_local_sources,
    safe_path_component,
)
from scripts.s3_uri import parse_s3_uri


def test_path_and_s3_helpers_normalize_operator_inputs() -> None:
    """Keep path and S3 parsing helpers aligned with operator-facing inputs."""

    assert safe_path_component(" Big 2/Still: Review ") == "Big 2 - Still- Review"
    assert parse_s3_uri("s3://ihv-cenic/IHV_UPLOAD/GIS/") == (
        "ihv-cenic",
        "IHV_UPLOAD/GIS",
    )


def test_load_local_sources_reads_json_and_ignores_system_sidecars(tmp_path: Path) -> None:
    """Load local UgCS JSON payloads while skipping hidden macOS sidecars."""

    mission_path = tmp_path / "Mission of 1_7_2026.json"
    mission_payload = {"mission": {"name": "Mission 1/7", "routes": []}}
    mission_path.write_text(json.dumps(mission_payload), encoding="utf-8")
    (tmp_path / ".hidden.json").write_text(
        '{"mission": {"name": "hidden"}}',
        encoding="utf-8",
    )
    (tmp_path / "._Mission of 1_7_2026.json").write_text("{}", encoding="utf-8")

    sources = load_local_sources(tmp_path)

    assert [(source.name, source.uri, source.payload) for source in sources] == [
        (mission_path.name, str(mission_path), mission_payload)
    ]
