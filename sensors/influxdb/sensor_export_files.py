"""Write sensor frames to exclusive CSV, JSON, or bounded Excel output files.

This owner keeps format validation, workbook partitioning, and Excel text safety.
The streaming publisher shares row safety and the workbook limit while retaining
its own output reservation, staging, progress, and final publication order.
"""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from . import sensor_export_records as export_records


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
