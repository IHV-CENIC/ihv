"""Write sensor frames to exclusive CSV, JSON, or bounded Excel output files.

This owner keeps format validation, workbook partitioning, and Excel text safety.
The streaming writer binds format streams and bounded workbooks to complete frame writes.
The query publisher retains reservation, temporary staging, progress, and atomic publication.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
import csv
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from collections.abc import Iterator
from typing import Any, TextIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from sensors.influxdb import sensor_export_records as export_records


def append_excel_row(sheet, values) -> None:
    """Append one row while preserving formula-like strings as text.

    Args:
        sheet: Write-only worksheet owned by the export operation.
        values: Native cell values after timestamp and missing-value conversion.
    """
    cells = []
    for value in values:
        cell = WriteOnlyCell(sheet, value=value)
        if cell.data_type == "f":
            cell.data_type = "s"
        cells.append(cell)
    sheet.append(cells)


EXCEL_MAX_OBSERVATIONS = 1_048_575


@dataclass
class _SensorExportWriter:
    """Bind staged format streams, row count, and bounded workbook state.

    Attributes:
        stage: Private directory whose files the publisher exposes after success.
        formats: Selected unique format names admitted by the publisher.
        csv_writer: Open CSV writer with its canonical header, when selected.
        json_stream: Open JSON array stream, when selected.
        observations: Rows fully written to every selected format.
    """

    stage: Path
    formats: tuple[str, ...]
    csv_writer: Any
    json_stream: TextIO | None
    observations: int = 0
    workbook: Any = None
    sheet: Any = None
    excel_rows: int = 0
    excel_paths: list[Path] = field(default_factory=list)

    def write_frame(self, frame: pd.DataFrame) -> None:
        """Append canonical columns in order, counting only completed rows.

        Args:
            frame: Observations with every canonical export column.

        Raises:
            KeyError: If canonical columns are absent.
            ValueError: If a value cannot be represented by a selected format.
            OSError: If a staged stream or workbook write fails.
        """
        for values in frame[export_records.COLUMNS].itertuples(index=False, name=None):
            row = [
                value.isoformat()
                if isinstance(value, datetime)
                else None
                if pd.isna(value)
                else value
                for value in values
            ]
            if self.csv_writer:
                self.csv_writer.writerow(row)
            if self.json_stream:
                if self.observations:
                    self.json_stream.write(",\n")
                json.dump(
                    dict(zip(export_records.COLUMNS, row, strict=True)),
                    self.json_stream,
                    ensure_ascii=False,
                    allow_nan=False,
                )
            if "xlsx" in self.formats:
                if self.excel_rows == EXCEL_MAX_OBSERVATIONS:
                    self.finish_excel()
                    self.start_excel()
                assert self.sheet is not None
                append_excel_row(self.sheet, row)
                self.excel_rows += 1
            self.observations += 1

    def finish_excel(self) -> None:
        """Save and close the active workbook before recording its staged path."""
        if self.workbook is not None:
            path = self.stage / f"sensor-data-part-{len(self.excel_paths) + 1:03d}.xlsx"
            self.workbook.save(path)
            self.workbook.close()
            self.excel_paths.append(path)
            self.workbook = None

    def start_excel(self) -> None:
        """Start a write-only workbook with the canonical header and zero rows."""
        self.workbook = Workbook(write_only=True)
        self.sheet = self.workbook.create_sheet("sensor_data")
        self.sheet.append(list(export_records.COLUMNS))
        self.excel_rows = 0


@contextmanager
def stream_sensor_export_files(
    stage: Path, formats: tuple[str, ...]
) -> Iterator[_SensorExportWriter]:
    """Open staged formats and finish each stream after complete frame writes.

    Args:
        stage: Existing private staging directory owned by the publisher.
        formats: Unique admitted CSV, JSON, or Excel format names.

    Yields:
        Bound frame writer with the exact count of fully written rows.

    Raises:
        OSError: If a stream, workbook, or final single-workbook rename fails.

    Always finish the workbook before closing text streams. Close the JSON array and
    rename a sole workbook only after successful iteration. Reservation, temporary-directory
    cleanup, callbacks, and publication belong to the caller.
    """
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
            stack.enter_context((stage / "sensor-data.json").open("w", encoding="utf-8"))
            if "json" in formats
            else None
        )
        if json_stream:
            json_stream.write("[")
        writer = _SensorExportWriter(stage, formats, csv_writer, json_stream)
        if "xlsx" in formats:
            writer.start_excel()
        try:
            yield writer
            if json_stream:
                json_stream.write("]\n")
        finally:
            writer.finish_excel()
    if len(writer.excel_paths) == 1:
        writer.excel_paths[0].rename(stage / "sensor-data.xlsx")


def write_sensor_export(frame: pd.DataFrame, destination: Path) -> Path:
    """Write CSV, JSON, or Excel with UTC text timestamps and no file replacement.

    Args:
        frame: Observations with all canonical export columns.
        destination: New file whose suffix selects the format.

    Returns:
        The destination after the file is closed.

    Raises:
        ValueError: If the format is unsupported or an Excel sheet would exceed its limit.
        FileExistsError: If the destination already exists.
    """
    suffix = destination.suffix.lower()
    if suffix not in {".csv", ".json", ".xlsx"}:
        raise ValueError("Export format must be CSV, JSON, or XLSX.")
    if suffix == ".xlsx" and len(frame) > EXCEL_MAX_OBSERVATIONS:
        raise ValueError(
            "Excel row limit exceeded. Use write_sensor_exports to split workbooks."
        )
    output = frame[export_records.COLUMNS].copy()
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
                append_excel_row(sheet, row)
            workbook.save(stream)
            workbook.close()
    return destination


def write_sensor_exports(
    frame: pd.DataFrame, output_dir: Path, formats: tuple[str, ...] = ("csv",)
) -> list[Path]:
    """Write selected formats, splitting Excel into bounded, numbered workbooks.

    Args:
        frame: Observations with all canonical export columns.
        output_dir: Directory for fixed CSV, JSON, or numbered Excel filenames.
        formats: Unique format names in write order.

    Returns:
        Written paths in format order, with Excel parts in observation order.

    Raises:
        ValueError: If formats are empty, unsupported, or repeated.
        FileExistsError: If any planned destination already exists.
    """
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
