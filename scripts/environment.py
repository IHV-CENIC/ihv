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


def bool_env(
    name: str,
    default: bool = False,
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Return an environment flag using the repository truthy-value contract.

    An absent setting selects ``default``. Any explicit value other than ``1``, ``true``,
    ``yes``, or ``on`` after whitespace and case normalization is false, including a blank
    value.

    Args:
        name: Environment variable to read.
        default: Value returned when the variable is absent.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The selected boolean value.
    """

    values = os.environ if environ is None else environ
    value = values.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def int_env(
    name: str,
    default: int,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Return an integer environment setting with blank-as-missing selection.

    Args:
        name: Environment variable to read.
        default: Value returned when the variable is absent or blank.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The parsed integer or the supplied default.

    Raises:
        ValueError: If a nonblank environment value is not an integer.
    """

    values = os.environ if environ is None else environ
    value = values.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def bounded_int_env(
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
    environ: Mapping[str, str] | None = None,
    error_type: type[Exception] = ValueError,
) -> int:
    """Return an integer environment setting inside an inclusive bound.

    Args:
        name: Environment variable to read and identify in errors.
        default: Value parsed when the variable is absent.
        minimum: Inclusive minimum accepted value.
        maximum: Inclusive maximum accepted value.
        environ: Optional environment mapping; process values are used when omitted.
        error_type: Exception class raised for parsing or range failures.

    Returns:
        The validated integer value.

    Raises:
        Exception: ``error_type`` when the selected value is not an integer or is outside the
            requested range.
    """

    values = os.environ if environ is None else environ
    raw_value = values.get(name, str(default)).strip()
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise error_type(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise error_type(f"{name} must be between {minimum} and {maximum}")
    return value


def required_text_env(
    name: str,
    default: str = "",
    environ: Mapping[str, str] | None = None,
    *,
    error_type: type[Exception] = ValueError,
) -> str:
    """Return one required environment setting after default selection.

    Args:
        name: Environment variable to read and identify in validation errors.
        default: Value selected when the environment variable is absent or blank.
        environ: Optional environment mapping; process values are used when omitted.
        error_type: Exception class raised when the selected setting is empty.

    Returns:
        The selected nonempty setting.

    Raises:
        Exception: ``error_type`` if both the environment value and default are empty.
    """

    value = text_env(name, default, environ)
    if not value:
        raise error_type(f"{name} is required")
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
    invalid_as_default: bool = False,
) -> int:
    """Return one positive integer environment setting.

    Args:
        name: Environment variable to read and identify in validation errors.
        default: Value parsed when the environment variable is absent.
        environ: Optional environment mapping; process values are used when omitted.
        blank_as_missing: Whether a blank explicit value selects ``default``.
        invalid_as_default: Whether malformed, zero, or negative values select ``default``
            instead of raising.

    Returns:
        The parsed positive integer value.

    Raises:
        ValueError: If the selected value is not a positive integer and
            ``invalid_as_default`` is false.
    """

    try:
        return _positive_number_env(
            name,
            default,
            int,
            environ,
            blank_as_missing=blank_as_missing,
        )
    except ValueError:
        if invalid_as_default:
            return default
        raise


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
    "bool_env",
    "bounded_int_env",
    "comma_separated_env",
    "int_env",
    "positive_float_env",
    "positive_int_env",
    "required_raw_env",
    "required_text_env",
    "text_env",
]
