"""Regression coverage for the multi-year GDD comparison widget."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import sensors.dashboard.thingsboard.gdd.multi_year_controller as controller_owner
import sensors.dashboard.thingsboard.gdd.multi_year_series as series_owner
import sensors.dashboard.thingsboard.gdd.multi_year_template as template_owner
import sensors.dashboard.thingsboard.gdd.multi_year_widget as widget_owner
from sensors.thingsboard.gdd.daily_contract import (
    ATMOS_GDD_SEASON_YEARS,
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
    TIMEZONE_NAME,
    season_bounds,
)
from sensors.dashboard.thingsboard.gdd.multi_year_controller import CONTROLLER_SCRIPT
from sensors.dashboard.thingsboard.gdd.multi_year_series import SERIES_SCRIPT
from sensors.dashboard.thingsboard.gdd.multi_year_template import (
    TEMPLATE_CSS,
    TEMPLATE_HTML,
)
from sensors.dashboard.thingsboard.gdd.dashboard_timewindow import comparison_timewindow
from sensors.dashboard.thingsboard.gdd.multi_year_widget import (
    WIDGET_FQN,
    WIDGET_NAME,
    WIDGET_TYPE_DEFINITION,
    WIDGET_TYPE_FULL_FQN,
    dashboard_widget,
    default_widget_config,
)
from sensors.dashboard.thingsboard.widget_type_payloads import build_widget_type_payload


def test_comparison_timewindow_covers_all_seasons_and_excludes_october_first() -> None:
    """Keep the independent subscription fixed across every comparison season."""

    expected_start, _ = season_bounds(FIRST_GDD_SEASON_YEAR)
    _, expected_end = season_bounds(LATEST_GDD_SEASON_YEAR)
    timewindow = comparison_timewindow()

    assert timewindow["history"]["fixedTimewindow"] == {
        "startTimeMs": int(expected_start.timestamp() * 1000),
        "endTimeMs": int(expected_end.timestamp() * 1000) - 1,
    }
    assert timewindow["aggregation"] == {"type": "NONE", "limit": 5000}
    assert timewindow["timezone"] == TIMEZONE_NAME


def test_widget_type_and_dashboard_instance_use_a_fixed_timeseries_subscription() -> None:
    """Keep the custom chart independent from the selected dashboard year."""

    payload = build_widget_type_payload(WIDGET_TYPE_DEFINITION)
    assert payload["fqn"] == WIDGET_FQN
    assert payload["name"] == WIDGET_NAME
    assert payload["deprecated"] is False
    assert payload["description"] == (
        "Overlays January 1 through September 30 cumulative KSTS GDD for every "
        "available year and corrected ATMOS GDD where vineyard data exists."
    )
    assert payload["descriptor"]["type"] == "timeseries"
    assert payload["descriptor"]["sizeX"] == 24
    assert payload["descriptor"]["sizeY"] == 13
    assert payload["descriptor"]["resources"] == []
    assert payload["descriptor"]["templateHtml"] == TEMPLATE_HTML
    assert payload["descriptor"]["templateCss"] == TEMPLATE_CSS
    assert payload["descriptor"]["controllerScript"] == CONTROLLER_SCRIPT
    assert payload["descriptor"]["settingsSchema"] == "{}"
    assert payload["descriptor"]["dataKeySettingsSchema"] == "{}"
    assert json.loads(payload["descriptor"]["defaultConfig"]) == default_widget_config()
    assert payload["scada"] is False
    assert payload["tags"] == ["gdd", "comparison", "timeseries", "year"]

    datasources = [{"name": "KSTS"}, {"name": "ATMOS 41"}]
    widget = dashboard_widget(widget_id="comparison", datasources=datasources)
    assert widget["typeFullFqn"] == WIDGET_TYPE_FULL_FQN
    assert widget["type"] == "timeseries"
    assert widget["config"]["datasources"] == datasources
    assert widget["config"]["useDashboardTimewindow"] is False
    assert widget["config"]["settings"]["atmosYears"] == list(ATMOS_GDD_SEASON_YEARS)


def test_widget_owner_consumes_direct_assets_without_reexporting_them() -> None:
    """Keep normalization, presentation, and controller content on direct owners."""

    source = Path(widget_owner.__file__).read_text(encoding="utf-8")
    controller_source = Path(controller_owner.__file__).read_text(encoding="utf-8")
    series_source = Path(series_owner.__file__).read_text(encoding="utf-8")
    retired_renderer = Path(widget_owner.__file__).with_name("gdd_multi_year_renderer.py")

    assert "gdd.multi_year_controller import" in source
    assert "gdd.multi_year_template import" in source
    assert "gdd.multi_year_series import" in controller_source
    assert "gdd_multi_year_renderer" not in source
    assert "self.renderComparison" not in source
    assert controller_owner.__all__ == ["CONTROLLER_SCRIPT"]
    assert series_owner.__all__ == ["SERIES_SCRIPT"]
    assert template_owner.__all__ == ["TEMPLATE_CSS", "TEMPLATE_HTML"]
    for asset_name in [
        *controller_owner.__all__,
        *series_owner.__all__,
        *template_owner.__all__,
    ]:
        assert asset_name not in widget_owner.__dict__
    assert "Intl.DateTimeFormat" not in controller_source
    assert "Intl.DateTimeFormat" in series_source
    assert "SERIES_SCRIPT as _SERIES_SCRIPT" in controller_source
    assert "SERIES_SCRIPT" not in controller_owner.__dict__
    assert not hasattr(widget_owner, "widget_type_payload")
    assert not retired_renderer.exists()


def test_series_owner_normalizes_vineyard_dates_and_filters_source_years() -> None:
    """Project supported KSTS and ATMOS points onto one stable month/day axis."""

    runner = r"""
const script = process.argv[1];
const self = {};
new Function("self", script)(self);
function point(iso, value) { return [Date.parse(iso), value]; }
const normalized = self.buildComparisonSeries(
  [
    {
      dataKey: {label: "KSTS cumulative GDD"},
      data: [
        point("2020-09-30T19:00:00Z", 3000),
        point("2020-01-01T20:00:00Z", 0),
        point("2026-10-01T19:00:00Z", 4000),
        point("2026-07-19T19:00:00Z", "invalid")
      ]
    },
    {
      dataKey: {label: "Corrected ATMOS cumulative GDD"},
      data: [
        point("2025-07-28T19:00:00Z", 1700),
        point("2026-07-28T19:00:00Z", 1639)
      ]
    }
  ],
  {
    startYear: 2020,
    endYear: 2026,
    atmosYears: [2026],
    yearColors: {"2020": "#111111", "2026": "#666666"}
  }
);
console.log(JSON.stringify(normalized));
"""
    result = subprocess.run(
        ["node", "--input-type=commonjs", "--eval", runner, SERIES_SCRIPT],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)

    assert payload["maxDay"] == 273
    assert payload["monthTicks"] == [
        [0, "Jan"],
        [60, "Mar"],
        [121, "May"],
        [182, "Jul"],
        [244, "Sep"],
        [273, "Sep 30"],
    ]
    assert [item["key"] for item in payload["series"]] == ["2020-KSTS", "2026-ATMOS"]
    assert payload["series"][0] == {
        "key": "2020-KSTS",
        "year": 2020,
        "source": "KSTS",
        "color": "#111111",
        "points": [[0, 0], [273, 3000]],
    }
    assert payload["series"][1]["points"] == [[209, 1639]]


def test_controller_overlays_each_ksts_year_and_only_available_atmos_years() -> None:
    """Render normalized month/day lines and suppress ATMOS-only gap-filled years."""

    runner = r"""
const controller = process.argv[1];
function childElement(className, key) {
  const classes = new Set(className.split(/\s+/).filter(Boolean));
  const listeners = {};
  return {
    key,
    classList: {
      toggle(name, active) { active ? classes.add(name) : classes.delete(name); },
      remove(name) { classes.delete(name); },
      contains(name) { return classes.has(name); }
    },
    getAttribute(name) { return name === "data-series-key" ? key : null; },
    addEventListener(name, callback) { listeners[name] = callback; },
    dispatch(name) { if (listeners[name]) listeners[name](); }
  };
}
function element() {
  let html = "";
  let children = [];
  return {
    textContent: "",
    style: {},
    attributes: {},
    get innerHTML() { return html; },
    set innerHTML(value) {
      html = value;
      children = [];
      const expression = /class="([^"]+)"[^>]*data-series-key="([^"]+)"/g;
      let match;
      while ((match = expression.exec(value)) !== null) {
        children.push(childElement(match[1], match[2]));
      }
    },
    setAttribute(name, value) { this.attributes[name] = value; },
    querySelectorAll(selector) {
      if (selector === "[data-series-key]") return children;
      if (selector === ".ihv-gdd-comparison-series") {
        return children.filter(child => child.classList.contains("ihv-gdd-comparison-series"));
      }
      if (selector === ".ihv-gdd-comparison-legend-item") {
        return children.filter(child =>
          child.classList.contains("ihv-gdd-comparison-legend-item")
        );
      }
      return [];
    }
  };
}
const chart = element();
const legend = element();
const status = element();
const root = {
  querySelector(selector) {
    if (selector === ".ihv-gdd-comparison-chart") return chart;
    if (selector === ".ihv-gdd-comparison-legend") return legend;
    if (selector === ".ihv-gdd-comparison-status") return status;
    return null;
  }
};
function point(iso, value) { return [Date.parse(iso), value]; }
const self = {ctx: {
  settings: {
    startYear: 2020,
    endYear: 2026,
    atmosYears: [2026],
    yearColors: {"2020": "#111111", "2025": "#555555", "2026": "#666666"}
  },
  $container: [{querySelector() { return root; }}],
  data: [
    {
      dataKey: {label: "KSTS cumulative GDD"},
      data: [
        point("2020-01-01T20:00:00Z", 0),
        point("2020-09-30T19:00:00Z", 3000),
        point("2026-01-01T20:00:00Z", 0),
        point("2026-07-19T19:00:00Z", 1905)
      ]
    },
    {
      dataKey: {label: "Corrected ATMOS cumulative GDD"},
      data: [
        point("2025-01-01T20:00:00Z", 0),
        point("2025-09-30T19:00:00Z", 3000),
        point("2026-01-01T20:00:00Z", 0),
        point("2026-07-28T19:00:00Z", 1639)
      ]
    }
  ]
}};
new Function("self", controller)(self);
self.onInit();
self.onDataUpdated();
const highlighted = chart.querySelectorAll(".ihv-gdd-comparison-series")
  .find(line => line.key === "2026-KSTS");
highlighted.dispatch("pointerenter");
const highlightState = chart.querySelectorAll(".ihv-gdd-comparison-series").map(line => ({
  key: line.key,
  highlighted: line.classList.contains("ihv-gdd-comparison-series-highlighted"),
  muted: line.classList.contains("ihv-gdd-comparison-series-muted")
}));
highlighted.dispatch("pointerleave");
const initialPolylineCount = (chart.innerHTML.match(/<polyline/g) || []).length;
const initialSeriesCount = (chart.innerHTML.match(/ihv-gdd-comparison-series"/g) || []).length;
const hiddenButton = legend.querySelectorAll(".ihv-gdd-comparison-legend-item")
  .find(button => button.key === "2020-KSTS");
hiddenButton.dispatch("click");
console.log(JSON.stringify({
  legend: legend.innerHTML,
  svg: chart.innerHTML,
  aria: chart.attributes["aria-label"],
  initialPolylineCount,
  initialSeriesCount,
  visibleSeriesAfterToggle:
    (chart.innerHTML.match(/ihv-gdd-comparison-series"/g) || []).length,
  highlightState,
  chartDisplay: chart.style.display,
  statusDisplay: status.style.display
}));
"""
    result = subprocess.run(
        [
            "node",
            "--input-type=commonjs",
            "--eval",
            runner,
            CONTROLLER_SCRIPT,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)

    assert "2020 KSTS" in payload["legend"]
    assert "2026 KSTS" in payload["legend"]
    assert "2026 ATMOS" in payload["legend"]
    assert "2025 ATMOS" not in payload["legend"]
    assert payload["initialPolylineCount"] == 6
    assert payload["initialSeriesCount"] == 3
    assert payload["visibleSeriesAfterToggle"] == 2
    assert 'data-series-key="2020-KSTS" aria-pressed="false"' in payload["legend"]
    assert "ihv-gdd-comparison-legend-item-hidden" in payload["legend"]
    assert payload["highlightState"] == [
        {"key": "2020-KSTS", "highlighted": False, "muted": True},
        {"key": "2026-KSTS", "highlighted": True, "muted": False},
        {"key": "2026-ATMOS", "highlighted": False, "muted": True},
    ]
    assert payload["aria"] == "2020 KSTS, 2026 KSTS, 2026 ATMOS"
    assert "Sep 30" in payload["svg"]
    assert payload["chartDisplay"] == "block"
    assert payload["statusDisplay"] == "none"
