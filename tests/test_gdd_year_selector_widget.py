"""Regression coverage for the GDD dashboard year selector."""

from __future__ import annotations

import json
import subprocess

from dashboard.thingsboard.gdd_daily_contract import (
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
    season_bounds,
)
from dashboard.thingsboard.gdd_year_selector_widget import (
    CONTROLLER_SCRIPT,
    WIDGET_FQN,
    WIDGET_TYPE_FULL_FQN,
    dashboard_widget,
    widget_type_payload,
    year_windows,
)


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

    payload = widget_type_payload()
    assert payload["fqn"] == WIDGET_FQN
    assert payload["descriptor"]["type"] == "static"
    default_config = json.loads(payload["descriptor"]["defaultConfig"])
    assert default_config["settings"]["defaultYear"] == LATEST_GDD_SEASON_YEAR
    assert default_config["settings"]["yearWindows"] == year_windows()

    widget = dashboard_widget(widget_id="selector")
    assert widget["typeFullFqn"] == WIDGET_TYPE_FULL_FQN
    assert widget["type"] == "static"
    assert widget["config"] == default_config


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
