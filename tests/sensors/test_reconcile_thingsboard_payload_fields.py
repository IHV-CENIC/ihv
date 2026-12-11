"""ThingsBoard-to-PostgreSQL matched-payload repair regressions."""

from __future__ import annotations

from typing import Any

import pytest

import sensors.reconciliation.reconcile_thingsboard_payload_fields as repair
import sensors.reconciliation.thingsboard_payload_repair_plan as repair_plan
import sensors.reconciliation.thingsboard_payload_repair_writes as repair_writes
from sensors.reconciliation.thingsboard_payload_repair_plan import (
    PostgresPayloadRepairCandidate,
    PostgresPayloadRow,
    plan_postgres_payload_repairs,
)
from sensors.reconciliation.sensor_store_frame_identity import FrameIdentity


def test_plan_adds_only_missing_postgres_scalar_on_exact_packet() -> None:
    """Plan a repair only for a matched packet whose Postgres row has no value."""

    matches = [
        (FrameIdentity(1_000, 41), FrameIdentity(980, 41)),
        (FrameIdentity(2_000, 42), FrameIdentity(1_970, 42)),
    ]
    candidates, report = plan_postgres_payload_repairs(
        matches,
        device_name="UV-1",
        dev_eui="a840410000000001",
        object_key="uv_a_irradiance_w_m2",
        thingsboard_values={
            FrameIdentity(1_000, 41): 1.25,
            FrameIdentity(2_000, 42): 2.5,
        },
        postgres_rows=[
            PostgresPayloadRow(
                identity=FrameIdentity(980, 41),
                deduplication_id="00000000-0000-0000-0000-000000000041",
                observed_at_ns=980_123_456,
                has_value=False,
                value=None,
            ),
            PostgresPayloadRow(
                identity=FrameIdentity(1_970, 42),
                deduplication_id="00000000-0000-0000-0000-000000000042",
                observed_at_ns=1_970_123_456,
                has_value=True,
                value=2.5,
            ),
        ],
    )

    assert candidates == [
        PostgresPayloadRepairCandidate(
            device_name="UV-1",
            dev_eui="a840410000000001",
            thingsboard_timestamp_ms=1_000,
            postgres_timestamp_ms=980,
            observed_at_ns=980_123_456,
            frame_counter=41,
            deduplication_id="00000000-0000-0000-0000-000000000041",
            object_key="uv_a_irradiance_w_m2",
            value=1.25,
        )
    ]
    assert report == {
        "matched_frame_count": 2,
        "thingsboard_value_count": 2,
        "postgres_value_count": 1,
        "equal_value_count": 1,
        "planned_value_count": 1,
        "conflicting_value_count": 0,
        "conflict_frame_samples": [],
    }


def test_plan_reports_conflict_without_exposing_values() -> None:
    """Count a conflicting Postgres value and keep the values out of the report."""

    candidates, report = plan_postgres_payload_repairs(
        [(FrameIdentity(1_000, 42), FrameIdentity(980, 42))],
        device_name="UV-1",
        dev_eui="a840410000000001",
        object_key="uv_a_irradiance_w_m2",
        thingsboard_values={FrameIdentity(1_000, 42): 1.25},
        postgres_rows=[
            PostgresPayloadRow(
                identity=FrameIdentity(980, 42),
                deduplication_id="00000000-0000-0000-0000-000000000042",
                observed_at_ns=980_123_456,
                has_value=True,
                value=9.5,
            )
        ],
    )

    assert candidates == []
    assert report["conflicting_value_count"] == 1
    assert report["conflict_frame_samples"] == [
        {
            "thingsboard_timestamp_ms": 1_000,
            "postgres_timestamp_ms": 980,
            "frame_counter": 42,
        }
    ]
    assert "1.25" not in str(report)
    assert "9.5" not in str(report)


def test_plan_rejects_payload_rows_outside_current_packet_pairs() -> None:
    """Refuse a plan whose ThingsBoard values fall outside the current packet pairs."""

    with pytest.raises(ValueError, match="outside current packet pairs"):
        plan_postgres_payload_repairs(
            [(FrameIdentity(1_000, 42), FrameIdentity(980, 42))],
            device_name="UV-1",
            dev_eui="a840410000000001",
            object_key="uv_a_irradiance_w_m2",
            thingsboard_values={
                FrameIdentity(1_000, 42): 1.25,
                FrameIdentity(2_000, 43): 2.5,
            },
            postgres_rows=[
                PostgresPayloadRow(
                    identity=FrameIdentity(980, 42),
                    deduplication_id="00000000-0000-0000-0000-000000000042",
                    observed_at_ns=980_123_456,
                    has_value=False,
                    value=None,
                )
            ],
        )


def _candidate(value: float = 1.25) -> PostgresPayloadRepairCandidate:
    """Build one Postgres payload repair candidate, with a settable value."""

    return PostgresPayloadRepairCandidate(
        device_name="UV-1",
        dev_eui="a840410000000001",
        thingsboard_timestamp_ms=1_000,
        postgres_timestamp_ms=980,
        observed_at_ns=980_123_456,
        frame_counter=42,
        deduplication_id="00000000-0000-0000-0000-000000000042",
        object_key="uv_a_irradiance_w_m2",
        value=value,
    )


def test_plan_digest_is_stable_and_value_sensitive() -> None:
    """Give the same plan one stable digest, and a changed value a different one."""

    assert repair_plan.payload_repair_plan_sha256(
        [_candidate()]
    ) == repair_plan.payload_repair_plan_sha256([_candidate()])
    assert repair_plan.payload_repair_plan_sha256(
        [_candidate()]
    ) != repair_plan.payload_repair_plan_sha256([_candidate(2.5)])


def test_planning_contract_is_not_reexported_by_reconciler() -> None:
    """Keep pure planning callers on the direct owner."""

    assert not hasattr(repair, "PostgresPayloadRepairCandidate")
    assert not hasattr(repair, "PostgresPayloadRow")
    assert not hasattr(repair, "plan_postgres_payload_repairs")
    assert not hasattr(repair, "_plan_sha256")
    assert not hasattr(repair, "_apply_postgres_payload_repairs")
    assert not hasattr(repair, "execute_values")
    assert not hasattr(repair, "_read_postgres_payload_rows")
    assert not hasattr(repair, "_read_thingsboard_scalar_values")
    assert not hasattr(repair, "_validated_scalar")


class _Cursor:
    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _Connection:
    """Hand out one cursor and record the exception type that closed the block."""

    def __init__(self) -> None:
        self.cursor_instance = _Cursor()
        self.transaction_entries = 0
        self.exit_error: type[BaseException] | None = None

    def __enter__(self) -> "_Connection":
        self.transaction_entries += 1
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        _error: BaseException | None,
        _traceback: object,
    ) -> None:
        self.exit_error = error_type

    def cursor(self) -> _Cursor:
        return self.cursor_instance


def test_apply_uses_identity_guards_and_refuses_overwrites(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Guard each write on full frame identity and refuse to overwrite an existing key."""

    connection = _Connection()
    call: dict[str, Any] = {}

    def fake_execute_values(
        cursor: object,
        query: str,
        rows: list[tuple[object, ...]],
        **kwargs: object,
    ) -> list[tuple[str]]:
        call.update(cursor=cursor, query=query, rows=rows, kwargs=kwargs)
        return [("00000000-0000-0000-0000-000000000042",)]

    monkeypatch.setattr(repair_writes, "execute_values", fake_execute_values)

    assert repair_writes.apply_postgres_payload_repairs(connection, [_candidate()]) == 1
    assert "uplink.deduplication_id = repairs.deduplication_id" in call["query"]
    assert "uplink.observed_at_ns = repairs.observed_at_ns" in call["query"]
    assert "uplink.f_cnt = repairs.frame_counter" in call["query"]
    assert "NOT (uplink.object ? repairs.object_key)" in call["query"]
    assert "thingsboard_reconciled" in call["query"]
    assert call["kwargs"]["fetch"] is True
    assert connection.exit_error is None


def test_apply_rolls_back_when_any_approved_row_is_not_updated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Roll back the transaction when the write count differs from the approved count."""

    connection = _Connection()
    monkeypatch.setattr(repair_writes, "execute_values", lambda *_args, **_kwargs: [])

    with pytest.raises(ValueError, match="expected 1 updates, wrote 0"):
        repair_writes.apply_postgres_payload_repairs(connection, [_candidate()])

    assert connection.exit_error is ValueError


def _plan_report(*, planned: int = 1, conflicts: int = 0) -> dict[str, object]:
    """Build one repair plan report, with settable planned and conflict counts."""

    return {
        "device_name": "UV-1",
        "dev_eui": "a840410000000001",
        "key": "data_uv_a_irradiance_w_m2",
        "matched_frame_count": 1,
        "thingsboard_value_count": 1,
        "postgres_value_count": 1 - planned,
        "equal_value_count": 1 - planned,
        "planned_value_count": planned,
        "conflicting_value_count": conflicts,
        "conflict_frame_samples": [],
    }


def test_reconcile_requires_exact_plan_hash_and_count_before_apply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refuse to apply unless the approved plan hash and count match the fresh plan."""

    candidate = _candidate()
    monkeypatch.setattr(
        repair,
        "_plan_selected_repairs",
        lambda **_kwargs: ([candidate], [_plan_report()]),
    )

    with pytest.raises(ValueError, match="APPROVED_PLAN_SHA256"):
        repair.reconcile_thingsboard_payload_fields(
            parity_report={
                "all_counter_bearing_frames_match": True,
                "window_start": "2026-01-01T00:00:00Z",
                "window_end": "2026-01-02T00:00:00Z",
            },
            thingsboard_connection=object(),
            postgres_connection=object(),
            device_names={"UV-1"},
            payload_keys={"data_uv_a_irradiance_w_m2"},
            apply=True,
            approved_plan_sha256="wrong",
            approved_value_count=1,
        )

    with pytest.raises(ValueError, match="APPROVED_VALUE_COUNT"):
        repair.reconcile_thingsboard_payload_fields(
            parity_report={
                "all_counter_bearing_frames_match": True,
                "window_start": "2026-01-01T00:00:00Z",
                "window_end": "2026-01-02T00:00:00Z",
            },
            thingsboard_connection=object(),
            postgres_connection=object(),
            device_names={"UV-1"},
            payload_keys={"data_uv_a_irradiance_w_m2"},
            apply=True,
            approved_plan_sha256=repair_plan.payload_repair_plan_sha256([candidate]),
            approved_value_count=2,
        )


def test_reconcile_applies_and_replans_for_post_write_proof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-plan after the write, so the report proves nothing is left to repair."""

    candidate = _candidate()
    plans = iter(
        (
            ([candidate], [_plan_report()]),
            ([], [_plan_report(planned=0)]),
        )
    )
    monkeypatch.setattr(repair, "_plan_selected_repairs", lambda **_kwargs: next(plans))
    monkeypatch.setattr(
        repair_writes,
        "apply_postgres_payload_repairs",
        lambda _connection, candidates: len(candidates),
    )

    report = repair.reconcile_thingsboard_payload_fields(
        parity_report={
            "all_counter_bearing_frames_match": True,
            "window_start": "2026-01-01T00:00:00Z",
            "window_end": "2026-01-02T00:00:00Z",
        },
        thingsboard_connection=object(),
        postgres_connection=object(),
        device_names={"UV-1"},
        payload_keys={"data_uv_a_irradiance_w_m2"},
        apply=True,
        approved_plan_sha256=repair_plan.payload_repair_plan_sha256([candidate]),
        approved_value_count=1,
    )

    assert report["written_value_count"] == 1
    assert report["remaining_candidate_value_count"] == 0
    assert report["post_write_conflicting_value_count"] == 0
    assert report["post_write_verified"] is True


@pytest.mark.parametrize("count", [0, 2_000, 2_001])
def test_apply_batches_share_one_transaction(
    monkeypatch: pytest.MonkeyPatch, count: int
) -> None:
    """Preserve candidate order and one transaction across empty and full batches."""

    connection = _Connection()
    batches: list[list[tuple[Any, ...]]] = []

    def execute_values(
        cursor: object, _query: str, rows: list[tuple[Any, ...]], **kwargs: Any
    ) -> list[tuple[str]]:
        assert cursor is connection.cursor_instance
        assert kwargs["page_size"] == 2_000
        batches.append(rows)
        return [(str(row[0]),) for row in rows]

    monkeypatch.setattr(repair_writes, "execute_values", execute_values)
    candidates = [_candidate(float(index)) for index in range(count)]

    assert repair_writes.apply_postgres_payload_repairs(connection, candidates) == count
    assert [len(batch) for batch in batches] == ([2_000] * (count // 2_000)) + (
        [count % 2_000] if count % 2_000 else []
    )
    assert [row[4].adapted for batch in batches for row in batch] == [
        item.value for item in candidates
    ]
    assert connection.transaction_entries == 1
    assert connection.exit_error is None


def test_apply_later_batch_failure_closes_whole_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Propagate a short second write through the transaction and skip later batches."""

    connection = _Connection()
    batch_sizes: list[int] = []

    def execute_values(
        _cursor: object, _query: str, rows: list[tuple[Any, ...]], **_kwargs: Any
    ) -> list[tuple[str]]:
        batch_sizes.append(len(rows))
        return [(str(row[0]),) for row in rows] if len(batch_sizes) == 1 else []

    monkeypatch.setattr(repair_writes, "execute_values", execute_values)

    with pytest.raises(ValueError, match="expected 2000 updates, wrote 0"):
        repair_writes.apply_postgres_payload_repairs(connection, [_candidate()] * 4_001)

    assert batch_sizes == [2_000, 2_000]
    assert connection.transaction_entries == 1
    assert connection.exit_error is ValueError
