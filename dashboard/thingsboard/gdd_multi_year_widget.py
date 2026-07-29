"""Define the ThingsBoard multi-year cumulative GDD comparison widget."""

from __future__ import annotations

import copy
import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo


WIDGET_FQN = "ihv_gdd_multi_year_comparison"
WIDGET_TYPE_FULL_FQN = f"tenant.{WIDGET_FQN}"
WIDGET_NAME = "IHV multi-year GDD comparison"
START_YEAR = 2020
END_YEAR = 2026
TIMEZONE_NAME = "America/Los_Angeles"
TIMEZONE = ZoneInfo(TIMEZONE_NAME)
DAY_MS = 86_400_000

TEMPLATE_HTML = """<div class="ihv-gdd-comparison" role="img"
     aria-label="Cumulative growing degree day comparison by year">
  <div class="ihv-gdd-comparison-subtitle">
    Jan 1–Sep 30 · solid KSTS · dashed corrected ATMOS
  </div>
  <div class="ihv-gdd-comparison-status">Loading annual GDD series…</div>
  <svg class="ihv-gdd-comparison-chart" preserveAspectRatio="none"></svg>
  <div class="ihv-gdd-comparison-legend" aria-label="GDD series legend"></div>
</div>"""

TEMPLATE_CSS = """.ihv-gdd-comparison {
  color: var(--tb-primary-text-color, rgba(0, 0, 0, 0.87));
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  width: 100%;
}

.ihv-gdd-comparison-subtitle {
  color: var(--tb-secondary-text-color, rgba(0, 0, 0, 0.58));
  flex: 0 0 auto;
  font: 400 12px/18px Roboto, sans-serif;
  padding: 0 4px 4px;
}

.ihv-gdd-comparison-status {
  align-items: center;
  color: var(--tb-secondary-text-color, rgba(0, 0, 0, 0.58));
  display: flex;
  flex: 1 1 auto;
  font: 400 14px/20px Roboto, sans-serif;
  justify-content: center;
}

.ihv-gdd-comparison-chart {
  display: none;
  flex: 1 1 auto;
  min-height: 220px;
  overflow: visible;
  width: 100%;
}

.ihv-gdd-comparison-legend {
  display: none;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 6px 14px;
  padding: 5px 8px 0 58px;
}

.ihv-gdd-comparison-legend-item {
  align-items: center;
  display: inline-flex;
  font: 400 11px/16px Roboto, sans-serif;
  gap: 5px;
  white-space: nowrap;
}

.ihv-gdd-comparison-swatch {
  border-top: 3px solid;
  display: inline-block;
  width: 18px;
}

.ihv-gdd-comparison-swatch-atmos {
  border-top-style: dashed;
}"""

CONTROLLER_SCRIPT = """self.typeParameters = function() {
  return {
    maxDatasources: 2,
    maxDataKeys: 1,
    datasourcesOptional: false,
    dataKeysOptional: false
  };
};

self.onInit = function() {
  var root = self.ctx.$container[0].querySelector(".ihv-gdd-comparison");
  self.chartElement = root.querySelector(".ihv-gdd-comparison-chart");
  self.legendElement = root.querySelector(".ihv-gdd-comparison-legend");
  self.statusElement = root.querySelector(".ihv-gdd-comparison-status");
};

self.renderComparison = function() {
  var settings = self.ctx.settings || {};
  var startYear = Number(settings.startYear || 2020);
  var endYear = Number(settings.endYear || 2026);
  var atmosYears = Array.isArray(settings.atmosYears) ? settings.atmosYears : [];
  var colors = settings.yearColors || {};
  var formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/Los_Angeles",
    year: "numeric",
    month: "numeric",
    day: "numeric"
  });
  var anchorStart = Date.UTC(2024, 0, 1);
  var dayMs = 86400000;

  function localParts(timestamp) {
    var parts = formatter.formatToParts(new Date(Number(timestamp)));
    var result = {};
    parts.forEach(function(part) {
      if (part.type === "year" || part.type === "month" || part.type === "day") {
        result[part.type] = Number(part.value);
      }
    });
    return result;
  }

  function seasonDay(month, day) {
    return Math.round((Date.UTC(2024, month - 1, day) - anchorStart) / dayMs);
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  var grouped = {};
  (self.ctx.data || []).forEach(function(entry) {
    var label = String(entry.dataKey && entry.dataKey.label || "").toLowerCase();
    var source = label.indexOf("atmos") >= 0 ? "ATMOS" : "KSTS";
    (entry.data || []).forEach(function(point) {
      var parts = localParts(point[0]);
      var value = Number(point[1]);
      if (
        !isFinite(value) ||
        parts.year < startYear ||
        parts.year > endYear ||
        parts.month < 1 ||
        parts.month > 9 ||
        (source === "ATMOS" && atmosYears.indexOf(parts.year) < 0)
      ) {
        return;
      }
      var key = String(parts.year) + "-" + source;
      if (!grouped[key]) {
        grouped[key] = {
          year: parts.year,
          source: source,
          color: colors[String(parts.year)] || "#607d8b",
          points: []
        };
      }
      grouped[key].points.push([seasonDay(parts.month, parts.day), value]);
    });
  });

  var series = Object.keys(grouped).map(function(key) {
    grouped[key].points.sort(function(left, right) {
      return left[0] - right[0];
    });
    return grouped[key];
  }).filter(function(item) {
    return item.points.length > 0;
  }).sort(function(left, right) {
    return left.year - right.year || (left.source === "KSTS" ? -1 : 1);
  });

  if (!series.length) {
    self.statusElement.textContent = "No annual GDD data is available.";
    self.statusElement.style.display = "flex";
    self.chartElement.style.display = "none";
    self.legendElement.style.display = "none";
    return;
  }

  var width = 1000;
  var height = 420;
  var left = 64;
  var right = 20;
  var top = 16;
  var bottom = 42;
  var plotWidth = width - left - right;
  var plotHeight = height - top - bottom;
  var maxDay = seasonDay(9, 30);
  var maximum = 0;
  series.forEach(function(item) {
    item.points.forEach(function(point) {
      maximum = Math.max(maximum, point[1]);
    });
  });
  var yMaximum = Math.max(500, Math.ceil(maximum / 500) * 500);

  function x(day) {
    return left + (day / maxDay) * plotWidth;
  }

  function y(value) {
    return top + plotHeight - (value / yMaximum) * plotHeight;
  }

  var svg = [
    '<g fill="none" stroke="currentColor" stroke-opacity="0.16" stroke-width="1">'
  ];
  for (var tick = 0; tick <= 4; tick += 1) {
    var tickValue = yMaximum * tick / 4;
    var tickY = y(tickValue);
    svg.push('<line x1="' + left + '" y1="' + tickY + '" x2="' +
      (width - right) + '" y2="' + tickY + '"></line>');
  }
  var monthTicks = [
    [1, 1, "Jan"],
    [3, 1, "Mar"],
    [5, 1, "May"],
    [7, 1, "Jul"],
    [9, 1, "Sep"],
    [9, 30, "Sep 30"]
  ];
  monthTicks.forEach(function(item) {
    var tickX = x(seasonDay(item[0], item[1]));
    svg.push('<line x1="' + tickX + '" y1="' + top + '" x2="' + tickX +
      '" y2="' + (height - bottom) + '"></line>');
  });
  svg.push("</g>");

  svg.push('<g fill="currentColor" fill-opacity="0.68" ' +
    'font-family="Roboto, sans-serif" font-size="12">');
  for (var labelTick = 0; labelTick <= 4; labelTick += 1) {
    var labelValue = yMaximum * labelTick / 4;
    svg.push('<text x="' + (left - 10) + '" y="' + (y(labelValue) + 4) +
      '" text-anchor="end">' + Math.round(labelValue) + "</text>");
  }
  monthTicks.forEach(function(item, index) {
    var anchor = index === monthTicks.length - 1 ? "end" : "middle";
    svg.push('<text x="' + x(seasonDay(item[0], item[1])) + '" y="' +
      (height - 14) + '" text-anchor="' + anchor + '">' +
      escapeHtml(item[2]) + "</text>");
  });
  svg.push('<text x="15" y="' + (top + plotHeight / 2) +
    '" text-anchor="middle" transform="rotate(-90 15 ' +
    (top + plotHeight / 2) + ')">Cumulative GDD (°F-day)</text>');
  svg.push("</g>");

  series.forEach(function(item) {
    var points = item.points.map(function(point) {
      return x(point[0]).toFixed(2) + "," + y(point[1]).toFixed(2);
    }).join(" ");
    var dash = item.source === "ATMOS" ? ' stroke-dasharray="9 6"' : "";
    var widthValue = item.source === "ATMOS" ? 3 : 2;
    svg.push('<polyline points="' + points + '" fill="none" stroke="' +
      escapeHtml(item.color) + '" stroke-width="' + widthValue +
      '" stroke-linejoin="round" stroke-linecap="round"' + dash + "></polyline>");
  });

  self.chartElement.setAttribute("viewBox", "0 0 " + width + " " + height);
  self.chartElement.setAttribute(
    "aria-label",
    series.map(function(item) {
      return item.year + " " + item.source;
    }).join(", ")
  );
  self.chartElement.innerHTML = svg.join("");
  self.legendElement.innerHTML = series.map(function(item) {
    var atmosClass = item.source === "ATMOS" ? " ihv-gdd-comparison-swatch-atmos" : "";
    return '<span class="ihv-gdd-comparison-legend-item"><span class="' +
      "ihv-gdd-comparison-swatch" + atmosClass + '" style="border-color:' +
      escapeHtml(item.color) + '"></span>' + item.year + " " + item.source + "</span>";
  }).join("");
  self.statusElement.style.display = "none";
  self.chartElement.style.display = "block";
  self.legendElement.style.display = "flex";
};

self.onDataUpdated = function() {
  self.renderComparison();
};

self.onResize = function() {
  if (self.chartElement && self.ctx.data) {
    self.renderComparison();
  }
};

self.onDestroy = function() {
  self.chartElement = null;
  self.legendElement = null;
  self.statusElement = null;
};"""


def comparison_timewindow() -> dict[str, Any]:
    """Return the fixed history subscription needed to compare all available years."""

    start = datetime(START_YEAR, 1, 1, tzinfo=TIMEZONE)
    end = datetime(END_YEAR, 10, 1, tzinfo=TIMEZONE)
    return {
        "hideAggregation": True,
        "hideAggInterval": True,
        "hideTimezone": True,
        "selectedTab": 1,
        "realtime": {
            "realtimeType": 0,
            "interval": DAY_MS,
            "timewindowMs": DAY_MS,
            "quickInterval": "CURRENT_DAY",
            "hideInterval": True,
            "hideLastInterval": True,
            "hideQuickInterval": True,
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
            "hideInterval": True,
            "hideLastInterval": True,
            "hideFixedInterval": True,
            "hideQuickInterval": True,
        },
        "aggregation": {
            "type": "NONE",
            "limit": 5000,
        },
        "timezone": TIMEZONE_NAME,
    }


def default_widget_config(
    *,
    datasources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return the shared custom-widget configuration."""

    return {
        "datasources": copy.deepcopy(datasources or []),
        "timewindow": comparison_timewindow(),
        "showTitle": True,
        "backgroundColor": "rgba(0, 0, 0, 0)",
        "color": "rgba(0, 0, 0, 0.87)",
        "padding": "12px",
        "settings": {
            "startYear": START_YEAR,
            "endYear": END_YEAR,
            "atmosYears": [2026],
            "yearColors": {
                "2020": "#8e24aa",
                "2021": "#3949ab",
                "2022": "#00897b",
                "2023": "#7cb342",
                "2024": "#f9a825",
                "2025": "#ef6c00",
                "2026": "#1565c0",
            },
        },
        "title": "Multi-year Cumulative GDD Comparison",
        "dropShadow": True,
        "enableFullscreen": True,
        "widgetStyle": {},
        "titleStyle": {"fontSize": "16px", "fontWeight": 400},
        "useDashboardTimewindow": False,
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
            "Overlays January 1 through September 30 cumulative KSTS GDD for every "
            "available year and corrected ATMOS GDD where vineyard data exists."
        ),
        "descriptor": {
            "type": "timeseries",
            "sizeX": 24,
            "sizeY": 13,
            "resources": [],
            "templateHtml": TEMPLATE_HTML,
            "templateCss": TEMPLATE_CSS,
            "controllerScript": CONTROLLER_SCRIPT,
            "settingsSchema": "{}",
            "dataKeySettingsSchema": "{}",
            "defaultConfig": json.dumps(default_widget_config(), separators=(",", ":")),
        },
        "scada": False,
        "tags": ["gdd", "comparison", "timeseries", "year"],
    }


def dashboard_widget(
    *,
    widget_id: str,
    datasources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build one configured multi-year comparison widget."""

    return {
        "typeFullFqn": WIDGET_TYPE_FULL_FQN,
        "type": "timeseries",
        "sizeX": 24,
        "sizeY": 13,
        "row": 27,
        "col": 0,
        "id": widget_id,
        "config": default_widget_config(datasources=datasources),
    }


__all__ = [
    "CONTROLLER_SCRIPT",
    "END_YEAR",
    "START_YEAR",
    "TEMPLATE_CSS",
    "TEMPLATE_HTML",
    "WIDGET_FQN",
    "WIDGET_NAME",
    "WIDGET_TYPE_FULL_FQN",
    "comparison_timewindow",
    "dashboard_widget",
    "default_widget_config",
    "widget_type_payload",
]
