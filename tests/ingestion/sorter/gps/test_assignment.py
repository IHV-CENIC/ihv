"""Regression tests for sorter GPS assignment behavior."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ingestion.sorter.gps import assignment as gps_assignment
from ingestion.sorter.gps.sidecar import SidecarExtraction


def test_assign_file_to_block_skips_exiftool_when_sidecar_points_exist(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Per-file sidecars should avoid expensive embedded metadata extraction."""
    media_file = tmp_path / "DJI_20260603115515_0002_F_point65.MP4"
    media_file.touch()

    monkeypatch.setattr(
        gps_assignment,
        "extract_sidecar_points_with_diagnostics",
        lambda path: SidecarExtraction(
            points=[(-121.0, 38.0)],
            files=[path.with_suffix(".SRT")],
            warnings=[],
        ),
    )

    def unexpected_exiftool(*args: Any, **kwargs: Any) -> list[tuple[float, float]]:
        raise AssertionError("exiftool should not run when sidecar GPS exists")

    monkeypatch.setattr(gps_assignment, "exiftool_points", unexpected_exiftool)
    monkeypatch.setattr(
        gps_assignment,
        "blocks_for_point",
        lambda lon, lat, block_polygons, block_bounds=None: ["Cc"],
    )

    assignment = gps_assignment.assign_file_to_block(
        media_file,
        block_polygons={},
        use_exiftool=True,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=0,
    )

    assert assignment.dominant_block == "Cc"
    assert assignment.point_count == 1


def test_assign_file_to_block_reads_dji_srt_sidecar(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """DJI SRT latitude/longitude lines should provide GPS without exiftool."""
    media_file = tmp_path / "DJI_20260325120628_0291_D_point40.MP4"
    media_file.touch()
    media_file.with_suffix(".SRT").write_text(
        "\n".join(
            [
                "1",
                "00:00:00,000 --> 00:00:00,033",
                '<font size="28">FrameCnt: 1, DiffTime: 33ms',
                "2026-03-25 12:06:28.134",
                "[iso: 110] [latitude: 38.455925] [longitude: -122.898255] "
                "[rel_alt: -0.000 abs_alt: 26.860] </font>",
            ]
        ),
        encoding="utf-8",
    )

    def unexpected_exiftool(*args: Any, **kwargs: Any) -> list[tuple[float, float]]:
        raise AssertionError("exiftool should not run when SRT GPS exists")

    monkeypatch.setattr(gps_assignment, "exiftool_points", unexpected_exiftool)
    monkeypatch.setattr(
        gps_assignment,
        "blocks_for_point",
        lambda lon, lat, block_polygons, block_bounds=None: ["H2"],
    )

    assignment = gps_assignment.assign_file_to_block(
        media_file,
        block_polygons={},
        use_exiftool=True,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=0,
    )

    assert assignment.dominant_block == "H2"
    assert assignment.point_count == 1
    assert assignment.point_blocks == ["H2"]


def test_assign_file_to_block_keeps_stationary_video_sidecar_as_gps_evidence(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Stationary multi-row video sidecars remain usable GPS evidence."""
    media_file = tmp_path / "DJI_20260325120628_0291_D_point40.MP4"
    media_file.touch()
    media_file.with_suffix(".SRT").write_text(
        "\n".join(
            f"{idx}\n00:00:00,000 --> 00:00:00,033\n"
            "[latitude: 38.455925] [longitude: -122.898255]\n"
            for idx in range(1, 32)
        ),
        encoding="utf-8",
    )

    def unexpected_exiftool(*args: Any, **kwargs: Any) -> list[tuple[float, float]]:
        raise AssertionError("sidecar GPS should not trigger slow embedded fallback")

    monkeypatch.setattr(gps_assignment, "exiftool_points", unexpected_exiftool)
    monkeypatch.setattr(
        gps_assignment,
        "blocks_for_point",
        lambda lon, lat, block_polygons, block_bounds=None: [],
    )
    monkeypatch.setattr(
        gps_assignment,
        "nearest_block_across_points",
        lambda points, block_polygons: ("H2", 9.8),
    )

    assignment = gps_assignment.assign_file_to_block(
        media_file,
        block_polygons={},
        use_exiftool=True,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=0,
    )

    assert assignment.dominant_block == "UNKNOWN"
    assert assignment.point_count > 0
    assert assignment.point_blocks == ["UNKNOWN"] * assignment.point_count
    assert assignment.nearest_block == "H2"
    assert assignment.nearest_block_dist_m == 9.8
    assert any("recording may be stationary" in warning for warning in assignment.gps_warnings)


def test_assign_file_to_block_uses_exiftool_when_sidecar_points_are_missing(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Embedded metadata remains the fallback when no sidecar GPS exists."""
    media_file = tmp_path / "VID_20260603_120000_00_001.insv"
    media_file.touch()
    called = False

    monkeypatch.setattr(
        gps_assignment,
        "extract_sidecar_points_with_diagnostics",
        lambda path: SidecarExtraction(points=[], files=[], warnings=[]),
    )

    def fake_exiftool(*args: Any, **kwargs: Any) -> list[tuple[float, float]]:
        nonlocal called
        called = True
        return [(-121.0, 38.0)]

    monkeypatch.setattr(gps_assignment, "exiftool_points", fake_exiftool)
    monkeypatch.setattr(
        gps_assignment,
        "blocks_for_point",
        lambda lon, lat, block_polygons, block_bounds=None: ["Cc"],
    )

    assignment = gps_assignment.assign_file_to_block(
        media_file,
        block_polygons={},
        use_exiftool=True,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=0,
    )

    assert called is True
    assert assignment.dominant_block == "Cc"
