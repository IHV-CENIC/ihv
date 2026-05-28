# GIS

Geospatial reference assets for the Iron Horse Vineyard (IHV) capture area.

## Contents

### Top-level files

- `IHV 2026-05-26.kmz` — current vineyard boundary KMZ export (May 2026 survey).
- `IHV Sensors.csv` — sensor deploy locations plus canonical telemetry identifiers and
  side-by-side coordinate provenance columns (`IDB Device Name`, `euid`, `Thingsboard coords`,
  `kmz coords`, `Nearest block (thingsboard)`, `Nearest block (kmz)`) and a `Fix` column
  sourced from KMZ `Fix Quality` placemark descriptions.
- `Field Capture Schedule.md` — field-day planning notes for drone and Insta360 I360 capture
  runs.

Normalize device placemark naming and icon styling inside `IHV 2026-05-26.kmz` with
`python3 tmp/normalize_ihv_kmz.py`. The helper renames any SE0X child placemarks that are not
already in the `SE0X-LS-# Sensor n` form, reuses the cross-icon style from `SE0X-LS-2 SOIL 1`
for all device point placemarks, leaves polygon and photo placemark styles untouched, and
normalizes each device-point description to this field order:

- `Device Name:`
- `Block:`
- `Label:`
- `Slope:`
- `Fix Quality:`
- `EUID:`

Description fields are filled from `IHV Sensors.csv` when available, with KMZ description
fallbacks for `Slope`, `Fix Quality`, and `EUID`.

Refresh the sensor sheet enrichment with `python3 tmp/enrich_sensor_sheet.py`. The helper uses
`IHV-LoRaWAN devices.xlsx` as the authoritative source for `IDB Device Name` and `euid`,
appends any workbook devices that are missing from `IHV Sensors.csv`, then refreshes live
`Thingsboard coords` from device attributes and `kmz coords` from point placemarks in
`IHV 2026-05-26.kmz`. When a workbook-appended row still has a blank `Block` but its gathered
coordinate evidence falls cleanly inside one vineyard polygon, the helper now backfills that
`Block` from `GIS/BLOCKS`. For `SE0X-LS-*` quad sensors, parent rows now use the dedicated SE0X
parent placemark coordinates in `kmz coords`, while the CSV output still includes separate rows
for each `SE0X-LS-* Sensor 1-4` placemark alongside the parent row.

### BLOCKS/

Per-block KML boundary polygons used by the media sorter to assign captured files to their
vineyard block. This is the **active** block-boundary dataset.

Default `--kml-dir` in [`scripts/ihv_sorter/runtime.py`](../scripts/ihv_sorter/runtime.py)
points here (`GIS/BLOCKS`).

### qgis/

QGIS project files for visualizing IHV spatial data:

- `ihv.qgz` — main QGIS project (vineyard boundary, block polygons, sensor locations).
- `Iron-Horse.qgs` — alternate QGIS project (promoted from `tmp/`).

### \_archive/

Superseded GIS assets kept for historical reference:

- `BLOCKS/` — copy of the block KML files before they were promoted to `GIS/BLOCKS/`.
- `BLOCKS.tar` — tarball of the same data.
- `IHV 2026-03-16.kmz`, `IHV 20260309.kmz`, `IHV_archive.kmz`, `IHV_dupes.kmz` — older vineyard
  boundary exports.
- `Iron-Horse.qgz` — older version of the main QGIS project.
- `IronHorseBlocks2013/`, `IronHorseBlocks2013.tar` — 2013-era block shapefile data.
- `ihv-blocks/` — block shapefile layer (`.shp`, `.dbf`, `.prj`, etc.).

## Related

- `scripts/ihv_sorter/` — pipeline that consumes `BLOCKS/` KML files for GPS-based media
  assignment; see `--kml-dir` flag in `runtime.py`.
- `metadata/I360_EMBEDDED.csv` — embedded camera metadata cross-referenced with GIS data.
- `tmp/analyze_drone_schedule_inputs.py` — candidate script for refreshing
  `drone_schedule_inputs.json` from GIS planning data (not yet promoted).
