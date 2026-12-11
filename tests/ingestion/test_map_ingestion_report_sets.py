"""Tests for shared report-set identity and capture-source accessors."""

from __future__ import annotations

import pytest

from ingestion.contracts.report_sets import (
    report_capture_source,
    report_review_id,
    report_set_reference,
)


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        ({"extracted_metadata": {"source": "M3M"}}, "m3m"),
        ({"path_metadata": {"source": " I360 "}}, "i360"),
        ({"sorting_candidate": {"source": "Glasses"}}, "glasses"),
        (
            {
                "extracted_metadata": {"source": "m3m"},
                "path_metadata": {"source": "i360"},
                "sorting_candidate": {"source": "glasses"},
            },
            "m3m",
        ),
        ({"extracted_metadata": {"source": ""}, "path_metadata": {"source": "i360"}}, "i360"),
        ({"extracted_metadata": "not a mapping"}, ""),
        ({}, ""),
    ],
)
def test_capture_source_prefers_extracted_then_path_then_candidate(
    record: dict[str, object],
    expected: str,
) -> None:
    """One set's source may only be populated on whichever projection a stage owns."""

    assert report_capture_source(record) == expected


def test_set_reference_falls_back_to_the_relative_path() -> None:
    """Candidate members are named by set ID when a report has assigned one."""

    assert report_set_reference({"set_id": "set-1", "relative_set_path": "F/DJI_1"}) == "set-1"
    assert report_set_reference({"relative_set_path": "F/DJI_1"}) == "F/DJI_1"
    assert report_set_reference({}) == ""


def test_review_id_marks_sets_that_have_neither_identity_field() -> None:
    """Operator review rows always carry a nonblank ID."""

    assert report_review_id({"relative_set_path": "F/DJI_1"}) == "F/DJI_1"
    assert report_review_id({}) == "unknown"
