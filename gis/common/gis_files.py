"""Name the checked-in GIS files that GIS and sensor commands read.

GIS commands, the sensor inventory tools, and field-capture planning import these paths. The
ingestion catalog commands keep their own repository-relative source names for the inventory
and the snapshot, because the catalog stores those names. A file move needs an edit here and
in those catalog commands. Each path here is absolute and resolves from this checkout. Each
command keeps its own output name. The KMZ exports write into ``GIS_ROOT``.

Attributes:
    GIS_ROOT: The ``gis/`` folder of this checkout.
    SENSOR_INVENTORY_CSV: Sensor deployment inventory, enriched from live PostGIS and
        ThingsBoard.
    DEVICE_INVENTORY_XLSX: LoRaWAN device workbook that sensor-sheet enrichment reads.
    ARCHIVED_SNAPSHOT_KMZ: Archived June 24 migration snapshot that the KMZ maintenance and
        export commands read.
"""

from __future__ import annotations

from pathlib import Path

GIS_ROOT = Path(__file__).resolve().parents[1]
SENSOR_INVENTORY_CSV = GIS_ROOT / "data" / "IHV Sensors.csv"
DEVICE_INVENTORY_XLSX = GIS_ROOT / "data" / "IHV-LoRaWAN Devices.xlsx"
ARCHIVED_SNAPSHOT_KMZ = GIS_ROOT / "maps" / "IHV-2026-06-24.kmz"

__all__ = [
    "ARCHIVED_SNAPSHOT_KMZ",
    "DEVICE_INVENTORY_XLSX",
    "GIS_ROOT",
    "SENSOR_INVENTORY_CSV",
]
