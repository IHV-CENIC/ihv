"""Capture identity conflicts in sorted metadata reports."""

from ingestion.sorting.set_validation.contamination import sorted_set_contamination_findings
from ingestion.sorting.set_validation.duplicate_lineage import annotate_sorted_set_duplicates
from ingestion.sorting.set_validation.records import build_sorted_set_validation


def _media(key: str) -> dict[str, str]:
    return {"key": key, "role": "media"}


def test_nested_capture_and_foreign_date_are_reported() -> None:
    """A capture set nested in another set and media from another date are both flagged."""
    parent = "UGCS/Big-3+Big-4/2026-08-04/m3m/DJI_202608041242_006"
    child = "DJI_202608071139_001"
    findings = sorted_set_contamination_findings(
        f"{parent}/{child}",
        [_media(f"IHV/SORTED/{parent}/{child}/DJI_20260807114100_0001_D_point1.JPG")],
    )
    assert {finding["category"] for finding in findings} == {
        "nested_capture_set",
        "extraneous_media_candidate",
    }


def test_sorted_validation_exposes_contamination_findings() -> None:
    """Sorted set validation counts contamination findings and marks the set for review."""
    parent = "UGCS/Big-3+Big-4/2026-08-04/m3m/DJI_202608041242_006"
    child = "DJI_202608071139_001"
    path = f"{parent}/{child}"
    validation = build_sorted_set_validation(
        "ihv-cenic",
        [
            {
                **_media(f"IHV/SORTED/{path}/DJI_20260807114100_0001_D_point1.JPG"),
                "relative_parent": path,
                "size": 100,
                "path_metadata": {
                    "capture_date": "2026-08-04",
                    "source": "m3m",
                    "set_name": f"DJI_202608041242_006/{child}",
                },
            }
        ],
        sorted_prefix="IHV/SORTED",
    )
    assert validation["review_needed_set_count"] == 1
    assert validation["by_finding_category"]["nested_capture_set"] == 1
    assert validation["by_finding_category"]["extraneous_media_candidate"] == 1


def test_same_day_media_before_set_start_is_reported() -> None:
    """Same-day media that predate the named set start are flagged."""
    parent = "BLOCKS/Cd/2025-12-13/m3m/DJI_202512131614_003 Cd"
    findings = sorted_set_contamination_findings(
        parent,
        [_media(f"IHV/SORTED/{parent}/DJI_20251213160000_0001_D_point1.JPG")],
    )
    assert [finding["category"] for finding in findings] == ["extraneous_media_candidate"]


def test_later_media_in_set_and_sidecars_do_not_raise_findings() -> None:
    """Media after the set start and sidecar files raise no findings."""
    parent = "BLOCKS/Cd/2025-12-13/m3m/DJI_202512131614_003 Cd"
    findings = sorted_set_contamination_findings(
        parent,
        [
            _media(f"IHV/SORTED/{parent}/DJI_20251213161755_0001_D_point1.JPG"),
            {"key": f"IHV/SORTED/{parent}/DJI_202512131614_003_PPKNAV.nav", "role": "sidecar"},
        ],
    )
    assert findings == []


def test_i360_and_mini_capture_identity_conflicts() -> None:
    """Mini and I360 media whose capture identity differs from the set name are flagged."""
    mini = "BLOCKS/B-North/2026-06-01/mini/DJI_20260601122348_0001"
    i360 = "BLOCKS/B-North/2026-06-02/i360/20260602_132301_004"
    assert (
        sorted_set_contamination_findings(
            mini, [_media(f"IHV/SORTED/{mini}/DJI_20260601122914_0002_D_point1.MP4")]
        )[0]["category"]
        == "extraneous_media_candidate"
    )
    assert (
        sorted_set_contamination_findings(
            i360, [_media(f"IHV/SORTED/{i360}/VID_20260602_140000_00_005.insv")]
        )[0]["category"]
        == "extraneous_media_candidate"
    )


def test_cross_set_identical_media_are_reported_even_with_different_folder_names() -> None:
    """Identical media in two sets are flagged for review even when folder names differ."""
    first = "BLOCKS/E/2025-12-13/m3m/DJI_202512131502_002"
    second = "BLOCKS/E/2025-12-13/m3m/DJI_202512131502_002 E"
    name = "DJI_20251213150300_0001_D_point1.JPG"
    rows = [{"relative_set_path": path, "path_metadata": {}} for path in (first, second)]
    files = [
        {
            "relative_parent": path,
            "key": f"IHV/SORTED/{path}/{name}",
            "role": "media",
            "size": 100,
            "etag": "same",
        }
        for path in (first, second)
    ]
    annotated = annotate_sorted_set_duplicates(rows, files)
    assert all(row["status"] == "needs_review" for row in annotated)
    assert all(
        row["findings"][0]["category"] == "cross_set_media_copy_candidate" for row in annotated
    )
