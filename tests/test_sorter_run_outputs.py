"""Verify report write ordering and failure propagation for one sorter run."""

from pathlib import Path

import pytest

from ingestion.sorter import run_outputs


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
