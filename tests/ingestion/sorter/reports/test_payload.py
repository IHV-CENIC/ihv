"""Tests for sorter JSON report payload helpers."""

from __future__ import annotations

from ingestion.sorter.reports.run_outputs import (
    _collect_discrepancy_notes,
    _previous_generated_at_from_report,
)


def test_previous_generated_at_from_report_handles_missing_payloads() -> None:
    """Previous-report timestamp extraction should tolerate missing reports."""
    assert _previous_generated_at_from_report(None) is None
    assert _previous_generated_at_from_report({}) is None
    assert _previous_generated_at_from_report({"generated_at": "2026-07-01T00:00:00Z"}) == (
        "2026-07-01T00:00:00Z"
    )


def test_collect_discrepancy_notes_keeps_failed_sets_and_date_notes() -> None:
    """Discrepancy notes should preserve failed sets and set-created warnings."""
    notes = _collect_discrepancy_notes(
        [
            {"set": "A", "status": "failed", "error": "metadata unavailable"},
            {"set_created": {"discrepancy_note": "Set B date mismatch"}},
            {"set": "C", "status": "failed", "error": "   "},
        ]
    )

    assert notes == [
        "Set A failed: metadata unavailable",
        "Set B date mismatch",
    ]
