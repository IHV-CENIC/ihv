"""Tests for shared vineyard GDD command date policy."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import pytest

from dashboard.thingsboard.gdd_cli_dates import (
    last_complete_vineyard_date,
    parse_iso_date_argument,
    validate_season_window,
)


def test_parse_iso_date_argument_accepts_calendar_date() -> None:
    """Return a typed date for a valid command-line value."""

    assert parse_iso_date_argument("2026-08-17") == date(2026, 8, 17)


def test_parse_iso_date_argument_uses_argparse_error() -> None:
    """Expose invalid values through argparse's typed-error contract."""

    with pytest.raises(argparse.ArgumentTypeError, match="invalid ISO date: 2026-02-30"):
        parse_iso_date_argument("2026-02-30")


def test_last_complete_vineyard_date_excludes_today() -> None:
    """Keep live daily workflows bounded to a fully elapsed local day."""

    assert last_complete_vineyard_date(today=date(2026, 8, 17)) == date(2026, 8, 16)


def test_season_window_arguments_are_shared_by_both_backfills() -> None:
    """Keep both season backfills on one option set rather than two copies."""
    repository = Path(__file__).resolve().parents[1]
    commands = (
        "dashboard/thingsboard/backfill_block_gdd.py",
        "dashboard/thingsboard/backfill_ksts_daily_summary_gaps.py",
    )

    for relative_path in commands:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "add_season_window_arguments(parser)" in source
        assert "validate_season_window(parser, args)" in source
        assert '"--end-date"' not in source
        assert '"--apply"' not in source
        assert '"--report"' not in source
        assert "must be a complete day before today" not in source
        assert "is required with --apply" not in source


def test_season_window_rejects_a_day_that_is_not_complete() -> None:
    """Refuse a window running past the last complete day, which is still in progress."""
    parser = argparse.ArgumentParser()
    args = argparse.Namespace(
        end_date=last_complete_vineyard_date() + timedelta(days=1),
        apply=False,
        report=None,
    )

    with pytest.raises(SystemExit):
        validate_season_window(parser, args)


def test_season_window_requires_a_report_destination_when_applying() -> None:
    """Refuse an apply that would mutate telemetry with nothing recording the change."""
    parser = argparse.ArgumentParser()

    with pytest.raises(SystemExit):
        validate_season_window(
            parser,
            argparse.Namespace(
                end_date=last_complete_vineyard_date(),
                apply=True,
                report=None,
            ),
        )

    validate_season_window(
        parser,
        argparse.Namespace(
            end_date=last_complete_vineyard_date(),
            apply=True,
            report=Path("report.json"),
        ),
    )
    validate_season_window(
        parser,
        argparse.Namespace(
            end_date=last_complete_vineyard_date(),
            apply=False,
            report=None,
        ),
    )
