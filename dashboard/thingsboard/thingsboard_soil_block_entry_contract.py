"""Define the shared widget-entry contract for soil-by-block dashboards.

Template discovery, quad-device enrichment, datasource generation, and layout
composition exchange immutable :class:`WidgetEntry` records through this
module. Each policy owner imports the record directly instead of coupling to
another stage in the generation pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WidgetEntry:
    """Represent one soil widget and its resolved live device metadata.

    Attributes:
        widget_id: Source or generated widget identifier.
        widget: ThingsBoard widget payload.
        device_name: Resolved ThingsBoard device name.
        block: Canonical block or ``UNASSIGNED`` when no mapping exists.
        label: Optional mapped device label.
        current_title: Existing widget title, falling back to ``device_name``.
    """

    widget_id: str
    widget: dict[str, Any]
    device_name: str
    block: str
    label: str | None
    current_title: str


__all__ = ["WidgetEntry"]
