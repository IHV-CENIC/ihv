"""Regression coverage for the GDD dashboard year selector."""

from __future__ import annotations

import json
import subprocess

import sensors.dashboard.thingsboard.gdd_year_selector_widget as widget_owner
from sensors.thingsboard.gdd_daily_contract import (
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
    season_bounds,
)
from sensors.dashboard.thingsboard.gdd_year_selector_widget import (
    CONTROLLER_SCRIPT,
    TEMPLATE_CSS,
    TEMPLATE_HTML,
    WIDGET_FQN,
    WIDGET_NAME,
    WIDGET_TYPE_DEFINITION,
    WIDGET_TYPE_FULL_FQN,
    dashboard_widget,
    default_widget_config,
    year_windows,
)
from sensors.dashboard.thingsboard.widget_type_payloads import build_widget_type_payload


def test_year_windows_are_exact_vineyard_seasons_from_2020_through_2026() -> None:
    """Keep every dropdown choice fixed to local January 1 through September 30."""

    windows = year_windows()
    start, end = season_bounds(LATEST_GDD_SEASON_YEAR)
    assert [window["year"] for window in windows] == list(
        range(FIRST_GDD_SEASON_YEAR, LATEST_GDD_SEASON_YEAR + 1)
    )
    assert windows[-1] == {
        "year": LATEST_GDD_SEASON_YEAR,
        "startTs": int(start.timestamp() * 1000),
        "endTs": int(end.timestamp() * 1000) - 1,
    }


def test_widget_type_and_dashboard_instance_share_stable_settings() -> None:
    """Keep the tenant widget type and generated instance reproducible."""

    payload = build_widget_type_payload(WIDGET_TYPE_DEFINITION)
    assert payload["fqn"] == WIDGET_FQN
    assert payload["name"] == WIDGET_NAME
    assert payload["deprecated"] is False
    assert payload["description"] == (
        "Selects a vineyard GDD season year and updates the dashboard to that year's "
        "January 1 through September 30 window."
    )
    assert payload["descriptor"]["type"] == "static"
    assert payload["descriptor"]["sizeX"] == 24
    assert payload["descriptor"]["sizeY"] == 3
    assert payload["descriptor"]["resources"] == []
    assert payload["descriptor"]["templateHtml"] == TEMPLATE_HTML
    assert payload["descriptor"]["templateCss"] == TEMPLATE_CSS
    assert payload["descriptor"]["controllerScript"] == CONTROLLER_SCRIPT
    assert payload["descriptor"]["settingsSchema"] == "{}"
    assert payload["descriptor"]["dataKeySettingsSchema"] == "{}"
    default_config = json.loads(payload["descriptor"]["defaultConfig"])
    assert default_config == default_widget_config()
    assert default_config["settings"]["defaultYear"] == LATEST_GDD_SEASON_YEAR
    assert default_config["settings"]["yearWindows"] == year_windows()
    assert payload["scada"] is False
    assert payload["tags"] == ["date", "gdd", "time-window", "year"]

    widget = dashboard_widget(widget_id="selector")
    assert widget["typeFullFqn"] == WIDGET_TYPE_FULL_FQN
    assert widget["type"] == "static"
    assert widget["config"] == default_config
    assert not hasattr(widget_owner, "widget_type_payload")


def test_controller_populates_descending_years_and_updates_timewindow() -> None:
    """Exercise the actual controller with a small DOM and widget-context shim."""

    runner = """
const controller = process.argv[1];
const windows = JSON.parse(process.argv[2]);
const options = [];
let listener = null;
let update = null;
let dispatchedYear = null;
const select = {
  value: "",
  appendChild(option) { options.push(option); },
  addEventListener(_name, callback) { listener = callback; },
  removeEventListener() {}
};
const self = {ctx: {
  settings: {defaultYear: 2026, yearWindows: windows},
  $container: [{querySelector() { return select; }}],
  dashboard: {
    onUpdateTimewindow(startTs, endTs) { update = [startTs, endTs]; }
  }
}};
const document = {createElement() { return {value: "", textContent: ""}; }};
const window = {
  CustomEvent: function(_name, options) { this.detail = options.detail; },
  addEventListener() {},
  removeEventListener() {},
  dispatchEvent(event) { dispatchedYear = event.detail.year; }
};
new Function("self", "document", "window", controller)(self, document, window);
self.onInit();
select.value = "2024";
listener();
console.log(JSON.stringify({
  years: options.map(option => Number(option.value)),
  selected: Number(select.value),
  update,
  dispatchedYear
}));
"""
    result = subprocess.run(
        [
            "node",
            "--input-type=commonjs",
            "--eval",
            runner,
            CONTROLLER_SCRIPT,
            json.dumps(year_windows()),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    selected = next(window for window in year_windows() if window["year"] == 2024)
    assert payload == {
        "years": list(range(2026, 2019, -1)),
        "selected": 2024,
        "update": [selected["startTs"], selected["endTs"]],
        "dispatchedYear": 2024,
    }
