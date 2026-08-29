"""Parse environment values shared by repository operational processes."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import os
from typing import TypeVar


_NumberT = TypeVar("_NumberT", int, float)


def comma_separated_env(
    name: str,
    default: Sequence[str] = (),
    environ: Mapping[str, str] | None = None,
    *,
    blank_as_missing: bool = False,
    deduplicate: bool = False,
) -> tuple[str, ...]:
    """Return trimmed nonempty items from a comma-separated environment setting.

    Args:
        name: Environment variable to read.
        default: Items selected when the environment variable is absent.
        environ: Optional environment mapping; process values are used when omitted.
        blank_as_missing: Whether a blank explicit value selects ``default``.
        deduplicate: Whether to remove repeated items while preserving their first-seen order.

    Returns:
        The normalized items.
    """

    values = os.environ if environ is None else environ
    raw_value = values.get(name, ",".join(default))
    if blank_as_missing and not raw_value.strip():
        raw_value = ",".join(default)
    items = tuple(item.strip() for item in raw_value.split(",") if item.strip())
    return tuple(dict.fromkeys(items)) if deduplicate else items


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


def required_raw_env(
    name: str,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Return one required environment setting without normalizing its value.

    This variant is for secrets, connection strings, and integrity values whose surrounding
    whitespace can be significant. Unlike :func:`required_text_env`, a whitespace-only value
    is nonempty and is therefore preserved.

    Args:
        name: Environment variable to read and identify in validation errors.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The exact nonempty setting value.

    Raises:
        ValueError: If the environment value is absent or empty.
    """

    values = os.environ if environ is None else environ
    value = values.get(name, "")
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

    return _positive_number_env(
        name,
        default,
        float,
        environ,
        blank_as_missing=blank_as_missing,
    )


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

    return _positive_number_env(
        name,
        default,
        int,
        environ,
        blank_as_missing=blank_as_missing,
    )


def _positive_number_env(
    name: str,
    default: _NumberT,
    parser: Callable[[str], _NumberT],
    environ: Mapping[str, str] | None,
    *,
    blank_as_missing: bool,
) -> _NumberT:
    """Select, parse, and validate one positive numeric environment setting."""

    values = os.environ if environ is None else environ
    raw_value = values.get(name, str(default))
    if blank_as_missing and not raw_value.strip():
        raw_value = str(default)
    value = parser(raw_value)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


__all__ = [
    "comma_separated_env",
    "positive_float_env",
    "positive_int_env",
    "required_raw_env",
    "required_text_env",
    "text_env",
]
