"""Keep the first-seen identity of a capture through verified moves and splits."""

from pathlib import Path

import pytest

from ingestion.odm.survey.relocations import SourceRelocations

UNSORTED = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291149_001/"
BIG_1 = "IHV/SORTED/UGCS/Big-1/2026-06-29/m3m/DJI_202606291149_001/"
BIG_2 = "IHV/SORTED/UGCS/Big-2/2026-06-29/m3m/DJI_202606291149_001/"


def _inventory(prefix, names, *, etag="abc", size=10):
    """Return a bounded inventory in the shape that ``source_inventory`` writes."""
    return dict(
        prefix=prefix,
        objects=[dict(key=prefix + name, size=size, etag=f'"{etag}"') for name in names],
    )


NAMES = ["DJI_0010_MS_G.TIF", "DJI_0010_MS_R.TIF", "DJI_0020_MS_G.TIF", "DJI_0020_MS_R.TIF"]


def _moved():
    """Return a ledger that holds one move of the unsorted flight into its Big 1 folder."""
    return SourceRelocations().record(_inventory(UNSORTED, NAMES), [_inventory(BIG_1, NAMES)])


def test_a_move_resolves_each_new_key_and_prefix_to_its_first_seen_location():
    """A moved capture keeps the keys and prefix where the survey first saw it."""
    ledger = _moved()

    assert ledger.first_seen_key(BIG_1 + NAMES[2]) == UNSORTED + NAMES[2]
    assert ledger.first_seen_prefix(BIG_1) == UNSORTED
    assert ledger.first_seen_prefix(BIG_1.rstrip("/")) == UNSORTED


def test_unrelocated_keys_and_prefixes_resolve_to_themselves():
    """A key or prefix that never moved is its own first-seen location."""
    ledger = SourceRelocations()

    assert ledger.first_seen_key(UNSORTED + NAMES[0]) == UNSORTED + NAMES[0]
    assert ledger.first_seen_prefix(UNSORTED) == UNSORTED


def test_a_split_maps_every_piece_back_to_one_first_seen_prefix():
    """Route pieces of one flight resolve to the one capture the survey first saw."""
    ledger = SourceRelocations().record(
        _inventory(UNSORTED, NAMES),
        [_inventory(BIG_1, NAMES[:2]), _inventory(BIG_2, NAMES[2:])],
    )

    assert ledger.first_seen_prefix(BIG_1) == UNSORTED
    assert ledger.first_seen_prefix(BIG_2) == UNSORTED
    assert ledger.first_seen_key(BIG_2 + NAMES[3]) == UNSORTED + NAMES[3]


def test_a_second_move_still_resolves_to_the_first_location():
    """A chain of moves keeps the original identity, not the intermediate one."""
    ledger = _moved()
    later = "IHV/SORTED/UGCS/Big-1+Big-2/2026-06-29/m3m/DJI_202606291149_001/"
    ledger = ledger.record(_inventory(BIG_1, NAMES), [_inventory(later, NAMES)])

    assert ledger.first_seen_key(later + NAMES[1]) == UNSORTED + NAMES[1]
    assert ledger.first_seen_prefix(later) == UNSORTED


def test_the_ledger_survives_a_json_round_trip(tmp_path: Path):
    """The saved ledger reads back with the same resolutions."""
    path = tmp_path / "survey-areas" / "relocations.json"
    _moved().save(path)

    loaded = SourceRelocations.load(path)

    assert loaded.first_seen_key(BIG_1 + NAMES[0]) == UNSORTED + NAMES[0]
    assert SourceRelocations.load(tmp_path / "absent.json").first_seen_prefix(BIG_1) == BIG_1


def test_a_multipart_copy_may_change_the_etag_but_not_the_size():
    """A server-side copy of a multipart object gets a new ETag with the same bytes."""
    old = _inventory(UNSORTED, NAMES, etag="d41d8cd9-3")
    ledger = SourceRelocations().record(old, [_inventory(BIG_1, NAMES, etag="9e107d9d")])

    assert ledger.first_seen_prefix(BIG_1) == UNSORTED


@pytest.mark.parametrize(
    "pieces, message",
    [
        ([_inventory(BIG_1, NAMES[:3])], "missing"),
        ([_inventory(BIG_1, NAMES + ["DJI_0030_MS_G.TIF"])], "not in the original"),
        ([_inventory(BIG_1, NAMES[:2]), _inventory(BIG_2, NAMES[1:])], "more than one piece"),
        ([_inventory(BIG_1, NAMES, size=11)], "size"),
        ([_inventory(BIG_1, NAMES, etag="other")], "ETag"),
        ([_inventory(UNSORTED, NAMES)], "same prefix"),
        ([], "at least one piece"),
    ],
)
def test_a_piece_list_that_is_not_an_exact_copy_is_refused(pieces, message):
    """Refuse a relocation unless the pieces hold exactly the original files."""
    with pytest.raises(ValueError, match=message):
        SourceRelocations().record(_inventory(UNSORTED, NAMES), pieces)


def test_a_piece_cannot_join_files_of_two_first_seen_captures():
    """A destination prefix belongs to one capture, so a second capture cannot reuse it."""
    other = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291224_002/"
    ledger = _moved()

    with pytest.raises(ValueError, match="another capture"):
        ledger.record(_inventory(other, ["X.TIF"]), [_inventory(BIG_1, ["X.TIF"])])


def test_current_objects_read_back_as_the_first_seen_inventory():
    """A multipart copy with a new ETag still lists as the objects the survey first saw."""
    old = _inventory(UNSORTED, NAMES, etag="d41d8cd9-3")
    ledger = SourceRelocations().record(
        old, [_inventory(BIG_1, NAMES[:2], etag="aa"), _inventory(BIG_2, NAMES[2:], etag="aa")]
    )
    current = _inventory(BIG_1, NAMES[:2], etag="aa")["objects"]
    current += _inventory(BIG_2, NAMES[2:], etag="aa")["objects"]

    assert ledger.first_seen_objects(current) == old["objects"]


def test_current_keys_map_relocated_first_seen_keys_only():
    """Downloads find each relocated object at its current key, and others stay unmapped."""
    ledger = SourceRelocations().record(
        _inventory(UNSORTED, NAMES),
        [_inventory(BIG_1, NAMES[:2]), _inventory(BIG_2, NAMES[2:])],
    )
    other = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291224_002/X.TIF"

    assert ledger.current_keys([UNSORTED + NAMES[0], UNSORTED + NAMES[3], other]) == {
        UNSORTED + NAMES[0]: BIG_1 + NAMES[0],
        UNSORTED + NAMES[3]: BIG_2 + NAMES[3],
    }


def test_a_changed_copy_keeps_its_current_key_so_the_inventory_changes():
    """A file that changed after the move must not pass as the first-seen object."""
    ledger = _moved()
    changed = [dict(key=BIG_1 + NAMES[0], size=99, etag='"abc"')]

    assert ledger.first_seen_objects(changed) == changed


def test_a_chain_of_moves_lists_only_the_current_folders():
    """After a second move the empty middle folder is no longer a piece of the capture."""
    later = "IHV/SORTED/UGCS/Big-1+Big-2/2026-06-29/m3m/DJI_202606291149_001/"
    ledger = _moved().record(_inventory(BIG_1, NAMES), [_inventory(later, NAMES)])

    assert ledger.current_prefixes(UNSORTED) == [later]
    assert ledger.is_piece(later) and not ledger.is_piece(BIG_1)
    assert ledger.current_prefixes(BIG_2) == [BIG_2]
