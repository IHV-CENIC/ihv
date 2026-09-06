"""Packet-paired payload mismatch classification regressions."""

from dashboard.chirpstack import classify_sensor_store_payload_mismatches as classifier

from dashboard.chirpstack.classify_sensor_store_payload_mismatches import (
    classify_sensor_store_payload_mismatches,
)
from dashboard.chirpstack.sensor_store_payload_classification import (
    classify_matched_payload_values,
)
from dashboard.chirpstack.sensor_store_frame_identity import FrameIdentity


def _pair() -> list[tuple[FrameIdentity, FrameIdentity]]:
    return [(FrameIdentity(1_000, 42), FrameIdentity(980, 42))]


def test_classifier_identifies_safe_missing_scalar_candidate() -> None:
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
    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={(1_000, 42): ["n:20"]},
        postgres_values={(980, 42): ["n:21"]},
    )

    assert report["classifications"] == ["matched_frame_value_conflict"]
    assert report["repair_decision"] == "manual_value_review_required"
    assert report["conflicting_value_frame_count"] == 1


def test_classifier_keeps_non_scalar_source_out_of_timeseries_repair() -> None:
    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={},
        postgres_values={(980, 42): ['j:[{"type":"report"}]']},
    )

    assert report["classifications"] == ["postgres_non_scalar_not_timeseries_repairable"]
    assert report["repair_decision"] == "no_scalar_timeseries_repair"
    assert report["postgres_only_non_scalar_frame_count"] == 1


def test_classifier_separates_unpaired_values_and_resolved_mismatch() -> None:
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
    report = classify_matched_payload_values(
        _pair(),
        thingsboard_values={(1_000, 42): ["b:true"]},
        postgres_values={(980, 42): ["b:true"]},
    )

    assert report["classifications"] == ["resolved_since_source_report"]
    assert report["repair_decision"] == "no_write_needed"


def test_classifier_does_not_reuse_values_across_same_millisecond_counters() -> None:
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
