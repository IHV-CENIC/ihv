"""Name every folder of a source record, including the folders of a verified relocation."""

from ingestion.catalog.source_folders import (
    current_folder_uris,
    relocated_input,
    source_folder_uris,
)

ORIGINAL = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/DJI_202606291149_001/"
BIG_1 = "s3://ihv-cenic/IHV/SORTED/UGCS/Big-1/2026-06-29/m3m/DJI_202606291149_001/"
BIG_2 = "s3://ihv-cenic/IHV/SORTED/UGCS/Big-2/2026-06-29/m3m/DJI_202606291149_001/"


def test_a_record_that_never_moved_is_named_by_its_storage_uri():
    """Without a relocation the storage URI is the only folder, without its last slash."""
    data = dict(storage_uri=ORIGINAL)

    assert source_folder_uris(data) == {ORIGINAL.rstrip("/")}
    assert current_folder_uris(data) == [ORIGINAL]


def test_a_relocated_record_is_named_by_its_original_and_current_folders():
    """A split record answers to the folder it came from and to every piece."""
    data = dict(
        storage_uri=BIG_1,
        relocation=dict(original_folders=[ORIGINAL], current_folders=[BIG_1, BIG_2]),
    )

    assert source_folder_uris(data) == {u.rstrip("/") for u in (ORIGINAL, BIG_1, BIG_2)}
    assert current_folder_uris(data) == [BIG_1, BIG_2]


def test_a_map_input_from_a_moved_folder_gets_the_current_folders():
    """A map made from the first-seen folder names the main piece and every current piece."""
    data = dict(
        storage_uri=BIG_1,
        relocation=dict(original_folders=[ORIGINAL], current_folders=[BIG_1, BIG_2]),
    )
    relative = [uri.removeprefix("s3://ihv-cenic/") for uri in (ORIGINAL, BIG_1, BIG_2)]

    assert relocated_input(data, relative[0].rstrip("/"), bucket="ihv-cenic") == dict(
        set_prefix=relative[1].rstrip("/"),
        relocation=dict(
            original_folders=[relative[0].rstrip("/")],
            current_folders=[relative[1].rstrip("/"), relative[2].rstrip("/")],
        ),
    )
    assert relocated_input(data, relative[2], bucket="ihv-cenic") == {}
    assert relocated_input(dict(storage_uri=ORIGINAL), relative[0], bucket="ihv-cenic") == {}
