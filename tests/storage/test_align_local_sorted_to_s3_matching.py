"""Tests for local sorted-storage target matching policy."""

from __future__ import annotations

from storage.scripts.align_local_sorted_to_s3_matching import (
    choose_target,
    common_suffix_score,
    matching_prefix_move,
    normalize_path,
)
from storage.scripts.align_local_sorted_to_s3_report import PrefixMove
from tests.support.align_local_sorted_to_s3_test_support import object_entry


def _candidate_indexes(
    candidates: list,
) -> tuple[dict[tuple[str, int], list], dict[str, list]]:
    """Build the candidate lookup tables consumed by target matching."""

    by_name_size: dict[tuple[str, int], list] = {}
    by_name: dict[str, list] = {}
    for candidate in candidates:
        by_name_size.setdefault((candidate.name, candidate.size), []).append(candidate)
        by_name.setdefault(candidate.name, []).append(candidate)
    return by_name_size, by_name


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


def test_normalized_suffix_score_uses_casefolded_segments() -> None:
    """Case-only folder differences should not block suffix scoring."""

    assert normalize_path("H2/2025-08-28/M3M/DJI_0001.JPG") == "h2/2025-08-28/m3m/dji_0001.jpg"
    assert (
        common_suffix_score(
            "H2/2025-08-28/M3M/DJI_0001.JPG",
            "H4/2025-08-28/m3m/DJI_0001.JPG",
        )
        == 3
    )


def test_choose_target_uses_unique_best_suffix_for_ambiguous_candidates() -> None:
    """Ambiguous filename matches should resolve only when one path is closest."""

    local = object_entry("H2/2025-08-28/m3m/images/DJI_0001.JPG", 12)
    candidates = [
        object_entry("H4/2025-08-28/m3m/images/DJI_0001.JPG", 12),
        object_entry("H5/older/m3m/images/DJI_0001.JPG", 12),
    ]
    by_name_size, by_name = _candidate_indexes(candidates)

    assert choose_target(local, by_name_size, by_name) == candidates[0]


def test_choose_target_rejects_tied_suffix_scores() -> None:
    """A tie between plausible S3 targets should stay unmatched for review."""

    local = object_entry("H2/old/m3m/images/DJI_0001.JPG", 12)
    candidates = [
        object_entry("H4/new-a/m3m/images/DJI_0001.JPG", 12),
        object_entry("H5/new-b/m3m/images/DJI_0001.JPG", 12),
    ]
    by_name_size, by_name = _candidate_indexes(candidates)

    assert choose_target(local, by_name_size, by_name) is None
