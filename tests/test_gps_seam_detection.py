"""Tests for direct seam-boundary analysis and hard-transition summaries."""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

import pytest

from scripts.ihv_sorter import set_report_gps_seam, set_report_seam_analysis
from scripts.ihv_sorter.kml_distance import haversine_dist_m
from scripts.ihv_sorter.models import FileAssignment
from scripts.ihv_sorter.set_report_gps_seam import build_folder_gps_seam_summary
from scripts.ihv_sorter.set_report_seam_analysis import locate_seam_boundary


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _asgn(
    name: str,
    block: str,
    *,
    gps: tuple[float, float] | None = None,
) -> FileAssignment:
    """Build a minimal file assignment record for seam-detection tests."""
    return FileAssignment(
        file_name=name,
        dominant_block=block,
        point_count=1 if gps else 0,
        block_counts=Counter({block: 1}) if block != "UNKNOWN" else Counter(),
        point_blocks=[block],
        gps_point=gps,
    )


# Block ordering map: blocks spaced 2 apart so any pair triggers "hard" seam.
BLOCK_ORDER = {"A": 0, "B": 2, "C": 4, "D": 6}


# ---------------------------------------------------------------------------
# haversine_dist_m
# ---------------------------------------------------------------------------


class TestHaversineDistM:
    """Exercise the distance helper used by seam-boundary analysis."""

    def test_same_point_is_zero(self) -> None:
        """Verify zero distance when both coordinates are identical."""
        assert haversine_dist_m(-122.4, 38.5, -122.4, 38.5) == pytest.approx(
            0.0,
            abs=1e-6,
        )

    def test_known_distance(self) -> None:
        """Verify one degree of latitude stays within the expected haversine range."""
        # Roughly 1 degree of latitude ≈ 111 km at the equator.
        d = haversine_dist_m(0.0, 0.0, 0.0, 1.0)
        assert 110_000 < d < 112_000

    def test_symmetric(self) -> None:
        """Verify the distance calculation is symmetric across argument order."""
        d1 = haversine_dist_m(-122.4, 38.5, -122.3, 38.6)
        d2 = haversine_dist_m(-122.3, 38.6, -122.4, 38.5)
        assert d1 == pytest.approx(d2, rel=1e-9)

    def test_lon_displacement(self) -> None:
        """Verify a small east-west offset near 38°N lands in the expected meter range."""
        # Small east displacement near 38° N latitude.
        d = haversine_dist_m(-122.4, 38.0, -122.3, 38.0)
        # 0.1° lon at 38° N ≈ 8 700 m
        assert 8_000 < d < 9_500


# ---------------------------------------------------------------------------
# locate_seam_boundary
# ---------------------------------------------------------------------------


class TestLocateSeamBoundary:
    """Cover the low-level seam-boundary locator across GPS and timestamp inputs."""

    def test_gps_jump_detected_at_single_pair(self) -> None:
        """Verify a single large GPS jump is reported as the seam boundary."""
        asgns = [
            _asgn("a.jpg", "A", gps=(-122.40, 38.50)),
            _asgn("b.jpg", "B", gps=(-121.90, 38.50)),  # large jump
        ]
        result = locate_seam_boundary(asgns, 0, 1, media_files=None)
        assert result["gps_seam_before"] == "a.jpg"
        assert result["gps_seam_after"] == "b.jpg"
        assert result["gps_distance_m"] == pytest.approx(
            haversine_dist_m(-122.40, 38.50, -121.90, 38.50), rel=0.01
        )

    def test_largest_gps_jump_chosen_across_multiple_pairs(self) -> None:
        """Verify GPS seam detection picks the largest jump within the candidate span."""
        asgns = [
            _asgn("a.jpg", "A", gps=(-122.40, 38.50)),
            _asgn("b.jpg", "UNKNOWN", gps=(-122.39, 38.50)),  # small jump
            _asgn("c.jpg", "B", gps=(-121.80, 38.50)),  # large jump
        ]
        result = locate_seam_boundary(asgns, 0, 2, media_files=None)
        assert result["gps_seam_before"] == "b.jpg"
        assert result["gps_seam_after"] == "c.jpg"

    def test_no_gps_points_returns_empty(self) -> None:
        """Verify GPS seam fields are omitted when no assignments carry GPS points."""
        asgns = [
            _asgn("a.jpg", "A"),
            _asgn("b.jpg", "B"),
        ]
        result = locate_seam_boundary(asgns, 0, 1, media_files=None)
        assert "gps_seam_before" not in result
        assert "gps_distance_m" not in result

    def test_timestamp_gap_detected_via_media_files(self, tmp_path: Path) -> None:
        """Timestamp gap is found from file mtime when media_files are provided."""
        file_a = tmp_path / "a.jpg"
        file_b = tmp_path / "b.jpg"
        file_a.write_bytes(b"img")
        file_b.write_bytes(b"img")
        # Force a large mtime difference
        os.utime(file_a, (1_000_000.0, 1_000_000.0))
        os.utime(file_b, (1_000_000.0 + 300.0, 1_000_000.0 + 300.0))  # 300 s gap

        asgns = [
            _asgn("a.jpg", "A"),
            _asgn("b.jpg", "B"),
        ]
        result = locate_seam_boundary(asgns, 0, 1, media_files=[file_a, file_b])
        assert result["timestamp_seam_before"] == "a.jpg"
        assert result["timestamp_seam_after"] == "b.jpg"
        assert result["timestamp_gap_s"] == pytest.approx(300.0, abs=1.0)

    def test_largest_timestamp_gap_chosen(self, tmp_path: Path) -> None:
        """Verify timestamp seam detection chooses the largest gap in the scanned range."""
        files = []
        mtimes = [1_000_000.0, 1_000_001.0, 1_001_000.0]  # big gap at index 1->2
        for idx, mtime in enumerate(mtimes):
            p = tmp_path / f"f{idx}.jpg"
            p.write_bytes(b"img")
            os.utime(p, (mtime, mtime))
            files.append(p)

        asgns = [_asgn(f"f{i}.jpg", "A" if i < 2 else "B") for i in range(3)]
        result = locate_seam_boundary(asgns, 0, 2, media_files=files)
        assert result["timestamp_seam_before"] == "f1.jpg"
        assert result["timestamp_seam_after"] == "f2.jpg"

    def test_missing_media_file_skipped_gracefully(self, tmp_path: Path) -> None:
        """Verify missing local media files do not crash timestamp seam analysis."""
        existing = tmp_path / "a.jpg"
        existing.write_bytes(b"img")
        asgns = [
            _asgn("a.jpg", "A"),
            _asgn("missing.jpg", "B"),
        ]
        # Should not raise even though "missing.jpg" is absent from media_files
        result = locate_seam_boundary(asgns, 0, 1, media_files=[existing])
        assert "timestamp_seam_before" not in result

    def test_from_equals_to_returns_empty(self) -> None:
        """Verify seam lookup returns an empty payload for a zero-width span."""
        asgns = [_asgn("a.jpg", "A", gps=(-122.4, 38.5))]
        result = locate_seam_boundary(asgns, 0, 0, media_files=None)
        assert result == {}

    def test_summary_composes_the_direct_owner_without_forwarding_it(self) -> None:
        """Keep boundary analysis public only from its direct module."""

        summary_source = Path(set_report_gps_seam.__file__).read_text(encoding="utf-8")

        assert set_report_seam_analysis.__all__ == ["locate_seam_boundary"]
        assert not hasattr(set_report_gps_seam, "locate_seam_boundary")
        assert "_set_report_seam_analysis.locate_seam_boundary(" in summary_source


# ---------------------------------------------------------------------------
# build_folder_gps_seam_summary
# ---------------------------------------------------------------------------


class TestBuildFolderGpsSeamSummary:
    """Cover the folder-level seam summary builder for hard block transitions."""

    def test_no_seam_when_block_order_is_none(self) -> None:
        """Verify folder seam summaries are disabled when no block ordering is supplied."""
        asgns = [_asgn("a.jpg", "A"), _asgn("b.jpg", "B")]
        assert build_folder_gps_seam_summary(asgns, None) is None

    def test_no_seam_when_adjacent_blocks(self) -> None:
        """Verify adjacent block transitions are not reported as hard seams."""
        # A=0, B=2 but order map makes them adjacent
        order = {"A": 0, "B": 1}
        asgns = [_asgn("a.jpg", "A"), _asgn("b.jpg", "B")]
        assert build_folder_gps_seam_summary(asgns, order) is None

    def test_hard_seam_detected(self) -> None:
        """Verify non-adjacent block transitions produce a detected seam summary."""
        asgns = [
            _asgn("a.jpg", "A", gps=(-122.40, 38.50)),
            _asgn("b.jpg", "C", gps=(-122.00, 38.50)),
        ]
        result = build_folder_gps_seam_summary(asgns, BLOCK_ORDER)
        assert result is not None
        assert result["detected"] is True
        assert result["seam_transition"]["before_block"] == "A"
        assert result["seam_transition"]["after_block"] == "C"
        assert result["seam_transition"]["block_gap"] == 4

    def test_seam_analysis_included(self) -> None:
        """Verify detected hard seams include the low-level GPS seam analysis payload."""
        asgns = [
            _asgn("a.jpg", "A", gps=(-122.40, 38.50)),
            _asgn("b.jpg", "C", gps=(-122.00, 38.50)),
        ]
        result = build_folder_gps_seam_summary(asgns, BLOCK_ORDER)
        assert result is not None
        analysis = result["seam_analysis"]
        assert "gps_seam_before" in analysis
        assert "gps_distance_m" in analysis
        assert analysis["gps_distance_m"] > 0

    def test_seam_analysis_empty_without_gps_points(self) -> None:
        """Verify seam summaries keep an empty analysis payload when no GPS points exist."""
        asgns = [
            _asgn("a.jpg", "A"),
            _asgn("b.jpg", "C"),
        ]
        result = build_folder_gps_seam_summary(asgns, BLOCK_ORDER)
        assert result is not None
        assert result["seam_analysis"] == {}

    def test_unknown_blocks_between_seam_boundary_are_scanned(self) -> None:
        """UNKNOWN files between block runs are included in seam scan."""
        asgns = [
            _asgn("a.jpg", "A", gps=(-122.40, 38.50)),
            _asgn("u1.jpg", "UNKNOWN", gps=(-122.20, 38.50)),
            _asgn("b.jpg", "C", gps=(-122.00, 38.50)),
        ]
        result = build_folder_gps_seam_summary(asgns, BLOCK_ORDER)
        assert result is not None
        analysis = result["seam_analysis"]
        # The largest GPS jump lands somewhere in the [a.jpg, u1.jpg, b.jpg] span
        assert "gps_seam_before" in analysis
        assert "gps_distance_m" in analysis

    def test_media_files_enable_timestamp_analysis(self, tmp_path: Path) -> None:
        """Verify seam summaries include timestamp-gap analysis when media files are
        supplied."""
        file_a = tmp_path / "a.jpg"
        file_b = tmp_path / "b.jpg"
        file_a.write_bytes(b"img")
        file_b.write_bytes(b"img")
        os.utime(file_a, (1_000_000.0, 1_000_000.0))
        os.utime(file_b, (1_000_600.0, 1_000_600.0))  # 600 s gap

        asgns = [
            _asgn("a.jpg", "A", gps=(-122.40, 38.50)),
            _asgn("b.jpg", "C", gps=(-122.00, 38.50)),
        ]
        result = build_folder_gps_seam_summary(asgns, BLOCK_ORDER, [file_a, file_b])
        assert result is not None
        analysis = result["seam_analysis"]
        assert analysis.get("timestamp_gap_s") == pytest.approx(600.0, abs=1.0)
        assert analysis["timestamp_seam_before"] == "a.jpg"
        assert analysis["timestamp_seam_after"] == "b.jpg"
