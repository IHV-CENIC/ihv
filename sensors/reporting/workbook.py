"""Export a prepared sensor report as a formula-based Excel workbook."""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.cell import get_column_letter, range_boundaries
from openpyxl.worksheet.worksheet import Worksheet

from common.io.json_helpers import load_json_object


def populate_sheet(sheet: Worksheet, spec: dict[str, Any]) -> None:
    """Write the plan's literal cell values, formulas, and display settings."""
    values = spec["values"]
    columns = max(map(len, values))
    header_row = (spec.get("headerRow") or 0) + 1
    overview = sheet.title == "Overview"
    hourly = sheet.title == "Hourly_source"
    sheet.sheet_view.showGridLines = False
    body_font = Font(name="Arial", size=10)
    header_font = Font(name="Arial", size=10, bold=True)
    body_alignment = Alignment(vertical="center")
    header_alignment = Alignment(vertical="center", wrap_text=True)
    header_fill = PatternFill("solid", fgColor="FFEEEEEE")

    for row, row_values in enumerate(values, start=1):
        header = row == header_row
        sheet.row_dimensions[row].height = (65 if hourly else 42) if header else 20
        for column in range(1, columns + 1):
            value = row_values[column - 1] if column <= len(row_values) else None
            cell = sheet.cell(row, column, value)
            if isinstance(value, str):
                cell.data_type = "s"
            cell.font = header_font if header else body_font
            cell.alignment = header_alignment if header else body_alignment
            if header:
                cell.fill = header_fill

    for column in range(1, columns + 1):
        sheet.column_dimensions[get_column_letter(column)].width = 22 if overview else 24
    for span, width in spec.get("widths", {}).items():
        first, _, last, _ = range_boundaries(span)
        if first is None or last is None:
            raise ValueError(f"Column width requires a column address: {span}")
        for column in range(first, last + 1):
            sheet.column_dimensions[get_column_letter(column)].width = width

    for address, formula in spec.get("formulas", {}).items():
        sheet[address] = formula
    for span, number_format in spec.get("numberFormats", {}).items():
        cell_range = span if ":" in span else f"{span}:{span}"
        for cells in sheet[cell_range]:
            for cell in cells:
                cell.number_format = number_format

    if hourly or len(values) > 50:
        first_column = "C" if hourly else "A"
        first_row = header_row + 1 if len(values) > 50 else 1
        sheet.freeze_panes = f"{first_column}{first_row}"
    if overview:
        sheet["A1"].font = Font(name="Arial", size=14, bold=True)


def main() -> None:
    """Load the saved workbook plan and write the requested XLSX file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = load_json_object(args.analysis / "workbook-input.json")
    workbook = Workbook()
    del workbook["Sheet"]
    try:
        for name in plan["sheetOrder"]:
            populate_sheet(workbook.create_sheet(name), plan["sheets"][name])
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.output.parent) as directory:
            candidate = Path(directory) / args.output.name
            workbook.save(candidate)
            candidate.replace(args.output)
    finally:
        workbook.close()
    print(args.output)


if __name__ == "__main__":
    main()
