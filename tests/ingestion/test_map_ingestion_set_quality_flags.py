"""Tests for conservative set-level quality flags."""

from __future__ import annotations

from ingestion.sorting import set_quality_flags
from ingestion.review.review_queue import build_unsorted_review_queue
from ingestion.sorting.set_quality_flags import annotate_set_quality_flags


def test_quality_flag_owner_exports_conservative_thresholds() -> None:
    """Keep set-quality thresholds explicit for report consumers."""

    assert set_quality_flags.__all__ == [
        "TINY_DRONE_STILL_MAX_CAPTURE_COUNT",
        "TINY_DRONE_STILL_MAX_GPS_POINT_COUNT",
        "TINY_DRONE_VIDEO_MAX_GPS_POINT_COUNT",
        "TINY_VIDEO_MAX_DURATION_SECONDS",
        "annotate_set_quality_flags",
        "quality_fields_for_set",
    ]


def test_no_gps_flag_is_explicit_without_guessing_tiny() -> None:
    """Missing GPS is flagged, but cannot prove that the capture itself was tiny."""

    record = _record("drone_multispectral", gps_points=0, capture_times=["120000"])

    flagged = annotate_set_quality_flags([record])[0]

    assert flagged["set_flags"] == ["no_gps"]
    assert flagged["set_quality"]["tiny_reason"] is None


def test_two_point_drone_still_set_is_tiny_and_stays_separate() -> None:
    """One or two GPS-backed still captures meet the conservative tiny cutoff."""

    record = _record(
        "drone_multispectral",
        gps_points=2,
        capture_times=["120000", "120003"],
    )

    flagged = annotate_set_quality_flags([record])[0]

    assert flagged["set_flags"] == ["tiny"]
    assert flagged["set_quality"]["primary_capture_count"] == 2
    assert flagged["sorting_candidate"]["status"] == "needs_review"
    review = build_unsorted_review_queue([flagged])[0]
    assert "tiny_capture" in review["categories"]
    assert review["evidence"]["set_flags"] == ["tiny"]


def test_route_continuation_fragment_is_not_tiny() -> None:
    """A small route continuation remains distinct from an accidental capture."""

    record = _record(
        "drone_multispectral",
        gps_points=2,
        capture_times=["120000", "120003"],
    )
    record["extracted_metadata"]["route_continuation_candidates"] = [
        {"candidate": True, "route_boundary_id": "Big 2/Still boundary"}
    ]

    flagged = annotate_set_quality_flags([record])[0]

    assert flagged["set_flags"] == ["route_continuation"]
    assert flagged["set_quality"]["tiny_reason"] is None


def test_short_drone_video_cutoff_is_bounded_to_about_two_seconds() -> None:
    """A tiny video needs one capture identity and no more than 60 GPS samples."""

    tiny = annotate_set_quality_flags(
        [_record("drone_rgb_video", gps_points=60, capture_times=["120000"])]
    )[0]
    longer = annotate_set_quality_flags(
        [_record("drone_rgb_video", gps_points=61, capture_times=["120000"])]
    )[0]

    assert "tiny" in tiny["set_flags"]
    assert "tiny" not in longer["set_flags"]


def test_ground_video_uses_parsed_duration_without_gps() -> None:
    """A sub-minute ground video is tiny even when it has no GPS samples."""

    record = _record(
        "i360_row_video",
        source="i360",
        gps_points=0,
        capture_times=["120000"],
    )
    record["files"][0]["embedded_gps_metadata"] = {"duration_seconds": 42.5}

    flagged = annotate_set_quality_flags([record])[0]

    assert flagged["set_flags"] == ["no_gps", "tiny"]
    assert flagged["set_quality"]["video_duration_seconds"] == 42.5


def test_ground_video_does_not_use_drone_gps_sample_fallback() -> None:
    """Legacy drone-like class labels do not make ground media UAV captures."""

    record = _record(
        "drone_rgb_video",
        source="glasses",
        gps_points=1,
        capture_times=["120000"],
    )

    flagged = annotate_set_quality_flags([record])[0]

    assert flagged["set_flags"] == []
    assert flagged["set_quality"]["tiny_reason"] is None


def _record(
    asset_class: str,
    *,
    source: str = "m3m",
    gps_points: int,
    capture_times: list[str],
) -> dict[str, object]:
    """Return one compact set record for flag policy."""

    media_kind = "video" if "video" in asset_class else "raster"
    return {
        "classification": {"asset_class": asset_class},
        "files": [
            {
                "role": "media",
                "media_kind": media_kind,
                "filename_metadata": {
                    "date_token": "20260527",
                    "time_token": time_token,
                },
            }
            for time_token in capture_times
        ],
        "extracted_metadata": {
            "source": source,
            "sidecar_gps_summary": {"point_count": gps_points},
            "embedded_gps_summary": {"point_count": 0},
        },
        "sorting_candidate": {"status": "ready", "reasons": []},
    }
