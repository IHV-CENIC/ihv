"""Packet-paired payload mismatch classification regressions."""

import pytest

from sensors.reconciliation import classify_sensor_store_payload_mismatches as classifier
from sensors.reconciliation import sensor_store_sources

from sensors.reconciliation.classify_sensor_store_payload_mismatches import (
    classify_sensor_store_payload_mismatches,
)
from sensors.reconciliation.sensor_store_payload_classification import (
    classify_matched_payload_values,
)
from sensors.reconciliation.sensor_store_frame_identity import FrameIdentity


def _pair() -> list[tuple[FrameIdentity, FrameIdentity]]:
    """Return one matched ThingsBoard and Postgres frame pair."""

    return [(FrameIdentity(1_000, 42), FrameIdentity(980, 42))]


def test_classifier_identifies_safe_missing_scalar_candidate() -> None:
    """Mark a Postgres-only scalar for review and keep the value out of the samples."""

    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={},
        postgres_values={(980, 42): ["n:21.5"]},
    )

    assert report["classifications"] == ["missing_thingsboard_scalar_on_matched_frame"]
    assert report["repair_decision"] == "review_missing_thingsboard_scalar_repair"
    assert report["postgres_only_scalar_frame_count"] == 1
    assert report["samples"][0]["frame_counter"] == 42
    assert "n:21.5" not in str(report["samples"])


def test_classifier_requires_review_for_matched_value_conflict() -> None:
    """Require manual review when a matched frame holds two different values."""

    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={(1_000, 42): ["n:20"]},
        postgres_values={(980, 42): ["n:21"]},
    )

    assert report["classifications"] == ["matched_frame_value_conflict"]
    assert report["repair_decision"] == "manual_value_review_required"
    assert report["conflicting_value_frame_count"] == 1


def test_classifier_keeps_non_scalar_source_out_of_timeseries_repair() -> None:
    """Exclude a non-scalar Postgres value from any timeseries repair."""

    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={},
        postgres_values={(980, 42): ['j:[{"type":"report"}]']},
    )

    assert report["classifications"] == ["postgres_non_scalar_not_timeseries_repairable"]
    assert report["repair_decision"] == "no_scalar_timeseries_repair"
    assert report["postgres_only_non_scalar_frame_count"] == 1


def test_classifier_separates_unpaired_values_and_resolved_mismatch() -> None:
    """Report each unpaired value on its own side and count the equal frames separately."""

    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={(1_000, 42): ["s:2:ok"], (2_000, 43): ["n:1"]},
        postgres_values={(980, 42): ["s:2:ok"], (1_980, 43): ["n:1"]},
    )

    assert report["equal_value_frame_count"] == 1
    assert report["classifications"] == [
        "postgres_value_without_matched_counter_frame",
        "thingsboard_value_without_matched_counter_frame",
    ]
    assert report["postgres_value_without_matched_counter_count"] == 1
    assert report["thingsboard_value_without_matched_counter_count"] == 1


def test_classifier_marks_currently_equal_values_resolved() -> None:
    """Mark a frame resolved and needing no write when both sides now agree."""

    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={(1_000, 42): ["b:true"]},
        postgres_values={(980, 42): ["b:true"]},
    )

    assert report["classifications"] == ["resolved_since_source_report"]
    assert report["repair_decision"] == "no_write_needed"


def test_classifier_does_not_reuse_values_across_same_millisecond_counters() -> None:
    """Keep each frame counter's value distinct when two share one millisecond."""

    matches = [
        (FrameIdentity(1_000, 41), FrameIdentity(980, 41)),
        (FrameIdentity(1_001, 42), FrameIdentity(980, 42)),
    ]

    report = classify_matched_payload_values(
        matches,
        thingsboard_values={(1_000, 41): ["n:20"], (1_001, 42): ["n:21"]},
        postgres_values={(980, 41): ["n:20"]},
    )

    assert report["classifications"] == ["thingsboard_only_value_on_matched_frame"]
    assert report["repair_decision"] == "review_missing_postgres_scalar_repair"
    assert report["thingsboard_only_value_frame_count"] == 1
    assert report["thingsboard_only_scalar_frame_count"] == 1
    assert not hasattr(classifier, "_read_thingsboard_payload_values")
    assert not hasattr(classifier, "_read_postgres_payload_values")


def test_live_classifier_does_not_reexport_pure_policy() -> None:
    """Keep read orchestration from becoming a compatibility facade for pure policy."""
    assert callable(classify_sensor_store_payload_mismatches)
    assert not hasattr(classifier, "classify_matched_payload_values")


def test_classifier_refuses_blind_repair_when_each_store_misses_a_scalar() -> None:
    """Require manual review when scalar gaps run in both directions."""
    matches = [
        (FrameIdentity(1_000, 41), FrameIdentity(980, 41)),
        (FrameIdentity(1_001, 42), FrameIdentity(981, 42)),
    ]

    report = classify_matched_payload_values(
        matches,
        thingsboard_values={(1_000, 41): ["n:20"]},
        postgres_values={(981, 42): ["n:21"]},
    )

    assert report["classifications"] == [
        "missing_thingsboard_scalar_on_matched_frame",
        "thingsboard_only_value_on_matched_frame",
    ]
    assert report["repair_decision"] == "manual_bidirectional_repair_review_required"
    assert report["postgres_only_scalar_frame_count"] == 1
    assert report["thingsboard_only_scalar_frame_count"] == 1


def test_classifier_reports_ambiguous_alignment_for_duplicated_frame_pairing() -> None:
    """Refuse a repair decision when one frame answers two packet pairs."""
    matches = [
        (FrameIdentity(1_000, 41), FrameIdentity(980, 41)),
        (FrameIdentity(1_000, 41), FrameIdentity(990, 42)),
    ]

    report = classify_matched_payload_values(
        matches,
        thingsboard_values={(1_000, 41): ["n:20"]},
        postgres_values={(980, 41): ["n:20"], (990, 42): ["n:20"]},
    )

    assert report["classifications"] == ["ambiguous_duplicate_frame_value_alignment"]
    assert report["repair_decision"] == "manual_value_review_required"
    assert report["aggregate_values_equal"] is False
    assert report["equal_value_frame_count"] == 2


def test_classifier_keeps_thingsboard_only_non_scalar_out_of_repair() -> None:
    """Count a ThingsBoard-only JSON value without proposing a PostgreSQL write."""
    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={(1_000, 42): ['j:[{"type":"report"}]']},
        postgres_values={},
    )

    assert report["classifications"] == ["thingsboard_only_value_on_matched_frame"]
    assert report["repair_decision"] == "no_write_needed"
    assert report["thingsboard_only_value_frame_count"] == 1
    assert report["thingsboard_only_non_scalar_frame_count"] == 1
    assert report["thingsboard_only_scalar_frame_count"] == 0


def test_classifier_bounds_samples_without_bounding_frame_counts() -> None:
    """Keep the redacted sample list bounded while every frame stays counted."""
    matches = [
        (FrameIdentity(1_000 + index, index), FrameIdentity(980 + index, index))
        for index in range(6)
    ]

    report = classify_matched_payload_values(
        matches,
        thingsboard_values={},
        postgres_values={(980 + index, index): ["n:21.5"] for index in range(6)},
    )

    assert report["postgres_only_scalar_frame_count"] == 6
    assert len(report["samples"]) == 5
    assert {sample["category"] for sample in report["samples"]} == {
        "missing_thingsboard_scalar_on_matched_frame"
    }


def test_classifier_ignores_matched_frames_that_neither_store_holds() -> None:
    """Count a paired frame without an outcome when neither store holds a value."""
    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={},
        postgres_values={},
    )

    assert report["classifications"] == ["resolved_since_source_report"]
    assert report["repair_decision"] == "no_write_needed"
    assert report["matched_frame_count"] == 1
    assert report["equal_value_frame_count"] == 0
    assert report["samples"] == []


class _KeyCursor:
    """Answer the frame-counter key query with a configured row."""

    def __init__(self, row: tuple[object, ...] | None) -> None:
        self.row = row

    def __enter__(self) -> "_KeyCursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str, params: tuple[object, ...] | None = None) -> None:
        """Accept only the frame-counter key lookup."""
        assert params == (["f_cnt"],)

    def fetchall(self) -> list[tuple[object, ...]]:
        """Return the configured key ID as a key-dictionary row."""
        return [] if self.row is None else [(self.row[0], "f_cnt")]


class _KeyConnection:
    """Provide the cursor seam the classifier uses for both databases."""

    def __init__(self, row: tuple[object, ...] | None = (7,)) -> None:
        self.row = row

    def cursor(self) -> _KeyCursor:
        """Return a fresh cursor."""
        return _KeyCursor(self.row)


def _mismatch(key: str) -> dict[str, object]:
    """Build one reported decoded-payload mismatch record."""
    return {
        "key": key,
        "thingsboard": {"value_count": 1},
        "influx_postgres": {"value_count": 2},
    }


def _classification_report(**overrides: object) -> dict[str, object]:
    """Build one complete parity report naming a single mismatching device."""
    report: dict[str, object] = {
        "all_counter_bearing_frames_match": True,
        "window_start": "2026-08-01T00:00:00Z",
        "window_end": "2026-08-02T00:00:00Z",
        "recorded_at": "2026-08-02T01:00:00Z",
        "devices": [
            {
                "device_name": "dev-0",
                "dev_eui": "AA01",
                "decoded_payload_mismatches": [_mismatch("data_temperature")],
            }
        ],
    }
    report.update(overrides)
    return report


@pytest.fixture
def classify_seams(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Replace the classifier's database reads with deterministic fakes."""
    state: dict[str, object] = {
        "devices": [{"id": "tb-1", "name": "dev-0", "dev_eui": "aa01"}],
        "tb_frames": [FrameIdentity(1_000, 0)],
        "pg_frames": [FrameIdentity(1_000, 0)],
        "tb_values": {},
        "pg_values": {"data_temperature": {(1_000, 0): ["n:21.5"]}},
    }
    monkeypatch.setattr(
        sensor_store_sources, "read_thingsboard_devices", lambda _c: state["devices"]
    )
    monkeypatch.setattr(
        classifier, "read_thingsboard_frames", lambda _c, **_k: state["tb_frames"]
    )
    monkeypatch.setattr(
        classifier, "read_postgres_frames", lambda _c, **_k: state["pg_frames"]
    )
    monkeypatch.setattr(
        classifier.payload_reads,
        "read_thingsboard_payload_values",
        lambda _c, **_k: state["tb_values"],
    )
    monkeypatch.setattr(
        classifier.payload_reads,
        "read_postgres_payload_values",
        lambda _c, **_k: state["pg_values"],
    )
    return state


def _classify(*, parity_report=None, device_names=None, row=(7,)):
    """Run one classification against the fake connections."""
    return classify_sensor_store_payload_mismatches(
        parity_report=parity_report if parity_report is not None else _classification_report(),
        thingsboard_connection=_KeyConnection(row),
        postgres_connection=_KeyConnection(row),
        device_names=device_names,
    )


def test_classification_refuses_an_incomplete_parity_report(classify_seams) -> None:
    """Never classify payload values while packet parity is still unproven."""
    with pytest.raises(ValueError, match="packet parity must be complete"):
        _classify(parity_report=_classification_report(all_counter_bearing_frames_match=False))


def test_classification_refuses_a_device_whose_parity_drifted(classify_seams) -> None:
    """Stop when either store now holds a frame the other does not."""
    classify_seams["pg_frames"] = [FrameIdentity(1_000, 0), FrameIdentity(1_010, 1)]

    with pytest.raises(ValueError, match="current packet parity drifted for dev-0"):
        _classify()


def test_classification_requires_every_selected_device_to_report_a_mismatch(
    classify_seams,
) -> None:
    """Name the selected devices the report never mentions."""
    with pytest.raises(ValueError, match=r"no mismatches for selected devices: \['dev-9'\]"):
        _classify(device_names={"dev-0", "dev-9"})


def test_classification_totals_every_mismatch_it_classified(classify_seams) -> None:
    """Carry the source counts and the repair-candidate totals into the report."""
    report = _classify()

    assert report["device_count"] == 1
    assert report["mismatch_count"] == 1
    assert report["all_mismatches_classified"] is True
    assert report["thingsboard_repair_candidate_frame_count"] == 1
    assert report["postgres_repair_candidate_frame_count"] == 0
    assert report["classification_counts"] == {
        "missing_thingsboard_scalar_on_matched_frame": 1
    }
    assert report["window_start"] == "2026-08-01T00:00:00Z"
    assert report["source_report_recorded_at"] == "2026-08-02T01:00:00Z"
    assert report["credentials_in_report"] is False
    mismatch = report["devices"][0]["mismatches"][0]
    assert mismatch["key"] == "data_temperature"
    assert mismatch["source_report"] == {
        "thingsboard": {"value_count": 1},
        "influx_postgres": {"value_count": 2},
    }


def test_classification_skips_devices_without_a_reported_mismatch(classify_seams) -> None:
    """Leave a device out of the report when parity found nothing to explain."""
    report = _classification_report()
    report["devices"] = [
        {"device_name": "quiet", "dev_eui": "bb02", "decoded_payload_mismatches": []},
        *report["devices"],
    ]

    result = _classify(parity_report=report)

    assert [device["device_name"] for device in result["devices"]] == ["dev-0"]


def test_classification_rejects_a_malformed_mismatch_list(classify_seams) -> None:
    """Reject a device whose mismatch records are not a list."""
    report = _classification_report()
    report["devices"][0]["decoded_payload_mismatches"] = "not-a-list"

    with pytest.raises(ValueError, match="decoded payload mismatches must be a list"):
        _classify(parity_report=report)
