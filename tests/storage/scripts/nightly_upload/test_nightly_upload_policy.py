"""The Saturday-night audit follows Pacific calendar time through DST changes."""

from datetime import datetime

import pytest

from storage.scripts.nightly_upload.nightly_upload_policy import full_audit_due


@pytest.mark.parametrize(
    "instant,expected",
    [
        ("2026-09-12T09:00:00+00:00", False),  # Saturday morning
        ("2026-09-13T06:59:59+00:00", False),  # Saturday night before midnight
        ("2026-09-13T09:00:00+00:00", True),  # Sunday 02:00 PDT
        ("2026-09-14T07:00:00+00:00", False),  # Monday midnight PDT
        ("2026-11-01T10:00:00+00:00", True),  # Sunday 02:00 PST
        ("2026-03-08T10:00:00+00:00", True),  # Spring-forward launch catch-up
    ],
)
def test_audit_calendar(instant: str, expected: bool) -> None:
    """Make the full audit due only for a launch on a Pacific Sunday, across DST changes."""
    assert full_audit_due(datetime.fromisoformat(instant)) is expected


def test_audit_rejects_naive_launch_time() -> None:
    """Reject a launch time that has no timezone."""
    with pytest.raises(ValueError, match="timezone"):
        full_audit_due(datetime(2026, 9, 13, 2))
