"""Tests for matching local sorted-storage paths to applied prefix moves."""

from __future__ import annotations

from storage.scripts.align_local_sorted_to_s3_matching import matching_prefix_move
from storage.scripts.align_local_sorted_to_s3_report import PrefixMove


def test_matching_prefix_move_respects_path_boundaries() -> None:
    """Prefix moves should match full path segments, not same-prefix siblings."""

    prefix_moves = [PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")]

    assert matching_prefix_move("Cd/2025-12-15/mini/images/DJI_0001.JPG", prefix_moves)
    assert (
        matching_prefix_move(
            "Cd/2025-12-15/mini/images-extra/DJI_0001.JPG",
            prefix_moves,
        )
        is None
    )
