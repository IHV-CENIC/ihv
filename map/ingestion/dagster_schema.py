"""Build shared Dagster config schemas for map ingestion assets.

The helper in this module keeps asset declarations concise by pairing each
default config value with the Dagster type object used for that field. Dagster
is imported lazily so modules that only inspect non-Dagster helpers can still be
loaded in environments where Dagster is optional.
"""

from __future__ import annotations

from typing import Any, Mapping


def config_schema_from_defaults(
    defaults: Mapping[str, Any],
    field_types: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a Dagster config schema from default values and field types.

    Args:
        defaults: Mapping of config field names to default values.
        field_types: Mapping of config field names to Dagster config type
            objects, such as ``String``, ``Int``, or ``Bool``.

    Returns:
        Mapping of field names to Dagster ``Field`` instances with default
        values copied from ``defaults``.

    Raises:
        ImportError: If Dagster is not installed when the helper is called.
        KeyError: If ``field_types`` includes a name that is absent from
            ``defaults``.
    """

    from dagster import Field  # type: ignore[import-not-found]

    return {
        name: Field(kind, default_value=defaults[name]) for name, kind in field_types.items()
    }
