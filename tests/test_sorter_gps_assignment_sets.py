"""Tests for sorter GPS assignment projection helpers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from scripts.ihv_sorter import gps_assignment_projection
from scripts.ihv_sorter.models import FileAssignment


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

    assignments = gps_assignment_projection.expand_sampled_assignments(media_files, sampled)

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
        gps_assignment_projection,
        "assignment_for_point",
        fake_assignment_for_point,
    )

    assignments = gps_assignment_projection.assign_folder_files_from_sidecar(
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
