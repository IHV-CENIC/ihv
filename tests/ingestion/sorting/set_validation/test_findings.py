"""Direct sorted-set finding-owner and cross-set relation-policy regressions."""

from __future__ import annotations

from ingestion.sorting.set_validation import records as sorted_set_validation
from ingestion.sorting.set_validation import findings as sorted_set_validation_findings
from ingestion.sorting.set_validation.findings import (
    SortedSetFindingContext,
    build_sorted_relation_findings,
    build_sorted_set_findings,
)


def test_sorted_set_validation_assembly_and_finding_owners_are_bounded() -> None:
    """Keep set assembly separate from path and evidence review policy."""

    assert sorted_set_validation.__all__ == ["build_sorted_set_validation"]
    assert sorted_set_validation_findings.__all__ == [
        "SortedSetFindingContext",
        "build_sorted_relation_findings",
        "build_sorted_set_findings",
    ]
    for module in (sorted_set_validation, sorted_set_validation_findings):
        for name in ("classify_sorted_media_set", "is_route_boundary", "SortedMediaSet"):
            assert name not in module.__dict__

    findings = build_sorted_set_findings(
        SortedSetFindingContext(
            path_metadata={"block_id": "H4"},
            asset_class="drone_rgb_image",
            modality="image",
            classification_confidence="high",
            classification_reasons=(),
            extracted_metadata={
                "spatial_assignment": {
                    "block_id": "H5",
                    "assignment_confidence": "high",
                }
            },
        )
    )

    assert findings == [
        {
            "category": "spatial_discrepancy",
            "priority": "high",
            "message": "sorted path block H4 does not match GPS-assigned block H5",
        }
    ]


def test_sorted_relation_findings_own_combination_and_mixed_split_policy() -> None:
    """Render unresolved cross-set combination and mixed-split evidence."""

    findings = build_sorted_relation_findings(
        {
            "combination_candidates": [
                {
                    "block_id": "H5",
                    "lineage_tracking": {
                        "classification": "tracked_combination_pending_marker"
                    },
                }
            ],
            "mixed_combination_split_candidates": [{"candidate": True}],
        }
    )

    assert findings == [
        {
            "category": "combination_candidate",
            "priority": "medium",
            "message": "time-adjacent set footprints jointly cover block(s): H5",
        },
        {
            "category": "split_candidate",
            "priority": "medium",
            "message": (
                "set contributes to a time-adjacent combination while also covering "
                "another block"
            ),
        },
    ]


def test_sorted_relation_findings_accept_tracked_combinations() -> None:
    """Suppress combination review findings for durable reciprocal markers."""

    findings = build_sorted_relation_findings(
        {
            "combination_candidates": [
                {
                    "block_id": "H5",
                    "lineage_tracking": {"classification": "tracked_combination"},
                }
            ]
        }
    )

    assert findings == []


def test_sorted_relation_findings_include_route_continuations() -> None:
    """Keep detected route continuations in sorted-set review."""

    findings = build_sorted_relation_findings(
        {
            "route_continuation_candidates": [
                {
                    "candidate": True,
                    "route_boundary_id": "Big 4/Still boundary",
                }
            ]
        }
    )

    assert findings == [
        {
            "category": "route_continuation_candidate",
            "priority": "medium",
            "message": (
                "time-adjacent sets have compatible route and altitude evidence: "
                "Big 4/Still boundary"
            ),
        }
    ]
