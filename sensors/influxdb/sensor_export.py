"""Publish complete authenticated sensor exports after all batches succeed.

``sensor_export_records`` owns native decoding and columns. ``sensor_export_files``
owns staged frame writes, bounded workbooks, and Excel text safety. This owner keeps
authenticated reads, timeout subdivision, reservation, staging, progress, and publication.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import json
import math
import os
import tempfile
from pathlib import Path

import pandas as pd
from influxdb_client import Dialect, InfluxDBClient

from sensors.influxdb.sensor_notebook import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    DEFAULT_URL,
)
from common.values.time_helpers import parse_aware_rfc3339_utc
from sensors.influxdb import sensor_export_records as export_records
from sensors.influxdb import sensor_export_files as export_files


CATALOG_PATH = Path(__file__).resolve().parents[1] / "data/device_block_map.json"


@dataclass(frozen=True)
class ExportFilters:
    """Select a UTC time interval and optional fleet categories or measurements."""

    start: str
    stop: str
    sensor_types: tuple[str, ...] = ()
    blocks: tuple[str, ...] = ()
    device_names: tuple[str, ...] = ()
    measurements: tuple[str, ...] = ()
    slopes: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    latitude_range: tuple[float, float] | None = None
    longitude_range: tuple[float, float] | None = None
    altitude_asl_m_range: tuple[float, float] | None = None


def sensor_catalog() -> pd.DataFrame:
    """List current fleet names and block assignments from the checked-in map."""
    entries = json.loads(CATALOG_PATH.read_text())["by_device_name"]
    return pd.DataFrame(
        [
            {
                "device_name": name,
                "sensor_type": "SE01-LS"
                if name.startswith("SE01-LS-")
                else entry["application_name"],
                "block": entry["block"],
                **{column: entry.get(column) for column in export_records.METADATA_COLUMNS},
            }
            for name, entry in entries.items()
            if name != "EM300-DI"
        ]
    )


def _load_sensor_interval(filters: ExportFilters) -> pd.DataFrame:
    """Read a bounded interval with an explicit personal credential.

    The start is inclusive and the stop is exclusive. Block labels describe the current
    fleet map, not the device location at each historical observation.
    """
    start = parse_aware_rfc3339_utc(filters.start)
    stop = parse_aware_rfc3339_utc(filters.stop)
    if start >= stop:
        raise ValueError("Export start must be before stop.")
    catalog = sensor_catalog()
    for column, selected in (
        ("sensor_type", filters.sensor_types),
        ("block", filters.blocks),
        ("device_name", filters.device_names),
        ("slope", filters.slopes),
        ("label", filters.labels),
    ):
        if selected:
            catalog = catalog[catalog[column].isin(selected)]
    for column, bounds in (
        ("latitude", filters.latitude_range),
        ("longitude", filters.longitude_range),
        ("altitude_asl_m", filters.altitude_asl_m_range),
    ):
        if bounds is not None:
            if len(bounds) != 2 or not all(math.isfinite(value) for value in bounds):
                raise ValueError(f"{column} range needs two finite numbers.")
            low, high = bounds
            if low > high:
                raise ValueError(f"{column} range minimum must not exceed maximum.")
            catalog = catalog[catalog[column].between(low, high, inclusive="both")]
    if catalog.empty:
        raise ValueError("No fleet devices match the export filters.")
    query = [
        f"from(bucket: {json.dumps(DEFAULT_BUCKET)})",
        f"  |> range(start: time(v: {json.dumps(start.isoformat())}), "
        f"stop: time(v: {json.dumps(stop.isoformat())}))",
        '  |> filter(fn: (r) => r["_field"] == "value")',
        "  |> filter(fn: (r) => "
        + " or ".join(
            f'r["device_name"] == {json.dumps(name)}' for name in catalog["device_name"]
        )
        + ")",
    ]
    if filters.measurements:
        query.append(
            "  |> filter(fn: (r) => "
            + " or ".join(
                f'r["_measurement"] == {json.dumps(name)}' for name in filters.measurements
            )
            + ")"
        )
    token = os.environ.get("INFLUXDB_TOKEN")
    if not token:
        raise RuntimeError(
            "Raw exports require a personal INFLUXDB_TOKEN. "
            "Use the public export notebook for sanitized readings."
        )
    with InfluxDBClient(
        url=os.environ.get("INFLUXDB_URL", DEFAULT_URL),
        token=token,
        org=os.environ.get("INFLUXDB_ORG", DEFAULT_ORG),
        timeout=120_000,
    ) as client:
        records = list(
            export_records.native_records(
                client.query_api().query_csv(
                    query="\n".join(query),
                    dialect=Dialect(
                        annotations=["datatype", "group", "default"],
                        date_time_format="RFC3339Nano",
                    ),
                )
            )
        )
    if not records:
        return pd.DataFrame(columns=export_records.COLUMNS)
    frame = pd.DataFrame.from_records(records)
    # Mixed numeric series must not round integer values through float64.
    frame["value"] = pd.Series([record["value"] for record in records], dtype=object)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.merge(catalog, on="device_name", how="inner", validate="many_to_one")
    return frame[export_records.COLUMNS].sort_values(
        ["timestamp", "device_name", "measurement"], ignore_index=True
    )


def iter_sensor_export(
    filters: ExportFilters,
    *,
    on_interval_complete: Callable[[datetime, datetime], None] | None = None,
) -> Iterator[pd.DataFrame]:
    """Read consecutive UTC days with no overlap; split timed-out days down to hours."""
    from influxdb_client.rest import ApiException
    from urllib3.exceptions import ReadTimeoutError

    start = parse_aware_rfc3339_utc(filters.start)
    stop = parse_aware_rfc3339_utc(filters.stop)
    if start >= stop:
        raise ValueError("Export start must be before stop.")

    def read_interval(left: datetime, right: datetime) -> Iterator[pd.DataFrame]:
        try:
            frame = _load_sensor_interval(
                replace(filters, start=left.isoformat(), stop=right.isoformat())
            )
        except (ApiException, ReadTimeoutError) as error:
            if isinstance(error, ApiException) and error.status not in {502, 503, 504}:
                raise
            if right - left <= timedelta(hours=1):
                raise
            middle = left + (right - left) / 2
            yield from read_interval(left, middle)
            yield from read_interval(middle, right)
        else:
            yield frame
            if on_interval_complete:
                on_interval_complete(left, right)

    while start < stop:
        end = min(start + timedelta(days=1), stop)
        yield from read_interval(start, end)
        start = end


def load_sensor_export(filters: ExportFilters) -> pd.DataFrame:
    """Load batched observations into memory; use export_sensor_selection for large files."""
    frames = [frame for frame in iter_sensor_export(filters) if not frame.empty]
    return (
        pd.concat(frames, ignore_index=True)
        if frames
        else pd.DataFrame(columns=export_records.COLUMNS)
    )


@dataclass(frozen=True)
class SensorExportResult:
    """Completed files, exact row count, and a small preview."""

    paths: list[Path]
    observations: int
    preview: pd.DataFrame


@dataclass(frozen=True)
class SensorExportProgress:
    """Export state with exact time coverage and a provisional row-count estimate."""

    phase: str
    completed_batches: int
    total_batches: int
    observations: int
    covered_seconds: float
    total_seconds: float

    @property
    def estimated_observations(self) -> int | None:
        """Project the observed record rate over the selected time range."""
        if self.phase in {"complete", "finalizing"}:
            return self.observations
        if not self.covered_seconds or not self.observations:
            return None
        return max(
            self.observations,
            math.ceil(self.observations * self.total_seconds / self.covered_seconds),
        )

    def message(self) -> str:
        """Describe running, file publication, success, or failure explicitly."""
        batches = f"{self.completed_batches}/{self.total_batches} batches"
        if self.phase == "complete":
            return (
                f"Export complete: {batches}. "
                f"{self.observations:,} observations (exact total)."
            )
        if self.phase == "failed":
            return (
                f"Export cancelled or failed: {batches}. "
                f"{self.observations:,} observations read. "
                "No completed export was published."
            )
        if self.phase == "finalizing":
            return (
                f"Finalizing files: {batches}. "
                f"{self.observations:,} observations (exact total). "
                "Export is still running. Files are not yet published."
            )
        percent = 100 * self.covered_seconds / self.total_seconds
        estimate = self.estimated_observations
        total = (
            "total not yet estimated"
            if estimate is None
            else f"of ~{estimate:,} estimated total"
        )
        return (
            f"Exporting: completed {batches} ({percent:.1f}% of date range). "
            f"{self.observations:,} observations {total}. Export is continuing."
        )


def export_sensor_selection(
    filters: ExportFilters,
    output_dir: Path,
    formats: tuple[str, ...] = ("csv",),
    progress: Callable[[int, int], None] | None = None,
    *,
    status: Callable[[SensorExportProgress], None] | None = None,
) -> SensorExportResult:
    """Write a complete selection with bounded memory and publish only after success."""
    if (
        not formats
        or isinstance(formats, str)
        or any(extension not in {"csv", "json", "xlsx"} for extension in formats)
        or len(set(formats)) != len(formats)
    ):
        raise ValueError('Choose each format once, such as ("csv",) or ("csv", "xlsx").')
    start = parse_aware_rfc3339_utc(filters.start)
    stop = parse_aware_rfc3339_utc(filters.stop)
    if start >= stop:
        raise ValueError("Export start must be before stop.")
    total_seconds = (stop - start).total_seconds()
    total_batches = math.ceil(total_seconds / timedelta(days=1).total_seconds())
    covered_seconds = 0.0
    completed_batches = 0
    # Reserve the output name before querying. On failure remove the empty reservation.
    output_dir.mkdir(parents=True, exist_ok=False)
    count = 0
    preview = pd.DataFrame(columns=export_records.COLUMNS)

    def report(phase: str) -> None:
        """Send current coverage and row totals to the optional status callback."""
        if status:
            status(
                SensorExportProgress(
                    phase,
                    completed_batches,
                    total_batches,
                    count,
                    covered_seconds,
                    total_seconds,
                )
            )

    def interval_complete(left: datetime, right: datetime) -> None:
        """Count covered time after a successful interval, including empty results."""
        nonlocal covered_seconds, completed_batches
        covered_seconds += (right - left).total_seconds()
        completed_batches = (
            total_batches
            if covered_seconds >= total_seconds
            else int(covered_seconds // timedelta(days=1).total_seconds())
        )
        report("exporting")

    try:
        report("exporting")
        with tempfile.TemporaryDirectory(
            prefix=".sensor-export-", dir=output_dir.parent
        ) as tmp:
            stage = Path(tmp)
            with export_files.stream_sensor_export_files(stage, formats) as writer:
                frames = (
                    iter_sensor_export(filters, on_interval_complete=interval_complete)
                    if status
                    else iter_sensor_export(filters)
                )
                for batch, frame in enumerate(frames, 1):
                    if len(preview) < 20 and not frame.empty:
                        sample = frame.head(20 - len(preview))
                        preview = (
                            sample.copy()
                            if preview.empty
                            else pd.concat([preview, sample], ignore_index=True)
                        )
                    try:
                        writer.write_frame(frame)
                    finally:
                        count = writer.observations
                    if progress:
                        progress(batch, count)
                completed_batches = total_batches
                covered_seconds = total_seconds
                report("finalizing")
            # The reserved directory stays empty until all formats and batches succeed.
            stage.replace(output_dir)
    except BaseException:
        output_dir.rmdir()
        with suppress(Exception):
            report("failed")
        raise
    report("complete")
    return SensorExportResult(sorted(output_dir.iterdir()), count, preview)
