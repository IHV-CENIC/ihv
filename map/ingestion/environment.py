"""Read process-environment settings shared by map-ingestion runtime owners.

Dagster run configuration, guarded S3 clients, and standalone previews consume these
normalizers directly so parsing policy does not drift between runtime entrypoints.
"""

from __future__ import annotations

import os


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


__all__ = ["bool_env", "int_env", "positive_int_env", "store_root_default"]
