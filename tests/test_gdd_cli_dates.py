"""Tests for shared vineyard GDD command date policy."""

from __future__ import annotations

import argparse
from datetime import date

import pytest

from dashboard.thingsboard.gdd_cli_dates import (
    last_complete_vineyard_date,
    parse_iso_date_argument,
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
