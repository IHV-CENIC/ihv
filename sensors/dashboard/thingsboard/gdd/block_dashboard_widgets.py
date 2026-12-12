"""Own complete block-GDD chart, guide, and layout content.

A private chart builder binds one template across overview, block, and reference curves.
Source resolution, reusable series, season policy, and export replacement retain their owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.thingsboard.gdd.block_materialization import (
    BLOCK_CUMULATIVE_GDD_KEY as _BLOCK_CUMULATIVE_GDD_KEY,
    BLOCK_SOIL_CUMULATIVE_GDD_KEY as _BLOCK_SOIL_CUMULATIVE_GDD_KEY,
    SOIL_CUMULATIVE_GDD_KEY as _SOIL_CUMULATIVE_GDD_KEY,
)
from sensors.thingsboard.gdd.block_sources import BlockGddSources
from sensors.thingsboard.gdd.daily_contract import (
    ATMOS41_DEVICE_ID as _ATMOS41_DEVICE_ID,
    KSTS_DEVICE_ID as _KSTS_DEVICE_ID,
)
from sensors.dashboard.thingsboard.gdd.dashboard_series import (
    CumulativeGddSeries as _CumulativeGddSeries,
)
from sensors.thingsboard.gdd.hybrid_records import CUMULATIVE_GDD_KEY as _CUMULATIVE_GDD_KEY
from sensors.thingsboard.gdd.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY as _KSTS_CUMULATIVE_GDD_KEY,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_templates import (
    ChartWidgetTemplateParts as _ChartWidgetTemplateParts,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import (
    clone_layout_cell,
    clone_timeseries_widget_shell as _clone_timeseries_widget_shell,
    stable_widget_id as _stable_widget_id,
)


_OVERVIEW_WIDGET_ID = _stable_widget_id("block-gdd", "overview")
_SOIL_OVERVIEW_WIDGET_ID = _stable_widget_id("block-gdd", "soil-overview")
_BLOCK_COLORS = {
    "B North": "#7b1fa2",
    "F": "#ef6c00",
    "Ca-Cc": "#00897b",
    "P": "#c62828",
}


_SLOPE_COLORS = {
    "upslope-air": "#7b1fa2",
    "upslope-soil": "#2e7d32",
    "downslope-air": "#ef6c00",
    "downslope-soil": "#6d4c41",
    "weather": "#1565c0",
}


_CORRECTION_GUIDE_WIDGET_ID = _stable_widget_id("block-gdd", "correction-guide")
_CORRECTION_GUIDE_HTML = """<div class="ihv-gdd-guide">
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

_CORRECTION_GUIDE_CSS = """.ihv-gdd-guide {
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
class _Charts:
    """Bind the chart template used by every block-GDD curve and reference.

    Attributes:
        template: Detached widget, layout, datasource, and data-key shells to clone.
    """

    template: _ChartWidgetTemplateParts

    def reference_datasources(self) -> list[dict[str, Any]]:
        """Build the shared corrected-ATMOS and independent-KSTS references.

        Returns:
            ATMOS 41 and KSTS datasource payloads in stable display order.
        """

        return [
            _CumulativeGddSeries(
                name="ATMOS 41",
                device_id=_ATMOS41_DEVICE_ID,
                key_name=_CUMULATIVE_GDD_KEY,
                label="Corrected ATMOS 41 GDD",
                color="#2e7d32",
                dashed=True,
            ).datasource(self.template),
            _CumulativeGddSeries(
                name="NWS KSTS (5.43 mi)",
                device_id=_KSTS_DEVICE_ID,
                key_name=_KSTS_CUMULATIVE_GDD_KEY,
                label="KSTS GDD",
                color="#1565c0",
                dashed=True,
            ).datasource(self.template),
        ]

    def overview(
        self,
        sources: tuple[BlockGddSources, ...],
        *,
        soil: bool,
    ) -> dict[str, Any]:
        """Build one corrected block-average overview with shared references.

        Args:
            sources: Resolved source devices for every displayed vineyard block.
            soil: Select corrected block-soil series instead of corrected block-air series.

        Returns:
            A configured full-width ThingsBoard timeseries widget.
        """

        if soil:
            widget_id = _SOIL_OVERVIEW_WIDGET_ID
            row = 14
            key_name = _BLOCK_SOIL_CUMULATIVE_GDD_KEY
            source_kind = "soil"
            title = "Corrected Block Soil GDD vs ATMOS 41 and KSTS"
        else:
            widget_id = _OVERVIEW_WIDGET_ID
            row = 0
            key_name = _BLOCK_CUMULATIVE_GDD_KEY
            source_kind = "air"
            title = "Corrected Block Air GDD vs ATMOS 41 and KSTS"
        parts = _clone_timeseries_widget_shell(
            self.template.widget,
            widget_id=widget_id,
            widget_size=(24, 14),
            y_axis_label="Cumulative GDD (°F-day)",
            row=row,
            col=0,
        )
        parts.config["title"] = title
        parts.config["useDashboardTimewindow"] = True
        datasources = []
        for block in sources:
            source = block.upslope_soil if soil else block.upslope
            datasources.append(
                _CumulativeGddSeries(
                    name=block.block,
                    device_id=source.device_id,
                    key_name=key_name,
                    label=f"{block.block} corrected block {source_kind} GDD",
                    color=_BLOCK_COLORS[block.block],
                    dashed=not soil,
                ).datasource(self.template)
            )
        datasources.extend(self.reference_datasources())
        parts.config["datasources"] = datasources
        return parts.widget

    def block(
        self,
        block: BlockGddSources,
        *,
        widget_id: str,
    ) -> dict[str, Any]:
        """Compare one block's corrected slope air/soil GDD with ATMOS 41.

        Args:
            block: Resolved air and soil source devices for one vineyard block.
            widget_id: Stable ID shared with this chart's layout cell.

        Returns:
            A configured five-line ThingsBoard timeseries widget.
        """

        parts = _clone_timeseries_widget_shell(
            self.template.widget,
            widget_id=widget_id,
            widget_size=(12, 12),
            y_axis_label="Cumulative GDD (°F-day)",
        )
        parts.config["title"] = f"{block.block} - Corrected Air and Soil GDD"
        parts.config["useDashboardTimewindow"] = True
        parts.config["datasources"] = [
            _CumulativeGddSeries(
                name="Upslope EM500-CO2",
                device_id=block.upslope.device_id,
                key_name=_CUMULATIVE_GDD_KEY,
                label="Upslope air GDD (corrected)",
                color=_SLOPE_COLORS["upslope-air"],
                dashed=True,
            ).datasource(self.template),
            _CumulativeGddSeries(
                name=block.upslope_soil.device_name,
                device_id=block.upslope_soil.device_id,
                key_name=_SOIL_CUMULATIVE_GDD_KEY,
                label="Upslope soil GDD (corrected)",
                color=_SLOPE_COLORS["upslope-soil"],
            ).datasource(self.template),
            _CumulativeGddSeries(
                name="Downslope EM500-CO2",
                device_id=block.downslope.device_id,
                key_name=_CUMULATIVE_GDD_KEY,
                label="Downslope air GDD (corrected)",
                color=_SLOPE_COLORS["downslope-air"],
                dashed=True,
            ).datasource(self.template),
            _CumulativeGddSeries(
                name=block.downslope_soil.device_name,
                device_id=block.downslope_soil.device_id,
                key_name=_SOIL_CUMULATIVE_GDD_KEY,
                label="Downslope soil GDD (corrected)",
                color=_SLOPE_COLORS["downslope-soil"],
            ).datasource(self.template),
            _CumulativeGddSeries(
                name="ATMOS 41",
                device_id=_ATMOS41_DEVICE_ID,
                key_name=_CUMULATIVE_GDD_KEY,
                label="Weather Station GDD (corrected)",
                color=_SLOPE_COLORS["weather"],
                dashed=True,
            ).datasource(self.template),
        ]
        return parts.widget


def _correction_guide_widget() -> dict[str, Any]:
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
        "id": _CORRECTION_GUIDE_WIDGET_ID,
        "config": {
            "datasources": [],
            "timewindow": {"realtime": {"timewindowMs": 60_000}},
            "showTitle": True,
            "backgroundColor": "rgb(255, 255, 255)",
            "color": "rgba(0, 0, 0, 0.87)",
            "padding": "12px 16px",
            "settings": {
                "cardHtml": _CORRECTION_GUIDE_HTML,
                "cardCss": _CORRECTION_GUIDE_CSS,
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


@dataclass(frozen=True)
class BlockGddDashboardContent:
    """Collect generated widgets and their matching main-layout cells.

    Attributes:
        widgets: Dashboard widget payloads keyed by stable widget ID.
        layouts: Main-layout cells keyed by the same widget IDs.
    """

    widgets: dict[str, Any]
    layouts: dict[str, Any]


def build_block_gdd_dashboard_content(
    template: _ChartWidgetTemplateParts,
    sources: tuple[BlockGddSources, ...],
) -> BlockGddDashboardContent:
    """Build two overviews, per-block charts, and the correction guide.

    Args:
        template: Chart widget, layout, datasource, and data-key template parts.
        sources: Resolved source devices for every displayed vineyard block.

    Returns:
        Widget and layout maps ready for generated-dashboard replacement.
    """

    charts = _Charts(template)
    widgets = {
        _OVERVIEW_WIDGET_ID: charts.overview(sources, soil=False),
        _SOIL_OVERVIEW_WIDGET_ID: charts.overview(sources, soil=True),
    }
    layouts = {
        _OVERVIEW_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=0,
            col=0,
        ),
        _SOIL_OVERVIEW_WIDGET_ID: clone_layout_cell(
            template.layout,
            widget_size=(24, 14),
            row=14,
            col=0,
        ),
    }
    for index, block in enumerate(sources):
        widget_id = _stable_widget_id("block-gdd", block.block)
        widgets[widget_id] = charts.block(block, widget_id=widget_id)
        layouts[widget_id] = clone_layout_cell(
            template.layout,
            widget_size=(12, 12),
            row=28 + (index // 2) * 12,
            col=(index % 2) * 12,
        )
    widgets[_CORRECTION_GUIDE_WIDGET_ID] = _correction_guide_widget()
    layouts[_CORRECTION_GUIDE_WIDGET_ID] = clone_layout_cell(
        template.layout,
        widget_size=(24, 7),
        row=52,
        col=0,
    )
    return BlockGddDashboardContent(widgets=widgets, layouts=layouts)


__all__ = [
    "BlockGddDashboardContent",
    "build_block_gdd_dashboard_content",
]
