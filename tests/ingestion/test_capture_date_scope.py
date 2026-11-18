"""Source-date scope for mixed physical capture folders."""

from ingestion.media.capture_date_scope import same_date_capture_files
from ingestion.media.capture_gallery import publish_report_gallery
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.intake.unsorted_intake import build_unsorted_media_intake_report
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions
from tests.support.capture_gallery_support import gallery_publisher as gallery_publisher
from tests.support.map_ingestion_unsorted_report_support import object_lister, s3_object


def test_nested_other_date_is_excluded_from_gps_but_preserved_in_inventory(
    gallery_publisher,
) -> None:
    """August 7 media below an August 4 set must not extend the source GPS geometry."""

    root = "IHV_UPLOAD/_unsorted/M3M/DJI_202608041242_006"
    august_4 = f"{root}/DJI_20260804125043_0001_D.JPG"
    august_7 = f"{root}/DJI_202608071139_001/DJI_20260807114415_0004_D.JPG"
    points = {august_4: (-122.4, 38.5), august_7: (-123.5, 39.5)}
    extracted: list[str] = []

    def load_gps(
        _bucket: str, key: str, _endpoint: str | None, _max_points: int
    ) -> dict[str, object]:
        extracted.append(key)
        return {"points": [points[key]]}

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_embedded_gps_content=True),
        object_lister=object_lister([s3_object(key, size=10) for key in points]),
        readers=MediaInspectionReaders(embedded_gps_loader=load_gps),
    )
    assert len(report["sets"]) == 1
    row = report["sets"][0]
    assert extracted == [august_4]
    assert {item["key"] for item in row["files"]} == set(points)
    assert row["extracted_metadata"]["capture_date"] == "2026-08-04"
    assert row["extracted_metadata"]["embedded_gps_summary"]["point_count"] == 1
    assert row["extracted_metadata"]["capture_geometry"]["point"]["coordinates"] == [
        -122.4,
        38.5,
    ]
    publish_report_gallery({"sets": [row]}, "unsorted")
    gallery = gallery_publisher.rendered_records[0]
    assert gallery["files"] == 2
    assert [track["points"] for track in gallery["tracks"]] == [[[-122.4, 38.5]]]


def test_same_day_nested_folder_and_unmarked_support_files_remain_scoped() -> None:
    """Date scope excludes only a nested directory that names another day."""

    root = "IHV_UPLOAD/_unsorted/M3M/DJI_202608041242_006"
    files = [
        {"key": f"{root}/root.JPG"},
        {"key": f"{root}/DJI_202608041500_007/same-day.JPG"},
        {"key": f"{root}/support/sidecar.SRT"},
        {"key": f"{root}/2026-08-07/foreign.JPG"},
    ]
    selected = same_date_capture_files(files, root)
    assert selected == files[:3]
    assert len(files) == 4


def test_sorted_nested_capture_gets_its_own_gallery_date(gallery_publisher) -> None:
    """A nested August 7 physical folder is not labelled as August 4."""

    root = "IHV/SORTED/BLOCKS/F/2026-08-04/m3m/DJI_202608041242_006"
    nested = f"{root}/DJI_202608071139_001"
    publish_report_gallery(
        {
            "files": [
                {"key": f"{root}/root.JPG"},
                {"key": f"{nested}/nested.JPG"},
            ]
        },
        "sorted",
    )
    assert {(row["path"], row["date"]) for row in gallery_publisher.rendered_records} == {
        (root, "2026-08-04"),
        (nested, "2026-08-07"),
    }
