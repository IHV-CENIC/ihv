"""Stream sensor frames to staged CSV, JSON, or bounded Excel output files.

This owner keeps workbook partitioning and Excel text safety.
The streaming writer binds format streams and bounded workbooks to complete frame writes.
The query publisher retains format validation, reservation, temporary staging, progress, and
atomic publication.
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
