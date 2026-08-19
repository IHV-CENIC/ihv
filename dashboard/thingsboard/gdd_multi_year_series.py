"""Own JavaScript telemetry normalization for the multi-year GDD comparison.

The dependency-free asset installs an explicit data-and-settings function on the ThingsBoard
widget controller. It filters supported vineyard seasons and sources, projects timestamps onto
one leap-year month/day axis, and returns stable series and axis ticks without DOM access.
"""

from dashboard.thingsboard.gdd_daily_contract import (
    FIRST_GDD_SEASON_YEAR,
    LATEST_GDD_SEASON_YEAR,
    SEASON_END_DAY,
    SEASON_END_MONTH,
    SEASON_START_DAY,
    SEASON_START_MONTH,
    TIMEZONE_NAME,
)

SERIES_SCRIPT = """self.buildComparisonSeries = function(data, settings) {
  settings = settings || {};
  var startYear = Number(settings.startYear || __FIRST_GDD_SEASON_YEAR__);
  var endYear = Number(settings.endYear || __LATEST_GDD_SEASON_YEAR__);
  var atmosYears = Array.isArray(settings.atmosYears) ? settings.atmosYears : [];
  var colors = settings.yearColors || {};
  var formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: "__TIMEZONE_NAME__",
    year: "numeric",
    month: "numeric",
    day: "numeric"
  });
  var anchorStart = Date.UTC(2024, __SEASON_START_MONTH_INDEX__, __SEASON_START_DAY__);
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

  var grouped = {};
  (data || []).forEach(function(entry) {
    var label = String(entry.dataKey && entry.dataKey.label || "").toLowerCase();
    var source = label.indexOf("atmos") >= 0 ? "ATMOS" : "KSTS";
    (entry.data || []).forEach(function(point) {
      var parts = localParts(point[0]);
      var value = Number(point[1]);
      if (
        !isFinite(value) ||
        parts.year < startYear ||
        parts.year > endYear ||
        parts.month < __SEASON_START_MONTH__ ||
        parts.month > __SEASON_END_MONTH__ ||
        (source === "ATMOS" && atmosYears.indexOf(parts.year) < 0)
      ) {
        return;
      }
      var key = String(parts.year) + "-" + source;
      if (!grouped[key]) {
        grouped[key] = {
          key: key,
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

  return {
    maxDay: seasonDay(__SEASON_END_MONTH__, __SEASON_END_DAY__),
    monthTicks: [
      [seasonDay(1, 1), "Jan"],
      [seasonDay(3, 1), "Mar"],
      [seasonDay(5, 1), "May"],
      [seasonDay(7, 1), "Jul"],
      [seasonDay(9, 1), "Sep"],
      [seasonDay(__SEASON_END_MONTH__, __SEASON_END_DAY__), "Sep 30"]
    ],
    series: series
  };
};

"""
SERIES_SCRIPT = (
    SERIES_SCRIPT.replace("__FIRST_GDD_SEASON_YEAR__", str(FIRST_GDD_SEASON_YEAR))
    .replace("__LATEST_GDD_SEASON_YEAR__", str(LATEST_GDD_SEASON_YEAR))
    .replace("__TIMEZONE_NAME__", TIMEZONE_NAME)
    .replace("__SEASON_START_MONTH_INDEX__", str(SEASON_START_MONTH - 1))
    .replace("__SEASON_START_MONTH__", str(SEASON_START_MONTH))
    .replace("__SEASON_START_DAY__", str(SEASON_START_DAY))
    .replace("__SEASON_END_MONTH__", str(SEASON_END_MONTH))
    .replace("__SEASON_END_DAY__", str(SEASON_END_DAY))
)


__all__ = ["SERIES_SCRIPT"]
