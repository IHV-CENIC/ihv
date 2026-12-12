"""Own the presentation templates for the multi-year GDD comparison.

The HTML establishes accessible status, chart, and legend surfaces while the CSS defines the
self-contained ThingsBoard presentation. JavaScript normalization belongs to
:mod:`sensors.dashboard.thingsboard.gdd.multi_year_series`, while SVG rendering remains in
:mod:`sensors.dashboard.thingsboard.gdd.multi_year_controller`.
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


__all__ = ["TEMPLATE_CSS", "TEMPLATE_HTML"]
