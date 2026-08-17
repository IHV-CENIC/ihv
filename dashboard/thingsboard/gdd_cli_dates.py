"""Share calendar-date CLI policy across vineyard GDD commands."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta

from dashboard.thingsboard.gdd_daily_contract import TIMEZONE


def parse_iso_date_argument(value: str) -> date:
    """Parse an ISO calendar date for an argparse option.

    Args:
        value: Candidate ``YYYY-MM-DD`` argument value.

    Returns:
        Parsed calendar date.

    Raises:
        argparse.ArgumentTypeError: If ``value`` is not a valid ISO calendar date.
    """

    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from error


def last_complete_vineyard_date(*, today: date | None = None) -> date:
    """Return the last complete vineyard-local calendar date.

    Args:
        today: Optional vineyard-local current date for deterministic callers and tests.

    Returns:
        The calendar date immediately before ``today`` or the current vineyard-local date.
    """

    local_today = today if today is not None else datetime.now(TIMEZONE).date()
    return local_today - timedelta(days=1)


__all__ = ["last_complete_vineyard_date", "parse_iso_date_argument"]
