"""Read process-environment settings shared by map runtime owners.

Dagster configuration, guarded S3 clients, Field Capture services, and standalone previews
consume these normalizers directly so parsing policy does not drift between runtime
entrypoints.
"""

from __future__ import annotations

from collections.abc import Mapping
import os
from typing import TypeVar


_ErrorT = TypeVar("_ErrorT", bound=Exception)


def store_root_default() -> str:
    """Return the configured map-ingestion catalog root.

    Returns:
        ``MAP_INGESTION_STORE_ROOT`` when set, otherwise the local catalog path.
    """

    return os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")


def bool_env(name: str, default: bool = False) -> bool:
    """Return an environment flag using the map-ingestion truthy-value contract.

    Args:
        name: Environment variable to read.
        default: Value returned when the variable is absent.

    Returns:
        ``True`` for ``1``, ``true``, ``yes``, or ``on`` after whitespace and case
        normalization; otherwise ``False`` or the supplied default.
    """

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def int_env(name: str, default: int) -> int:
    """Return an integer environment setting.

    Args:
        name: Environment variable to read.
        default: Value returned when the variable is absent or blank.

    Returns:
        The parsed integer or the supplied default.

    Raises:
        ValueError: If a nonblank environment value is not an integer.
    """

    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def positive_int_env(name: str, default: int) -> int:
    """Return a positive integer environment setting with a safe fallback.

    Guarded S3 client settings use fallback semantics so malformed timeout, retry, or
    connection-pool overrides cannot remove their bounded defaults.

    Args:
        name: Environment variable to read.
        default: Value returned for absent, malformed, zero, or negative input.

    Returns:
        A parsed positive integer or the supplied default.
    """

    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


def bounded_int(
    values: Mapping[str, str],
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
    error_type: type[_ErrorT] = ValueError,
) -> int:
    """Read one integer setting and reject values outside an inclusive bound.

    Invalid values raise ``error_type`` with stable messages so runtime owners can share the
    parsing policy while retaining their public configuration exception.

    Args:
        values: Environment-like mapping that supplies the raw setting.
        name: Environment variable name used in errors.
        default: Value used when the setting is absent.
        minimum: Inclusive minimum accepted value.
        maximum: Inclusive maximum accepted value.
        error_type: Exception class raised when parsing or range validation fails.

    Returns:
        Validated integer setting.
    """

    raw = values.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise error_type(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise error_type(f"{name} must be between {minimum} and {maximum}")
    return value


def required_text(
    values: Mapping[str, str],
    name: str,
    *,
    error_type: type[_ErrorT] = ValueError,
) -> str:
    """Read one required non-empty text setting from an environment-like mapping.

    Args:
        values: Environment-like mapping that supplies the raw setting.
        name: Environment variable name used in errors.
        error_type: Exception class raised when the setting is absent or blank.

    Returns:
        The stripped non-empty setting value.

    Raises:
        Exception: ``error_type`` when the setting is absent or blank.
    """

    value = values.get(name, "").strip()
    if not value:
        raise error_type(f"{name} is required")
    return value


__all__ = [
    "bool_env",
    "bounded_int",
    "int_env",
    "positive_int_env",
    "required_text",
    "store_root_default",
]
