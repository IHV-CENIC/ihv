"""Exercise reviewed UGCS destinations through planning, discovery, and reconciliation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.intake.asset_organizer import organize_unsorted_report_assets
from ingestion.review.actions.updates import apply_review_actions
from ingestion.storage.s3_scanner import scan_sorted_media
from ingestion.storage.sorted_paths import (
    dataset_metadata_from_sorted_set,
    parse_sorted_set_path,
)
from ingestion.sorting.approval.manifests import build_sorting_approval_plan
from ingestion.intake.unsorted.sorting_candidate import build_sorting_candidate
from storage.scripts.preupload.preupload_reconcile_unsorted_report import (
    load_processed_unsorted_plans,
)


def _report(source: str = "m3m") -> dict:
    """Return an unresolved drone set with preserved source object identity."""

    key = "IHV_UPLOAD/_unsorted/M3M/DJI_001/photo.JPG"
    return {
        "source": {"bucket": "ihv-cenic"},
        "sets": [
            {
                "set_id": "one",
                "bucket": "ihv-cenic",
                "relative_set_path": "M3M/DJI_001",
                "files": [
                    {
                        "key": key,
                        "relative_path": "M3M/DJI_001/photo.JPG",
                        "uri": "s3://ihv-cenic/" + key,
                        "etag": "abc",
                        "size": 4,
                    }
                ],
                "sorting_candidate": build_sorting_candidate(
                    "ihv-cenic",
                    "IHV/SORTED/BLOCKS",
                    block_id=None,
                    capture_date="2026-07-23",
                    source=source,
                    set_name="DJI_001",
                    classification={"confidence": "high"},
                    spatial_assignment={
                        "route_boundary_id": "C High PG boundary",
                        "reasons": ["review footprint"],
                    },
                ),
            }
        ],
    }


@pytest.mark.parametrize(
    ("route_id", "alias"),
    [
        ("C High PG boundary", "Ca-Cc"),
        *[(f"Big {i}/Still boundary", f"Big-{i}") for i in range(1, 5)],
    ],
)
def test_reviewed_route_survives_organization_approval_and_scan(
    route_id: str, alias: str
) -> None:
    """A route remains distinct from a block throughout the copy and scan contracts."""

    original = _report()
    assert build_sorting_approval_plan(original)["approval_candidates"] == []
    reviewed = apply_review_actions(original, route_overrides={"one": route_id})
    organized = organize_unsorted_report_assets(reviewed)
    candidate = organized["sets"][0]["sorting_candidate"]
    prefix = f"IHV/SORTED/UGCS/{alias}/2026-07-23/m3m/DJI_001/"
    assert candidate["block_id"] is None
    assert candidate["route_boundary_id"] == route_id
    assert candidate["route_alias"] == (alias.replace("-", " ") if alias != "Ca-Cc" else alias)
    assert candidate["destination_prefix"] == prefix
    plan = build_sorting_approval_plan(organized, approved_set_ids=["one"])
    approved = plan["approval_candidates"][0]
    assert approved["metadata"]["route_boundary_id"] == route_id
    operation = approved["copy_operations"][0]
    assert operation["source_etag"] == "abc"
    assert operation["copy_tags"]["ihv:route-alias"] == candidate["route_alias"]
    assert operation["copy_tags"]["ihv:route-boundary-id"] == route_id
    assert operation["destination_key"] == prefix + "photo.JPG"
    scan = scan_sorted_media(
        "s3://ihv-cenic/IHV/SORTED/",
        object_lister=lambda *_: [
            {"Key": prefix + "photo.JPG", "Size": 4},
            {"Key": "IHV/SORTED/BLOCKS/H4/2026-07-23/mini/flight/clip.MP4", "Size": 8},
        ],
    )
    metadata = [
        dataset_metadata_from_sorted_set(s, asset_class="drone_rgb_image", modality="rgb")
        for s in scan.sets
    ]
    route = next(m for m in metadata if m.get("route_boundary_id"))
    assert route["block_id"] is None
    assert route["route_boundary_id"] == route_id
    assert route["route_alias"] == candidate["route_alias"]
    assert route["processing_state"] == "sorted"
    assert next(m for m in metadata if m["block_id"])["block_id"] == "H4"
    assert original["sets"][0]["sorting_candidate"]["status"] == "needs_review"


@pytest.mark.parametrize("source", ["i360", "iphone", "glasses", "a7cr"])
def test_route_override_preserves_single_block_source_policy(source: str) -> None:
    """Non-drone media cannot be filed under an UGCS route."""

    with pytest.raises(ValueError, match="M3M or Mini"):
        apply_review_actions(_report(source), route_overrides={"one": "Big 1"})


def test_conflicting_review_destinations_are_rejected() -> None:
    """A reviewer must choose either a route or a block decision for one set."""

    with pytest.raises(ValueError, match="both route and block"):
        apply_review_actions(
            _report(), route_overrides={"one": "Big 1"}, block_overrides={"one": "H4"}
        )
    reviewed = apply_review_actions(_report(), route_overrides={"one": "Big 1"})
    changed = apply_review_actions(reviewed, block_overrides={"one": "H4"})
    candidate = changed["sets"][0]["sorting_candidate"]
    assert "route_boundary_id" not in candidate
    assert "/SORTED/BLOCKS/H4/" in candidate["destination_prefix"]


def test_route_paths_reject_traversal_and_preserve_missing_date_identity() -> None:
    """Unsafe route IDs fail before planning and malformed route paths remain reviewable."""

    for route_id in ("../H4", "Big 1/../H4", "/Big 1", ""):
        with pytest.raises(ValueError):
            apply_review_actions(_report(), route_overrides={"one": route_id})
    from ingestion.storage.prefixes import sorted_route_set_prefix

    with pytest.raises(ValueError, match="must not be empty"):
        sorted_route_set_prefix(" ", "2026-07-23", "m3m", "flight")
    parts = parse_sorted_set_path("UGCS/Big 1")
    assert parts.block_id is None
    assert parts.route_boundary_id == "Big 1/Still boundary"
    assert parts.review_notes


def test_nightly_routes_to_archive_sibling_and_rejects_unsafe_paths(tmp_path: Path) -> None:
    """Route copies reconcile to UGCS without entering BLOCKS or accepting traversal."""

    report = tmp_path / "copy.json"
    report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/M3M/photo.JPG",
                        "destination_key": (
                            "IHV/SORTED/UGCS/Big-1/2026-07-23/m3m/DJI_001/photo.JPG"
                        ),
                    },
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/M3M/bad.JPG",
                        "destination_key": "IHV/SORTED/UGCS/../../bad.JPG",
                    },
                ]
            }
        )
    )
    plans = load_processed_unsorted_plans(report, s3_prefix="IHV_UPLOAD")
    assert plans[0].destination_root == "archive"
    assert plans[0].destination_relatives == (
        Path("UGCS/Big-1/2026-07-23/m3m/DJI_001/photo.JPG"),
    )
    assert plans[1].destination_relatives == (None,)


def test_local_route_reconciliation_is_idempotent(tmp_path: Path) -> None:
    """A completed route copy moves the raw local file once into the UGCS sibling."""

    from storage.scripts.preupload.preupload_reconcile_unsorted_execution import (
        ProcessedUnsortedExecutionContext,
        execute_processed_unsorted_plans,
    )
    from storage.scripts.preupload.preupload_reconcile_unsorted_report import (
        ProcessedUnsortedSourcePlan,
    )

    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_unsorted/M3M/photo.JPG"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"jpeg")
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    plan = ProcessedUnsortedSourcePlan(
        Path("_unsorted/M3M/photo.JPG"),
        (Path("UGCS/Big-1/2026-07-23/m3m/DJI_001/photo.JPG"),),
        "archive",
    )
    from tests.support.subprocess_test_support import RecordingRcloneMoveRunner

    context = ProcessedUnsortedExecutionContext(
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "quarantine",
        dry_run=False,
        conflict_quarantine_root=tmp_path / "conflicts",
        hold_root=tmp_path / "hold",
        rclone_bin="rclone",
        runner=RecordingRcloneMoveRunner(),
    )
    execute_processed_unsorted_plans((plan,), context)
    assert not source.exists()
    assert (sorted_root.parent / plan.destination_relatives[0]).read_bytes() == b"jpeg"
    assert execute_processed_unsorted_plans((plan,), context)[0].action == "already_reconciled"


def test_route_dataset_storage_prefix_stays_sorted() -> None:
    """Registering a route must not send its canonical storage prefix back to UNSORTED."""

    from ingestion.catalog.dataset_contracts import DatasetRecord
    from ingestion.storage.prefixes import dataset_storage_prefix

    record = DatasetRecord(
        {
            "dataset_id": "flight",
            "route_boundary_id": "Big 1/Still boundary",
            "block_id": None,
            "source": "m3m",
            "capture_start": "2026-07-23T12:00:00Z",
        }
    )
    assert dataset_storage_prefix(record) == "IHV/SORTED/UGCS/Big-1/2026-07-23/m3m/flight/"
    assert (
        dataset_storage_prefix(record, product_name="ndvi")
        == "IHV/PUBLISHED/UGCS/Big-1/2026-07-23/m3m/flight/derivatives/ndvi/"
    )


def test_parent_archive_scan_keeps_block_corrections_in_blocks() -> None:
    """A broader scan must not create BLOCKS/BLOCKS or move field media into UGCS."""

    from ingestion.sorting.mismatch.contracts import SortedMismatchS3Root
    from ingestion.sorting.mismatch.plan_builder import (
        build_sorted_mismatch_correction_plan,
    )

    source_key = "IHV/SORTED/BLOCKS/H4/2026-07-23/mini/flight/clip.MP4"
    seen = []

    def lister(prefix, root):
        seen.append(prefix)
        return [{"Key": source_key, "Size": 8, "ETag": "abc"}]

    plan = build_sorted_mismatch_correction_plan(
        [
            {
                "finding_category": "spatial_discrepancy",
                "relative_set_path": "BLOCKS/H4/2026-07-23/mini/flight",
                "path_block": "H4",
                "gps_suggested_block": "H5",
            }
        ],
        SortedMismatchS3Root("ihv-cenic", "IHV/SORTED"),
        lister,
    )
    assert seen == [source_key.removesuffix("clip.MP4")]
    assert plan.destination_prefixes == ["IHV/SORTED/BLOCKS/H5/2026-07-23/mini/flight/"]


@pytest.mark.parametrize("route", ["Big 1", "Big-1", "Big 1/Still boundary"])
def test_mini_cannot_use_big_multispectral_routes(route: str) -> None:
    """Big route envelopes retain their M3M-only scope in operator review."""

    with pytest.raises(ValueError, match="Big UGCS"):
        apply_review_actions(_report("mini"), route_overrides={"one": route})


def test_stac_keeps_reviewed_route_identity() -> None:
    """Published catalog properties identify the route independently of blocks."""

    from ingestion.catalog.dataset_contracts import DatasetRecord
    from ingestion.catalog.stac.items import dataset_to_stac_item

    record = DatasetRecord(
        {
            "dataset_id": "flight",
            "route_boundary_id": "Big 1/Still boundary",
            "block_id": None,
            "source": "m3m",
            "capture_start": "2026-07-23T12:00:00Z",
            "capture_end": "2026-07-23T12:05:00Z",
            "asset_class": "drone_rgb_image",
            "modality": "rgb",
            "processing_state": "sorted",
            "storage_uri": ("s3://ihv-cenic/IHV/SORTED/UGCS/Big-1/2026-07-23/m3m/flight/"),
        }
    )
    item = dataset_to_stac_item(record)
    assert item["properties"]["ihv:route_boundary_id"] == "Big 1/Still boundary"
    assert item["properties"]["ihv:route_alias"] == "Big 1"
    assert item["properties"]["ihv:block_id"] is None


def test_alignment_rejects_unsafe_route_destinations(tmp_path: Path) -> None:
    """Generated shell moves cannot escape the sorted archive through a route key."""

    from ingestion.review.actions.alignment import (
        write_review_action_alignment_artifacts,
    )

    report = apply_review_actions(_report(), route_overrides={"one": "C High PG boundary"})
    approval = build_sorting_approval_plan(report, approved_set_ids=["one"])
    operations = approval["approval_candidates"][0]["copy_operations"]
    operations.append(
        {**operations[0], "destination_key": "IHV/SORTED/UGCS/../../outside/a.JPG"}
    )
    approval_path = tmp_path / "approval.json"
    approval_path.write_text(json.dumps(approval))
    result = write_review_action_alignment_artifacts(approval_path)
    assert result["alignment_summary"]["move_count"] == 1
    assert result["alignment_summary"]["skipped_operation_count"] == 1
    script = Path(result["alignment_script_output"]).read_text()
    assert "outside/a.JPG" not in script
    assert "$DST_BASE/../UGCS/Ca-Cc/" in script


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("Ca-Cc", "C High PG boundary"),
        ("Big-1", "Big 1/Still boundary"),
        ("Big-2", "Big 2/Still boundary"),
        ("Big-3", "Big 3/Still boundary"),
        ("Big-4", "Big 4/Still boundary"),
    ],
)
def test_route_alias_input_and_legacy_archive_keep_canonical_identity(
    alias: str, canonical: str
) -> None:
    """Review aliases and old folders resolve to the same underlying route boundary."""

    reviewed = apply_review_actions(_report(), route_overrides={"one": alias})
    candidate = reviewed["sets"][0]["sorting_candidate"]
    assert candidate["route_boundary_id"] == canonical
    assert candidate["route_alias"] == (alias.replace("-", " ") if alias != "Ca-Cc" else alias)
    assert f"/UGCS/{alias}/" in candidate["destination_prefix"]
    old = parse_sorted_set_path(f"UGCS/{canonical}/2026-07-23/m3m/DJI_001")
    new = parse_sorted_set_path(f"UGCS/{alias}/2026-07-23/m3m/DJI_001")
    assert old.route_boundary_id == new.route_boundary_id == canonical
    assert old.capture_date == new.capture_date == "2026-07-23"
    assert old.source == new.source == "m3m"


@pytest.mark.parametrize(
    "canonical,path",
    [
        ("B North", "B-North"),
        ("B South", "B-South"),
        ("Train Barn", "Train-Barn"),
        ("Triangle A", "Triangle-A"),
    ],
)
def test_block_display_and_directory_aliases_across_sorting(canonical: str, path: str) -> None:
    """Review, scan, correction, and products agree on block identity and path spelling."""
    from ingestion.catalog.dataset_contracts import DatasetRecord
    from ingestion.storage.prefixes import dataset_storage_prefix, sorted_set_prefix
    from ingestion.sorting.mismatch.contracts import (
        SortedMismatchS3Root,
        sorted_destination_prefix,
    )
    from ingestion.storage.prefixes import sorted_block_path_parts
    from ingestion.spatial.spatial_boundary_labels import block_alias

    prefix = f"IHV/SORTED/BLOCKS/{path}/2026-07-23/m3m/DJI_001/"
    for value in (canonical, path, path.replace("-", "_")):
        reviewed = apply_review_actions(_report(), block_overrides={"one": value})
        candidate = reviewed["sets"][0]["sorting_candidate"]
        assert candidate["block_id"] == canonical
        assert candidate["block_alias"] == canonical
        assert candidate["destination_prefix"] == prefix
        approval = build_sorting_approval_plan(reviewed, approved_set_ids=["one"])
        operation = approval["approval_candidates"][0]["copy_operations"][0]
        assert operation["copy_tags"]["ihv:block-alias"] == canonical
        assert sorted_set_prefix(value, "2026-07-23", "m3m", "DJI_001") == prefix
        record = DatasetRecord(
            {
                "dataset_id": "DJI_001",
                "block_id": value,
                "source": "m3m",
                "capture_start": "2026-07-23T12:00:00Z",
                "set_name": "DJI_001",
            }
        )
        assert (
            dataset_storage_prefix(record, product_name="ndvi")
            == prefix.replace("/SORTED/", "/PUBLISHED/") + "derivatives/ndvi/"
        )
        assert (
            sorted_destination_prefix(
                SortedMismatchS3Root("ihv-cenic", "IHV/SORTED"),
                value,
                "2026-07-23/m3m/DJI_001",
            )
            == prefix
        )
        assert (
            parse_sorted_set_path(f"BLOCKS/{value}/2026-07-23/m3m/DJI_001").block_id
            == canonical
        )
        assert block_alias(value) == canonical
    assert (
        sorted_block_path_parts(f"{path}/2026-07-23/m3m/DJI_001", canonical)[1]
        == "2026-07-23/m3m/DJI_001"
    )
    direct = build_sorting_candidate(
        "ihv-cenic",
        "IHV/SORTED/BLOCKS",
        block_id=canonical,
        capture_date="2026-07-23",
        source="m3m",
        set_name="DJI_001",
        classification={"confidence": "high"},
        spatial_assignment={},
    )
    assert direct["destination_prefix"] == prefix


def test_legacy_nested_route_can_be_corrected_to_aliased_block() -> None:
    """A block correction removes every legacy route component."""
    report = _report()
    candidate = report["sets"][0]["sorting_candidate"]
    candidate["destination_prefix"] = (
        "IHV/SORTED/UGCS/Big 1/Still boundary/2026-07-23/m3m/DJI_001/"
    )
    reviewed = apply_review_actions(report, block_overrides={"one": "B North"})
    assert (
        reviewed["sets"][0]["sorting_candidate"]["destination_prefix"]
        == "IHV/SORTED/BLOCKS/B-North/2026-07-23/m3m/DJI_001/"
    )


def test_empty_folder_marker_copy_requires_matching_size_and_etag() -> None:
    """Empty folder markers receive the same fingerprint checks as capture files."""
    from ingestion.review.actions.s3_destinations import destination_matches_source

    source = {"ContentLength": 0, "ETag": "empty-file-etag"}
    assert destination_matches_source(source, dict(source), expected_etag="empty-file-etag")
    from ingestion.review.actions.s3_destinations import existing_destination_copy_state

    assert existing_destination_copy_state(
        None,
        source,
        expected_etag="empty-file-etag",
        expected_size=0,
        allow_size_only_destination=False,
    ) == {"destination_state": "already_copied", "source_present": False}
    assert not destination_matches_source(
        source,
        {"ContentLength": 1, "ETag": "empty-file-etag"},
        expected_etag="empty-file-etag",
    )
    assert not destination_matches_source(
        source, {"ContentLength": 0, "ETag": "other"}, expected_etag="empty-file-etag"
    )
    assert not destination_matches_source(
        source, {"ETag": "empty-file-etag"}, expected_etag="empty-file-etag"
    )


def test_grouped_sorted_report_uses_block_path_alias() -> None:
    """Grouped report paths use the same block spelling as archive paths."""
    from ingestion.intake.single_block_source_grouping_policy import (
        build_single_block_source_group,
    )

    group = build_single_block_source_group(
        projection="sorted", source="i360", capture_date="2026-07-23", block_id="B North"
    )
    assert group.block_id == "B North"
    assert group.relative_set_path.startswith("B-North/2026-07-23/i360/")
