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
