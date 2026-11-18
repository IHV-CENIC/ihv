"""Shared helpers for optional map-ingestion Dagster tests.

The helpers in this module keep Dagster-focused tests concise while preserving the repo's
documented local-development behavior: map-ingestion modules can be imported without Dagster,
and tests skip Dagster-only assertions when the optional dependency is absent.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.dagster.dagster_defs import load_definitions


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


def dagster_op_config(
    run_config: Mapping[str, Any],
    op_name: str,
) -> dict[str, Any]:
    """Return one op's nested config from a Dagster run-config mapping.

    Args:
        run_config: Dagster run config containing an ``ops`` mapping.
        op_name: Op or asset key inside ``run_config["ops"]``.

    Returns:
        Copy of the selected op's ``config`` mapping.
    """

    return dict(run_config["ops"][op_name]["config"])


def dagster_op_names(run_config: Mapping[str, Any]) -> set[str]:
    """Return op names from a Dagster run-config mapping.

    Args:
        run_config: Dagster run config containing an ``ops`` mapping.

    Returns:
        Set of configured op names.
    """

    return set(run_config["ops"])
