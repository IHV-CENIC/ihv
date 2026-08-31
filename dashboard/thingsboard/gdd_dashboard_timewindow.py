"""Configure the shared vineyard-local GDD season dashboard time window."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.gdd_daily_contract import (
    DAY_MS,
    LATEST_GDD_SEASON_YEAR,
    TIMEZONE_NAME,
    season_bounds,
)
from scripts.json_helpers import required_json_container as _required_json_container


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
    visible_start, visible_end = season_bounds(LATEST_GDD_SEASON_YEAR)
    timewindow.update(
        {
            "hideAggregation": True,
            "hideAggInterval": True,
            "hideTimezone": False,
            "selectedTab": 1,
            "realtime": {
                "realtimeType": 0,
                "interval": DAY_MS,
                "timewindowMs": DAY_MS,
                "quickInterval": "CURRENT_DAY",
                "disableCustomInterval": True,
                "disableCustomGroupInterval": True,
                "hideInterval": True,
                "hideLastInterval": True,
                "hideQuickInterval": False,
            },
            "history": {
                "historyType": 1,
                "interval": DAY_MS,
                "timewindowMs": DAY_MS,
                "fixedTimewindow": {
                    "startTimeMs": int(visible_start.timestamp() * 1000),
                    "endTimeMs": int(visible_end.timestamp() * 1000) - 1,
                },
                "quickInterval": "CURRENT_DAY",
                "disableCustomInterval": True,
                "disableCustomGroupInterval": True,
                "hideInterval": True,
                "hideLastInterval": True,
                "hideFixedInterval": True,
                "hideQuickInterval": False,
            },
            "aggregation": {
                "type": "AVG",
                "interval": DAY_MS,
                "limit": 400,
            },
            "timezone": TIMEZONE_NAME,
        }
    )


__all__ = ["configure_gdd_timewindow"]
