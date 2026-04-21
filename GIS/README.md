# GIS

Geospatial reference assets for the Iron Horse Vineyard (IHV) capture area.

## Contents

### Top-level files

- `IHV 2026-03-25.kmz` — current vineyard boundary KML export (March 2025 survey).
- `IHV Sensors - Sheet1.csv` — sensor serial numbers mapped to physical deploy locations.
- `Field Capture Schedule.md` — field-day planning notes for drone and Insta360 I360 capture
  runs.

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
