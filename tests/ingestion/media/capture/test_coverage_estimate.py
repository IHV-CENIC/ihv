"""Regression checks for reviewed scan selection and area inputs."""

from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import ingestion.media.capture.coverage_review as coverage_review
import ingestion.media.capture.coverage_sources as coverage_sources

from ingestion.media.capture.coverage_estimate import (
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
    """An empty sidecar gives no footprint, zero input points, and no excluded ranges."""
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
    """A changed sidecar hash or an out-of-bounds review range raises an error."""
    content = _srt([(1.0, 1.0, -35.0)])
    with pytest.raises(ValueError, match="SHA-256"):
        reviewed_scan_footprint(content + b"\n", ".srt", _selection(content, [[0, 0]]))
    with pytest.raises(ValueError, match="in bounds"):
        reviewed_scan_footprint(content, ".srt", _selection(content, [[0, 1]]))


def test_area_measure_uses_union_and_keeps_missing_evidence_unknown() -> None:
    """Area comes from a PostGIS union of all footprints, and no footprints give no area."""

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
    """The reviewed scan manifest keeps its block scopes, return cuts, and empty sidecars."""
    manifest = json.loads(Path("ingestion/config/reviewed_capture_scans.json").read_text())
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


def test_reviewed_same_day_group_unions_only_shared_date_and_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two incomplete scans can form one complete same-day union, never a cross-date one."""

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def execute(self, *_args: object) -> None:
            return None

        def fetchall(self):
            return [
                (
                    "P",
                    "vineyard_block",
                    json.dumps({"type": "Polygon", "coordinates": []}),
                )
            ]

    class Store:
        schema = "gis"

        def __init__(self) -> None:
            self.connection = SimpleNamespace(cursor=lambda: Cursor())

        def close(self) -> None:
            return None

    class S3:
        def get_object(self, **_kwargs: object):
            return {"Body": SimpleNamespace(read=lambda: b"scan")}

    monkeypatch.setattr(coverage_review, "LiveCatalogStore", SimpleNamespace(from_env=Store))
    monkeypatch.setattr(coverage_review, "s3_client", lambda _profile: S3())
    monkeypatch.setattr(
        coverage_review, "spatial_boundary_polygons_from_records", lambda _rows: None
    )
    monkeypatch.setattr(
        coverage_review,
        "_snapshot",
        lambda *_args: SimpleNamespace(
            revision="reviewed-revision",
            polygons=SimpleNamespace(vineyard_blocks=None, ugcs_route_boundaries=None),
        ),
    )
    monkeypatch.setattr(coverage_sources, "_verify_source_inventory", lambda *_args: [])
    monkeypatch.setattr(
        coverage_sources,
        "reviewed_scan_footprint",
        lambda _blob, _extension, sidecar, **_kwargs: (
            {"type": "Polygon", "scan": sidecar["key"]},
            {},
        ),
    )
    measured: list[list[str]] = []

    def measure(_cursor: object, footprints: list[dict], _boundaries: list[dict]):
        names = sorted({item["scan"] for item in footprints})
        measured.append(names)
        return {
            "boundary_area_m2": 100.0,
            "covered_area_m2": 45.0 * len(names),
            "ratio": 0.45 * len(names),
        }

    monkeypatch.setattr(coverage_review, "measure_footprint_area", measure)

    def capture(name: str, date: str) -> dict:
        return {
            "set_id": name,
            "capture_date": date,
            "source_prefix": f"source/{name}",
            "source_manifest_sha256": "digest",
            "sidecars": [{"key": f"source/{name}/track.srt"}],
            "boundary_scope": [{"type": "vineyard_block", "id": "P"}],
        }

    report = coverage_review.estimate_reviewed_sets(
        {
            "schema_version": 1,
            "source_bucket": "bucket",
            "boundary_revision": "reviewed-revision",
            "sets": [
                capture("a", "2026-07-14"),
                capture("b", "2026-07-14"),
                capture("c", "2026-07-15"),
            ],
        }
    )
    assert [row["associations"][0]["decision"] for row in report["sets"]] == [
        "incomplete",
        "incomplete",
        "incomplete",
    ]
    assert len(report["groups"]) == 1
    assert report["groups"][0]["set_ids"] == ["a", "b"]
    assert report["groups"][0]["area"]["ratio"] == 0.9
    assert report["groups"][0]["decision"] == "complete_group"
    assert report["summary"] == {
        "reviewed_set_count": 3,
        "same_day_group_count": 1,
        "complete_group_count": 1,
    }
    assert measured[-1] == ["source/a/track.srt", "source/b/track.srt"]

    with pytest.raises(ValueError, match="duplicate reviewed set ID"):
        coverage_review.estimate_reviewed_sets(
            {
                "schema_version": 1,
                "source_bucket": "bucket",
                "boundary_revision": "reviewed-revision",
                "sets": [capture("a", "2026-07-14"), capture("a", "2026-07-14")],
            }
        )


def test_coverage_threshold_keeps_group_exception_strict() -> None:
    """A set meets a threshold it equals, a group must exceed it, and no area is unknown."""
    area = {"ratio": 0.85}
    assert coverage_review._coverage_decision(area, 0.85, group=False) == "complete"
    assert coverage_review._coverage_decision(area, 0.85, group=True) == "incomplete"
    assert coverage_review._coverage_decision(None, 0.85, group=True) == "unknown"


@pytest.mark.parametrize("relocated", [False, True])
@pytest.mark.parametrize("failure", [None, "inventory", "sidecar", "outside-prefix"])
def test_reviewed_source_guards_before_area_estimation(
    monkeypatch: pytest.MonkeyPatch, relocated: bool, failure: str | None
) -> None:
    """Verify live listings and real SRT geometry before emitting a coverage decision."""

    from ingestion.catalog.live.spatial_boundary_source import _snapshot
    from ingestion.catalog.live.postgis_reference import spatial_boundary_polygons_from_records

    content = _srt(
        [(1.0, 1.0, -35.0), (1.1, 1.0, -35.0), (1.1, 1.1, -35.0), (1.0, 1.1, -35.0)]
    )
    polygon = {
        "type": "Polygon",
        "coordinates": [[[1.0, 1.0], [1.1, 1.0], [1.1, 1.1], [1.0, 1.0]]],
    }
    snapshot = _snapshot(
        spatial_boundary_polygons_from_records(
            [{"boundary_name": "P", "boundary_type": "vineyard_block", "geometry": polygon}]
        ),
        coverage_review.POSTGIS_BOUNDARY_SOURCE,
    )
    review_prefix = "review/source"
    current_prefix = "sorted/source" if relocated else review_prefix
    inventory = [(current_prefix + "/track.srt", len(content), '"etag"')]
    capture = {
        "set_id": "a",
        "capture_date": "2026-07-14",
        "source_prefix": review_prefix,
        "current_source_prefix": current_prefix,
        "source_manifest_sha256": sha256(json.dumps(inventory).encode()).hexdigest(),
        "source_shape_sha256": sha256(
            json.dumps([("track.srt", len(content))]).encode()
        ).hexdigest(),
        "sidecars": [{"key": review_prefix + "/track.srt", **_selection(content, [[0, 3]])}],
        "boundary_scope": [{"type": "vineyard_block", "id": "P"}],
    }
    if failure == "inventory":
        inventory[0] = (inventory[0][0], len(content) + 1, '"etag"')
    elif failure == "sidecar":
        content += b"\n"
    elif failure == "outside-prefix":
        capture["sidecars"][0]["key"] = "other/track.srt"
    reads: list[str] = []
    queries: list[str] = []
    closed: list[bool] = []

    class S3:
        def get_paginator(self, name: str):
            assert name == "list_objects_v2"
            return self

        def paginate(self, **kwargs: object):
            assert kwargs == {"Bucket": "bucket", "Prefix": current_prefix + "/"}
            return [
                {
                    "Contents": [
                        {"Key": key, "Size": size, "ETag": etag}
                        for key, size, etag in inventory
                    ]
                }
            ]

        def get_object(self, **kwargs: str):
            assert kwargs["Bucket"] == "bucket"
            reads.append(kwargs["Key"])
            return {"Body": BytesIO(content)}

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def execute(self, query: str, parameters: tuple[str, str] | None = None) -> None:
            queries.append(query)
            if parameters is not None:
                footprints = json.loads(parameters[0])["geometries"]
                assert footprints[0]["type"] == "Polygon"
                assert max(lon for lon, _ in footprints[0]["coordinates"][0]) == 1.1

        def fetchall(self):
            return [("P", "vineyard_block", json.dumps(polygon))]

        def fetchone(self):
            return 100.0, 90.0

    class Store:
        schema = "gis"
        connection = SimpleNamespace(cursor=Cursor)

        def close(self) -> None:
            closed.append(True)

    monkeypatch.setattr(coverage_review, "LiveCatalogStore", SimpleNamespace(from_env=Store))
    monkeypatch.setattr(coverage_review, "s3_client", lambda _profile: S3())
    manifest = {
        "schema_version": 1,
        "source_bucket": "bucket",
        "boundary_revision": snapshot.revision,
        "sets": [capture],
    }
    errors = {
        "inventory": "source (inventory|listing) changed",
        "sidecar": "SHA-256",
        "outside-prefix": "sidecar outside source prefix",
    }
    if failure:
        with pytest.raises(ValueError, match=errors[failure]):
            coverage_review.estimate_reviewed_sets(manifest)
        assert not any("ST_UnaryUnion" in query for query in queries)
    else:
        report = coverage_review.estimate_reviewed_sets(manifest)
        result = report["sets"][0]
        assert result["current_source_prefix"] == current_prefix
        assert result["sidecars"][0]["retained_ranges"] == [[0, 3]]
        assert result["clock_alignment"] is None
        assert result["associations"][0]["decision"] == "complete"
    assert reads == (
        [] if failure in {"inventory", "outside-prefix"} else [current_prefix + "/track.srt"]
    )
    assert queries[:2] == [
        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ",
        "SET TRANSACTION READ ONLY",
    ]
    assert closed == [True]
