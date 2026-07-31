"""Tests for direct ATMOS 41 temperature-correction planning and execution owners."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from dashboard.thingsboard import (
    atmos41_temperature_correction_execution as correction_execution,
)
from dashboard.thingsboard import (
    atmos41_temperature_correction_planning as correction_planning,
)
from dashboard.thingsboard.atmos41_replay_planning import DEVICE_ID


def _audit() -> dict[str, Any]:
    """Return a complete audit with one safe proposal and one ambiguity."""

    return {
        "deviceId": DEVICE_ID,
        "targetKey": "airTemperature",
        "complete": True,
        "failure": None,
        "uniquelyMappedDisagreements": 1,
        "ambiguousTimestampDisagreements": 1,
        "affectedRows": [
            {
                "rawTs": 1_000,
                "storedTs": 1_100,
                "expectedAirTemperature": -0.1,
                "storedAirTemperature": 0.61,
                "classification": "legacy-plus-split-vapor-pressure",
                "nearbyRawCandidateTimestamps": [1_000],
                "uniqueTimestampMapping": True,
                "proposedCorrection": {"ts": 1_100, "value": -0.1},
            },
            {
                "rawTs": 30_000,
                "storedTs": 35_000,
                "expectedAirTemperature": 4.3,
                "storedAirTemperature": 4.4,
                "classification": "ambiguous-timestamp-disagreement",
                "nearbyRawCandidateTimestamps": [30_000, 40_000],
                "uniqueTimestampMapping": False,
                "proposedCorrection": None,
            },
        ],
    }


def test_plan_preserves_rollback_value_and_excludes_ambiguity() -> None:
    """Keep the exact old value recoverable while omitting an ambiguous mapping."""

    plan = correction_planning.build_temperature_correction_plan(_audit())

    assert plan["candidateRows"] == 1
    assert plan["excludedAmbiguousRows"] == 1
    assert plan["records"] == [{"ts": 1_100, "values": {"airTemperature": -0.1}}]
    assert plan["inverseRecords"] == [{"ts": 1_100, "values": {"airTemperature": 0.61}}]


def test_rollback_plan_swaps_decoded_and_snapshot_values() -> None:
    """Use the original stored snapshot as the rollback write source."""

    plan = correction_planning.build_temperature_correction_plan(_audit(), rollback=True)

    assert plan["records"] == [{"ts": 1_100, "values": {"airTemperature": 0.61}}]
    assert plan["inverseRecords"] == [{"ts": 1_100, "values": {"airTemperature": -0.1}}]


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda audit: audit.update(complete=False), "complete and failure-free"),
        (
            lambda audit: audit["affectedRows"][0].update(uniqueTimestampMapping=False),
            "not uniquely timestamp-mapped",
        ),
        (
            lambda audit: audit["affectedRows"][0].update(
                nearbyRawCandidateTimestamps=[900, 1_000]
            ),
            "does not prove one raw timestamp candidate",
        ),
        (
            lambda audit: (
                audit["affectedRows"].append(deepcopy(audit["affectedRows"][0]))
                or audit.update(uniquelyMappedDisagreements=2)
            ),
            "duplicate proposed stored timestamp",
        ),
    ],
)
def test_plan_rejects_incomplete_or_inconsistent_snapshots(
    mutation: Any,
    message: str,
) -> None:
    """Refuse a write plan unless every proposed timestamp is proven safe."""

    audit = _audit()
    mutation(audit)

    with pytest.raises(ValueError, match=message):
        correction_planning.build_temperature_correction_plan(audit)


def test_execute_dry_run_persists_inverse_records_without_writing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Finish a dry run while retaining the complete recovery payload."""

    monkeypatch.setattr(
        correction_execution,
        "_write_batch_with_retries",
        lambda *_args, **_kwargs: pytest.fail("dry run attempted a write"),
    )
    callbacks: list[dict[str, Any]] = []
    plan = correction_planning.build_temperature_correction_plan(_audit())

    report = correction_execution.execute_temperature_correction_plan(
        object(),
        plan,
        apply=False,
        write_batch_size=500,
        max_write_attempts=3,
        write_retry_delay_seconds=0,
        report_callback=lambda payload: callbacks.append(deepcopy(payload)),
    )

    assert report["complete"] is True
    assert report["writtenRows"] == 0
    assert report["inverseRecords"] == plan["inverseRecords"]
    assert callbacks[0]["complete"] is False
    assert callbacks[-1]["complete"] is True


@pytest.mark.parametrize(
    "arguments",
    [
        {"write_batch_size": 0},
        {"max_write_attempts": 0},
        {"write_retry_delay_seconds": -1},
    ],
)
def test_execute_rejects_invalid_write_policy_during_dry_run(
    arguments: dict[str, int],
) -> None:
    """Validate write bounds before a dry run can bless an unusable plan."""

    policy = {
        "write_batch_size": 500,
        "max_write_attempts": 3,
        "write_retry_delay_seconds": 0,
        **arguments,
    }

    with pytest.raises(ValueError):
        correction_execution.execute_temperature_correction_plan(
            object(),
            correction_planning.build_temperature_correction_plan(_audit()),
            apply=False,
            **policy,
        )


def test_execute_tracks_batches_retries_and_terminal_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Checkpoint successful batches and stop at the first terminal write failure."""

    audit = _audit()
    second_row = deepcopy(audit["affectedRows"][0])
    second_row.update(
        {
            "rawTs": 31_000,
            "storedTs": 31_100,
            "nearbyRawCandidateTimestamps": [31_000],
            "proposedCorrection": {"ts": 31_100, "value": -0.1},
        }
    )
    audit["affectedRows"].insert(1, second_row)
    audit["uniquelyMappedDisagreements"] = 2
    calls = 0

    def fake_write(*_args: object, **_kwargs: object) -> tuple[int, str | None]:
        nonlocal calls
        calls += 1
        return (1, None) if calls == 1 else (2, "HTTPError: unavailable")

    monkeypatch.setattr(correction_execution, "_write_batch_with_retries", fake_write)
    plan = correction_planning.build_temperature_correction_plan(audit)

    report = correction_execution.execute_temperature_correction_plan(
        object(),
        plan,
        apply=True,
        write_batch_size=1,
        max_write_attempts=3,
        write_retry_delay_seconds=0,
    )

    assert report["complete"] is False
    assert report["writtenBatches"] == 1
    assert report["writtenRows"] == 1
    assert report["writeRetries"] == 3
    assert report["failure"] == "HTTPError: unavailable"
