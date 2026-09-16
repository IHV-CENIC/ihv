"""Filter public sensor observations and export their canonical measurement values."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import json
import math
import tempfile
from pathlib import Path

import pandas as pd
from influxdb_client import InfluxDBClient
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from sensors.influxdb.sensor_notebook import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    DEFAULT_URL,
    PUBLIC_READ_TOKEN,
)
from common.time_helpers import parse_aware_rfc3339_utc


CATALOG_PATH = Path(__file__).resolve().parents[1] / "device_block_map.json"
EXCEL_MAX_OBSERVATIONS = 1_048_575
METADATA_COLUMNS = ["slope", "latitude", "longitude", "label", "altitude_asl_m"]
COLUMNS = [
    "timestamp",
    "device_name",
    "sensor_type",
    "block",
    "measurement",
    "value",
    *METADATA_COLUMNS,
]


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
                **{column: entry.get(column) for column in METADATA_COLUMNS},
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
    query.append('  |> keep(columns: ["_time", "device_name", "_measurement", "_value"])')
    with InfluxDBClient(
        url=DEFAULT_URL, token=PUBLIC_READ_TOKEN, org=DEFAULT_ORG, timeout=120_000
    ) as client:
        records = [
            {
                "timestamp": record.get_time(),
                "device_name": record.values["device_name"],
                "measurement": record.get_measurement(),
                "value": record.get_value(),
            }
            for record in client.query_api().query_stream(query="\n".join(query))
        ]
    if not records:
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.DataFrame.from_records(records)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.merge(catalog, on="device_name", how="inner", validate="many_to_one")
    return frame[COLUMNS].sort_values(
        ["timestamp", "device_name", "measurement"], ignore_index=True
    )


def write_sensor_export(frame: pd.DataFrame, destination: Path) -> Path:
    """Write CSV, JSON, or Excel with UTC text timestamps and no file replacement."""
    suffix = destination.suffix.lower()
    if suffix not in {".csv", ".json", ".xlsx"}:
        raise ValueError("Export format must be CSV, JSON, or XLSX.")
    if suffix == ".xlsx" and len(frame) > EXCEL_MAX_OBSERVATIONS:
        raise ValueError(
            "Excel row limit exceeded. Use write_sensor_exports to split workbooks."
        )
    output = frame[COLUMNS].copy()
    output["timestamp"] = output["timestamp"].map(
        lambda value: value.isoformat() if isinstance(value, datetime) else value
    )
    output = output.astype(object).where(pd.notna(output), None)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        if suffix == ".csv":
            stream.write(output.to_csv(index=False).encode("utf-8"))
        elif suffix == ".json":
            stream.write(
                json.dumps(
                    output.to_dict("records"), ensure_ascii=False, allow_nan=False
                ).encode("utf-8")
            )
        else:
            workbook = Workbook(write_only=True)
            sheet = workbook.create_sheet("sensor_data")
            sheet.append(list(output.columns))
            for row in output.itertuples(index=False, name=None):
                cells = []
                for value in row:
                    cell = WriteOnlyCell(sheet, value=value)
                    if cell.data_type == "f":
                        cell.data_type = "s"
                    cells.append(cell)
                sheet.append(cells)
            workbook.save(stream)
            workbook.close()
    return destination


def write_sensor_exports(
    frame: pd.DataFrame, output_dir: Path, formats: tuple[str, ...] = ("csv",)
) -> list[Path]:
    """Write selected formats, splitting Excel into bounded, numbered workbooks."""
    if (
        not formats
        or isinstance(formats, str)
        or any(extension not in {"csv", "json", "xlsx"} for extension in formats)
    ):
        raise ValueError('Choose formats such as ("csv",) or ("csv", "xlsx").')
    if len(set(formats)) != len(formats):
        raise ValueError("Choose each export format only once.")
    planned: list[tuple[Path, int, int]] = []
    for extension in formats:
        if extension == "xlsx" and len(frame) > EXCEL_MAX_OBSERVATIONS:
            for part, start in enumerate(range(0, len(frame), EXCEL_MAX_OBSERVATIONS), 1):
                planned.append(
                    (
                        output_dir / f"sensor-data-part-{part:03d}.xlsx",
                        start,
                        start + EXCEL_MAX_OBSERVATIONS,
                    )
                )
        else:
            planned.append((output_dir / f"sensor-data.{extension}", 0, len(frame)))
    for destination, _, _ in planned:
        if destination.exists():
            raise FileExistsError(destination)
    return [
        write_sensor_export(frame.iloc[start:stop], destination)
        for destination, start, stop in planned
    ]


def iter_sensor_export(filters: ExportFilters) -> Iterator[pd.DataFrame]:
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

    while start < stop:
        end = min(start + timedelta(days=1), stop)
        yield from read_interval(start, end)
        start = end


def load_sensor_export(filters: ExportFilters) -> pd.DataFrame:
    """Load batched observations into memory; use export_sensor_selection for large files."""
    frames = [frame for frame in iter_sensor_export(filters) if not frame.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)


@dataclass(frozen=True)
class SensorExportResult:
    """Completed files, exact row count, and a small preview."""

    paths: list[Path]
    observations: int
    preview: pd.DataFrame


def export_sensor_selection(
    filters: ExportFilters,
    output_dir: Path,
    formats: tuple[str, ...] = ("csv",),
    progress: Callable[[int, int], None] | None = None,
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
    # Reserve the output name before querying. On failure remove the empty reservation.
    output_dir.mkdir(parents=True, exist_ok=False)
    count = 0
    preview = pd.DataFrame(columns=COLUMNS)
    try:
        with tempfile.TemporaryDirectory(
            prefix=".sensor-export-", dir=output_dir.parent
        ) as tmp:
            stage = Path(tmp)
            workbook = None
            sheet = None
            excel_rows = 0
            excel_paths: list[Path] = []

            def finish_excel() -> None:
                nonlocal workbook
                if workbook is not None:
                    path = stage / f"sensor-data-part-{len(excel_paths) + 1:03d}.xlsx"
                    workbook.save(path)
                    workbook.close()
                    excel_paths.append(path)
                    workbook = None

            def start_excel() -> None:
                nonlocal workbook, sheet, excel_rows
                workbook = Workbook(write_only=True)
                sheet = workbook.create_sheet("sensor_data")
                sheet.append(list(COLUMNS))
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
                    csv_writer.writerow(COLUMNS)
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
                    for batch, frame in enumerate(iter_sensor_export(filters), 1):
                        if len(preview) < 20 and not frame.empty:
                            sample = frame.head(20 - len(preview))
                            preview = (
                                sample.copy()
                                if preview.empty
                                else pd.concat([preview, sample], ignore_index=True)
                            )
                        for values in frame[COLUMNS].itertuples(index=False, name=None):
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
                                    dict(zip(COLUMNS, row, strict=True)),
                                    json_stream,
                                    ensure_ascii=False,
                                    allow_nan=False,
                                )
                            if "xlsx" in formats:
                                if excel_rows == EXCEL_MAX_OBSERVATIONS:
                                    finish_excel()
                                    start_excel()
                                assert sheet is not None
                                cells = []
                                for value in row:
                                    cell = WriteOnlyCell(sheet, value=value)
                                    if cell.data_type == "f":
                                        cell.data_type = "s"
                                    cells.append(cell)
                                sheet.append(cells)
                                excel_rows += 1
                            count += 1
                        if progress:
                            progress(batch, count)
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
        raise
    return SensorExportResult(sorted(output_dir.iterdir()), count, preview)
