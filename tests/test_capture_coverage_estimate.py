"""Regression checks for reviewed scan selection and area inputs."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pytest

from ingestion.capture_coverage_estimate import (
    measure_footprint_area,
    pitch_scan_ranges,
    reviewed_scan_footprint,
)


def _srt(points: list[tuple[float, float, float]]) -> bytes:
    return "\n".join(
        f"[latitude: {lat}] [longitude: {lon}] [gb_pitch: {pitch}]"
        for lon, lat, pitch in points
    ).encode()


def _selection(content: bytes, ranges: list[list[int]], **extra: object) -> dict[str, object]:
    return {
        "sha256": sha256(content).hexdigest(),
        "point_count": len(content.splitlines()),
        "retained_ranges": ranges,
        **extra,
    }


def test_same_pitch_return_is_excluded_by_reviewed_scan_range() -> None:
    """Pitch alone retains a return, so the reviewed range must still constrain it."""

    content = _srt(
        [
            (1.0, 1.0, -35.0),
            (1.1, 1.0, -35.0),
            (1.1, 1.1, -35.0),
            (1.0, 1.1, -35.0),
            (1.5, 1.0, -35.0),
            (2.0, 1.0, -35.0),
        ]
    )
    assert pitch_scan_ranges(content.decode(), [[-35.1, -34.8]]) == [[0, 5]]

    footprint, details = reviewed_scan_footprint(
        content,
        ".srt",
        _selection(content, [[0, 3]], pitch_bands=[[-35.1, -34.8]]),
    )

    assert footprint is not None
    assert footprint["type"] == "Polygon"
    assert max(lon for lon, _ in footprint["coordinates"][0]) == 1.1
    assert details["retained_ranges"] == [[0, 3]]
    assert details["excluded_ranges"] == [
        {
            "start_index": 4,
            "end_index": 5,
            "point_count": 2,
            "reason": "outside_reviewed_scan_range",
        }
    ]


def test_pitch_selection_splits_disjoint_oblique_video_runs() -> None:
    """A transit interval cannot bridge two retained scan hulls."""

    content = _srt(
        [
            (1.0, 1.0, -35.0),
            (1.1, 1.0, -35.0),
            (1.0, 1.1, -35.0),
            (1.5, 1.0, 0.0),
            (2.0, 1.0, -35.0),
            (2.1, 1.0, -35.0),
            (2.0, 1.1, -35.0),
        ]
    )
    footprint, details = reviewed_scan_footprint(
        content,
        ".SRT",
        _selection(content, [[0, 6]], pitch_bands=[[-45, -25]]),
    )

    assert footprint is not None
    assert footprint["type"] == "GeometryCollection"
    assert len(footprint["geometries"]) == 2
    assert details["retained_ranges"] == [[0, 2], [4, 6]]
    assert details["excluded_ranges"][0]["reason"] == "outside_reviewed_pitch_band"


def test_empty_sidecar_stays_unknown_and_does_not_shift_other_indexes() -> None:
    content = b"1\n00:00:00,000 --> 00:00:00,033\n"
    footprint, details = reviewed_scan_footprint(
        content,
        ".srt",
        {
            "sha256": sha256(content).hexdigest(),
            "point_count": 0,
            "retained_ranges": [],
            "pitch_bands": [[-45, -25]],
        },
    )
    assert footprint is None
    assert details["input_point_count"] == 0
    assert details["excluded_ranges"] == []


def test_changed_sidecar_or_invalid_review_range_fails_closed() -> None:
    content = _srt([(1.0, 1.0, -35.0)])
    with pytest.raises(ValueError, match="SHA-256"):
        reviewed_scan_footprint(content + b"\n", ".srt", _selection(content, [[0, 0]]))
    with pytest.raises(ValueError, match="in bounds"):
        reviewed_scan_footprint(content, ".srt", _selection(content, [[0, 1]]))


def test_area_measure_uses_union_and_keeps_missing_evidence_unknown() -> None:
    class Cursor:
        def __init__(self) -> None:
            self.parameters: tuple[str, str] | None = None

        def execute(self, query: str, parameters: tuple[str, str]) -> None:
            assert "ST_UnaryUnion" in query
            assert "ST_Intersection" in query
            self.parameters = parameters

        def fetchone(self) -> tuple[float, float]:
            return 100.0, 85.0

    cursor = Cursor()
    polygon = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [0, 1], [0, 0]]]}
    assert measure_footprint_area(cursor, [], [polygon]) is None
    assert measure_footprint_area(cursor, [polygon, polygon], [polygon]) == {
        "boundary_area_m2": 100.0,
        "covered_area_m2": 85.0,
        "ratio": 0.85,
    }
    assert cursor.parameters is not None
    assert cursor.parameters[0].count('"Polygon"') == 2


def test_reviewed_manifest_preserves_return_and_empty_sidecar_evidence() -> None:
    manifest = json.loads(Path("ingestion/reviewed_capture_scans.json").read_text())
    sets = {row["set_id"]: row for row in manifest["sets"]}

    july15 = sets["DJI_202607151114_003"]
    assert july15["boundary_scope"] == [
        {"type": "vineyard_block", "id": "F"},
        {"type": "vineyard_block", "id": "P"},
        {"type": "vineyard_block", "id": "Q"},
    ]
    assert july15["sidecars"][0]["point_count"] == 375
    assert july15["sidecars"][0]["retained_ranges"] == [[0, 351]]

    june2 = sets["DJI_202606021411_001"]
    assert june2["boundary_scope"] == [{"type": "vineyard_block", "id": "Cb"}]
    assert [row["retained_ranges"] for row in june2["sidecars"][-2:]] == [
        [[0, 1303]],
        [[0, 1305]],
    ]

    july14 = sets["DJI_202607141301_005"]
    assert july14["boundary_scope"] == [{"type": "vineyard_block", "id": "F"}]
    assert [row["point_count"] for row in july14["sidecars"][-2:]] == [0, 9]
    assert all(row["retained_ranges"] == [] for row in july14["sidecars"][-2:])
