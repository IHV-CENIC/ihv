"""Own fixed GDD history windows for dashboards and multi-year comparison widgets."""

from __future__ import annotations

from typing import Any

from sensors.thingsboard.gdd_daily_contract import (
    DAY_MS,
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
    TIMEZONE_NAME,
    season_bounds,
)
from common.io.json_helpers import required_json_container as _required_json_container


def configure_gdd_timewindow(configuration: dict[str, Any]) -> None:
    """Lock one generated dashboard to daily January-through-September aggregation.

    Args:
        configuration: Mutable ThingsBoard dashboard configuration containing a timewindow.

    Raises:
        ValueError: If the dashboard configuration has no object-shaped timewindow.
    """
    timewindow = _required_json_container(
        configuration.get("timewindow"),
        "timewindow",
        dict,
        error_message="GDD dashboard template has no timewindow",
    )
    timewindow.update(
        _fixed_history_timewindow(
            LATEST_GDD_SEASON_YEAR,
            hide_controls=False,
            aggregation={"type": "AVG", "interval": DAY_MS, "limit": 400},
        )
    )


def comparison_timewindow() -> dict[str, Any]:
    """Return the fixed subscription covering every comparison season.

    Returns:
        A ThingsBoard history timewindow from the first tracked GDD season through the latest
        tracked season, with unaggregated telemetry.
    """
    return _fixed_history_timewindow(
        FIRST_GDD_SEASON_YEAR,
        hide_controls=True,
        aggregation={"type": "NONE", "limit": 5000},
    )


def _fixed_history_timewindow(
    first_year: int,
    *,
    hide_controls: bool,
    aggregation: dict[str, Any],
) -> dict[str, Any]:
    """Build a detached GDD subscription through the latest season's last millisecond.

    Args:
        first_year: First season included in this subscription.
        hide_controls: Hide timezone and quick intervals for the comparison widget. Visible
            dashboard controls retain the explicit custom-interval disabling flags.
        aggregation: Fresh aggregation payload selected by the public operation.

    Returns:
        Common daily history/realtime fields with the selected control and aggregation policy.
    """
    start, _ = season_bounds(first_year)
    _, end = season_bounds(LATEST_GDD_SEASON_YEAR)
    interval_controls = (
        {}
        if hide_controls
        else {"disableCustomInterval": True, "disableCustomGroupInterval": True}
    )
    return {
        "hideAggregation": True,
        "hideAggInterval": True,
        "hideTimezone": hide_controls,
        "selectedTab": 1,
        "realtime": {
            "realtimeType": 0,
            "interval": DAY_MS,
            "timewindowMs": DAY_MS,
            "quickInterval": "CURRENT_DAY",
            **interval_controls,
            "hideInterval": True,
            "hideLastInterval": True,
            "hideQuickInterval": hide_controls,
        },
        "history": {
            "historyType": 1,
            "interval": DAY_MS,
            "timewindowMs": DAY_MS,
            "fixedTimewindow": {
                "startTimeMs": int(start.timestamp() * 1000),
                "endTimeMs": int(end.timestamp() * 1000) - 1,
            },
            "quickInterval": "CURRENT_DAY",
            **interval_controls,
            "hideInterval": True,
            "hideLastInterval": True,
            "hideFixedInterval": True,
            "hideQuickInterval": hide_controls,
        },
        "aggregation": aggregation,
        "timezone": TIMEZONE_NAME,
    }


__all__ = ["comparison_timewindow", "configure_gdd_timewindow"]
