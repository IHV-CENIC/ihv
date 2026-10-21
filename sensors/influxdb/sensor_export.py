"""Select public sensor observations and publish complete exports after all batches succeed.

``sensor_export_records`` owns native decoding and columns. ``sensor_export_files``
owns frame writers and Excel text safety. This owner keeps public reads, timeout
subdivision, output reservation, staging, progress, and atomic directory publication.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import json
import math
import tempfile
from pathlib import Path

import pandas as pd
from influxdb_client import Dialect, InfluxDBClient
from openpyxl import Workbook

from sensors.influxdb.sensor_notebook import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    DEFAULT_URL,
    PUBLIC_READ_TOKEN,
)
from common.time_helpers import parse_aware_rfc3339_utc
from . import sensor_export_records as export_records
from . import sensor_export_files as export_files


CATALOG_PATH = Path(__file__).resolve().parents[1] / "device_block_map.json"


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
    """Read a bounded public interval, without loading private environment credentials.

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
    with InfluxDBClient(
        url=DEFAULT_URL, token=PUBLIC_READ_TOKEN, org=DEFAULT_ORG, timeout=120_000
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
    import csv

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
            workbook = None
            sheet = None
            excel_rows = 0
            excel_paths: list[Path] = []

            def finish_excel() -> None:
                """Save and close the active workbook before recording its staged path."""
                nonlocal workbook
                if workbook is not None:
                    path = stage / f"sensor-data-part-{len(excel_paths) + 1:03d}.xlsx"
                    workbook.save(path)
                    workbook.close()
                    excel_paths.append(path)
                    workbook = None

            def start_excel() -> None:
                """Start a write-only workbook with the canonical header and zero rows."""
                nonlocal workbook, sheet, excel_rows
                workbook = Workbook(write_only=True)
                sheet = workbook.create_sheet("sensor_data")
                sheet.append(list(export_records.COLUMNS))
                excel_rows = 0

            with ExitStack() as stack:
                csv_stream = (
                    stack.enter_context(
                        (stage / "sensor-data.csv").open("w", newline="", encoding="utf-8")
                    )
                    if "csv" in formats
                    else None
                )
                csv_writer = csv.writer(csv_stream) if csv_stream else None
                if csv_writer:
                    csv_writer.writerow(export_records.COLUMNS)
                json_stream = (
                    stack.enter_context(
                        (stage / "sensor-data.json").open("w", encoding="utf-8")
                    )
                    if "json" in formats
                    else None
                )
                if json_stream:
                    json_stream.write("[")
                if "xlsx" in formats:
                    start_excel()
                try:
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
                        for values in frame[export_records.COLUMNS].itertuples(
                            index=False, name=None
                        ):
                            row = [
                                value.isoformat()
                                if isinstance(value, datetime)
                                else None
                                if pd.isna(value)
                                else value
                                for value in values
                            ]
                            if csv_writer:
                                csv_writer.writerow(row)
                            if json_stream:
                                if count:
                                    json_stream.write(",\n")
                                json.dump(
                                    dict(zip(export_records.COLUMNS, row, strict=True)),
                                    json_stream,
                                    ensure_ascii=False,
                                    allow_nan=False,
                                )
                            if "xlsx" in formats:
                                if excel_rows == export_files.EXCEL_MAX_OBSERVATIONS:
                                    finish_excel()
                                    start_excel()
                                assert sheet is not None
                                export_files.append_excel_row(sheet, row)
                                excel_rows += 1
                            count += 1
                        if progress:
                            progress(batch, count)
                    completed_batches = total_batches
                    covered_seconds = total_seconds
                    report("finalizing")
                    if json_stream:
                        json_stream.write("]\n")
                finally:
                    finish_excel()
            if len(excel_paths) == 1:
                excel_paths[0].rename(stage / "sensor-data.xlsx")
            # The reserved directory stays empty until all formats and batches succeed.
            stage.replace(output_dir)
    except BaseException:
        output_dir.rmdir()
        with suppress(Exception):
            report("failed")
        raise
    report("complete")
    return SensorExportResult(sorted(output_dir.iterdir()), count, preview)
