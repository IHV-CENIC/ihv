"""Own the JavaScript SVG lifecycle for the multi-year GDD comparison.

The controller renders normalized annual series, accessible legend controls, and visibility
and focus interactions. Pure telemetry normalization belongs to
:mod:`sensors.dashboard.thingsboard.gdd_multi_year_series`; HTML and CSS presentation remain in
:mod:`sensors.dashboard.thingsboard.gdd_multi_year_template`.
"""

from sensors.dashboard.thingsboard.gdd_multi_year_series import SERIES_SCRIPT as _SERIES_SCRIPT


CONTROLLER_SCRIPT = (
    _SERIES_SCRIPT
    + """self.typeParameters = function() {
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
  var comparison = self.buildComparisonSeries(
    self.ctx.data || [],
    self.ctx.settings || {}
  );
  var series = comparison.series;

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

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
  var maxDay = comparison.maxDay;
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
  var monthTicks = comparison.monthTicks;
  monthTicks.forEach(function(item) {
    var tickX = x(item[0]);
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
    svg.push('<text x="' + x(item[0]) + '" y="' +
      (height - 14) + '" text-anchor="' + anchor + '">' +
      escapeHtml(item[1]) + "</text>");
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
)


__all__ = ["CONTROLLER_SCRIPT"]
