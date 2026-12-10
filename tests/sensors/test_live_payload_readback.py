"""Exercise fleet and rollout diagnostics through isolated database and clock doubles."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

from sensors.chirpstack import sensor_store_frame_reads, sensor_store_reconciliation_job
from sensors.chirpstack import sensor_store_sources
from sensors.thingsboard import ts_kv
from sensors.chirpstack.sensor_store_frame_identity import FrameIdentity


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = {
    "fleet": "sensors/thingsboard/diagnostics/thingsboard_fleet_recovery/live-values.py",
    "rollout": "sensors/thingsboard/diagnostics/thingsboard_root_cause/verify-rollout.py",
}


def _run_diagnostic(monkeypatch, name, defect):
    """Run the real script with fixed time and traceable in-memory query results."""
    trace = []
    stamp = 1_788_900_000_000
    count = 24 if defect == "count" else 25
    rows = [
        (
            str(i),
            f"device-{i}",
            stamp,
            42,
            {
                "temp": 1.0,
                "data_sum": "a b",
                "firmwareVersion": 1,
                "flag": True,
                "text": "exact",
            },
        )
        for i in range(count)
    ]

    class Cursor:
        def __init__(self, kind):
            self.kind = kind
            self.rows = []

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, sql, params):
            trace.append((self.kind, sql, params))
            if self.kind == "pg":
                self.rows = rows if "DISTINCT ON" in sql else [(stamp, 42)]
            elif "SELECT ts FROM" in sql:
                self.rows = [] if defect == "frame" else [(stamp,)]
            else:
                actual = {
                    "data_temp": 1.0 + (0.1 if defect == "value" else 1e-7),
                    "data_sum": "ab",
                    "data_firmwareVersion": "1.0",
                    "data_flag": 1,
                    "data_text": "exact",
                }
                if defect == "missing":
                    del actual["data_text"]
                self.rows = [
                    (key, None, value, None, None, None) for key, value in actual.items()
                ]

        def fetchone(self):
            return self.rows[0] if self.rows else None

        def __iter__(self):
            return iter(self.rows)

    def connect_tb():
        trace.append(("connect-tb",))
        return SimpleNamespace(cursor=lambda: Cursor("tb"))

    def connect_pg(*, readonly):
        trace.append(("connect-pg", readonly))
        return SimpleNamespace(cursor=lambda: Cursor("pg"))

    def source_index(_connection):
        trace.append(("source-index",))
        return SimpleNamespace(match=lambda **kwargs: {"id": kwargs["dev_eui"]})

    def frame_key(_connection):
        trace.append(("frame-key",))
        return 7

    def now():
        trace.append(("clock",))
        return stamp / 1000 + 180

    monkeypatch.setattr(sensor_store_reconciliation_job, "_connect_thingsboard", connect_tb)
    monkeypatch.setattr(sensor_store_reconciliation_job, "_connect_postgres", connect_pg)
    monkeypatch.setattr(
        sensor_store_sources.ThingsBoardSourceIndex, "from_connection", source_index
    )
    monkeypatch.setattr(ts_kv, "frame_counter_key_id", frame_key)
    monkeypatch.setattr("time.time", now)
    monkeypatch.setattr(
        sensor_store_frame_reads,
        "read_thingsboard_frames",
        lambda *_args, **_kwargs: [] if defect == "window" else [FrameIdentity(stamp, 42)],
    )
    output = StringIO()
    error = None
    with redirect_stdout(output):
        try:
            runpy.run_path(str(ROOT / SCRIPTS[name]))
        except AssertionError as exc:
            error = (type(exc).__name__, str(exc))
    return trace, output.getvalue(), error


@pytest.mark.parametrize("name", SCRIPTS)
@pytest.mark.parametrize("defect", ["none", "count", "frame", "value", "missing", "window"])
def test_diagnostics_preserve_failure_and_output_order(monkeypatch, name, defect):
    """Keep fleet evidence printing and rollout preconditions in their existing order."""
    trace, output, error = _run_diagnostic(monkeypatch, name, defect)
    failing_live = defect in {"count", "frame", "value", "missing"}
    assert (error is not None) == (failing_live or (name == "rollout" and defect == "window"))
    assert bool(output) == (defect != "frame" if name == "fleet" else not failing_live)
    assert [item[0] for item in trace[:5]] == [
        "connect-tb",
        "connect-pg",
        "source-index",
        "frame-key",
        "clock",
    ]
    assert trace[1] == ("connect-pg", True)
    first_query = trace[5]
    end = 1_788_900_060_000
    assert first_query[2] == ((end - 3_600_000) * 1_000_000, end * 1_000_000, "{}")
    frame_query = trace[6]
    assert frame_query[2] == (
        "0",
        7,
        42,
        1_788_899_700_000,
        1_788_900_300_000,
        1_788_900_000_000,
    )
    if defect == "frame":
        assert error == ("AssertionError", "('device-0', 42)")
