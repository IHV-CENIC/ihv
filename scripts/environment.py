"""Parse environment values shared by repository operational processes."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import os
from typing import TypeVar


_NumberT = TypeVar("_NumberT", int, float)
TRUTHY_ENV_VALUES = {"1", "true", "yes", "on"}
FALSY_ENV_VALUES = {"0", "false", "no", "off"}


def parse_bool(raw_value: str | None, *, default: bool) -> bool:
    """Parse a raw boolean-like environment value.

    Args:
        raw_value: Raw value to interpret. Missing and unrecognized values select ``default``.
        default: Value returned for missing or unrecognized input.

    Returns:
        ``True`` for repository truthy tokens, ``False`` for falsy tokens, or ``default`` when
        the normalized input matches neither set.
    """

    normalized = (raw_value or "").strip().lower()
    if normalized in TRUTHY_ENV_VALUES:
        return True
    if normalized in FALSY_ENV_VALUES:
        return False
    return default


def parse_int(
    raw_value: str | None,
    *,
    default: int,
    allow_float: bool = False,
) -> int:
    """Parse a raw integer-like environment value.

    Args:
        raw_value: Raw value to parse.
        default: Value returned when ``raw_value`` is missing.
        allow_float: Whether to accept float-like input and truncate it through ``int()``.

    Returns:
        The parsed integer, or ``default`` when the value is missing.

    Raises:
        ValueError: If an explicit value is not integer-like.
        OverflowError: If float conversion succeeds but cannot be converted to an integer.
    """

    if raw_value is None:
        return default
    return int(float(raw_value)) if allow_float else int(raw_value)


def parse_float(raw_value: str | None, *, default: float) -> float:
    """Parse a raw floating-point environment value.

    Args:
        raw_value: Raw value to parse.
        default: Value returned when ``raw_value`` is missing.

    Returns:
        The parsed floating-point value, or ``default`` when the value is missing.

    Raises:
        ValueError: If an explicit value is not numeric.
    """

    if raw_value is None:
        return default
    return float(raw_value)


def parse_csv(
    raw_value: str | None,
    *,
    deduplicate: bool = False,
) -> tuple[str, ...]:
    """Parse a raw comma-separated value into stripped nonempty items.

    Args:
        raw_value: Raw comma-separated text.
        deduplicate: Whether to remove repeated items in first-seen order.

    Returns:
        Normalized items, or an empty tuple for missing or blank input.
    """

    items = tuple(item.strip() for item in (raw_value or "").split(",") if item.strip())
    return tuple(dict.fromkeys(items)) if deduplicate else items


def parse_positive_int(raw_value: str | None) -> int | None:
    """Parse a raw positive integer while treating other input as absent.

    Args:
        raw_value: Raw value to parse.

    Returns:
        The positive integer when the stripped input contains only digits; otherwise ``None``.
    """

    stripped = (raw_value or "").strip()
    if stripped.isdigit():
        parsed = int(stripped)
        if parsed > 0:
            return parsed
    return None


def parse_csv_ints(raw_value: str | None) -> tuple[int, ...] | None:
    """Parse digit-only items from a raw comma-separated integer list.

    Args:
        raw_value: Raw comma-separated text.

    Returns:
        Parsed integer items, or ``None`` when no valid items remain.
    """

    parsed = tuple(int(item) for item in parse_csv(raw_value) if item.isdigit())
    return parsed or None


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
    return parse_csv(raw_value, deduplicate=deduplicate)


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
    return parse_bool(value, default=False)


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
    return parse_int(value, default=default)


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
    try:
        value = parse_int(values.get(name), default=default)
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
