"""Configure the shared vineyard-local GDD season dashboard time window."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from dashboard.thingsboard.gdd_dashboard_widgets import (
    DAY_MS,
    SEASON_END_MONTH,
    SEASON_START_MONTH,
    SEASON_YEAR,
    TIMEZONE,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import required_mapping


def configure_gdd_timewindow(configuration: dict[str, Any]) -> None:
    """Lock one generated dashboard to daily January-through-September aggregation."""

    timewindow = required_mapping(
        configuration,
        "timewindow",
        "GDD dashboard template has no timewindow",
    )
    timezone = ZoneInfo(TIMEZONE)
    visible_start = datetime(SEASON_YEAR, SEASON_START_MONTH, 1, tzinfo=timezone)
    visible_end = datetime(SEASON_YEAR, SEASON_END_MONTH + 1, 1, tzinfo=timezone)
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
            "timezone": TIMEZONE,
        }
    )


__all__ = ["configure_gdd_timewindow"]
