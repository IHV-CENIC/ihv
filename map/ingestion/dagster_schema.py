"""Build shared Dagster schema and runtime configuration for map-ingestion assets.

The helpers keep asset declarations concise by pairing defaults with their Dagster field types
and by applying one defaults-first runtime override contract. Dagster is imported lazily so
modules that only merge runtime values remain usable where Dagster is optional.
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


def runtime_config_from_defaults(
    defaults: Mapping[str, Any],
    op_config: Mapping[str, Any],
    **final_overrides: Any,
) -> dict[str, Any]:
    """Merge one asset's defaults, Dagster op config, and explicit final overrides.

    The input mappings are copied. Dagster-supplied values replace source defaults, and
    explicit keyword overrides replace both when a downstream stage propagates durable values.

    Args:
        defaults: Complete source defaults for the asset or operation.
        op_config: Runtime values supplied through the Dagster execution context.
        final_overrides: Values that must take precedence over both preceding mappings.

    Returns:
        Independent runtime configuration with stable precedence.
    """

    return {
        **defaults,
        **dict(op_config),
        **final_overrides,
    }


__all__ = ["config_schema_from_defaults", "runtime_config_from_defaults"]
