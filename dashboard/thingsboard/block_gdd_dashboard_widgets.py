"""Build the overview and per-block cumulative GDD dashboard cards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dashboard.thingsboard.block_gdd import (
    BLOCK_CUMULATIVE_GDD_KEY,
    BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    SOIL_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.block_gdd_sources import BlockGddSources
from dashboard.thingsboard.gdd_dashboard_series import build_gdd_data_key
from dashboard.thingsboard.gdd_dashboard_widgets import (
    NWS_REFERENCE_DEVICE_ID,
    WEATHER_STATION_DEVICE_ID,
)
from dashboard.thingsboard.hybrid_gdd_backfill import CUMULATIVE_GDD_KEY
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_datasource_helpers import (
    clone_layout_cell,
    clone_timeseries_widget_shell,
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_generated_dashboard_helpers import (
    ChartWidgetTemplateParts,
)


OVERVIEW_WIDGET_ID = stable_widget_id("block-gdd", "overview")
SOIL_OVERVIEW_WIDGET_ID = stable_widget_id("block-gdd", "soil-overview")
CORRECTION_GUIDE_WIDGET_ID = stable_widget_id("block-gdd", "correction-guide")
BLOCK_COLORS = {
    "B North": "#7b1fa2",
    "F": "#ef6c00",
    "Ca-Cc": "#00897b",
    "P": "#c62828",
}
SLOPE_COLORS = {
    "upslope-air": "#7b1fa2",
    "upslope-soil": "#2e7d32",
    "downslope-air": "#ef6c00",
    "downslope-soil": "#6d4c41",
    "weather": "#1565c0",
}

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


@dataclass(frozen=True)
class BlockGddDashboardContent:
    """Generated widget and matching layout maps."""

    widgets: dict[str, Any]
    layouts: dict[str, Any]


def block_widget_id(block: str) -> str:
    """Return the stable widget ID for one block detail card."""

    return stable_widget_id("block-gdd", block)


def _line_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    dashed: bool = False,
) -> dict[str, Any]:
    """Build one direct cumulative GDD line."""

    data_key = build_gdd_data_key(
        template,
        key_name=key_name,
        label=label,
        color=color,
        axis_id="default",
        chart_type="line",
    )
    line_settings = data_key["settings"].get("lineSettings")
    if not isinstance(line_settings, dict):
        raise ValueError("Block GDD line-chart template has no lineSettings object")
    line_settings["lineType"] = "dashed" if dashed else "solid"
    data_key["settings"].pop("lineType", None)
    return data_key


def _overview_widget(
    template: ChartWidgetTemplateParts,
    sources: tuple[BlockGddSources, ...],
) -> dict[str, Any]:
    """Compare each corrected block-air curve with ATMOS 41 and KSTS."""

    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=OVERVIEW_WIDGET_ID,
        widget_size=(24, 14),
        y_axis_label="Cumulative GDD (°F-day)",
        row=0,
        col=0,
    )
    parts.config["title"] = "Corrected Block Air GDD vs ATMOS 41 and KSTS"
    parts.config["useDashboardTimewindow"] = True
    datasources = [
        retarget_datasource(
            template.datasource,
            name=block.block,
            device_id=block.upslope.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=BLOCK_CUMULATIVE_GDD_KEY,
                    label=f"{block.block} corrected block air GDD",
                    color=BLOCK_COLORS[block.block],
                    dashed=True,
                )
            ],
        )
        for block in sources
    ]
    datasources.extend(
        [
            retarget_datasource(
                template.datasource,
                name="ATMOS 41",
                device_id=WEATHER_STATION_DEVICE_ID,
                data_keys=[
                    _line_key(
                        template.datakey,
                        key_name=CUMULATIVE_GDD_KEY,
                        label="Corrected ATMOS 41 GDD",
                        color="#2e7d32",
                        dashed=True,
                    )
                ],
            ),
            retarget_datasource(
                template.datasource,
                name="NWS KSTS (5.43 mi)",
                device_id=NWS_REFERENCE_DEVICE_ID,
                data_keys=[
                    _line_key(
                        template.datakey,
                        key_name=KSTS_CUMULATIVE_GDD_KEY,
                        label="KSTS GDD",
                        color="#1565c0",
                        dashed=True,
                    )
                ],
            ),
        ]
    )
    parts.config["datasources"] = datasources
    return parts.widget


def _soil_overview_widget(
    template: ChartWidgetTemplateParts,
    sources: tuple[BlockGddSources, ...],
) -> dict[str, Any]:
    """Compare each corrected block-soil curve with ATMOS 41 and KSTS."""

    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=SOIL_OVERVIEW_WIDGET_ID,
        widget_size=(24, 14),
        y_axis_label="Cumulative GDD (°F-day)",
        row=14,
        col=0,
    )
    parts.config["title"] = "Corrected Block Soil GDD vs ATMOS 41 and KSTS"
    parts.config["useDashboardTimewindow"] = True
    datasources = [
        retarget_datasource(
            template.datasource,
            name=block.block,
            device_id=block.upslope_soil.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=BLOCK_SOIL_CUMULATIVE_GDD_KEY,
                    label=f"{block.block} corrected block soil GDD",
                    color=BLOCK_COLORS[block.block],
                )
            ],
        )
        for block in sources
    ]
    datasources.extend(
        [
            retarget_datasource(
                template.datasource,
                name="ATMOS 41",
                device_id=WEATHER_STATION_DEVICE_ID,
                data_keys=[
                    _line_key(
                        template.datakey,
                        key_name=CUMULATIVE_GDD_KEY,
                        label="Corrected ATMOS 41 GDD",
                        color="#2e7d32",
                        dashed=True,
                    )
                ],
            ),
            retarget_datasource(
                template.datasource,
                name="NWS KSTS (5.43 mi)",
                device_id=NWS_REFERENCE_DEVICE_ID,
                data_keys=[
                    _line_key(
                        template.datakey,
                        key_name=KSTS_CUMULATIVE_GDD_KEY,
                        label="KSTS GDD",
                        color="#1565c0",
                        dashed=True,
                    )
                ],
            ),
        ]
    )
    parts.config["datasources"] = datasources
    return parts.widget


def _block_widget(
    template: ChartWidgetTemplateParts,
    block: BlockGddSources,
) -> dict[str, Any]:
    """Compare both slopes' corrected air/soil GDD with the Weather Station."""

    widget_id = block_widget_id(block.block)
    parts = clone_timeseries_widget_shell(
        template.widget,
        widget_id=widget_id,
        widget_size=(12, 12),
        y_axis_label="Cumulative GDD (°F-day)",
    )
    parts.config["title"] = f"{block.block} — Corrected Air and Soil GDD"
    parts.config["useDashboardTimewindow"] = True
    parts.config["datasources"] = [
        retarget_datasource(
            template.datasource,
            name="Upslope EM500-CO2",
            device_id=block.upslope.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Upslope air GDD (corrected)",
                    color=SLOPE_COLORS["upslope-air"],
                    dashed=True,
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name=block.upslope_soil.device_name,
            device_id=block.upslope_soil.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=SOIL_CUMULATIVE_GDD_KEY,
                    label="Upslope soil GDD (corrected)",
                    color=SLOPE_COLORS["upslope-soil"],
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name="Downslope EM500-CO2",
            device_id=block.downslope.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Downslope air GDD (corrected)",
                    color=SLOPE_COLORS["downslope-air"],
                    dashed=True,
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name=block.downslope_soil.device_name,
            device_id=block.downslope_soil.device_id,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=SOIL_CUMULATIVE_GDD_KEY,
                    label="Downslope soil GDD (corrected)",
                    color=SLOPE_COLORS["downslope-soil"],
                )
            ],
        ),
        retarget_datasource(
            template.datasource,
            name="ATMOS 41",
            device_id=WEATHER_STATION_DEVICE_ID,
            data_keys=[
                _line_key(
                    template.datakey,
                    key_name=CUMULATIVE_GDD_KEY,
                    label="Weather Station GDD (corrected)",
                    color=SLOPE_COLORS["weather"],
                    dashed=True,
                )
            ],
        ),
    ]
    return parts.widget


def _correction_guide_widget() -> dict[str, Any]:
    """Explain the source and fallback contract for every dashboard line family."""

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


def build_block_gdd_dashboard_content(
    template: ChartWidgetTemplateParts,
    sources: tuple[BlockGddSources, ...],
) -> BlockGddDashboardContent:
    """Build two overviews, four block charts, and the correction guide card."""

    widgets = {
        OVERVIEW_WIDGET_ID: _overview_widget(template, sources),
        SOIL_OVERVIEW_WIDGET_ID: _soil_overview_widget(template, sources),
    }
    layouts = {
        OVERVIEW_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=0,
            col=0,
        ),
        SOIL_OVERVIEW_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=14,
            col=0,
        ),
    }
    for index, block in enumerate(sources):
        widget_id = block_widget_id(block.block)
        widgets[widget_id] = _block_widget(template, block)
        layouts[widget_id] = clone_layout_cell(
            template.layout,
            widget_size=(12, 12),
            row=28 + (index // 2) * 12,
            col=(index % 2) * 12,
        )
    widgets[CORRECTION_GUIDE_WIDGET_ID] = _correction_guide_widget()
    layouts[CORRECTION_GUIDE_WIDGET_ID] = clone_layout_cell(
        template.layout,
        widget_size=(24, 7),
        row=52,
        col=0,
    )
    return BlockGddDashboardContent(widgets=widgets, layouts=layouts)


__all__ = [
    "CORRECTION_GUIDE_CSS",
    "CORRECTION_GUIDE_HTML",
    "CORRECTION_GUIDE_WIDGET_ID",
    "OVERVIEW_WIDGET_ID",
    "SOIL_OVERVIEW_WIDGET_ID",
    "BlockGddDashboardContent",
    "block_widget_id",
    "build_block_gdd_dashboard_content",
]
