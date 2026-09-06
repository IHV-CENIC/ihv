"""Share calendar-date CLI policy across vineyard GDD commands."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path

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


def add_credentials_argument(
    parser: argparse.ArgumentParser,
    *,
    default_config: Path,
) -> None:
    """Add the shared ThingsBoard credential option.

    It is added separately from the season options so a command can place its own
    source-file options between the two, keeping its help output in its own order.

    Args:
        parser: Parser under construction.
        default_config: Credential file the command defaults to.
    """

    parser.add_argument("--config", type=Path, default=default_config)


def add_season_window_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the season end, apply, and report options every season backfill shares.

    Args:
        parser: Parser under construction.
    """

    parser.add_argument(
        "--end-date",
        type=parse_iso_date_argument,
        default=last_complete_vineyard_date(),
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)


def validate_season_window(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
) -> None:
    """Reject a window running past today, and an apply that would leave no evidence.

    A day that is still in progress would publish a partial curve, and an apply with no
    report destination would mutate telemetry with nothing recording what changed.

    Args:
        parser: Parser used to report the failure.
        args: Parsed arguments.
    """

    if args.end_date > last_complete_vineyard_date():
        parser.error("--end-date must be a complete day before today")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")


__all__ = [
    "add_credentials_argument",
    "add_season_window_arguments",
    "last_complete_vineyard_date",
    "parse_iso_date_argument",
    "validate_season_window",
]
