"""Keep raw capture and processing-output locations aligned across boundary aliases."""

import pytest

from ingestion.storage.media_storage_paths import (
    ODM_ORTHOPHOTO_PATH,
    ODM_STATS_PATH,
    canonical_set_path,
    odm_checkpoint_key,
    odm_output_key,
    odm_run_prefix,
    published_cog_key,
    published_prefix_of_cog,
    published_set_prefix,
)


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


def test_odm_layout_stays_inside_the_published_set():
    """ODM projects, checkpoints, and the COG share one published set folder."""
    published = published_set_prefix("IHV/SORTED/BLOCKS/B North/2026-07-01/m3m/set/")
    root = "IHV/PUBLISHED/BLOCKS/B-North/2026-07-01/m3m/set"
    assert published == root
    assert odm_output_key(published) == f"{root}/derivatives/odm"
    assert odm_output_key(published + "/", ODM_STATS_PATH) == (
        f"{root}/derivatives/odm/odm_report/stats.json"
    )
    assert odm_output_key(published, ODM_ORTHOPHOTO_PATH) == (
        f"{root}/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
    )
    assert odm_checkpoint_key(published + "/", "odm-job-1") == (
        f"{root}/derivatives/odm-checkpoints/odm-job-1"
    )
    assert published_cog_key(published + "/") == f"{root}/odm_orthophoto.cog.tif"
    assert published_prefix_of_cog(published_cog_key(published)) == root


def test_a_rerun_folder_has_the_layout_of_its_published_set():
    """A rerun keeps its project, checkpoints, and COG apart from the published outputs."""
    root = "IHV/PUBLISHED/BLOCKS/H4/2026-07-01/m3m/set"
    run = odm_run_prefix(root + "/", "recipe-1223")
    assert run == f"{root}/derivatives/odm-recipe-1223"
    assert odm_output_key(run) == f"{run}/derivatives/odm"
    assert odm_checkpoint_key(run, "job") == f"{run}/derivatives/odm-checkpoints/job"
    assert published_cog_key(run) == f"{run}/odm_orthophoto.cog.tif"
    assert published_prefix_of_cog(published_cog_key(run)) == run


@pytest.mark.parametrize("token", ["", "Upper", "a/b", "-lead", "checkpoints", "x" * 41])
def test_a_rerun_token_must_be_a_safe_folder_name(token):
    """A token cannot escape the derivatives folder or reuse the checkpoint folder."""
    with pytest.raises(ValueError, match="short lowercase slug"):
        odm_run_prefix("IHV/PUBLISHED/set", token)


def test_odm_layout_accepts_an_s3_uri_prefix():
    """Readers that start from a published COG URI get URIs in the same layout."""
    assert odm_output_key("s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-2/set", "summary.json") == (
        "s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-2/set/derivatives/odm/summary.json"
    )
    cog_uri = "s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-2/set/odm_orthophoto.cog.tif"
    assert published_prefix_of_cog(cog_uri) == "s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-2/set"


@pytest.mark.parametrize(
    "location",
    ["odm_orthophoto.cog.tif", "IHV/PUBLISHED/set/odm_orthophoto.tif", "IHV/PUBLISHED/set/"],
)
def test_published_prefix_of_cog_rejects_other_objects(location):
    """Only the published COG name identifies a published set."""
    assert published_prefix_of_cog(location) is None


def test_unsorted_source_needs_a_sorted_assignment():
    """Missing reviewed storage assignments must not create outputs in intake."""
    with pytest.raises(ValueError):
        published_set_prefix("IHV_UPLOAD/_unsorted/M3M/set")


def test_retired_mission_prefix_cannot_create_new_outputs():
    """Old batch plans must be relocated before they can publish again."""
    with pytest.raises(ValueError, match="reviewed boundary assignment"):
        published_set_prefix("IHV/SORTED/MISSIONS/2026-08-11/m3m/flight")


@pytest.mark.parametrize(
    "raw",
    [
        "IHV/SORTED/BLOCKS/B North/2026-08-17/m3m/flight/",
        "IHV/SORTED/UGCS/Big-1+Big-2/2026-08-11/m3m/group/",
    ],
)
def test_catalog_product_preserves_explicit_source_assignment(raw):
    """Product fallback must use the actual set assignment, not a guessed block path."""
    from ingestion.catalog.dataset_contracts import DatasetRecord
    from ingestion.storage.prefixes import dataset_storage_prefix

    record = DatasetRecord(
        {
            "dataset_id": "stable-old-id",
            "block_id": "H4",
            "source": "M3M",
            "capture_start": "2026-08-17T12:00:00Z",
            "ihv_storage_prefix": raw,
        }
    )
    assert dataset_storage_prefix(record, product_name="ndvi") == (
        published_set_prefix(raw) + "/derivatives/ndvi/"
    )


def test_product_without_sorted_assignment_is_rejected():
    """Unassigned sources must not persist products in the intake tree."""
    from ingestion.catalog.dataset_contracts import DatasetRecord
    from ingestion.storage.prefixes import dataset_storage_prefix

    record = DatasetRecord(
        {"dataset_id": "unassigned", "source": "M3M", "capture_start": "2026-08-17T12:00:00Z"}
    )
    with pytest.raises(ValueError, match="sorted source prefix"):
        dataset_storage_prefix(record, product_name="ndvi")


def test_unassigned_catalog_record_uses_actual_intake_root():
    """Unassigned records must not recreate the obsolete intake root."""
    from ingestion.catalog.dataset_contracts import DatasetRecord
    from ingestion.storage.prefixes import dataset_storage_prefix

    record = DatasetRecord(
        {
            "dataset_id": "unassigned",
            "source": "M3M",
            "set_name": "M3M/flight",
            "capture_start": "2026-08-17T12:00:00Z",
        }
    )
    assert dataset_storage_prefix(record) == "IHV_UPLOAD/_unsorted/M3M/flight/"
