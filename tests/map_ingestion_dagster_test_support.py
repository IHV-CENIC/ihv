"""Shared helpers for optional map-ingestion Dagster tests.

The helpers in this module keep Dagster-focused tests concise while preserving the repo's
documented local-development behavior: map-ingestion modules can be imported without Dagster,
and tests skip Dagster-only assertions when the optional dependency is absent.
"""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_defs import load_definitions


def load_optional_dagster_definitions() -> Any | None:
    """Return Dagster definitions or ``None`` when Dagster is intentionally absent.

    The map-ingestion Dagster entrypoint raises a documented ``RuntimeError`` when Dagster is
    not installed. This helper centralizes that optional-dependency assertion so tests can
    focus on definitions behavior when Dagster is available.

    Returns:
        Loaded Dagster ``Definitions`` when the optional dependency is installed, otherwise
        ``None`` after asserting the expected optional-import error.

    Raises:
        AssertionError: If ``load_definitions()`` fails for a reason other than the documented
            missing-Dagster message.
    """

    try:
        return load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
        return None
