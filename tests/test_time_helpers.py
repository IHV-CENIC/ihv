"""Test shared UTC timestamp rendering and parsing."""

from datetime import datetime, timedelta, timezone

import pytest

from scripts import time_helpers


def test_utc_now_iso_uses_aware_z_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render the current aware UTC time with the repository report suffix."""

    class FixedDateTime(datetime):
        """Provide a deterministic current time for report rendering."""

        @classmethod
        def now(cls, tz: timezone | None = None) -> "FixedDateTime":
            """Return one fixed aware timestamp in the requested timezone."""

            value = cls(2026, 8, 17, 12, 34, 56, 123456, tzinfo=timezone.utc)
            return value if tz is None else value.astimezone(tz)

    monkeypatch.setattr(time_helpers, "datetime", FixedDateTime)

    assert time_helpers.utc_now_iso() == "2026-08-17T12:34:56.123456Z"


def test_parse_rfc3339_utc_normalizes_offsets() -> None:
    """Normalize UTC suffixes and non-UTC offsets to the same aware instant."""

    expected = datetime(2026, 8, 17, 12, 34, 56, tzinfo=timezone.utc)
    assert time_helpers.parse_rfc3339_utc("2026-08-17T12:34:56Z") == expected
    assert time_helpers.parse_rfc3339_utc("2026-08-17T05:34:56-07:00") == expected


def test_parse_rfc3339_utc_preserves_current_naive_conversion_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep naive ISO parsing delegated to datetime's local-time conversion policy."""

    class LocalDateTime(datetime):
        """Simulate a fixed local offset for naive timestamp normalization."""

        def astimezone(self, tz: timezone | None = None) -> datetime:
            """Treat naive values as a fixed UTC-minus-seven local time."""

            if self.tzinfo is None:
                localized = self.replace(tzinfo=timezone(-timedelta(hours=7)))
                return datetime.astimezone(localized, tz)
            return datetime.astimezone(self, tz)

    monkeypatch.setattr(time_helpers, "datetime", LocalDateTime)

    assert time_helpers.parse_rfc3339_utc("2026-08-17T05:34:56") == datetime(
        2026,
        8,
        17,
        12,
        34,
        56,
        tzinfo=timezone.utc,
    )


def test_rfc3339_timestamp_ms_normalizes_offsets() -> None:
    """Return the same whole-millisecond epoch for equivalent RFC3339 values."""

    expected = 1_776_083_696_123
    assert time_helpers.rfc3339_timestamp_ms("2026-04-13T12:34:56.123456Z") == expected
    assert time_helpers.rfc3339_timestamp_ms("2026-04-13T05:34:56.123456-07:00") == expected
