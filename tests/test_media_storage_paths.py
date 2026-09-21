"""Keep raw capture and processing-output locations aligned across boundary aliases."""

import pytest

from ingestion.media_storage_paths import canonical_set_path, published_set_prefix


@pytest.mark.parametrize(
    "boundary,canonical",
    [("B North", "B-North"), ("b-north", "B-North"), ("B_North", "B-North")],
)
def test_output_uses_same_canonical_set_tree(boundary, canonical):
    """Different display aliases must converge without changing capture identity."""
    tail = "2026-07-01/m3m/DJI_202607011200_001"
    raw = f"IHV/SORTED/BLOCKS/{boundary}/{tail}"
    assert published_set_prefix(raw) == f"IHV/PUBLISHED/BLOCKS/{canonical}/{tail}"


def test_route_path_keeps_ugcs_collection():
    """A route cannot become a vineyard block during output planning."""
    assert published_set_prefix("IHV/SORTED/UGCS/Big 2/2026-07-01/m3m/set") == (
        "IHV/PUBLISHED/UGCS/Big-2/2026-07-01/m3m/set"
    )


def test_group_aliases_converge_independent_of_member_order():
    """A combined boundary uses one canonical folder for every equivalent spelling."""
    assert canonical_set_path("UGCS/Big 3+Big-1+big_3/2026-07-01/m3m/set") == (
        "UGCS/Big-1+Big-3/2026-07-01/m3m/set"
    )


@pytest.mark.parametrize("path", ["", "/BLOCKS/F", "BLOCKS/../F", "BLOCKS//F", "BLOCKS/F\n"])
def test_path_rejects_unsafe_components(path):
    """Reject paths that could escape the selected output tree."""
    with pytest.raises(ValueError):
        canonical_set_path(path)


def test_unsorted_source_needs_a_sorted_assignment():
    """Missing reviewed storage assignments must not create outputs in intake."""
    with pytest.raises(ValueError):
        published_set_prefix("IHV_UPLOAD/_unsorted/M3M/set")
