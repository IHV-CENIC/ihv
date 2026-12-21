"""Protect sensor file formats, workbook limits, and exclusive writes of published exports."""

from datetime import datetime, timezone
import json
from openpyxl import load_workbook
import pandas as pd
from pathlib import Path

import pytest

from sensors.influxdb import (
    sensor_export as export,
    sensor_export_files as export_files,
    sensor_export_records as export_records,
)

FILTERS = export.ExportFilters("2026-09-08T00:00Z", "2026-09-09T00:00Z")


def _publish(
    monkeypatch: pytest.MonkeyPatch,
    frame: pd.DataFrame,
    output_dir: Path,
    formats: tuple[str, ...],
) -> export.SensorExportResult:
    """Publish one query frame through the streamed export path."""
    monkeypatch.setattr(export, "iter_sensor_export", lambda *_args, **_kwargs: iter([frame]))
    return export.export_sensor_selection(FILTERS, output_dir, formats)


@pytest.mark.parametrize("suffix", ["csv", "json", "xlsx"])
def test_export_formats_preserve_values_and_existing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    """Preserve values, UTC text, literal formulas, and existing files in each format."""
    frame = pd.DataFrame(
        [
            [
                datetime(2026, 9, 8, tzinfo=timezone.utc),
                "one",
                "soil",
                "P",
                "temperature",
                23.5,
                "upslope",
                38.461576282,
                -122.898458759,
                "CO₂ Sensor - P",
                40.171,
                "double",
                '{"device_name":"one"}',
            ],
            [
                datetime(2026, 9, 8, tzinfo=timezone.utc),
                "one",
                "soil",
                None,
                "raw",
                "=1+1",
                None,
                None,
                None,
                None,
                None,
                "string",
                '{"device_name":"one"}',
            ],
        ],
        columns=export_records.COLUMNS,
    )
    _publish(monkeypatch, frame, tmp_path / "export", (suffix,))
    path = tmp_path / "export" / f"sensor-data.{suffix}"
    if suffix == "json":
        rows = json.loads(path.read_text())
        assert rows[0]["value"] == 23.5
        assert rows[0]["altitude_asl_m"] == 40.171
        assert rows[0]["latitude"] == 38.461576282
        assert rows[1]["altitude_asl_m"] is None
        assert rows[1]["block"] is None
        assert rows[1]["value"] == "=1+1"
        assert rows[0]["timestamp"] == "2026-09-08T00:00:00+00:00"
    elif suffix == "csv":
        saved = pd.read_csv(path)
        assert saved.iloc[0]["longitude"] == -122.898458759
        assert saved.iloc[0]["label"] == "CO₂ Sensor - P"
        assert saved.iloc[1]["value"] == "=1+1"
        assert saved.iloc[0]["timestamp"] == "2026-09-08T00:00:00+00:00"
    else:
        with path.open("rb") as stream:
            workbook = load_workbook(stream)
            sheet = workbook["sensor_data"]
            assert sheet["A2"].value == "2026-09-08T00:00:00+00:00"
            assert sheet["F2"].value == 23.5
            assert sheet["K2"].value == 40.171
            assert sheet["G2"].value == "upslope"
            assert sheet["F3"].value == "=1+1"
            assert sheet["F3"].data_type == "s"
            workbook.close()
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        _publish(monkeypatch, frame, tmp_path / "export", (suffix,))
    assert path.read_bytes() == before


def test_empty_exports_keep_the_column_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retain canonical CSV columns and an empty JSON record list for empty frames."""
    frame = pd.DataFrame(columns=export_records.COLUMNS)
    _publish(monkeypatch, frame, tmp_path / "empty", ("csv", "json"))
    assert pd.read_csv(tmp_path / "empty/sensor-data.csv").columns.tolist() == (
        export_records.COLUMNS
    )
    assert json.loads((tmp_path / "empty/sensor-data.json").read_text()) == []


def test_selected_formats_split_excel_without_losing_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Split Excel at the row limit into numbered parts that each keep the header."""
    monkeypatch.setattr(export_files, "EXCEL_MAX_OBSERVATIONS", 2)
    frame = pd.DataFrame(
        [
            {"timestamp": datetime(2026, 9, 8, tzinfo=timezone.utc), "value": n}
            for n in range(5)
        ]
    ).reindex(columns=export_records.COLUMNS)
    _publish(monkeypatch, frame, tmp_path / "split", ("json", "xlsx"))
    parts = sorted((tmp_path / "split").glob("*.xlsx"))
    assert sorted(path.name for path in (tmp_path / "split").iterdir()) == [
        "sensor-data-part-001.xlsx",
        "sensor-data-part-002.xlsx",
        "sensor-data-part-003.xlsx",
        "sensor-data.json",
    ]
    values = []
    for path, count in zip(parts, [2, 2, 1], strict=True):
        workbook = load_workbook(path, read_only=True)
        rows = list(workbook.active.values)
        assert list(rows[0]) == export_records.COLUMNS
        assert len(rows) == count + 1
        values.extend(row[5] for row in rows[1:])
        workbook.close()
    assert values == list(range(5))


@pytest.mark.parametrize("count", [0, 2])
def test_excel_at_limit_and_empty_use_one_workbook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, count: int
) -> None:
    """Use one workbook for empty frames and frames at the Excel limit."""
    monkeypatch.setattr(export_files, "EXCEL_MAX_OBSERVATIONS", 2)
    frame = pd.DataFrame(index=range(count), columns=export_records.COLUMNS)
    _publish(monkeypatch, frame, tmp_path / "limit", ("xlsx",))
    assert [path.name for path in (tmp_path / "limit").iterdir()] == ["sensor-data.xlsx"]
    workbook = load_workbook(tmp_path / "limit/sensor-data.xlsx", read_only=True)
    assert len(list(workbook.active.values)) == count + 1
    workbook.close()


@pytest.mark.parametrize("formats", [(), ("csv", "csv"), ("pdf",), "csv"])
def test_invalid_formats_write_nothing(tmp_path: Path, formats: tuple[str, ...]) -> None:
    """Reject missing, duplicate, unsupported, and scalar formats before creating files."""
    with pytest.raises(ValueError, match="Choose each format once"):
        export.export_sensor_selection(FILTERS, tmp_path / "invalid", formats)
    assert not list(tmp_path.iterdir())
