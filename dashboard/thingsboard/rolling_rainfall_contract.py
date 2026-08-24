"""Declare ThingsBoard rolling-rainfall fields and their capacity contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.gdd_daily_contract import ATMOS41_DEVICE_ID, DAY_MS


SOURCE_KEY = "atmos41Precipitation"
TBEL_CF_CONTEXT_SIZE = 32
TBEL_ROLLING_ARGUMENT_OVERHEAD = 12
TBEL_ROLLING_POINT_SIZE = 32


@dataclass(frozen=True)
class RollingRainfallSpec:
    """Declare one persisted rolling-rainfall total."""

    calculated_field_name: str
    output_key: str
    rolling_window_ms: int
    rolling_point_limit: int

    @property
    def expression(self) -> str:
        """Return the source-timestamped TBEL sum expression for this output key."""

        return (
            'return {"ts": ctx.latestTs, "values": {'
            f'"{self.output_key}": rainfall.sum()'
            "}};"
        )


ROLLING_RAINFALL_SPECS = (
    RollingRainfallSpec(
        calculated_field_name="ATMOS 41 rolling 24-hour rainfall",
        output_key="rainfallRolling24h",
        rolling_window_ms=DAY_MS,
        rolling_point_limit=4_000,
    ),
    RollingRainfallSpec(
        calculated_field_name="ATMOS 41 rolling 10-day rainfall",
        output_key="rainfallRolling10d",
        rolling_window_ms=10 * DAY_MS,
        rolling_point_limit=40_000,
    ),
)
REQUIRED_TENANT_ROLLING_POINT_CAPACITY = max(
    spec.rolling_point_limit for spec in ROLLING_RAINFALL_SPECS
)
REQUIRED_TENANT_STATE_SIZE_KB = 1_024
REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE = (
    TBEL_CF_CONTEXT_SIZE
    + TBEL_ROLLING_ARGUMENT_OVERHEAD
    + REQUIRED_TENANT_ROLLING_POINT_CAPACITY * TBEL_ROLLING_POINT_SIZE
)


def desired_calculated_field(spec: RollingRainfallSpec) -> dict[str, Any]:
    """Return one canonical ThingsBoard 4.3 calculated-field payload."""

    return {
        "entityId": {"entityType": "DEVICE", "id": ATMOS41_DEVICE_ID},
        "type": "SCRIPT",
        "name": spec.calculated_field_name,
        "configuration": {
            "type": "SCRIPT",
            "arguments": {
                "rainfall": {
                    "refEntityKey": {
                        "key": SOURCE_KEY,
                        "type": "TS_ROLLING",
                    },
                    "limit": spec.rolling_point_limit,
                    "timeWindow": spec.rolling_window_ms,
                }
            },
            "expression": spec.expression,
            "output": {
                "type": "TIME_SERIES",
                "strategy": {
                    "type": "IMMEDIATE",
                    "ttl": 0,
                    "saveTimeSeries": True,
                    "saveLatest": True,
                    "sendWsUpdate": True,
                    "processCfs": True,
                },
            },
        },
    }


def desired_calculated_fields() -> tuple[dict[str, Any], ...]:
    """Return both canonical rolling-rainfall field payloads in duration order."""

    return tuple(desired_calculated_field(spec) for spec in ROLLING_RAINFALL_SPECS)


__all__ = [
    "REQUIRED_TBEL_MAX_TOTAL_ARGS_SIZE",
    "REQUIRED_TENANT_ROLLING_POINT_CAPACITY",
    "REQUIRED_TENANT_STATE_SIZE_KB",
    "ROLLING_RAINFALL_SPECS",
    "SOURCE_KEY",
    "RollingRainfallSpec",
    "desired_calculated_field",
    "desired_calculated_fields",
]
