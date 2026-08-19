"""Define the reusable ThingsBoard year selector for the GDD dashboard."""

from __future__ import annotations

import json
from typing import Any

from dashboard.thingsboard.gdd_daily_contract import (
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
    season_bounds,
)


WIDGET_FQN = "ihv_gdd_year_selector"
WIDGET_TYPE_FULL_FQN = f"tenant.{WIDGET_FQN}"
WIDGET_NAME = "IHV GDD year selector"

TEMPLATE_HTML = """<div class="ihv-gdd-year-control">
  <label class="ihv-gdd-year-label">Season year</label>
  <select class="ihv-gdd-year-select"
          aria-label="Select growing degree day season year"></select>
</div>"""

TEMPLATE_CSS = """.ihv-gdd-year-control {
  align-items: center;
  display: flex;
  gap: 12px;
  height: 100%;
  justify-content: flex-end;
  width: 100%;
}

.ihv-gdd-year-label {
  color: var(--tb-primary-text-color, rgba(0, 0, 0, 0.76));
  font: 500 14px/20px Roboto, sans-serif;
}

.ihv-gdd-year-select {
  background: var(--tb-card-background-color, #fff);
  border: 1px solid var(--tb-divider-color, rgba(0, 0, 0, 0.18));
  border-radius: 6px;
  color: var(--tb-primary-text-color, rgba(0, 0, 0, 0.87));
  cursor: pointer;
  font: 500 14px/20px Roboto, sans-serif;
  min-width: 112px;
  padding: 8px 32px 8px 12px;
}"""

CONTROLLER_SCRIPT = """self.typeParameters = function() {
  return {
    maxDatasources: 0,
    maxDataKeys: 0,
    datasourcesOptional: true,
    dataKeysOptional: true
  };
};

self.onInit = function() {
  var settings = self.ctx.settings || {};
  var windows = Array.isArray(settings.yearWindows) ? settings.yearWindows : [];
  var select = self.ctx.$container[0].querySelector(".ihv-gdd-year-select");
  var eventName = "ihv-gdd-season-year-changed";
  self.yearSelect = select;
  self.yearChangeListener = function() {
    var selectedYear = Number(select.value);
    var selectedWindow = windows.find(function(window) {
      return window.year === selectedYear;
    });
    if (selectedWindow) {
      if (
        self.ctx.timewindowFunctions &&
        typeof self.ctx.timewindowFunctions.onUpdateTimewindow === "function"
      ) {
        self.ctx.timewindowFunctions.onUpdateTimewindow(
          selectedWindow.startTs,
          selectedWindow.endTs
        );
      } else {
        self.ctx.dashboard.onUpdateTimewindow(
          selectedWindow.startTs,
          selectedWindow.endTs
        );
      }
      window.dispatchEvent(new window.CustomEvent(eventName, {
        detail: {year: selectedYear}
      }));
    }
  };
  self.yearSyncListener = function(event) {
    if (event.detail && Number(event.detail.year)) {
      select.value = String(event.detail.year);
    }
  };
  windows.slice().reverse().forEach(function(window) {
    var option = document.createElement("option");
    option.value = String(window.year);
    option.textContent = String(window.year);
    select.appendChild(option);
  });
  var latestWindow = windows.length ? windows[windows.length - 1] : null;
  select.value = String(settings.defaultYear || (latestWindow && latestWindow.year) || "");
  select.addEventListener("change", self.yearChangeListener);
  window.addEventListener(eventName, self.yearSyncListener);
};

self.onDestroy = function() {
  if (self.yearSelect && self.yearChangeListener) {
    self.yearSelect.removeEventListener("change", self.yearChangeListener);
  }
  if (self.yearSyncListener) {
    window.removeEventListener("ihv-gdd-season-year-changed", self.yearSyncListener);
  }
};"""


def year_windows() -> list[dict[str, int]]:
    """Return exact vineyard-local January 1 through September 30 windows by year.

    Returns:
        Tracked season years and their inclusive Unix-millisecond bounds in ascending order.
    """

    windows: list[dict[str, int]] = []
    for year in range(FIRST_GDD_SEASON_YEAR, LATEST_GDD_SEASON_YEAR + 1):
        start, end = season_bounds(year)
        windows.append(
            {
                "year": year,
                "startTs": int(start.timestamp() * 1000),
                "endTs": int(end.timestamp() * 1000) - 1,
            }
        )
    return windows


def default_widget_config(*, compact: bool = False) -> dict[str, Any]:
    """Return the instance defaults shared by the widget type and dashboard."""

    return {
        "datasources": [],
        "timewindow": {"realtime": {"timewindowMs": 60_000}},
        "showTitle": False,
        "backgroundColor": "rgba(255, 255, 255, 0)" if compact else "rgb(255, 255, 255)",
        "color": "rgba(0, 0, 0, 0.87)",
        "padding": "5px 12px" if compact else "8px 12px",
        "settings": {
            "defaultYear": LATEST_GDD_SEASON_YEAR,
            "yearWindows": year_windows(),
        },
        "title": "GDD season year",
        "dropShadow": not compact,
        "enableFullscreen": False,
        "widgetStyle": {},
        "titleStyle": {"fontSize": "16px", "fontWeight": 400},
        "useDashboardTimewindow": True,
        "showLegend": False,
        "actions": {},
    }


def widget_type_payload() -> dict[str, Any]:
    """Return the idempotent tenant widget-type definition."""

    return {
        "fqn": WIDGET_FQN,
        "name": WIDGET_NAME,
        "deprecated": False,
        "description": (
            "Selects a vineyard GDD season year and updates the dashboard to that year's "
            "January 1 through September 30 window."
        ),
        "descriptor": {
            "type": "static",
            "sizeX": 24,
            "sizeY": 3,
            "resources": [],
            "templateHtml": TEMPLATE_HTML,
            "templateCss": TEMPLATE_CSS,
            "controllerScript": CONTROLLER_SCRIPT,
            "settingsSchema": "{}",
            "dataKeySettingsSchema": "{}",
            "defaultConfig": json.dumps(default_widget_config(), separators=(",", ":")),
        },
        "scada": False,
        "tags": ["date", "gdd", "time-window", "year"],
    }


def dashboard_widget(
    *,
    widget_id: str,
    row: int = 0,
    col: int = 0,
    size_x: int = 24,
    size_y: int = 3,
    compact: bool = False,
) -> dict[str, Any]:
    """Build one configured year-selector instance for a dashboard export."""

    return {
        "typeFullFqn": WIDGET_TYPE_FULL_FQN,
        "type": "static",
        "sizeX": size_x,
        "sizeY": size_y,
        "row": row,
        "col": col,
        "id": widget_id,
        "config": default_widget_config(compact=compact),
    }


__all__ = [
    "CONTROLLER_SCRIPT",
    "TEMPLATE_CSS",
    "TEMPLATE_HTML",
    "WIDGET_FQN",
    "WIDGET_NAME",
    "WIDGET_TYPE_FULL_FQN",
    "dashboard_widget",
    "default_widget_config",
    "widget_type_payload",
    "year_windows",
]
