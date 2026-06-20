"""Lightweight XLSX workbook XML readers for GIS data tools.

The helpers here intentionally avoid heavyweight spreadsheet dependencies. They read the
minimal workbook, relationship, shared-string, and worksheet XML needed by repository scripts
that consume checked-in operational workbooks.
"""

from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET

XLSX_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
XLSX_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def xlsx_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    """Return the shared-string table from an XLSX workbook archive.

    Args:
        archive: Open XLSX zip archive.

    Returns:
        Shared-string values in workbook index order, or an empty list when the workbook
        does not include ``xl/sharedStrings.xml``.
    """
    try:
        payload = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []

    root = ET.fromstring(payload)
    strings: list[str] = []
    for item in root.findall("m:si", XLSX_NS):
        strings.append("".join(text.text or "" for text in item.iterfind(".//m:t", XLSX_NS)))
    return strings


def xlsx_sheet_targets(archive: zipfile.ZipFile) -> dict[str, str]:
    """Map workbook sheet names to worksheet XML member paths.

    Args:
        archive: Open XLSX zip archive containing workbook metadata.

    Returns:
        Mapping from visible sheet name to zip member path, such as
        ``{"Devices": "xl/worksheets/sheet1.xml"}``.
    """
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    rel_by_id = {
        rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
        for rel in relationships
        if rel.attrib.get("Id") and rel.attrib.get("Target")
    }

    targets: dict[str, str] = {}
    sheets = workbook.find("m:sheets", XLSX_NS)
    if sheets is None:
        return targets
    rel_attr = f"{{{XLSX_REL_NS}}}id"
    for sheet in sheets:
        name = sheet.attrib.get("name", "")
        rel_id = sheet.attrib.get(rel_attr, "")
        target = rel_by_id.get(rel_id, "")
        if name and target:
            targets[name] = f"xl/{target.lstrip('/')}"
    return targets


def xlsx_cell_text(cell: ET.Element, shared_strings: list[str]) -> str:
    """Resolve the text value for one XLSX cell element.

    Args:
        cell: Worksheet ``c`` element.
        shared_strings: Shared-string table returned by :func:`xlsx_shared_strings`.

    Returns:
        Cell text for inline strings, shared-string cells, and scalar value cells. Missing or
        out-of-range values resolve to an empty string.
    """
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.iterfind(".//m:t", XLSX_NS))
    value = cell.find("m:v", XLSX_NS)
    if value is None:
        return ""
    if cell_type == "s":
        index = int(value.text or "0")
        if 0 <= index < len(shared_strings):
            return shared_strings[index]
        return ""
    return value.text or ""


def iter_xlsx_rows(
    archive: zipfile.ZipFile,
    sheet_path: str,
    shared_strings: list[str],
) -> list[list[str]]:
    """Return each worksheet row as resolved cell-text values.

    Args:
        archive: Open XLSX zip archive.
        sheet_path: Zip member path for the worksheet XML.
        shared_strings: Shared-string table returned by :func:`xlsx_shared_strings`.

    Returns:
        Worksheet rows in source order. Each row contains the text values for present cells.
    """
    worksheet = ET.fromstring(archive.read(sheet_path))
    sheet_data = worksheet.find("m:sheetData", XLSX_NS)
    if sheet_data is None:
        return []

    rows: list[list[str]] = []
    for row in sheet_data.findall("m:row", XLSX_NS):
        values = [xlsx_cell_text(cell, shared_strings) for cell in row.findall("m:c", XLSX_NS)]
        rows.append(values)
    return rows
