"""Retrieve official NOAA KSTS archives and summarize normalized coverage.

This module owns source-version selection, network access, inclusive year-range orchestration,
and report assembly. CSV parsing and telemetry policy remain in the pure
``ksts_archive_normalization`` owner.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any
from urllib.request import Request, urlopen

from dashboard.thingsboard import ksts_archive_normalization as _normalization


KSTS_LCD_V1_STATION_ID = "72495723213"
KSTS_LCD_V2_STATION_ID = "USW00023213"
LCD_V2_FIRST_YEAR = 2025
NOAA_USER_AGENT = "IHV vineyard weather archive (https://ihv.ucdavis.edu)"

_TextFetcher = Callable[[str], str]


@dataclass(frozen=True)
class ArchiveYear:
    """Represent one downloaded and normalized KSTS archive year.

    Attributes:
        year: Calendar year represented by the NOAA source.
        source_version: NOAA LCD archive generation.
        source_url: Canonical downloaded CSV URL.
        records: Chronological ThingsBoard telemetry records.
        uv_available: Whether the NOAA source schema exposed any UV field.
    """

    year: int
    source_version: str
    source_url: str
    records: list[dict[str, Any]]
    uv_available: bool


def archive_source(year: int) -> tuple[str, str]:
    """Resolve the canonical NOAA LCD source for one year.

    Args:
        year: Calendar year to retrieve.

    Returns:
        NOAA source-version label and canonical CSV URL.
    """

    if year < LCD_V2_FIRST_YEAR:
        return (
            "LCDv1",
            (
                "https://www.ncei.noaa.gov/data/local-climatological-data/"
                f"access/{year}/{KSTS_LCD_V1_STATION_ID}.csv"
            ),
        )
    return (
        "LCDv2",
        (
            "https://www.ncei.noaa.gov/oa/local-climatological-data/v2/"
            f"access/{year}/LCD_{KSTS_LCD_V2_STATION_ID}_{year}.csv"
        ),
    )


def _fetch_text(url: str) -> str:
    """Download and decode one NOAA archive file.

    Args:
        url: Canonical NOAA CSV URL.

    Returns:
        UTF-8 text with an optional byte-order mark removed.
    """

    request = Request(url, headers={"User-Agent": NOAA_USER_AGENT})
    with urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8-sig")


def fetch_archive_year(
    year: int,
    *,
    fetch: _TextFetcher = _fetch_text,
) -> ArchiveYear:
    """Download and normalize one KSTS Local Climatological Data year.

    Args:
        year: Calendar year to retrieve.
        fetch: Injectable text downloader used by tests and alternate transports.

    Returns:
        Source metadata and chronological normalized records for the year.
    """

    source_version, source_url = archive_source(year)
    records, uv_available = _normalization.normalize_archive_csv(
        fetch(source_url),
        year=year,
        source_version=source_version,
    )
    return ArchiveYear(
        year=year,
        source_version=source_version,
        source_url=source_url,
        records=records,
        uv_available=uv_available,
    )


def fetch_archive_range(
    start_year: int,
    end_year: int,
    *,
    fetch: _TextFetcher = _fetch_text,
) -> list[ArchiveYear]:
    """Download an inclusive sequence of KSTS archive years.

    Args:
        start_year: First calendar year to retrieve.
        end_year: Last calendar year to retrieve.
        fetch: Injectable text downloader shared across the range.

    Returns:
        Normalized archive years in ascending order.

    Raises:
        ValueError: If ``start_year`` is after ``end_year``.
    """

    if start_year > end_year:
        raise ValueError("start_year must not be after end_year")
    return [fetch_archive_year(year, fetch=fetch) for year in range(start_year, end_year + 1)]


def archive_report(years: Iterable[ArchiveYear]) -> dict[str, Any]:
    """Summarize NOAA source coverage and normalized telemetry counts.

    Args:
        years: Downloaded archive years in report order.

    Returns:
        JSON-ready KSTS coverage, field-count, timestamp-range, and UV metadata.
    """

    archive_years = list(years)
    records = [record for year in archive_years for record in year.records]
    field_counts: dict[str, int] = defaultdict(int)
    for record in records:
        for key in record["values"]:
            field_counts[key] += 1
    return {
        "station": "KSTS",
        "years": [
            {
                "year": year.year,
                "sourceVersion": year.source_version,
                "sourceUrl": year.source_url,
                "records": len(year.records),
            }
            for year in archive_years
        ],
        "records": len(records),
        "fieldCounts": dict(sorted(field_counts.items())),
        "oldestTs": records[0]["ts"] if records else None,
        "newestTs": records[-1]["ts"] if records else None,
        "uv": {
            "available": any(year.uv_available for year in archive_years),
            "status": (
                "available"
                if any(year.uv_available for year in archive_years)
                else "not measured by the KSTS ASOS archive"
            ),
        },
    }


__all__ = [
    "ArchiveYear",
    "archive_report",
    "archive_source",
    "fetch_archive_range",
    "fetch_archive_year",
]
