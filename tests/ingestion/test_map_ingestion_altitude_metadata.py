"""Tests for altitude metadata aggregation helpers."""

from __future__ import annotations

from importlib.util import find_spec

from ingestion.gps import altitude_summaries
from ingestion.media.gps_evidence import summary as gps_metadata_summary
from ingestion.gps.altitude_samples import altitude_sample, coerce_altitude_m
from ingestion.gps.altitude_summaries import (
    aggregate_altitude_summaries,
    altitude_summary_from_samples,
    has_only_altitude_reference,
    has_only_relative_altitude_reference,
)


def test_aggregate_altitude_summaries_preserves_zero_values() -> None:
    """Zero meter altitude samples are valid values, not missing fields."""

    assert aggregate_altitude_summaries(
        [
            {
                "altitude_count": 2,
                "average_altitude_m": 10.0,
                "first_altitude_m": 20.0,
                "last_altitude_m": 0.0,
                "max_altitude_m": 20.0,
                "min_altitude_m": 0.0,
            }
        ],
        altitude_source="sidecar_gps",
    ) == {
        "altitude_count": 2,
        "altitude_source": "sidecar_gps",
        "average_altitude_m": 10.0,
        "first_altitude_m": 20.0,
        "last_altitude_m": 0.0,
        "max_altitude_m": 20.0,
        "min_altitude_m": 0.0,
    }


def test_altitude_values_share_finite_conversion_without_losing_tagged_text() -> None:
    """Keep tagged altitude parsing local while rejecting non-finite numeric values."""

    assert coerce_altitude_m("height=31.5 m") == 31.5
    assert coerce_altitude_m(float("nan")) is None
    assert coerce_altitude_m(True) is None


def test_altitude_summary_preserves_selected_tag_reference_counts() -> None:
    """Altitude provenance should survive file and set-level aggregation."""

    file_summary = altitude_summary_from_samples(
        [
            altitude_sample(31.2, tag="rel_alt"),
            altitude_sample(31.4, tag="rel_alt"),
        ]
    )

    assert file_summary == {
        "altitude_count": 2,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 2},
        "altitude_tag_counts": {"rel_alt": 2},
        "average_altitude_m": 31.3,
        "first_altitude_m": 31.2,
        "last_altitude_m": 31.4,
        "max_altitude_m": 31.4,
        "min_altitude_m": 31.2,
    }
    assert has_only_relative_altitude_reference(file_summary)
    assert has_only_altitude_reference(file_summary, "relative")
    assert not has_only_relative_altitude_reference(
        {
            "altitude_reference": "ellipsoid",
            "altitude_reference_counts": {"ellipsoid": 2},
        }
    )
    assert has_only_altitude_reference(
        {
            "altitude_count": 2,
            "altitude_reference": "ellipsoid",
            "altitude_reference_counts": {"ellipsoid": 2},
        },
        "ellipsoid",
    )
    assert not has_only_relative_altitude_reference(
        {
            "altitude_count": 3,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 2},
        }
    )


def test_gps_file_summary_combines_source_neutral_state_and_altitude_evidence() -> None:
    """Share file-level status and endpoints without choosing point-list serialization."""

    summary = gps_metadata_summary.gps_file_summary(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        parsed=True,
        reason="partial track",
        altitude_samples=[
            altitude_sample(31.2, tag="rel_alt"),
            altitude_sample(31.4, tag="rel_alt"),
        ],
    )

    assert summary == {
        "altitude_count": 2,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 2},
        "altitude_tag_counts": {"rel_alt": 2},
        "average_altitude_m": 31.3,
        "first_altitude_m": 31.2,
        "first_point": [-122.4001, 38.5001],
        "last_altitude_m": 31.4,
        "last_point": [-122.4002, 38.5002],
        "max_altitude_m": 31.4,
        "min_altitude_m": 31.2,
        "parsed": True,
        "point_count": 2,
        "reason": "partial track",
    }
    assert "points" not in summary


def test_gps_evidence_reuses_one_source_selection_for_every_set_projection() -> None:
    """Build summaries, ordered points, and source-labelled altitude together."""

    file_summary = gps_metadata_summary.gps_file_summary(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        parsed=True,
        altitude_samples=[
            altitude_sample(31.2, tag="rel_alt"),
            altitude_sample(31.4, tag="rel_alt"),
        ],
    )
    file_summary["points"] = [
        [-122.4001, 38.5001],
        [-122.4002, 38.5002],
        ["invalid", 38.5],
    ]

    evidence = gps_metadata_summary.gps_evidence(
        [{"sidecar_gps_metadata": file_summary}],
        source="sidecar",
    )

    assert evidence.points == (
        (-122.4001, 38.5001),
        (-122.4002, 38.5002),
    )
    assert evidence.summary == {
        "altitude_count": 2,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 2},
        "altitude_tag_counts": {"rel_alt": 2},
        "average_altitude_m": 31.3,
        "first_altitude_m": 31.2,
        "first_point": [-122.4001, 38.5001],
        "last_altitude_m": 31.4,
        "last_point": [-122.4002, 38.5002],
        "max_altitude_m": 31.4,
        "min_altitude_m": 31.2,
        "parsed_sidecar_file_count": 1,
        "point_count": 2,
        "sidecar_file_count": 1,
    }
    assert evidence.altitude_summary == {
        "altitude_source": "sidecar_gps",
        "altitude_count": 2,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 2},
        "altitude_tag_counts": {"rel_alt": 2},
        "average_altitude_m": 31.3,
        "first_altitude_m": 31.2,
        "last_altitude_m": 31.4,
        "max_altitude_m": 31.4,
        "min_altitude_m": 31.2,
    }


def test_altitude_contract_does_not_restore_the_mixed_compatibility_module() -> None:
    """Keep parsing/provenance and aggregation on their direct owner modules."""
    assert find_spec("ingestion.altitude_metadata") is None
    assert "altitude_summary" not in altitude_summaries.__dict__
    assert "coerce_altitudes_m" not in altitude_summaries.__dict__
    assert set(altitude_summaries.__all__) == {
        "aggregate_altitude_summaries",
        "altitude_summary_from_samples",
        "has_only_altitude_reference",
        "has_only_relative_altitude_reference",
    }
    assert set(gps_metadata_summary.__all__) == {
        "GpsEvidence",
        "SetGpsEvidence",
        "gps_evidence",
        "gps_file_summary",
    }
    for name in (
        "embedded_gps_points",
        "embedded_gps_summary",
        "set_altitude_summary",
        "sidecar_gps_points",
        "sidecar_gps_summary",
    ):
        assert name not in gps_metadata_summary.__dict__
