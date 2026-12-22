"""Keep the first-seen identity of captures through verified moves, splits, and combines."""

from pathlib import Path

import pytest

from ingestion.odm.survey.relocations import SourceRelocations, capture_unit

UNSORTED = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291149_001/"
OTHER = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291224_002/"
BIG_1 = "IHV/SORTED/UGCS/Big-1/2026-06-29/m3m/DJI_202606291149_001/"
BIG_2 = "IHV/SORTED/UGCS/Big-2/2026-06-29/m3m/DJI_202606291149_001/"
BIG_12 = "IHV/SORTED/UGCS/Big-1+Big-2/2026-06-29/m3m/DJI_202606291149_001/"
BIG_23 = "IHV/SORTED/UGCS/Big-2+Big-3/2026-06-29/m3m/DJI_202606291149_001/"
COMBINED = "IHV/SORTED/BLOCKS/P+Q/2026-06-29/m3m/DJI_202606291149_001/"
AT = "2026-12-22T19:00:00Z"
LATER = "2026-12-23T19:00:00Z"
# Two captures of two band images each. NAMES[:2] is one capture and NAMES[2:] the other.
NAMES = [
    "DJI_20260629115001_0001_MS_G.TIF",
    "DJI_20260629115001_0001_MS_R.TIF",
    "DJI_20260629115201_0002_MS_G.TIF",
    "DJI_20260629115201_0002_MS_R.TIF",
]
OTHER_NAMES = ["DJI_20260629122501_0001_MS_G.TIF", "DJI_20260629122501_0001_MS_R.TIF"]
# Folder sidecars that belong to the whole flight.
FLIGHT = ["DJI_202606291149_001_PPKNAV.nav", "DJI_202606291149_001_Timestamp.MRK"]
VIDEO = "IHV_UPLOAD/_unsorted/M3M/DJI_202602081748_004/"
CLIP = [
    "DJI_20260208175016_0002_D_point1.MP4",
    "DJI_20260208175016_0002_D_point1.SRT",
    "DJI_20260208175016_0002_F_point1.MP4",
    "DJI_20260208175016_0002_F_point1.SRT",
    ".DJI_20260208175016_0002_F_point1.MP4.trinf",
]
NEXT_CLIP = ["DJI_20260208175422_0003_D_point2.MP4", "DJI_20260208175422_0003_F_point2.MP4"]


def _inventory(prefix, names, *, etag="abc", size=10):
    """Return a bounded inventory in the shape that ``source_inventory`` writes."""
    return dict(
        prefix=prefix,
        objects=[dict(key=prefix + name, size=size, etag=f'"{etag}"') for name in names],
    )


def _moved():
    """Return a ledger that holds one move of the unsorted flight into its Big 1 folder."""
    return SourceRelocations().record(
        [_inventory(UNSORTED, NAMES)], [_inventory(BIG_1, NAMES)], at=AT
    )


def _split():
    """Return a ledger that holds one split of the unsorted flight into two routes."""
    return SourceRelocations().record(
        [_inventory(UNSORTED, NAMES)],
        [_inventory(BIG_1, NAMES[:2]), _inventory(BIG_2, NAMES[2:])],
        at=AT,
    )


def test_a_move_resolves_each_new_key_and_folder_to_its_first_seen_location():
    """A moved capture keeps the keys and folder where the survey first saw it."""
    ledger = _moved()

    assert ledger.first_seen_key(BIG_1 + NAMES[2]) == UNSORTED + NAMES[2]
    assert ledger.first_seen_prefix(BIG_1) == UNSORTED
    assert ledger.first_seen_prefix(BIG_1.rstrip("/")) == UNSORTED
    assert ledger.current_prefixes(UNSORTED) == [BIG_1]
    assert ledger.history == [{"at": AT, "from": [UNSORTED], "to": [BIG_1]}]


def test_unrelocated_keys_and_folders_resolve_to_themselves():
    """A key or folder that never moved is its own first-seen location."""
    ledger = SourceRelocations()

    assert ledger.first_seen_key(UNSORTED + NAMES[0]) == UNSORTED + NAMES[0]
    assert ledger.first_seen_prefix(UNSORTED) == UNSORTED
    assert ledger.current_prefixes(UNSORTED) == [UNSORTED]
    assert not ledger.is_relocated(UNSORTED) and not ledger.is_piece(UNSORTED)


def test_a_split_keeps_the_original_folder_and_both_new_folders():
    """Route pieces of one flight resolve to the one capture the survey first saw."""
    ledger = _split()

    assert ledger.first_seen_prefix(BIG_1) == UNSORTED
    assert ledger.first_seen_prefix(BIG_2) == UNSORTED
    assert ledger.current_prefixes(UNSORTED) == [BIG_1, BIG_2]
    assert ledger.first_seen_key(BIG_2 + NAMES[3]) == UNSORTED + NAMES[3]
    assert ledger.history == [{"at": AT, "from": [UNSORTED], "to": [BIG_1, BIG_2]}]


def test_a_folder_holds_one_capture_so_captures_combine_in_a_group():
    """Two flights never share a folder. A processing group reads each from its own folder."""
    with pytest.raises(ValueError, match="processing group"):
        SourceRelocations().record(
            [_inventory(UNSORTED, NAMES), _inventory(OTHER, OTHER_NAMES)],
            [_inventory(COMBINED, NAMES + OTHER_NAMES)],
            at=AT,
        )


def test_a_piece_of_a_split_can_move_again():
    """Relocations stack: a route piece moves again and keeps its first-seen capture."""
    ledger = _split().record(
        [_inventory(BIG_2, NAMES[2:])], [_inventory(BIG_23, NAMES[2:])], at=LATER
    )

    assert ledger.current_prefixes(UNSORTED) == [BIG_1, BIG_23]
    assert ledger.first_seen_key(BIG_23 + NAMES[3]) == UNSORTED + NAMES[3]
    assert not ledger.is_piece(BIG_2) and ledger.is_piece(BIG_23)
    assert ledger.history[1] == {"at": LATER, "from": [BIG_2], "to": [BIG_23]}


@pytest.mark.parametrize("target", [BIG_12, BIG_1], ids=["new-folder", "into-a-piece"])
def test_pieces_of_one_capture_can_be_regrouped(target):
    """A later pass can put the route pieces of one flight back in one folder."""
    ledger = _split().record(
        [_inventory(BIG_1, NAMES[:2]), _inventory(BIG_2, NAMES[2:])],
        [_inventory(target, NAMES)],
        at=LATER,
    )

    assert ledger.current_prefixes(UNSORTED) == [target]
    assert ledger.first_seen_key(target + NAMES[3]) == UNSORTED + NAMES[3]
    assert ledger.first_seen_key(target + NAMES[0]) == UNSORTED + NAMES[0]
    assert ledger.history[1]["from"] == [BIG_1, BIG_2]


def test_a_second_move_still_resolves_to_the_first_location():
    """A chain of moves keeps the original identity, not the intermediate one."""
    ledger = _moved().record([_inventory(BIG_1, NAMES)], [_inventory(BIG_12, NAMES)], at=LATER)

    assert ledger.first_seen_key(BIG_12 + NAMES[1]) == UNSORTED + NAMES[1]
    assert ledger.first_seen_prefix(BIG_12) == UNSORTED
    assert ledger.current_prefixes(UNSORTED) == [BIG_12]
    assert ledger.is_piece(BIG_12) and not ledger.is_piece(BIG_1)
    assert ledger.current_prefixes(BIG_2) == [BIG_2]


def test_the_ledger_survives_a_json_round_trip(tmp_path: Path):
    """The saved ledger reads back with the same resolutions and history."""
    path = tmp_path / "survey-areas" / "relocations.json"
    _split().save(path)

    assert SourceRelocations.load(path) == _split()
    assert SourceRelocations.load(tmp_path / "absent.json") == SourceRelocations()


def test_a_multipart_copy_may_change_the_etag_but_not_the_size():
    """A server-side copy of a multipart object gets a new ETag with the same bytes."""
    old = _inventory(UNSORTED, NAMES, etag="d41d8cd9-3")
    pieces = [_inventory(BIG_1, NAMES, etag="9e107d9d")]

    assert (
        SourceRelocations().record([old], pieces, at=AT).first_seen_prefix(BIG_1) == UNSORTED
    )


@pytest.mark.parametrize(
    "originals, pieces, message",
    [
        ([_inventory(UNSORTED, NAMES)], [_inventory(BIG_1, NAMES[:3])], "missing"),
        (
            [_inventory(UNSORTED, NAMES)],
            [_inventory(BIG_1, NAMES + ["DJI_20260629115401_0003_MS_G.TIF"])],
            "not in an original",
        ),
        (
            [_inventory(UNSORTED, NAMES)],
            [_inventory(BIG_1, NAMES[:2]), _inventory(BIG_2, NAMES[1:])],
            "more than one piece",
        ),
        ([_inventory(UNSORTED, NAMES)], [_inventory(BIG_1, NAMES, size=11)], "size"),
        ([_inventory(UNSORTED, NAMES)], [_inventory(BIG_1, NAMES, etag="other")], "ETag"),
        ([_inventory(UNSORTED, NAMES)], [_inventory(UNSORTED, NAMES)], "move at least one"),
        ([_inventory(UNSORTED, NAMES)], [], "at least one piece"),
        ([], [_inventory(BIG_1, NAMES)], "at least one original"),
        (
            [_inventory(UNSORTED, NAMES), _inventory(OTHER, NAMES[:1])],
            [_inventory(BIG_1, NAMES)],
            "more than one original",
        ),
    ],
)
def test_pieces_that_are_not_an_exact_copy_are_refused(originals, pieces, message):
    """Refuse a relocation unless the pieces hold exactly the original files."""
    with pytest.raises(ValueError, match=message):
        SourceRelocations().record(originals, pieces, at=AT)


def test_a_folder_that_holds_relocated_files_must_be_an_original():
    """Files already in a destination stay recorded only when that folder is an original."""
    with pytest.raises(ValueError, match="must be an original"):
        _moved().record([_inventory(OTHER, NAMES)], [_inventory(BIG_1, NAMES)], at=AT)


def test_current_objects_read_back_as_the_first_seen_inventory():
    """A multipart copy with a new ETag still lists as the objects the survey first saw."""
    old = _inventory(UNSORTED, NAMES, etag="d41d8cd9-3")
    pieces = [_inventory(BIG_1, NAMES[:2], etag="aa"), _inventory(BIG_2, NAMES[2:], etag="aa")]
    ledger = SourceRelocations().record([old], pieces, at=AT)

    assert (
        ledger.first_seen_objects(pieces[0]["objects"] + pieces[1]["objects"])
        == old["objects"]
    )


@pytest.mark.parametrize(
    "item",
    [
        dict(key=BIG_1 + NAMES[0], size=99, etag='"abc"'),
        dict(key=BIG_1 + "DJI_0090_MS_G.TIF", size=10, etag='"abc"'),
    ],
    ids=["changed", "new"],
)
def test_a_changed_or_new_file_keeps_its_current_key_so_the_inventory_changes(item):
    """A file the ledger did not record must not pass as a first-seen object."""
    assert _moved().first_seen_objects([item]) == [item]


def test_current_keys_map_relocated_first_seen_keys_only():
    """Downloads find each relocated object at its current key, and others stay unmapped."""
    other = OTHER + OTHER_NAMES[0]

    assert _split().current_keys([UNSORTED + NAMES[0], UNSORTED + NAMES[3], other]) == {
        UNSORTED + NAMES[0]: BIG_1 + NAMES[0],
        UNSORTED + NAMES[3]: BIG_2 + NAMES[3],
    }


def _split_with_sidecars():
    """Split a flight with its folder sidecars, as the route splitter copies them."""
    return SourceRelocations().record(
        [_inventory(UNSORTED, NAMES + FLIGHT)],
        [_inventory(BIG_1, NAMES[:2] + FLIGHT), _inventory(BIG_2, NAMES[2:] + FLIGHT)],
        at=AT,
    )


def test_folder_sidecars_go_with_every_piece_of_a_split():
    """Each route piece keeps the MRK and PPK files, and both copies are one original."""
    ledger = _split_with_sidecars()
    current = [
        o
        for p, names in ((BIG_1, NAMES[:2] + FLIGHT), (BIG_2, NAMES[2:] + FLIGHT))
        for o in _inventory(p, names)["objects"]
    ]

    assert ledger.first_seen_key(BIG_2 + FLIGHT[1]) == UNSORTED + FLIGHT[1]
    assert ledger.first_seen_key(BIG_1 + FLIGHT[1]) == UNSORTED + FLIGHT[1]
    original = _inventory(UNSORTED, NAMES + FLIGHT)["objects"]
    assert ledger.first_seen_objects(current) == sorted(original, key=lambda o: o["key"])
    assert ledger.current_keys([UNSORTED + FLIGHT[1]]) == {
        UNSORTED + FLIGHT[1]: BIG_1 + FLIGHT[1]
    }


def test_a_piece_without_the_folder_sidecars_is_refused():
    """A route piece must not lose the MRK that its images need."""
    with pytest.raises(ValueError, match="must be in every piece"):
        SourceRelocations().record(
            [_inventory(UNSORTED, NAMES + FLIGHT)],
            [_inventory(BIG_1, NAMES[:2] + FLIGHT), _inventory(BIG_2, NAMES[2:])],
            at=AT,
        )


@pytest.mark.parametrize(
    "first, second",
    [
        (NAMES[:1], NAMES[1:]),
        (CLIP[:2], CLIP[2:] + NEXT_CLIP),
        (CLIP[:4] + NEXT_CLIP, CLIP[4:]),
    ],
    ids=["band-images", "video-pair-and-subtitles", "hidden-transfer-record"],
)
def test_files_of_one_capture_stay_in_one_piece(first, second):
    """A capture, a D and F video pair with its SRTs, or a hidden record never splits."""
    names = first + second
    folder = VIDEO if first[0].startswith(("DJI_20260208", ".DJI")) else UNSORTED
    with pytest.raises(ValueError, match="split across pieces"):
        SourceRelocations().record(
            [_inventory(folder, names)],
            [_inventory(BIG_1, first), _inventory(BIG_2, second)],
            at=AT,
        )


def test_a_video_segment_moves_with_its_subtitles_and_empty_files():
    """A segment piece takes its pair, its SRTs, and its hidden record, even at 0 bytes."""
    original = _inventory(VIDEO, CLIP + NEXT_CLIP)
    original["objects"][1]["size"] = 0
    first = dict(
        prefix=BIG_1,
        objects=[dict(o, key=BIG_1 + o["key"][len(VIDEO) :]) for o in original["objects"][:5]],
    )
    ledger = SourceRelocations().record(
        [original], [first, _inventory(BIG_2, NEXT_CLIP)], at=AT
    )

    assert ledger.first_seen_key(BIG_1 + CLIP[1]) == VIDEO + CLIP[1]
    assert ledger.current_prefixes(VIDEO) == [BIG_1, BIG_2]


def test_pieces_regroup_with_one_copy_of_their_folder_sidecars():
    """A later pass can rejoin route pieces, and their identical MRK copies become one."""
    ledger = _split_with_sidecars().record(
        [_inventory(BIG_1, NAMES[:2] + FLIGHT), _inventory(BIG_2, NAMES[2:] + FLIGHT)],
        [_inventory(BIG_12, NAMES + FLIGHT)],
        at=LATER,
    )

    assert ledger.first_seen_key(BIG_12 + FLIGHT[1]) == UNSORTED + FLIGHT[1]
    assert ledger.current_prefixes(UNSORTED) == [BIG_12]


def test_folder_sidecar_copies_that_differ_cannot_regroup():
    """Two different MRK files cannot become one, so the regroup is refused."""
    with pytest.raises(ValueError, match="differs between originals"):
        _split_with_sidecars().record(
            [
                _inventory(BIG_1, NAMES[:2] + FLIGHT),
                _inventory(BIG_2, NAMES[2:] + FLIGHT, size=11),
            ],
            [_inventory(BIG_12, NAMES + FLIGHT)],
            at=LATER,
        )


# Real names from each camera in the bucket, with the capture that each file belongs to.
@pytest.mark.parametrize(
    "name, unit",
    [
        ("DJI_20260601122348_0001_D_point1.LRF", "DJI_20260601122348_0001"),
        ("._DJI_20260601122348_0001_D_point1.MP4", "DJI_20260601122348_0001"),
        ("VID_20260417_150715_00_005.insv", "I360_20260417_150715_005"),
        ("LRV_20260417_150715_01_005.lrv", "I360_20260417_150715_005"),
        ("._VID_20260706_110818_00_001.insv", "I360_20260706_110818_001"),
        ("VID_20260609_125239_00_033-004.insv", "I360_20260609_125239_033"),
        ("LRV_20260524_183643_01_008.lrv.pb", "I360_20260524_183643_008"),
        ("VID_20260524_163114_00_005.insv.thumb696x440", "I360_20260524_163114_005"),
        ("VID_20250828_125403_00_002(1).mp4", "I360_20250828_125403_002"),
        ("photo-1151_singular_display_fullPicture.heic", "GLASSES_photo-1151"),
        ("photo-1151_singular_display_fullPicture.xmp", "GLASSES_photo-1151"),
        ("od_photo-1806_singular_display_fullPicture.xmp", "GLASSES_photo-1806"),
        ("video-5429_singular_display.mov", "GLASSES_video-5429"),
        ("20260723_092348_7c7d017a.mp4", "20260723_092348_7c7d017a"),
        ("IMG_1482.MOV", "IMG_1482"),
        ("IMG_1482.xmp", "IMG_1482"),
        ("IMG_E1482.HEIC", "IMG_1482"),
        ("DSC00147.ARW", "DSC00147"),
        ("DSC00147.HIF", "DSC00147"),
        ("DJI_202606291149_001_Timestamp.MRK", None),
        ("all_metadata.json", None),
        ("._.DS_Store", None),
        ("Iron Horse vine row insta360 16-9.mp4", None),
    ],
)
def test_each_camera_names_the_capture_of_its_companion_files(name, unit):
    """Files of one capture share a unit. A file without one is a folder sidecar."""
    assert capture_unit(name) == unit


I360 = "IHV/SORTED/BLOCKS/B-North/2026-04-17/i360/"
FIRST_360 = ["VID_20260417_150715_00_005.insv", "LRV_20260417_150715_01_005.lrv"]
NEXT_360 = ["VID_20260417_151502_00_006.insv", "LRV_20260417_151502_01_006.lrv"]


def test_a_360_preview_cannot_leave_its_video():
    """The LRV preview of an Insta360 video moves with the video, like a DJI SRT."""
    together = SourceRelocations().record(
        [_inventory(I360, FIRST_360 + NEXT_360)],
        [_inventory(I360 + "a/", FIRST_360), _inventory(I360 + "b/", NEXT_360)],
        at=AT,
    )
    assert together.first_seen_key(I360 + "b/" + NEXT_360[1]) == I360 + NEXT_360[1]

    with pytest.raises(ValueError, match="I360_20260417_150715_005 is split across pieces"):
        SourceRelocations().record(
            [_inventory(I360, FIRST_360 + NEXT_360)],
            [
                _inventory(I360 + "a/", FIRST_360[:1] + NEXT_360),
                _inventory(I360 + "b/", FIRST_360[1:]),
            ],
            at=AT,
        )
