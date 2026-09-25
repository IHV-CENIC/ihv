"""Calibrate DJI camera filename time against GPS time in MRK exposure logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

_MRK_TIME = re.compile(r"^\s*\d+\s+([\d.]+)\s+\[(\d+)\]")
_PHOTO_TIME = re.compile(r"DJI_(\d{14})_\d{4}_D(?:[_.]|$)", re.IGNORECASE)
_GPS_EPOCH = datetime(1980, 1, 6, tzinfo=timezone.utc)
_GPS_UTC_LEAP_SECONDS = 18
_MAX_RESIDUAL_SECONDS = 10.0


def mrk_exposure_time(line: str) -> datetime | None:
    """Convert one DJI MRK GPS week/seconds exposure stamp to UTC."""

    match = _MRK_TIME.match(line)
    if match is None:
        return None
    return _GPS_EPOCH + timedelta(
        weeks=int(match.group(2)),
        seconds=float(match.group(1)) - _GPS_UTC_LEAP_SECONDS,
    )


def photo_filename_time(
    filename: str, *, zone: str = "America/Los_Angeles"
) -> datetime | None:
    """Read a DJI RGB filename clock as local time without assuming its offset."""

    match = _PHOTO_TIME.search(filename)
    if match is None:
        return None
    return datetime.strptime(match.group(1), "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo(zone))


def calibrate_mrk_photo_clock(
    first_mrk_line: str,
    first_photo_filename: str,
    *,
    zone: str = "America/Los_Angeles",
) -> dict[str, float | int | str]:
    """Find a verified whole-hour camera offset for matching first exposures.

    A several-second residual is expected because the filename and MRK timestamps
    are recorded independently. Larger residuals do not establish a matching
    exposure, so cross-source grouping must wait for further review.
    """

    mrk = mrk_exposure_time(first_mrk_line)
    photo = photo_filename_time(first_photo_filename, zone=zone)
    if mrk is None or photo is None:
        raise ValueError("matching MRK exposure and RGB filename are required")
    observed = (photo.astimezone(timezone.utc) - mrk).total_seconds()
    hours = round(observed / 3600)
    residual = observed - hours * 3600
    if abs(residual) > _MAX_RESIDUAL_SECONDS:
        raise ValueError("MRK/photo time difference is not a verified whole-hour offset")
    return {
        "clock_basis": "gps_mrk_and_camera_filename",
        "camera_minus_mrk_seconds": observed,
        "camera_clock_offset_seconds": hours * 3600,
        "exposure_pair_residual_seconds": residual,
        "mrk_utc": mrk.isoformat(),
        "photo_clock_local": photo.isoformat(),
    }
