"""DJI MRK GPS clock versus camera filename time regression checks."""

from __future__ import annotations

import pytest

from ingestion.media.capture_telemetry_time import calibrate_mrk_photo_clock


def test_mrk_photo_first_exposure_calibrates_one_hour_camera_offset() -> None:
    """The July 15 reviewed pair is one hour apart with a small capture residual."""

    result = calibrate_mrk_photo_clock(
        "1\t321486.079603\t[2427]\t38.46169437,Lat\t-122.89776342,Lon",
        "DJI_20260715111751_0001_D_point0.JPG",
    )
    assert result["camera_clock_offset_seconds"] == 3600
    assert result["camera_minus_mrk_seconds"] == pytest.approx(3602.920397)
    assert result["exposure_pair_residual_seconds"] == pytest.approx(2.920397)
    assert result["mrk_utc"] == "2026-07-15T17:17:48.079603+00:00"


def test_nonmatching_photo_clock_cannot_calibrate_grouping() -> None:
    """A photo time far from a whole-hour offset of the MRK time cannot calibrate the clock."""
    with pytest.raises(ValueError, match="whole-hour offset"):
        calibrate_mrk_photo_clock(
            "1\t321486.079603\t[2427]",
            "DJI_20260715112051_0001_D_point0.JPG",
        )
