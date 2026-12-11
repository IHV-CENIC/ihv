"""Keep reviewed OFFICE destinations outside the vineyard BLOCKS collection."""

import pytest

from ingestion.storage.prefixes import processed_prefix, sorted_set_prefix
from ingestion.review.review_action_candidate_updates import apply_block_override
from ingestion.storage.sorted_paths import parse_sorted_set_path
from ingestion.intake.unsorted_intake_paths import sorting_destination_prefix


@pytest.mark.parametrize("location", ["OFFICE", "office"])
def test_office_builders_share_top_level_destination(location: str) -> None:
    """Every path builder maps OFFICE, in any case, to the top-level OFFICE prefix."""
    expected = "IHV/SORTED/OFFICE/2026-06-09/i360/capture/"
    assert sorted_set_prefix(location, "2026-06-09", "i360", "capture") == expected
    assert (
        processed_prefix(location, "2026-06-09", "i360", "panorama", set_name="capture")
        == expected.replace("/SORTED/", "/PUBLISHED/") + "derivatives/panorama/"
    )
    for root in ["IHV/SORTED", "IHV/SORTED/BLOCKS"]:
        assert (
            sorting_destination_prefix(
                root,
                block_id=location,
                capture_date="2026-06-09",
                source="i360",
                set_name="capture",
            )
            == expected
        )


@pytest.mark.parametrize("old", ["BLOCKS/_review", "BLOCKS/OFFICE", "OFFICE", "UGCS/Big-1"])
def test_review_office_uses_canonical_root_and_can_return_to_block(old: str) -> None:
    """An OFFICE override uses the top-level OFFICE root, and a block override undoes it."""
    candidate = {
        "capture_date": "2026-06-09",
        "source": "i360",
        "set_name": "capture",
        "destination_prefix": f"IHV/SORTED/{old}/2026-06-09/i360/capture/",
    }
    apply_block_override({"bucket": "ihv-cenic"}, candidate, "OFFICE", None, None)
    assert candidate["destination_prefix"] == "IHV/SORTED/OFFICE/2026-06-09/i360/capture/"
    apply_block_override({"bucket": "ihv-cenic"}, candidate, "H4", None, None)
    assert candidate["destination_prefix"] == "IHV/SORTED/BLOCKS/H4/2026-06-09/i360/capture/"


def test_office_legacy_and_canonical_paths_parse_same_identity() -> None:
    """Legacy BLOCKS/OFFICE and top-level OFFICE paths parse to the same set identity."""
    for prefix in ["OFFICE", "BLOCKS/OFFICE"]:
        parts = parse_sorted_set_path(prefix + "/2026-06-09/i360/capture")
        assert (parts.block_id, parts.capture_date, parts.source) == (
            "OFFICE",
            "2026-06-09",
            "i360",
        )
