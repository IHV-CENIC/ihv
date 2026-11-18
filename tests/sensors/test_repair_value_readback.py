"""Check collision and restoration diagnostics with isolated query results."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

from sensors.chirpstack import reconcile_sensor_store_parity, sensor_store_reconciliation_job


ROOT = Path(__file__).resolve().parents[2]
CASES = ["equal", "missing", "conflict", "empty", "duplicate", "null", "precedence"]


def _run_diagnostic(monkeypatch, name, case):
    """Capture the real script's queries, report, and assertion with no live connections."""
    records = {
        "device-a": [{"ts": 100, "values": {"flag": True, "count": 0, "text": "ok"}}],
        "device-b": [{"ts": 200, "values": {"temperature": 2.5}}],
    }
    if case == "empty":
        records = {}
    elif case == "duplicate":
        records["device-a"].append({"ts": 100, "values": {"count": 0}})
    rows = {
        "device-a": [
            (100, "flag", True, None, None, None, None),
            (100, "count", None, 0, None, None, None),
            (100, "text", None, None, None, "ok", None),
            (100, "unplanned", None, 999, None, None, None),
        ],
        "device-b": [(200, "temperature", None, None, 2.5, None, None)],
    }
    if case == "missing":
        rows["device-b"] = []
    elif case == "conflict":
        rows["device-b"] = [(200, "temperature", None, None, 3.0, None, None)]
    elif case == "null":
        rows["device-b"] = [(200, "temperature", None, None, None, None, None)]
    elif case == "precedence":
        rows["device-b"] = [(200, "temperature", False, 2.5, 2.5, None, None)]
    trace = []

    class Cursor:
        """Expose query results in their supplied database order."""

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, sql, params):
            trace.append((sql, params))
            self.rows = rows[params[0]]

        def __iter__(self):
            return iter(self.rows)

    tb = SimpleNamespace(cursor=Cursor)
    pg = object()

    def connect_pg(*, readonly):
        assert readonly is True
        return pg

    def plan(report, archive, thingsboard):
        assert report == {"fixture": True}
        assert archive is pg and thingsboard is tb
        return records, ["nested-a", "nested-b"]

    original_read = Path.read_text

    def read(path, *args, **kwargs):
        if str(path) == "/input/parity.json":
            return '{"fixture": true}'
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(sensor_store_reconciliation_job, "_connect_thingsboard", lambda: tb)
    monkeypatch.setattr(sensor_store_reconciliation_job, "_connect_postgres", connect_pg)
    monkeypatch.setattr(reconcile_sensor_store_parity, "plan_thingsboard_repairs", plan)
    output = StringIO()
    error = None
    with redirect_stdout(output):
        try:
            runpy.run_path(
                str(
                    ROOT
                    / "sensors/thingsboard/diagnostics/thingsboard_fleet_recovery"
                    / f"{name}-check.py"
                )
            )
        except AssertionError as exc:
            error = str(exc)
    return trace, output.getvalue(), error


@pytest.mark.parametrize("name", ["collision", "value"])
@pytest.mark.parametrize("case", CASES)
def test_repair_readback_reports_before_asserting(monkeypatch, name, case):
    """Keep conflict detection separate from the restoration completeness requirement."""
    trace, output, error = _run_diagnostic(monkeypatch, name, case)
    report = json.loads(output)
    conflicts = case in {"conflict", "null", "precedence"}
    incomplete = case in {"missing", "duplicate"}
    assert (error is not None) == (conflicts or (name == "value" and incomplete))
    if name == "value" and incomplete:
        assert error == "Missing restored values"
    assert report == {
        "devices": 0 if case == "empty" else 2,
        "records": 0 if case == "empty" else 3 if case == "duplicate" else 2,
        "values": 0 if case == "empty" else 5 if case == "duplicate" else 4,
        "existingEqualValues": 0
        if case == "empty"
        else 3
        if conflicts or case == "missing"
        else 4,
        "conflicts": [{"device": "device-b", "ts": 200, "key": "temperature"}]
        if conflicts
        else [],
        "skippedNestedFields": 2,
    }
    assert len(trace) == (0 if case == "empty" else 2)
    if trace:
        assert trace[0][1] == ("device-a", [100, 100] if case == "duplicate" else [100])
        assert trace[1][1] == ("device-b", [200])
