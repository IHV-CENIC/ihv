"""Own JavaScript telemetry normalization for the multi-year GDD comparison.

The dependency-free asset installs an explicit data-and-settings function on the ThingsBoard
widget controller. It filters supported vineyard seasons and sources, projects timestamps onto
one leap-year month/day axis, and returns stable series and axis ticks without DOM access.
"""

SERIES_SCRIPT = """self.buildComparisonSeries = function(data, settings) {
  settings = settings || {};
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
        parts.month < 1 ||
        parts.month > 9 ||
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
    maxDay: seasonDay(9, 30),
    monthTicks: [
      [seasonDay(1, 1), "Jan"],
      [seasonDay(3, 1), "Mar"],
      [seasonDay(5, 1), "May"],
      [seasonDay(7, 1), "Jul"],
      [seasonDay(9, 1), "Sep"],
      [seasonDay(9, 30), "Sep 30"]
    ],
    series: series
  };
};

"""


__all__ = ["SERIES_SCRIPT"]
