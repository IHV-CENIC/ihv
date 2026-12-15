"""Verify report write ordering and failure propagation for one sorter run."""

from pathlib import Path
import json

import pytest

from ingestion.sorter.reports import run_outputs


def _outputs(tmp_path: Path) -> run_outputs.SorterRunOutputs:
    """Bind all report destinations to one isolated directory."""
    return run_outputs.SorterRunOutputs(
        progress_path=tmp_path / "progress.json",
        unsorted_root=tmp_path,
        run_date="2026-10-22",
        source={"mode": "filesystem", "path": str(tmp_path)},
        report_text_path=tmp_path / "report.txt",
        json_report_path=tmp_path / "report.json",
    )


@pytest.mark.parametrize("failure", [None, "writing_summary", "summary", "json", "completed"])
def test_finish_preserves_write_order_and_stops_after_failure(
    tmp_path: Path, monkeypatch, failure: str | None
) -> None:
    """Propagate each write failure without reporting a later successful stage."""
    outputs = _outputs(tmp_path)
    calls = []

    def record(stage):
        calls.append(stage)
        if stage == failure:
            raise OSError(stage)

    monkeypatch.setattr(outputs, "write", lambda **kw: record(kw["phase"]))
    monkeypatch.setattr(
        run_outputs, "append_change_summary", lambda *a, **kw: record("summary")
    )
    monkeypatch.setattr(run_outputs, "_write_json", lambda *a, **kw: record("json"))
    arguments = dict(
        changes={"added": [], "changed": [], "deleted": []},
        inventory={},
        tree={},
        set_reports=[],
        media_metadata={},
    )
    stages = ["writing_summary", "summary", "json", "completed"]
    if failure is None:
        outputs.finish(**arguments)
        assert calls == stages
    else:
        with pytest.raises(OSError, match=failure):
            outputs.finish(**arguments)
        assert calls == stages[: stages.index(failure) + 1]


@pytest.mark.parametrize("failure", [None, "load", "header", "startup"])
def test_initialize_preserves_prior_read_before_truncation(
    tmp_path: Path, monkeypatch, failure: str | None
) -> None:
    """Keep prior report identity and stop initialization at the first failed stage."""
    outputs = _outputs(tmp_path)
    prior = {"sets": []}
    calls = []

    def record(stage):
        calls.append(stage)
        if stage == failure:
            raise OSError(stage)
        return prior

    monkeypatch.setattr(run_outputs, "load_json_report", lambda _: record("load"))
    monkeypatch.setattr(run_outputs, "write_report_header", lambda *a: record("header"))
    monkeypatch.setattr(outputs, "write", lambda **kw: record(kw["phase"]))
    stages = ["load", "header", "startup"]
    if failure is None:
        assert outputs.initialize() is prior
        assert calls == stages
    else:
        with pytest.raises(OSError, match=failure):
            outputs.initialize()
        assert calls == stages[: stages.index(failure) + 1]


@pytest.mark.parametrize("failure", ["append", "heartbeat"])
def test_set_append_preserves_partial_state_on_failure(tmp_path, monkeypatch, failure):
    """Advance counters only after text succeeds, before the heartbeat write."""
    outputs = _outputs(tmp_path)
    outputs.processed_sets = 2
    outputs.current_file = "previous.jpg"
    calls = []

    def record(stage):
        calls.append(stage)
        if stage == failure:
            raise OSError(stage)

    monkeypatch.setattr(run_outputs, "_append_report_set", lambda *a: record("append"))
    monkeypatch.setattr(outputs, "write", lambda **kw: record("heartbeat"))
    with pytest.raises(OSError, match=failure):
        outputs.append_set_report({"set": "one"})
    assert calls == (["append"] if failure == "append" else ["append", "heartbeat"])
    assert outputs.processed_sets == (2 if failure == "append" else 3)
    assert outputs.current_file == ("previous.jpg" if failure == "append" else None)


@pytest.mark.parametrize("valid_root", [False, True])
def test_reused_label_uses_execution_root_after_text_append(tmp_path, monkeypatch, valid_root):
    """Keep independent source roots and the original path-error write order."""
    from ingestion.sorter.models import MediaSet

    outputs = _outputs(tmp_path)
    outputs.processed_sets = 2
    outputs.current_set = "previous"
    outputs.current_file = "previous.jpg"
    source = tmp_path / "source"
    media_set = MediaSet("I360", "i360-video-set", source / "one", [])
    calls = []
    monkeypatch.setattr(run_outputs, "_append_report_set", lambda *a: calls.append("append"))
    monkeypatch.setattr(outputs, "write", lambda **kw: calls.append("heartbeat"))
    record = {"set": "one"}
    if valid_root:
        assert (
            outputs.append_reused_set_report(record, media_set=media_set, source_root=source)
            is record
        )
        assert calls == ["append", "heartbeat"]
        assert outputs.processed_sets == 3
        assert outputs.current_set == "one"
        assert outputs.current_file is None
    else:
        with pytest.raises(ValueError):
            outputs.append_reused_set_report(
                record, media_set=media_set, source_root=tmp_path / "wrong"
            )
        assert calls == ["append"]
        assert outputs.processed_sets == 2
        assert outputs.current_set == "previous"
        assert outputs.current_file == "previous.jpg"


def test_failed_report_formats_error_after_text_append(tmp_path, monkeypatch):
    """Keep text output when later error formatting fails before counter updates."""
    outputs = _outputs(tmp_path)
    calls = []

    class FormattingError(Exception):
        def __str__(self):
            calls.append("format")
            raise RuntimeError("format failed")

    monkeypatch.setattr(run_outputs, "_append_report_set", lambda *a: calls.append("append"))
    monkeypatch.setattr(outputs, "write", lambda **kw: calls.append("heartbeat"))
    with pytest.raises(RuntimeError, match="format failed"):
        outputs.append_failed_set_report({"set": "failed"}, FormattingError())
    assert calls == ["append", "format"]
    assert outputs.processed_sets == 0


def test_heartbeat_keeps_empty_optional_values_without_empty_console_labels(tmp_path, capsys):
    """Keep absent and explicitly empty fields distinct in the persisted heartbeat."""
    outputs = _outputs(tmp_path)
    outputs.current_set = ""
    outputs.current_file = None
    outputs.write(status="running", phase="processing_sets", message="")
    payload = json.loads(outputs.progress_path.read_text())
    assert payload["current_set"] == ""
    assert payload["message"] == ""
    assert "current_file" not in payload
    console = capsys.readouterr().out
    assert "processed=0/?" in console
    assert all(label not in console for label in (" set=", " file=", " message="))


def test_heartbeat_write_failure_emits_no_success_line(tmp_path, capsys):
    """Do not report a heartbeat when its real filesystem write fails."""
    outputs = _outputs(tmp_path)
    outputs.progress_path.mkdir()
    with pytest.raises(IsADirectoryError):
        outputs.write(status="running", phase="processing_sets")
    assert capsys.readouterr().out == ""
    assert outputs.processed_sets == 0
