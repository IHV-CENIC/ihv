"""Check packet-progress diagnostics with synthetic telemetry, profiles, and time."""

from contextlib import redirect_stdout
import datetime
from io import StringIO
import json
import os
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

from sensors.diagnostics import packet_progress_readback
from sensors.thingsboard import thingsboard_device_queries, thingsboard_telemetry_window_reads
from sensors.thingsboard import thingsboard_transport


ROOT = Path(__file__).resolve().parents[3]
NAMES = ["SE0X-LS-1", "SE0X-LS-2", "SE0X-LS-3", "SE0X-LS-4", "SDI-12-LS-US915-3"]
CASES = ["success", "empty", "missing_id", "profile_changed", "query_error", "bad_profile"]


def _run_progress(tmp_path, monkeypatch, kind, case):
    """Capture each script's query order, report, output, and errors without live requests."""
    defects = tmp_path / "tmp/task-packet-defects"
    permanent = tmp_path / "tmp/task-packet-permanent"
    defects.mkdir(parents=True)
    permanent.mkdir(parents=True)
    applied = defects / "quad-profile-applied.json"
    applied.write_text("{}")
    os.utime(applied, (1700, 1700))
    (permanent / "quad-deployment.json").write_text(
        '{"applied_at":"1970-01-01T00:30:00+00:00"}'
    )
    profile = {"id": {"id": "profile-id"}, "name": "unchanged"}
    (defects / "tb-profile-before.json").write_text(
        "invalid" if case == "bad_profile" else json.dumps(profile)
    )
    devices = {name: {"id": {"id": str(i)}} for i, name in enumerate(NAMES)}
    if case == "missing_id":
        devices[NAMES[1]] = {}
    trace = []

    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            trace.append(("clock",))
            return cls.fromtimestamp(2000, tz)

    def snapshot(config, page_size):
        trace.append(("snapshot", str(config), page_size))
        return SimpleNamespace(by_name=devices, session="synthetic-session")

    def fetch(session, **kwargs):
        trace.append(("telemetry", session, kwargs))
        if case == "query_error":
            raise OSError("synthetic query failure")
        return {} if case == "empty" else {"f_cnt": [{"ts": 1900000, "value": "42"}]}

    def request(session, **kwargs):
        trace.append(("profile", session, kwargs))
        return {} if case == "profile_changed" else profile

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(datetime, "datetime", Clock)
    monkeypatch.setattr(thingsboard_device_queries, "load_device_snapshot", snapshot)
    monkeypatch.setattr(thingsboard_telemetry_window_reads, "fetch_timeseries_rows", fetch)
    monkeypatch.setattr(thingsboard_transport, "session_request", request)
    monkeypatch.setattr(packet_progress_readback, "fetch_timeseries_rows", fetch)
    monkeypatch.setattr(packet_progress_readback, "session_request", request)
    output = StringIO()
    error = None
    with redirect_stdout(output):
        try:
            runpy.run_path(str(ROOT / f"sensors/diagnostics/packet_{kind}/live-progress.py"))
        except (ValueError, AssertionError, OSError) as exc:
            error = (type(exc).__name__, str(exc))
    report = (defects if kind == "defects" else permanent) / "live-progress.json"
    return trace, output.getvalue(), report.read_text() if report.exists() else None, error


@pytest.mark.parametrize("kind", ["defects", "permanent"])
@pytest.mark.parametrize("case", CASES)
def test_packet_progress_preserves_query_and_report_contract(
    tmp_path, monkeypatch, kind, case
):
    """Keep caller-specific bounds and reject profile changes before writing evidence."""
    trace, output, report, error = _run_progress(tmp_path, monkeypatch, kind, case)
    succeeds = case in {"success", "empty"}
    assert (error is None) == succeeds
    assert bool(output) == succeeds
    assert (report is not None) == succeeds
    assert trace[0][0] == "snapshot" and trace[0][2] == 100
    assert trace[1] == ("clock",)
    queries = [item for item in trace if item[0] == "telemetry"]
    assert len(queries) == (1 if case in {"missing_id", "query_error"} else 5)
    for index, (_, session, query) in enumerate(queries):
        assert session == "synthetic-session"
        assert query == {
            "device_id": str(index),
            "keys": ["f_cnt"],
            "start_ts": 1700000 if kind == "defects" else 1800000,
            "end_ts": 2000000,
            "limit": 1000,
        }
    if succeeds:
        payload = json.loads(report)
        assert list(payload["devices"]) == NAMES
        assert payload["thingsboard_profile_unchanged"] is True
        assert report.endswith("\n")
        assert output == str(dict.fromkeys(NAMES, 0 if case == "empty" else 1)) + "\n"
