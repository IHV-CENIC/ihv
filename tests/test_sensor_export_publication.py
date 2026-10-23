"""Protect streamed sensor publication, progress, and failure cleanup."""

import json
from openpyxl import load_workbook
import pandas as pd

import pytest

from sensors.influxdb import (
    sensor_export as export,
    sensor_export_files as export_files,
    sensor_export_records as export_records,
)


def test_long_export_writes_batches_and_splits_excel(tmp_path, monkeypatch):
    """Preserve UTC day batches, all rows, workbook limits, and a small preview."""
    from dataclasses import replace
    from datetime import timedelta

    filters = export.ExportFilters("2026-01-01T00:00:00-08:00", "2026-09-01T00:00:00-07:00")
    calls = []

    def load(selection):
        start = export.parse_aware_rfc3339_utc(selection.start)
        stop = export.parse_aware_rfc3339_utc(selection.stop)
        assert stop - start <= timedelta(days=1)
        calls.append((start, stop))
        return pd.DataFrame([dict(timestamp=start, value=len(calls))]).reindex(
            columns=export_records.COLUMNS
        )

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    monkeypatch.setattr(export_files, "EXCEL_MAX_OBSERVATIONS", 100)
    result = export.export_sensor_selection(
        filters, tmp_path / "full", ("csv", "json", "xlsx")
    )
    assert result.observations == 243
    assert calls[0][0].isoformat() == "2026-01-01T08:00:00+00:00"
    assert calls[-1][1].isoformat() == "2026-09-01T07:00:00+00:00"
    assert all(a[1] == b[0] for a, b in zip(calls, calls[1:]))
    assert pd.read_csv(tmp_path / "full/sensor-data.csv")["value"].tolist() == list(
        range(1, 244)
    )
    assert len(json.loads((tmp_path / "full/sensor-data.json").read_text())) == 243
    excel_parts = sorted((tmp_path / "full").glob("*.xlsx"))
    assert len(excel_parts) == 3
    excel_values = []
    for part in excel_parts:
        workbook = load_workbook(part, read_only=True)
        excel_values.extend(
            row[5] for row in workbook.active.iter_rows(min_row=2, values_only=True)
        )
        workbook.close()
    assert excel_values == list(range(1, 244))
    assert len(result.preview) == 20
    with pytest.raises(FileExistsError):
        export.export_sensor_selection(replace(filters), tmp_path / "full")


def test_failed_batch_never_publishes_partial_export(tmp_path, monkeypatch):
    """Remove the reserved output after a later query batch fails."""

    def batches(*args, **kwargs):
        yield pd.DataFrame(
            [dict(timestamp=pd.Timestamp("2026-01-01T00:00Z"), value=1)]
        ).reindex(columns=export_records.COLUMNS)
        raise RuntimeError("query failed")

    monkeypatch.setattr(export, "iter_sensor_export", batches)
    with pytest.raises(RuntimeError, match="query failed"):
        export.export_sensor_selection(
            export.ExportFilters("2026-01-01T00:00Z", "2026-09-01T00:00Z"), tmp_path / "failed"
        )
    assert not (tmp_path / "failed").exists()
    assert list(tmp_path.iterdir()) == []


def test_streaming_empty_and_formula_values(tmp_path, monkeypatch):
    """Write valid empty exports and keep formula-like values as Excel text."""
    empty = pd.DataFrame(columns=export_records.COLUMNS)
    monkeypatch.setattr(export, "iter_sensor_export", lambda _: iter([empty]))
    result = export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "empty",
        ("csv", "json", "xlsx"),
    )
    assert result.observations == 0
    assert json.loads((tmp_path / "empty/sensor-data.json").read_text()) == []
    assert pd.read_csv(tmp_path / "empty/sensor-data.csv").empty
    frame = pd.DataFrame(
        [dict(timestamp=pd.Timestamp("2026-01-01T00:00Z"), value="=1+1")]
    ).reindex(columns=export_records.COLUMNS)
    monkeypatch.setattr(export, "iter_sensor_export", lambda _: iter([frame]))
    export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "formula",
        ("xlsx",),
    )
    workbook = load_workbook(tmp_path / "formula/sensor-data.xlsx")
    assert workbook.active["F2"].data_type == "s"
    workbook.close()


def test_export_progress_reports_estimate_then_publication(tmp_path, monkeypatch):
    """Report covered time and estimated counts before publishing completed files."""
    events = []
    target = tmp_path / "progress"

    def load(selection):
        left = export.parse_aware_rfc3339_utc(selection.start)
        count = {1: 10, 2: 0, 3: 5}[left.day]
        return pd.DataFrame([dict(timestamp=left, value=i) for i in range(count)]).reindex(
            columns=export_records.COLUMNS
        )

    def status(state):
        events.append(state)
        if state.phase == "complete":
            assert (target / "sensor-data.csv").is_file()
        else:
            assert not list(target.iterdir())

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    result = export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-03T12:00Z"), target, status=status
    )
    assert result.observations == 15
    assert [e.phase for e in events] == ["exporting"] * 4 + ["finalizing", "complete"]
    assert [e.completed_batches for e in events] == [0, 1, 2, 3, 3, 3]
    assert all(e.total_batches == 3 for e in events)
    assert [e.estimated_observations for e in events] == [None, 25, 13, 15, 15, 15]
    assert "continuing" in events[1].message()
    assert "40.0% of date range" in events[1].message()
    assert "~25 estimated total" in events[1].message()
    assert "still running" in events[-2].message()
    assert "Export complete" in events[-1].message()
    assert "exact total" in events[-1].message()


def test_progress_retry_pieces_do_not_finish_a_daily_batch_early(tmp_path, monkeypatch):
    """Keep daily progress incomplete until every retried interval finishes."""
    from influxdb_client.rest import ApiException
    from datetime import timedelta

    events = []
    legacy = []

    def load(selection):
        left = export.parse_aware_rfc3339_utc(selection.start)
        right = export.parse_aware_rfc3339_utc(selection.stop)
        if right - left > timedelta(hours=6):
            raise ApiException(status=504)
        return pd.DataFrame([dict(timestamp=left, value=1)]).reindex(
            columns=export_records.COLUMNS
        )

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    result = export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "split",
        progress=lambda n, rows: legacy.append((n, rows)),
        status=events.append,
    )
    assert result.observations == 4
    exporting = [e for e in events if e.phase == "exporting"]
    assert [e.completed_batches for e in exporting] == [0, 0, 0, 0, 1]
    assert [e.covered_seconds / 3600 for e in exporting] == [0, 6, 12, 18, 24]
    assert all(e.total_batches == 1 for e in events)
    assert legacy == [(1, 1), (2, 2), (3, 3), (4, 4)]


def test_cancelled_export_reports_failure_without_published_files(tmp_path, monkeypatch):
    """Report cancellation and remove unpublished files after KeyboardInterrupt."""
    events = []

    def load(selection):
        left = export.parse_aware_rfc3339_utc(selection.start)
        if left.day == 2:
            raise KeyboardInterrupt()
        return pd.DataFrame([dict(timestamp=left, value=1)]).reindex(
            columns=export_records.COLUMNS
        )

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    with pytest.raises(KeyboardInterrupt):
        export.export_sensor_selection(
            export.ExportFilters("2026-01-01T00:00Z", "2026-01-03T00:00Z"),
            tmp_path / "cancelled",
            status=events.append,
        )
    assert events[-1].phase == "failed"
    assert events[-1].completed_batches == 1
    assert "cancelled or failed" in events[-1].message()
    assert not list(tmp_path.iterdir())


def test_empty_interval_does_not_predict_no_future_records(tmp_path, monkeypatch):
    """Keep running totals unknown after empty intervals and report zero at completion."""
    events = []
    monkeypatch.setattr(
        export, "_load_sensor_interval", lambda _: pd.DataFrame(columns=export_records.COLUMNS)
    )
    export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "empty-status",
        status=events.append,
    )
    assert events[1].estimated_observations is None
    assert "not yet estimated" in events[1].message()
    assert events[-1].estimated_observations == 0


def test_partial_frame_failure_keeps_exact_completed_row_count(tmp_path, monkeypatch):
    """Report completed rows after a later JSON value fails and remove all staged files."""
    events = []
    frame = pd.DataFrame([{"value": 1}, {"value": float("inf")}, {"value": 3}]).reindex(
        columns=export_records.COLUMNS
    )
    monkeypatch.setattr(export, "iter_sensor_export", lambda *args, **kwargs: iter([frame]))
    with pytest.raises(ValueError, match="Out of range float"):
        export.export_sensor_selection(
            export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
            tmp_path / "partial",
            ("csv", "json", "xlsx"),
            status=events.append,
        )
    assert events[-1].phase == "failed"
    assert events[-1].observations == 1
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("failure", ["finalizing", "publication"])
def test_finalization_failure_never_publishes_files(tmp_path, monkeypatch, failure):
    """Retain exact totals and clean unpublished output after callback or rename failure."""
    from pathlib import Path

    events = []
    frame = pd.DataFrame([{"value": 1}, {"value": "=2+2"}]).reindex(
        columns=export_records.COLUMNS
    )
    monkeypatch.setattr(export, "iter_sensor_export", lambda *args, **kwargs: iter([frame]))

    def status(state):
        events.append(state)
        if state.phase == "finalizing" and failure == "finalizing":
            raise OSError("finalizing failed")

    def fail_publication(*args):
        raise OSError("publication failed")

    if failure == "publication":
        monkeypatch.setattr(Path, "replace", fail_publication)
    with pytest.raises(OSError, match=f"{failure} failed"):
        export.export_sensor_selection(
            export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
            tmp_path / "unpublished",
            ("csv", "json", "xlsx"),
            status=status,
        )
    assert events[-1].phase == "failed"
    assert events[-1].observations == 2
    assert not list(tmp_path.iterdir())
