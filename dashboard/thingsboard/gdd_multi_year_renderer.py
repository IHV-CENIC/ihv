"""Own the tenant-rendered assets for the multi-year GDD comparison.

The HTML establishes accessible status, chart, and legend surfaces; the CSS
defines the self-contained ThingsBoard presentation; and the controller
normalizes annual telemetry onto a shared month/day axis before rendering SVG.
Python timewindow and widget payload assembly remain in
:mod:`dashboard.thingsboard.gdd_multi_year_widget`.
"""

TEMPLATE_HTML = """<div class="ihv-gdd-comparison" role="img"
     aria-label="Cumulative growing degree day comparison by year">
  <div class="ihv-gdd-comparison-subtitle">
    Jan 1–Sep 30 · solid KSTS · dashed corrected ATMOS
  </div>
  <div class="ihv-gdd-comparison-status">Loading annual GDD series…</div>
  <svg class="ihv-gdd-comparison-chart" preserveAspectRatio="none"></svg>
  <div class="ihv-gdd-comparison-legend" role="group"
       aria-label="Toggle GDD series visibility"></div>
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
  background: transparent;
  border: 0;
  color: inherit;
  cursor: pointer;
  display: inline-flex;
  font: 400 11px/16px Roboto, sans-serif;
  gap: 5px;
  padding: 2px;
  white-space: nowrap;
}

.ihv-gdd-comparison-legend-item:hover,
.ihv-gdd-comparison-legend-item:focus-visible {
  font-weight: 600;
  outline: 2px solid var(--tb-primary-300, rgba(21, 101, 192, 0.35));
  outline-offset: 2px;
}

.ihv-gdd-comparison-legend-item-hidden {
  opacity: 0.38;
  text-decoration: line-through;
}

.ihv-gdd-comparison-swatch {
  border-top: 3px solid;
  display: inline-block;
  width: 18px;
}

.ihv-gdd-comparison-swatch-atmos {
  border-top-style: dashed;
}

.ihv-gdd-comparison-series {
  opacity: 0.82;
  pointer-events: stroke;
  transition: opacity 120ms ease, stroke-width 120ms ease;
}

.ihv-gdd-comparison-series-highlighted {
  opacity: 1;
  stroke-width: 5px;
}

.ihv-gdd-comparison-series-muted {
  opacity: 0.16;
}

.ihv-gdd-comparison-hit-area {
  fill: none;
  pointer-events: stroke;
  stroke: transparent;
  stroke-width: 14px;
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
  self.hiddenSeries = {};
};

self.highlightSeries = function(seriesKey) {
  var lines = self.chartElement.querySelectorAll(".ihv-gdd-comparison-series");
  Array.prototype.forEach.call(lines, function(line) {
    var matches = line.getAttribute("data-series-key") === seriesKey;
    line.classList.toggle("ihv-gdd-comparison-series-highlighted", matches);
    line.classList.toggle("ihv-gdd-comparison-series-muted", !matches);
  });
};

self.clearSeriesHighlight = function() {
  var lines = self.chartElement.querySelectorAll(".ihv-gdd-comparison-series");
  Array.prototype.forEach.call(lines, function(line) {
    line.classList.remove("ihv-gdd-comparison-series-highlighted");
    line.classList.remove("ihv-gdd-comparison-series-muted");
  });
};

self.bindSeriesInteractions = function() {
  var interactive = [];
  Array.prototype.push.apply(
    interactive,
    self.chartElement.querySelectorAll("[data-series-key]")
  );
  Array.prototype.push.apply(
    interactive,
    self.legendElement.querySelectorAll("[data-series-key]")
  );
  interactive.forEach(function(element) {
    var seriesKey = element.getAttribute("data-series-key");
    element.addEventListener("pointerenter", function() {
      self.highlightSeries(seriesKey);
    });
    element.addEventListener("pointerleave", self.clearSeriesHighlight);
    element.addEventListener("focus", function() {
      self.highlightSeries(seriesKey);
    });
    element.addEventListener("blur", self.clearSeriesHighlight);
  });
  var buttons = self.legendElement.querySelectorAll(
    ".ihv-gdd-comparison-legend-item"
  );
  Array.prototype.forEach.call(buttons, function(button) {
    button.addEventListener("click", function() {
      var seriesKey = button.getAttribute("data-series-key");
      self.hiddenSeries[seriesKey] = !self.hiddenSeries[seriesKey];
      self.renderComparison();
    });
  });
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

  series.filter(function(item) {
    return !self.hiddenSeries[item.key];
  }).forEach(function(item) {
    var points = item.points.map(function(point) {
      return x(point[0]).toFixed(2) + "," + y(point[1]).toFixed(2);
    }).join(" ");
    var dash = item.source === "ATMOS" ? ' stroke-dasharray="9 6"' : "";
    var widthValue = item.source === "ATMOS" ? 3 : 2;
    var identity = ' data-series-key="' + escapeHtml(item.key) + '"';
    svg.push('<polyline class="ihv-gdd-comparison-series"' + identity +
      ' points="' + points + '" fill="none" stroke="' +
      escapeHtml(item.color) + '" stroke-width="' + widthValue +
      '" stroke-linejoin="round" stroke-linecap="round"' + dash +
      "></polyline>");
    svg.push('<polyline class="ihv-gdd-comparison-hit-area"' + identity +
      ' points="' + points + '"></polyline>');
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
    var hidden = Boolean(self.hiddenSeries[item.key]);
    var hiddenClass = hidden ? " ihv-gdd-comparison-legend-item-hidden" : "";
    return '<button type="button" class="ihv-gdd-comparison-legend-item' +
      hiddenClass + '" data-series-key="' + escapeHtml(item.key) +
      '" aria-pressed="' + String(!hidden) + '"><span class="' +
      "ihv-gdd-comparison-swatch" + atmosClass + '" style="border-color:' +
      escapeHtml(item.color) + '"></span>' + item.year + " " + item.source +
      "</button>";
  }).join("");
  self.bindSeriesInteractions();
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


__all__ = [
    "CONTROLLER_SCRIPT",
    "TEMPLATE_CSS",
    "TEMPLATE_HTML",
]
