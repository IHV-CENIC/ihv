"""Orchestration regressions for the Postgres-authoritative payload reconciler."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from dashboard.chirpstack import reconcile_postgres_payload_fields as reconciler
from dashboard.chirpstack import sensor_store_sources
from dashboard.chirpstack.sensor_store_frame_identity import FrameIdentity


CONFIG = Path("/nonexistent/thingsboard.env")
KEY_IDS = {"data_temperature": 11, "data_humidity": 12}


class _Cursor:
    """Answer the two key-dictionary queries the reconciler issues."""

    def __init__(self, *, frame_counter_key: int | None) -> None:
        self.frame_counter_key = frame_counter_key
        self.rows: list[tuple[Any, ...]] = []

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str, params: tuple[Any, ...] | None = None) -> None:
        """Record the rows the reconciler expects for one of its two queries."""
        if "key = 'f_cnt'" in query:
            self.rows = [] if self.frame_counter_key is None else [(self.frame_counter_key,)]
        elif params is not None:
            self.rows = [(KEY_IDS[key], key) for key in params[0] if key in KEY_IDS]
        else:
            self.rows = []

    def fetchone(self) -> tuple[Any, ...] | None:
        """Return the first recorded row, or None."""
        return self.rows[0] if self.rows else None

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self.rows)


class _Connection:
    """Provide the cursor seam the reconciler uses for both databases."""

    def __init__(self, *, frame_counter_key: int | None = 7) -> None:
        self.frame_counter_key = frame_counter_key

    def cursor(self) -> _Cursor:
        """Return a fresh cursor for one query."""
        return _Cursor(frame_counter_key=self.frame_counter_key)


def _parity_report(**overrides: Any) -> dict[str, Any]:
    """Build one complete parity report naming a single repairable device."""
    report: dict[str, Any] = {
        "all_counter_bearing_frames_match": True,
        "window_start": "2026-08-01T00:00:00Z",
        "window_end": "2026-08-02T00:00:00Z",
        "devices": [
            {
                "device_name": "dev-0",
                "dev_eui": "AA01",
                "decoded_payload_mismatches": [
                    {
                        "key": key,
                        "influx_postgres": {"value_count": 2},
                        "thingsboard": {"value_count": 0},
                    }
                    for key in KEY_IDS
                ],
            }
        ],
    }
    report.update(overrides)
    return report


@pytest.fixture
def seams(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace the reconciler's database reads and telemetry writes with fakes."""
    state: dict[str, Any] = {
        "devices": [{"id": "tb-1", "name": "dev-0", "dev_eui": "aa01"}],
        "postgres_rows": {
            "temperature": [(1_000, 0, 20.5), (1_010, 1, 21.5)],
            "humidity": [(1_000, 0, 41.0)],
        },
        "failure": None,
        "writes": [],
    }
    monkeypatch.setattr(
        sensor_store_sources, "read_thingsboard_devices", lambda _c: state["devices"]
    )
    monkeypatch.setattr(
        reconciler,
        "read_thingsboard_frames",
        lambda _c, **_kwargs: [FrameIdentity(1_000, 0), FrameIdentity(1_010, 1)],
    )
    monkeypatch.setattr(
        reconciler,
        "_read_scalar_postgres_rows",
        lambda _c, **kwargs: [
            (timestamp_ms, counter, {kwargs["object_key"]: value})
            for timestamp_ms, counter, value in state["postgres_rows"].get(
                kwargs["object_key"], []
            )
        ],
    )
    monkeypatch.setattr(reconciler, "load_authenticated_session", lambda _p: "session")

    def write_batch(_session, *, path, batch, max_attempts, retry_delay_seconds):
        """Record one telemetry batch and return the configured outcome."""
        del max_attempts, retry_delay_seconds
        state["writes"].append((path, [record["ts"] for record in batch]))
        return (1, state["failure"]) if state["failure"] else (0, None)

    monkeypatch.setattr(reconciler, "write_batch_with_retries", write_batch)
    return state


def _reconcile(*, apply: bool, parity_report: dict[str, Any] | None = None, **kwargs: Any):
    """Run one reconciliation against the fake connections."""
    return reconciler.reconcile_postgres_payload_fields(
        parity_report=parity_report if parity_report is not None else _parity_report(),
        thingsboard_connection=_Connection(**kwargs),
        postgres_connection=_Connection(**kwargs),
        thingsboard_config=CONFIG,
        apply=apply,
    )


def test_reconcile_refuses_an_incomplete_parity_report(seams) -> None:
    """Never repair fields while packet parity is still unproven."""
    with pytest.raises(ValueError, match="packet parity must be complete"):
        _reconcile(
            apply=False,
            parity_report=_parity_report(all_counter_bearing_frames_match=False),
        )


def test_reconcile_rejects_a_malformed_device_list(seams) -> None:
    """Reject a report whose device list is absent or holds a non-object entry."""
    with pytest.raises(ValueError, match="parity report has no device list"):
        _reconcile(apply=False, parity_report=_parity_report(devices=None))
    with pytest.raises(ValueError, match="parity device entry must be an object"):
        _reconcile(apply=False, parity_report=_parity_report(devices=["not-an-object"]))


def test_reconcile_requires_the_frame_counter_key(seams) -> None:
    """Stop when ThingsBoard has no f_cnt key to match frames by."""
    with pytest.raises(ValueError, match="no f_cnt telemetry key"):
        _reconcile(apply=False, frame_counter_key=None)


def test_reconcile_requires_a_thingsboard_source_for_every_device(seams) -> None:
    """Name the device when neither its DevEUI nor its name matches a source."""
    seams["devices"] = [{"id": "tb-9", "name": "other", "dev_eui": "ffff"}]

    with pytest.raises(ValueError, match="ThingsBoard source is missing for dev-0"):
        _reconcile(apply=False)


def test_reconcile_merges_keys_sharing_one_timestamp_without_writing(seams) -> None:
    """Plan one record per sink timestamp and write nothing without apply."""
    report = _reconcile(apply=False)

    assert report["apply"] is False
    assert report["planned_device_count"] == 1
    assert report["planned_record_count"] == 2
    assert report["planned_value_count"] == 3
    assert report["devices"][0]["keys"] == ["data_humidity", "data_temperature"]
    assert report["devices"][0]["skipped_non_scalar_keys"] == []
    assert report["written_record_count"] == 0
    assert seams["writes"] == []
    assert report["credentials_in_report"] is False


def test_reconcile_skips_keys_postgres_did_not_retain_as_scalars(seams) -> None:
    """Report a key with no repairable Postgres scalar as skipped, not repaired."""
    seams["postgres_rows"] = {"temperature": [(1_000, 0, 20.5)]}

    report = _reconcile(apply=False)

    assert report["devices"][0]["keys"] == ["data_temperature"]
    assert report["devices"][0]["skipped_non_scalar_keys"] == ["data_humidity"]
    assert report["planned_record_count"] == 1


def test_reconcile_writes_every_planned_batch_when_applying(seams) -> None:
    """Send the plan to the device timeseries endpoint and count what landed."""
    report = _reconcile(apply=True)

    assert seams["writes"] == [
        ("/api/plugins/telemetry/DEVICE/tb-1/timeseries/ANY", [1_000, 1_010])
    ]
    assert report["written_record_count"] == 2
    assert report["written_value_count"] == 3
    assert report["write_retry_count"] == 0
    assert report["write_failure"] is None


def test_reconcile_stops_at_the_first_failed_batch(seams) -> None:
    """Record the failure and the retries without counting the batch as written."""
    seams["failure"] = {"error": "rejected"}

    report = _reconcile(apply=True)

    assert report["write_failure"] == {"error": "rejected"}
    assert report["write_retry_count"] == 1
    assert report["written_record_count"] == 0
    assert report["written_value_count"] == 0


def test_reconcile_reports_an_earlier_device_failure_before_a_later_bad_entry(
    seams,
) -> None:
    """Check each device entry as it is reached, not the whole list up front."""
    seams["devices"] = [{"id": "tb-9", "name": "other", "dev_eui": "ffff"}]
    report = _parity_report()
    report["devices"] = [*report["devices"], "not-an-object"]

    with pytest.raises(ValueError, match="ThingsBoard source is missing for dev-0"):
        _reconcile(apply=False, parity_report=report)
