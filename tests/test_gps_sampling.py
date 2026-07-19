"""Tests for generic GPS point sampling helpers."""

from __future__ import annotations

from scripts.ihv_sorter.gps_sampling import (
    aligned_point_indices,
    evenly_spaced_indices,
    sample_gps_points,
    sample_points_at_percent_intervals,
)


def test_sample_gps_points_preserves_endpoints_when_capped() -> None:
    """Endpoint-preserving samples keep the first and last GPS fixes."""

    points = [
        (-122.0, 38.0),
        (-122.1, 38.1),
        (-122.2, 38.2),
        (-122.3, 38.3),
    ]

    assert sample_gps_points(points, 2) == [points[0], points[-1]]


def test_evenly_spaced_indices_deduplicate_rounded_positions() -> None:
    """Rounded samples should not emit the same sequence index twice."""

    assert evenly_spaced_indices(total=3, sample_count=5) == [0, 1, 2]
    assert evenly_spaced_indices(total=0, sample_count=5) == []
    assert evenly_spaced_indices(total=4, sample_count=1) == [0]


def test_percent_interval_sampling_uses_fixed_checkpoints() -> None:
    """Percent checkpoint sampling should project checkpoints onto sequence indices."""

    points = [(-122.0 - index, 38.0 + index) for index in range(5)]

    assert sample_points_at_percent_intervals(points, interval_percent=50) == [
        points[0],
        points[2],
        points[4],
    ]


def test_aligned_point_indices_spread_points_across_files() -> None:
    """Folder-level sidecar point streams should align across the full file sequence."""

    assert aligned_point_indices(point_count=5, file_count=3) == [0, 2, 4]
    assert aligned_point_indices(point_count=5, file_count=1) == [0]
    assert aligned_point_indices(point_count=0, file_count=3) == []
