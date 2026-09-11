"""Build the static correction-policy guide for the block-GDD dashboard."""

from __future__ import annotations

from typing import Any

from sensors.dashboard.thingsboard.thingsboard_widget_shells import stable_widget_id


CORRECTION_GUIDE_WIDGET_ID = stable_widget_id("block-gdd", "correction-guide")
CORRECTION_GUIDE_HTML = """<div class="ihv-gdd-guide">
  <div class="ihv-gdd-guide__intro">
    All curves are cumulative base-50 &deg;F GDD from vineyard-local daily means.
    Dashed lines are air-derived; solid lines are soil-derived.
  </div>
  <div class="ihv-gdd-guide__grid">
    <div><b>Block corrected air</b><span>
      Mean of corrected upslope and downslope EM500-CO2 temperatures. Each slope uses its
      sensor when present and KSTS + 0 &deg;C before its first native reading or during a
      later gap.</span></div>
    <div><b>Block corrected soil</b><span>
      Mean of corrected upslope and downslope soil temperatures. Multi-probe slope devices
      are equal-weighted; every missing probe uses KSTS + 4 &deg;C.</span></div>
    <div><b>Upslope air</b><span>
      Upslope EM500-CO2 daily mean, with KSTS + 0 &deg;C before that sensor starts and for
      later missing days.</span></div>
    <div><b>Downslope air</b><span>
      Downslope EM500-CO2 daily mean, with KSTS + 0 &deg;C before that sensor starts and for
      later missing days.</span></div>
    <div><b>Upslope soil</b><span>
      Upslope soil daily mean. Physical probes are equal-weighted and each missing probe is
      replaced by KSTS + 4 &deg;C.</span></div>
    <div><b>Downslope soil</b><span>
      Downslope soil daily mean. Physical probes are equal-weighted and each missing probe
      is replaced by KSTS + 4 &deg;C.</span></div>
    <div><b>Corrected ATMOS 41 / Weather Station</b><span>
      ATMOS 41 daily air mean when present; unshifted KSTS fills a missing ATMOS day.
      </span></div>
    <div><b>KSTS reference</b><span>
      Independent, unadjusted airport daily mean and GDD. It is a reference line, not a
      corrected vineyard-sensor line.</span></div>
  </div>
</div>"""

CORRECTION_GUIDE_CSS = """.ihv-gdd-guide {
  color: var(--tb-primary-text-color, rgba(0, 0, 0, 0.82));
  font: 400 13px/18px Roboto, sans-serif;
  height: 100%;
  overflow: auto;
}
.ihv-gdd-guide__intro {
  border-bottom: 1px solid var(--tb-divider-color, rgba(0, 0, 0, 0.12));
  margin-bottom: 12px;
  padding-bottom: 10px;
}
.ihv-gdd-guide__grid {
  display: grid;
  gap: 12px 24px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.ihv-gdd-guide__grid > div {
  display: grid;
  gap: 2px;
}
.ihv-gdd-guide__grid b {
  color: var(--tb-primary-text-color, rgba(0, 0, 0, 0.9));
  font-weight: 600;
}
.ihv-gdd-guide__grid span {
  color: var(--tb-secondary-text-color, rgba(0, 0, 0, 0.64));
}
@media (max-width: 720px) {
  .ihv-gdd-guide__grid { grid-template-columns: 1fr; }
}"""


def build_correction_guide_widget() -> dict[str, Any]:
    """Build the correction-policy card displayed beneath the GDD charts.

    Returns:
        A static ThingsBoard HTML-card payload with embedded responsive styles.
    """

    return {
        "typeFullFqn": "system.cards.html_card",
        "type": "static",
        "sizeX": 24,
        "sizeY": 7,
        "row": 52,
        "col": 0,
        "id": CORRECTION_GUIDE_WIDGET_ID,
        "config": {
            "datasources": [],
            "timewindow": {"realtime": {"timewindowMs": 60_000}},
            "showTitle": True,
            "backgroundColor": "rgb(255, 255, 255)",
            "color": "rgba(0, 0, 0, 0.87)",
            "padding": "12px 16px",
            "settings": {
                "cardHtml": CORRECTION_GUIDE_HTML,
                "cardCss": CORRECTION_GUIDE_CSS,
            },
            "title": "Corrected GDD Line Descriptions",
            "dropShadow": True,
            "enableFullscreen": False,
            "widgetStyle": {},
            "titleStyle": {"fontSize": "16px", "fontWeight": 500},
            "useDashboardTimewindow": False,
            "showLegend": False,
            "actions": {},
        },
    }


__all__ = [
    "CORRECTION_GUIDE_CSS",
    "CORRECTION_GUIDE_HTML",
    "CORRECTION_GUIDE_WIDGET_ID",
    "build_correction_guide_widget",
]
