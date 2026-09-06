"""Resolve sensor-sheet rows against normalized source indexes.

This pure owner bundles the ThingsBoard and PostGIS indexes used during enrichment and
resolves one sheet row to its matching source records. Row projection remains in
``enrich_sensor_sheet_rows``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from GIS.scripts.enrich_sensor_sheet_inventory import inventory_base_name
from GIS.scripts.enrich_sensor_sheet_postgis import (
    BlockBounds,
    BlockPolygons,
    PostGISReference,
)
from scripts.text_values import collapsed_text as _collapsed_text


@dataclass(frozen=True)
class SensorSheetRowEvidence:
    """Normalized identity and matched source records for one sensor-sheet row.

    Attributes:
        inventory_name: Normalized inventory device name from the sheet row.
        dev_eui: Normalized lowercase LoRaWAN device EUI.
        thingsboard: Matching ThingsBoard record, when one exists.
        postgis: Matching canonical PostGIS sensor record, when one exists.
    """

    inventory_name: str
    dev_eui: str
    thingsboard: dict[str, str] | None
    postgis: dict[str, Any] | None


@dataclass(frozen=True)
class SensorSheetEnrichmentReference:
    """Source indexes and vineyard geometry used by sensor-sheet row enrichment.

    Attributes:
        thingsboard_by_name: ThingsBoard records keyed by normalized display name.
        thingsboard_by_dev_eui: ThingsBoard records keyed by lowercase device EUI.
        postgis_by_name: Canonical PostGIS sensor records keyed by normalized sensor name.
        postgis_by_dev_eui: Canonical PostGIS sensor records keyed by lowercase device EUI.
        block_polygons: Vineyard polygon rings keyed by normalized block name.
        block_bounds: Bounding boxes corresponding to ``block_polygons``.
    """

    thingsboard_by_name: dict[str, dict[str, str]]
    thingsboard_by_dev_eui: dict[str, dict[str, str]]
    postgis_by_name: dict[str, dict[str, Any]]
    postgis_by_dev_eui: dict[str, dict[str, Any]]
    block_polygons: BlockPolygons
    block_bounds: BlockBounds

    @classmethod
    def from_postgis(
        cls,
        *,
        thingsboard_by_name: dict[str, dict[str, str]],
        thingsboard_by_dev_eui: dict[str, dict[str, str]],
        postgis: PostGISReference,
    ) -> SensorSheetEnrichmentReference:
        """Combine ThingsBoard indexes with one canonical PostGIS reference.

        Args:
            thingsboard_by_name: ThingsBoard records keyed by display name.
            thingsboard_by_dev_eui: ThingsBoard records keyed by lowercase device EUI.
            postgis: Canonical PostGIS sensor and vineyard-block reference.

        Returns:
            The complete reference required for sensor-sheet row enrichment.
        """

        return cls(
            thingsboard_by_name=thingsboard_by_name,
            thingsboard_by_dev_eui=thingsboard_by_dev_eui,
            postgis_by_name=postgis.sensors_by_name,
            postgis_by_dev_eui=postgis.sensors_by_dev_eui,
            block_polygons=postgis.block_polygons,
            block_bounds=postgis.block_bounds,
        )

    def evidence_for(self, row: dict[str, str]) -> SensorSheetRowEvidence:
        """Resolve normalized row identity and matching source records.

        Args:
            row: Merged sensor-sheet row containing inventory and operational identity fields.

        Returns:
            Normalized identity plus the preferred ThingsBoard and PostGIS records.
        """

        inventory_name = _collapsed_text(row.get("IDB Device Name"))
        dev_eui = _collapsed_text(row.get("euid")).lower()
        return SensorSheetRowEvidence(
            inventory_name=inventory_name,
            dev_eui=dev_eui,
            thingsboard=self._thingsboard_entry_for(
                row,
                inventory_name=inventory_name,
                dev_eui=dev_eui,
            ),
            postgis=self._postgis_entry_for(row, dev_eui=dev_eui),
        )

    def _thingsboard_entry_for(
        self,
        row: dict[str, str],
        *,
        inventory_name: str,
        dev_eui: str,
    ) -> dict[str, str] | None:
        """Find one row's ThingsBoard entry, matching DevEUI before inventory name.

        DevEUI is tried first, because a device can be renamed without changing it.

        Returns:
            The matched entry, or None when neither key matches.
        """
        if dev_eui:
            entry = self.thingsboard_by_dev_eui.get(dev_eui)
            if entry is not None:
                return entry
        for candidate in (
            inventory_name,
            inventory_base_name(inventory_name),
            _collapsed_text(row.get("Device Name")),
        ):
            if candidate and candidate in self.thingsboard_by_name:
                return self.thingsboard_by_name[candidate]
        return None

    def _postgis_entry_for(
        self,
        row: dict[str, str],
        *,
        dev_eui: str,
    ) -> dict[str, Any] | None:
        """Find one row's PostGIS entry, matching device name before DevEUI.

        Returns:
            The matched entry, or None when neither key matches.
        """

        entry = self.postgis_by_name.get(_collapsed_text(row.get("Device Name")))
        if entry is None and dev_eui:
            return self.postgis_by_dev_eui.get(dev_eui)
        return entry


__all__ = [
    "SensorSheetEnrichmentReference",
    "SensorSheetRowEvidence",
]
