"""Regression coverage for the multi-year GDD comparison widget."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import dashboard.thingsboard.gdd_multi_year_renderer as renderer
import dashboard.thingsboard.gdd_multi_year_widget as widget_owner
from dashboard.thingsboard.gdd_multi_year_renderer import (
    CONTROLLER_SCRIPT,
    TEMPLATE_CSS,
    TEMPLATE_HTML,
)
from dashboard.thingsboard.gdd_multi_year_widget import (
    END_YEAR,
    START_YEAR,
    WIDGET_FQN,
    WIDGET_TYPE_FULL_FQN,
    comparison_timewindow,
    dashboard_widget,
    widget_type_payload,
)


def test_comparison_timewindow_covers_all_seasons_and_excludes_october_first() -> None:
    """Keep the independent subscription fixed across every comparison season."""

    timezone = ZoneInfo("America/Los_Angeles")
    expected_start = datetime(START_YEAR, 1, 1, tzinfo=timezone)
    expected_end = datetime(END_YEAR, 10, 1, tzinfo=timezone)
    timewindow = comparison_timewindow()

    assert timewindow["history"]["fixedTimewindow"] == {
        "startTimeMs": int(expected_start.timestamp() * 1000),
        "endTimeMs": int(expected_end.timestamp() * 1000) - 1,
    }
    assert timewindow["aggregation"] == {"type": "NONE", "limit": 5000}
    assert timewindow["timezone"] == "America/Los_Angeles"


def test_widget_type_and_dashboard_instance_use_a_fixed_timeseries_subscription() -> None:
    """Keep the custom chart independent from the selected dashboard year."""

    payload = widget_type_payload()
    assert payload["fqn"] == WIDGET_FQN
    assert payload["descriptor"]["type"] == "timeseries"
    assert payload["descriptor"]["templateHtml"] == TEMPLATE_HTML
    assert payload["descriptor"]["templateCss"] == TEMPLATE_CSS
    assert payload["descriptor"]["controllerScript"] == CONTROLLER_SCRIPT

    datasources = [{"name": "KSTS"}, {"name": "ATMOS 41"}]
    widget = dashboard_widget(widget_id="comparison", datasources=datasources)
    assert widget["typeFullFqn"] == WIDGET_TYPE_FULL_FQN
    assert widget["type"] == "timeseries"
    assert widget["config"]["datasources"] == datasources
    assert widget["config"]["useDashboardTimewindow"] is False
    assert widget["config"]["settings"]["atmosYears"] == [2026]


def test_widget_owner_consumes_renderer_assets_without_reexporting_them() -> None:
    """Keep renderer content behind its direct asset owner."""

    source = Path(widget_owner.__file__).read_text(encoding="utf-8")

    assert "gdd_multi_year_renderer import" in source
    assert "self.renderComparison" not in source
    for asset_name in renderer.__all__:
        assert asset_name not in widget_owner.__dict__


def test_controller_overlays_each_ksts_year_and_only_available_atmos_years() -> None:
    """Render normalized month/day lines and suppress ATMOS-only gap-filled years."""

    runner = """
const controller = process.argv[1];
function element() {
  return {
    innerHTML: "",
    textContent: "",
    style: {},
    attributes: {},
    setAttribute(name, value) { this.attributes[name] = value; }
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
console.log(JSON.stringify({
  legend: legend.innerHTML,
  svg: chart.innerHTML,
  aria: chart.attributes["aria-label"],
  polylineCount: (chart.innerHTML.match(/<polyline/g) || []).length,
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
    assert payload["polylineCount"] == 3
    assert payload["aria"] == "2020 KSTS, 2026 KSTS, 2026 ATMOS"
    assert "Sep 30" in payload["svg"]
    assert payload["chartDisplay"] == "block"
    assert payload["statusDisplay"] == "none"
