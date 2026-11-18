"""Tests for sorter GPS assignment projection helpers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from dataclasses import replace
from types import SimpleNamespace

import pytest

from ingestion.sorter import gps_assignment_sets
from ingestion.sorter.models import FileAssignment, MediaSet


def _assignment(file_name: str, block: str) -> FileAssignment:
    """Build a minimal file assignment for projection-helper tests."""

    return FileAssignment(
        file_name=file_name,
        dominant_block=block,
        point_count=1,
        block_counts=Counter({block: 1}),
        point_blocks=[block],
        gps_warnings=["sample warning"],
    )


def test_expand_sampled_assignments_projects_nearest_sample() -> None:
    """Sparse metadata assignments should fill every file from the nearest sample."""

    media_files = [Path(f"DJI_{index:04d}.JPG") for index in range(5)]
    sampled = {
        0: _assignment("DJI_0000.JPG", "H2"),
        4: _assignment("DJI_0004.JPG", "H4"),
    }

    assignments = gps_assignment_sets._expand_sampled_assignments(media_files, sampled)

    assert [item.dominant_block for item in assignments] == [
        "H2",
        "H2",
        "H2",
        "H4",
        "H4",
    ]
    assert assignments[0].point_count == 1
    assert assignments[1].point_count == 0
    assert assignments[1].derived_from_file == "DJI_0000.JPG"
    assert assignments[4].derived_from_file == ""
    assert assignments[1].gps_warnings == ["sample warning"]
    assignments[1].block_counts["H2"] = 99
    assignments[1].gps_warnings.append("derived warning")
    assert sampled[0].block_counts["H2"] == 1
    assert sampled[0].gps_warnings == ["sample warning"]


def test_assign_folder_files_from_sidecar_aligns_points_to_files(monkeypatch) -> None:
    """Folder sidecar GPS points should be spread across the ordered media files."""

    seen: list[tuple[str, float, float]] = []

    def fake_assignment_for_point(
        file_name: str,
        lon: float,
        lat: float,
        block_polygons: dict[str, list[list[tuple[float, float]]]],
        block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
    ) -> FileAssignment:
        """Capture aligned point inputs and return a deterministic assignment."""

        seen.append((file_name, lon, lat))
        return _assignment(file_name, f"block-{len(seen)}")

    monkeypatch.setattr(
        gps_assignment_sets,
        "assignment_for_point",
        fake_assignment_for_point,
    )

    assignments = gps_assignment_sets._assign_folder_files_from_sidecar(
        [Path("a.jpg"), Path("b.jpg"), Path("c.jpg")],
        [
            (-122.0, 38.0),
            (-122.1, 38.1),
            (-122.2, 38.2),
            (-122.3, 38.3),
            (-122.4, 38.4),
        ],
        block_polygons={},
    )

    assert seen == [
        ("a.jpg", -122.0, 38.0),
        ("b.jpg", -122.2, 38.2),
        ("c.jpg", -122.4, 38.4),
    ]
    assert [item.dominant_block for item in assignments] == [
        "block-1",
        "block-2",
        "block-3",
    ]


@pytest.mark.parametrize("force_metadata", [False, True])
def test_set_assignment_overlays_only_more_specific_metadata(
    monkeypatch, force_metadata
) -> None:
    """Keep sidecar assignments unless sampled metadata supplies a block or GPS points."""
    files = [Path("media") / name for name in ("a.jpg", "b.jpg", "c.jpg")]
    sampled = []
    events = []
    progress = SimpleNamespace(current_file=None, write=lambda **event: events.append(event))
    monkeypatch.setattr(
        gps_assignment_sets,
        "parse_folder_sidecar_points",
        lambda path: [(-122.0, 38.0)] * 3,
    )
    monkeypatch.setattr(
        gps_assignment_sets,
        "assignment_for_point",
        lambda filename, *args, **kwargs: _assignment(filename, "H2"),
    )

    def read_metadata(path, **kwargs):
        """Return unknown metadata, retaining whether the read found GPS evidence."""
        sampled.append(path)
        return replace(
            _assignment(path.name, "UNKNOWN"), point_count=1 if path == files[-1] else 0
        )

    monkeypatch.setattr(gps_assignment_sets, "assign_media_file_to_block", read_metadata)
    settings = gps_assignment_sets.GpsAssignmentSettings(
        s3ctx=None,
        block_polygons={},
        use_exiftool=True,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=10,
        block_bounds=None,
        folder_density=2,
        force_sidecar_and_metadata=force_metadata,
    )
    assignments = gps_assignment_sets.assign_media_set(
        MediaSet(source="M3M", mode="folder-set", set_path=Path("media"), media_files=files),
        media_files=files,
        settings=settings,
        progress=progress,
    )
    assert [assignment.dominant_block for assignment in assignments] == (
        ["H2", "H2", "UNKNOWN"] if force_metadata else ["H2"] * 3
    )
    assert sampled == ([files[0], files[-1]] if force_metadata else [])
    assert [event["phase"] for event in events] == (
        ["analyzing_file"] * 2 if force_metadata else []
    )
    assert progress.current_file == ("c.jpg" if force_metadata else None)
