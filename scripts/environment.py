"""Parse environment values shared by repository operational processes."""

from __future__ import annotations

from collections.abc import Mapping
import os


def text_env(
    name: str,
    default: str = "",
    environ: Mapping[str, str] | None = None,
) -> str:
    """Return one stripped environment setting or its caller-provided default.

    Args:
        name: Environment variable to read.
        default: Value returned when the environment variable is absent or blank.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The stripped explicit value when nonempty, otherwise ``default`` unchanged.
    """

    values = os.environ if environ is None else environ
    return values.get(name, "").strip() or default


def required_text_env(
    name: str,
    default: str = "",
    environ: Mapping[str, str] | None = None,
) -> str:
    """Return one required environment setting after default selection.

    Args:
        name: Environment variable to read and identify in validation errors.
        default: Value selected when the environment variable is absent or blank.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The selected nonempty setting.

    Raises:
        ValueError: If both the environment value and default are empty.
    """

    value = text_env(name, default, environ)
    if not value:
        raise ValueError(f"{name} is required")
    return value


def positive_float_env(
    name: str,
    default: float,
    environ: Mapping[str, str] | None = None,
    *,
    blank_as_missing: bool = False,
) -> float:
    """Return one positive floating-point environment setting.

    Args:
        name: Environment variable to read and identify in validation errors.
        default: Value parsed when the environment variable is absent.
        environ: Optional environment mapping; process values are used when omitted.
        blank_as_missing: Whether a blank explicit value selects ``default``.

    Returns:
        The parsed positive floating-point value.

    Raises:
        ValueError: If the selected value is not numeric, zero, or negative.
    """

    values = os.environ if environ is None else environ
    raw_value = values.get(name, str(default))
    if blank_as_missing and not raw_value.strip():
        raw_value = str(default)
    value = float(raw_value)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def positive_int_env(
    name: str,
    default: int,
    environ: Mapping[str, str] | None = None,
    *,
    blank_as_missing: bool = False,
) -> int:
    """Return one positive integer environment setting.

    Args:
        name: Environment variable to read and identify in validation errors.
        default: Value parsed when the environment variable is absent.
        environ: Optional environment mapping; process values are used when omitted.
        blank_as_missing: Whether a blank explicit value selects ``default``.

    Returns:
        The parsed positive integer value.

    Raises:
        ValueError: If the selected value is not an integer, zero, or negative.
    """

    values = os.environ if environ is None else environ
    raw_value = values.get(name, str(default))
    if blank_as_missing and not raw_value.strip():
        raw_value = str(default)
    value = int(raw_value)
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


__all__ = ["positive_float_env", "positive_int_env", "required_text_env", "text_env"]
