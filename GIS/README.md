# GIS

Geospatial reference assets for the Iron Horse Vineyard (IHV) capture area.

## Contents

### Top-level files

- `IHV-2026-06-24.kmz` — current vineyard boundary KMZ export with the June 24 UgCS route
  boundaries for Big 1, Big 2, Big 3, Big 4, and Ca-Cc.
- `IHV-2026-06-24 sensors-blocks.kmz` — generated pruned review export containing only sensor
  point placemarks and block polygon placemarks, with photos, block labels, marker folders, and
  embedded photo resources removed.
- `IHV-2026-06-24 sensor-labels.kmz` — generated full KMZ export with sensor labels enlarged
  and renamed from `IHV Sensors.csv`; SE0X quad child placemarks keep their points but hide
  visible labels.
- `ugcs-export-2026-06-24-boundaries/` — generated KML route-boundary extract from the June 24
  UgCS JSON export, organized into one subfolder per source JSON filename with a
  `manifest.json` summary, per-mission `route-summary.csv` files, and a
  `route-summary-manifest.json` summary of those CSV outputs.
- `IHV Sensors.csv` — sensor deploy locations plus canonical telemetry identifiers and
  side-by-side coordinate provenance columns (`IDB Device Name`, `euid`, `Thingsboard coords`,
  `kmz coords`, `Nearest block (thingsboard)`, `Nearest block (kmz)`) and a `Fix` column
  sourced from KMZ `Fix Quality` placemark descriptions.
- `Field Capture Schedule.md` — field-day planning notes for drone and Insta360 I360 capture
  runs.

Run the GIS utilities from the repository root with package-module entrypoints; this keeps
shared `GIS`, `dashboard`, `map`, and `scripts` imports explicit and avoids per-script path
bootstrapping.

Normalize device placemark naming and icon styling inside `IHV-2026-06-24.kmz` with
`python3 -m GIS.kmz.normalize_ihv_kmz`. The helper renames any SE0X child placemarks that are
not already in the `SE0X-LS-# Sensor n` form, reuses the cross-icon style from
`SE0X-LS-2 SOIL 1` for all non-photo point placemarks except block-label anchors, leaves
polygon and photo placemark styles untouched, strips trailing `.kml` suffixes from imported
block document names, and normalizes each device-point description to this field order:

- `Device Name:`
- `Block:`
- `Label:`
- `Slope:`
- `Fix Quality:`
- `EUID:`

Description fields are filled from `IHV Sensors.csv` when available, with KMZ description
fallbacks for `Slope`, `Fix Quality`, and `EUID`.

Rebuild the canonical `Block Labels` folder inside `IHV-2026-06-24.kmz` with
`python3 -m GIS.kmz.add_block_labels_to_kmz`. The helper recomputes label placemarks from the
block polygons, preserves the dedicated block-label styles, and consumes any temporary
`<Block> Label Here` point placemarks that operators used as one-off manual anchors.

Internally, `GIS.kmz.kml_polygon_geometry` owns KML ring parsing, containment, bounds, and
interior-point candidates shared with the sorter and map boundary loader.
`GIS.kmz.kmz_label_geometry` retains only label-anchor and guide-line placement, so the command
above has one direct geometry contract.

Group direct photo placemarks into per-block `<block> Photos` folders with
`python3 -m GIS.kmz.organize_ihv_kmz_photos 'GIS/IHV-2026-06-24.kmz'`. The helper moves photo
placemarks that still sit directly under each block `Document` into a dedicated photo folder so
the KMZ stays easier to browse after new field-photo imports.

Promote per-block presentation folders into shared top-level `Photos` and `Markers` folders
with `python3 -m GIS.kmz.reorganize_kmz_presentation`. The helper defaults to the canonical
`IHV-2026-06-24.kmz` asset, preserves moved placemark style references by cloning any required
styles to the top level, and can recolor icon/label styles bright green with `--bright-green`
for review-oriented exports.

Create the sensor/block-only review export with `python3 -m GIS.kmz.create_sensor_block_kmz`.
The helper reads `IHV-2026-06-24.kmz` and writes `IHV-2026-06-24 sensors-blocks.kmz`, retaining
only device sensor point placemarks and vineyard block polygon placemarks while pruning photo
placemarks, block-label placemarks, marker folders, unused styles, and embedded photo
resources.

Extract route boundary polygons from a UgCS JSON export with
`python3 -m GIS.scripts.extract_ugcs_route_boundaries`. The helper reads a local JSON
file/directory or an S3 prefix, skips hidden AppleDouble sidecars and waypoint-only routes,
converts radian-looking UgCS coordinates into KML degrees, and writes one KML file per
polygon-bearing route under a source-filename folder. The June 24 export can be regenerated
with:

```bash
python3 -m GIS.scripts.extract_ugcs_route_boundaries \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output GIS/ugcs-export-2026-06-24-boundaries \
  --clean
```

Write route-parameter CSV summaries beside those KML folders with
`python3 -m GIS.scripts.extract_ugcs_route_summaries`. The helper reads the same UgCS JSON
sources, skips non-mission JSON payloads, links each row to its generated route KML when the
route has a boundary, infers covered blocks from `IHV-2026-06-24.kmz`, and records vehicle
profile, route altitude/speed settings, pattern parameters, waypoint coordinates, and camera
actions. Both commands use the same deterministic boundary-output planner, so each CSV
`route_kml` link matches the emitted KML path exactly, including duplicate route-name suffixes.
Run the boundary export before regenerating summaries when rebuilding the output directory.

The route implementation keeps direct ownership boundaries: `ugcs_route_sources.py` owns the
shared local/S3 CLI flags and source loading, `ugcs_route_points.py` owns the coordinate-unit
flag plus degree/radian normalization, `ugcs_route_boundaries.py` extracts polygon-bearing
route records, `ugcs_route_outputs.py` owns the shared default output root and deterministic
KML paths, and `ugcs_route_coverage.py` derives vineyard-block evidence. The boundary and
summary package entrypoints retain only their command-specific options and rendering. The
retired `ugcs_route_geometry.py` catch-all module has no compatibility import path.

The June 24 CSVs can be regenerated with:

```bash
python3 -m GIS.scripts.extract_ugcs_route_summaries \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output GIS/ugcs-export-2026-06-24-boundaries
```

Create the large sensor-label review export with `python3 -m GIS.kmz.create_sensor_label_kmz`.
The helper reads `IHV-2026-06-24.kmz`, loads `Label` and `Slope` values from `IHV Sensors.csv`,
writes `IHV-2026-06-24 sensor-labels.kmz`, scales sensor label styles by 1.5x, and assigns
no-label styles to SE0X child sensor placemarks so only each quad parent shows the visible
label.

Refresh the sensor sheet enrichment with `python3 -m GIS.scripts.enrich_sensor_sheet`. The
helper uses `IHV-LoRaWAN devices.xlsx` as the authoritative source for `IDB Device Name` and
`euid`, appends any workbook devices that are missing from `IHV Sensors.csv`, then refreshes
live `Thingsboard coords` from device attributes and `kmz coords` from point placemarks in
`IHV-2026-06-24.kmz`. When a workbook-appended row still has a blank `Block` but its gathered
coordinate evidence falls cleanly inside one vineyard polygon, the helper now backfills that
`Block` from `IHV-2026-06-24.kmz`. For `SE0X-LS-*` quad sensors, parent rows now use the
dedicated SE0X parent placemark coordinates in `kmz coords`, while the CSV output still
includes separate rows for each `SE0X-LS-* Sensor 1-4` placemark alongside the parent row.

Internally, `enrich_sensor_sheet_kmz_points` owns KMZ archive/XML reading and normalized point
records. `enrich_sensor_sheet_kmz` owns only sensor-sheet matching, coordinate formatting,
fix-quality selection, and SE0X row expansion. `enrich_sensor_sheet_rows` owns CSV header
normalization, ThingsBoard coordinate formatting, and row-level application of coordinate,
fix-quality, and block evidence. The `enrich_sensor_sheet` package command retains
authenticated source loading and CSV reads/writes without re-exporting those pure row
transforms.

### IHV-2026-06-24.kmz

The current vineyard boundary source used by the media sorter and UgCS route summaries. The
sorter defaults to this file through its `--boundary-source` option.

### field_capture/

Checked-in planning and validation assets used by
[`Field Capture Schedule.md`](Field%20Capture%20Schedule.md):

- `analyze_drone_schedule_inputs.py` — refreshes the cached field-capture planning inputs.
- `drone_schedule_inputs_sources.py` — parses checked-in sensor and KML planning sources.
- `drone_schedule_planning.py` — builds pure block ranking, priority-tier, and cadence records.
- `IHV_doc.kml` — checked-in KML source for the planning helper.
- `drone_schedule_inputs.json` — cached planning payload consumed by the field-capture notes.
- `metadata_dumps/` — checked-in ExifTool and ffprobe samples used by the planning helper and
  the i360 metadata table builder.
- `roundtrip/` — KML/CSV roundtrip validation artifacts promoted out of `tmp/`.

See [`field_capture/README.md`](field_capture/README.md) for the asset index.

### qgis/

QGIS project files for visualizing IHV spatial data:

- `ihv.qgz` — main QGIS project (vineyard boundary, block polygons, sensor locations).
- `Iron-Horse.qgs` — alternate QGIS project (promoted from `tmp/`).

### \_archive/

Superseded GIS assets kept for historical reference:

- `BLOCKS/` — archived per-block KML extract.
- `BLOCKS.tar` — tarball of the same data.
- `IHV 2026-03-16.kmz`, `IHV 20260309.kmz`, `IHV_archive.kmz`, `IHV_dupes.kmz` — older vineyard
  boundary exports.
- `Iron-Horse.qgz` — older version of the main QGIS project.
- `IronHorseBlocks2013/`, `IronHorseBlocks2013.tar` — 2013-era block shapefile data.
- `ihv-blocks/` — block shapefile layer (`.shp`, `.dbf`, `.prj`, etc.).

## Related

- `scripts/ihv_sorter/` — pipeline that uses the current KMZ boundary source for GPS-based
  media assignment; see `--boundary-source` in `scripts/ihv_sorter/sorter_cli.py`.
- `metadata/I360_EMBEDDED.csv` — embedded camera metadata cross-referenced with GIS data.
- `field_capture/README.md` — index of the field-capture planning helper, cached inputs,
  checked-in metadata dumps, and roundtrip validation artifacts.
