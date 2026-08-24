"""Parse environment values shared by repository operational processes."""

from __future__ import annotations

from collections.abc import Mapping
import os


def positive_float_env(
    name: str,
    default: float,
    environ: Mapping[str, str] | None = None,
) -> float:
    """Return one positive floating-point environment setting.

    Args:
        name: Environment variable to read and identify in validation errors.
        default: Value parsed when the environment variable is absent.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The parsed positive floating-point value.

    Raises:
        ValueError: If the selected value is not numeric, zero, or negative.
    """

    values = os.environ if environ is None else environ
    value = float(values.get(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


__all__ = ["positive_float_env"]
