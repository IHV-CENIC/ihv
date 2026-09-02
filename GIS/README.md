# GIS

Geospatial reference assets for the Iron Horse Vineyard (IHV) capture area.

## Contents

### Top-level files

- `IHV-2026-06-24.kmz` — archived migration snapshot retained for reproducibility. Its complete
  binary payload, KML, features, styles, schemas, hierarchy, and embedded resources are stored
  in PostGIS under `gis.map_catalog_gis_*`; it is not an operational GIS reference.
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
- `IHV Sensors.csv` — sensor deployment inventory enriched from live PostGIS and ThingsBoard,
  including `PostGIS coords`, `Altitude ASL (m, NAVD88)`, `Firmware version`, and nearest-block
  evidence.
- `Field Capture Schedule.md` — field-day planning notes for drone and Insta360 I360 capture
  runs.

Run the GIS utilities from the repository root with package-module entrypoints; this keeps
shared `GIS`, `dashboard`, `map`, and `scripts` imports explicit and avoids per-script path
bootstrapping.

The `GIS.kmz` commands below are archive/export maintenance tools only. Normalize device
placemark naming and icon styling inside `IHV-2026-06-24.kmz` with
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

Rebuild the archived snapshot's `Block Labels` folder inside `IHV-2026-06-24.kmz` with
`python3 -m GIS.kmz.add_block_labels_to_kmz`. The helper recomputes label placemarks from the
block polygons, preserves the dedicated block-label styles, and consumes any temporary
`<Block> Label Here` point placemarks that operators used as one-off manual anchors.

Internally, `GIS.kmz.kml_polygon_geometry` owns KML ring parsing plus shared planar
containment, GeoJSON-ordered coordinate bounds, centroid, and segment-distance primitives. KMZ
label placement, sorter polygon prefilters, map boundary and capture records, and public COG
inspection all reuse that coordinate-bounds contract while retaining their own parsing and
serialization policy. `GIS.kmz.polygon_interior_search` directly owns signed edge distance,
polylabel search, and sampled target clamping. `GIS.kmz.kmz_label_geometry` retains
label-anchor and guide-line math, while `GIS.kmz.kmz_label_placement` resolves each placemark's
point, stacked, or rotated-line representation before rendering.

Generic ElementTree operations also have direct owners: `GIS.scripts.xml_namespaces` provides
namespace-independent local tag names shared by KML reference parsing and GPX sidecars.
`GIS.kmz.kml_tree_queries` exposes KML namespaces, normalized names, structural traversal,
geometry-presence checks, style references, and archive references without mutation;
`GIS.kmz.kml_tree_mutations` owns child creation, text updates, placemark name/style changes,
and scope-selected named-element removal. Presentation replacement selects direct children,
while block-label regeneration selects the complete descendant tree without a rendering-layer
deletion wrapper.

`GIS.kmz.kmz_io` owns both atomic `doc.kml` archive replacement and the shared ElementTree
parse, mutate, and UTF-8 serialization lifecycle. ElementTree commands provide only their
domain mutation plus any required payload sanitizer or resource-copy filter; the minidom photo
organizer continues to use the raw-payload writer because its XML representation is distinct.
`GIS.kmz.kmz_command` owns the ElementTree commands' complete CLI lifecycle: parser
construction, common `--input`/`--output` options, command-specific argument registration,
input-derived output resolution, mutation dispatch, expected filesystem/archive/XML error
boundary, exit status, and ordered terminal emission. Block-label, normalization, presentation,
sensor/block, and sensor-label commands bind their defaults, extra arguments, mutation
functions, result types, and exact operator messages directly to that owner without local
command wrappers; the minidom photo organizer retains its separate positional-path and dry-run
lifecycle.

Group direct photo placemarks into per-block `<block> Photos` folders with
`python3 -m GIS.kmz.organize_ihv_kmz_photos 'GIS/IHV-2026-06-24.kmz'`. The helper moves photo
placemarks that still sit directly under each block `Document` into a dedicated photo folder so
the KMZ stays easier to browse after new field-photo imports.

Promote per-block presentation folders into shared top-level `Photos` and `Markers` folders
with `python3 -m GIS.kmz.reorganize_kmz_presentation`. The helper defaults to the archived
`IHV-2026-06-24.kmz` snapshot, preserves moved placemark style references by cloning any
required styles to the top level, and can recolor icon/label styles bright green with
`--bright-green` for review-oriented exports.

Create the sensor/block-only review export with `python3 -m GIS.kmz.create_sensor_block_kmz`.
The helper reads `IHV-2026-06-24.kmz` and writes `IHV-2026-06-24 sensors-blocks.kmz`, retaining
only device sensor point placemarks and vineyard block polygon placemarks while pruning photo
placemarks, block-label placemarks, marker folders, unused styles, and embedded photo
resources. Polygon detection and placemark traversal use the shared `kml_tree_queries` owners;
the exporter retains only its sensor, folder, summary, and resource-copy policy.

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
route has a boundary, infers covered blocks from the live PostGIS boundary table, and records
vehicle profile, route altitude/speed settings, pattern parameters, waypoint coordinates, and
camera actions. Both commands use the same deterministic boundary-output planner, so each CSV
`route_kml` link matches the emitted KML path exactly, including duplicate route-name suffixes.
Each command binds its parser factory and export operation directly to the shared
`ugcs_route_cli` lifecycle, which creates a fresh command-specific parser for every invocation
before resolving sources and emitting the final JSON report. Run the boundary export before
regenerating summaries when rebuilding the output directory.

The route implementation keeps direct ownership boundaries: `ugcs_route_source_arguments.py`
owns the shared local/S3 flags and environment-backed defaults, `ugcs_route_cli.py` composes
those flags with the common output/coordinate options and owns argument-to-source loading plus
the export/report/status lifecycle shared by both route commands, and `ugcs_route_sources.py`
owns the source payload contract, JSON filtering, and deterministic local/S3 payload loading.
Repository-wide `scripts.s3_cli` owns AWS command construction, response validation, and
paginated raw-object listing; `scripts.numeric_values` owns finite-float conversion while
`ugcs_route_points.py` retains coordinate-unit and point normalization;
`ugcs_route_boundaries.py` extracts polygon-bearing route records; `ugcs_route_outputs.py` owns
path sanitization, the shared default output root, and deterministic KML paths; and
`GIS.kmz.kml_tree_mutations` supplies the namespaced child creation and text mutation used by
the boundary KML renderer; `ugcs_route_coverage.py` derives vineyard-block evidence. For CSV
summaries, `ugcs_route_segment_values.py` normalizes one segment's waypoint, polygon, pattern,
altitude, camera, and action values; `ugcs_route_summary_segments.py` aggregates those typed
values across a route; `scripts.text_values` owns present optional text stripping shared with
map ingestion and sorted unique non-empty strings shared with dashboard-variable aggregation;
`ugcs_route_summary_values.py` renders stable JSON, scalar, timestamp, and joined-value cells;
and `ugcs_route_summary_rows.py` selects mission, route, and vehicle fields and assembles each
row. The summary-value owner retains blank, scalar, and separator policy while using
`scripts.time_helpers.format_unix_timestamp_ms` for whole-second UTC mission timestamps. The
boundary and summary entrypoints retain only command-specific options and rendering, and the
shared route CLI delegates canonical operator output to
`scripts.json_helpers.emit_json_report`. The retired `ugcs_route_geometry.py` catch-all module
has no compatibility import path.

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
helper uses `IHV-LoRaWAN devices.xlsx` for inventory identity, live ThingsBoard attributes and
latest telemetry for device coordinates and firmware, and `gis.map_catalog_sensors` plus
`gis.map_catalog_boundaries` for field-GPS coordinates, NAVD88 ASL altitude, and
`vineyard_block` geometry. UgCS route boundaries are excluded from both nearest-block columns.
Thirty-eight field points have measured ASL height, and `Apogee SU-221 UV` derives its ASL
height and coordinates from the co-mounted ATMOS 41. `EM500-PP-4842` and
`SenseCAP-S2103-CO2-1`, whose archived heights were zero placeholders, derive the 60.537 m
NAVD88 ASL height from the nearby `SenseCAP-S2103-CO2-2` Office reference. The two operational
devices without field points and unavailable firmware values are written as `unknown`.
`RS485-LS-US915` and `WT201-915M` are deployed at another location; the shared sensor-inventory
policy excludes them by name or DevEUI from the operational CSV, PostGIS adapters, dashboard
mapping, and ThingsBoard location sync while retaining them in the source workbook. The command
has no KMZ read or fallback path.

Internally, `enrich_sensor_sheet_postgis` owns authenticated PostGIS reference loading and
lookup construction. `enrich_sensor_sheet_reference` combines the ThingsBoard and PostGIS
indexes with vineyard geometry and resolves each row to its normalized source evidence.
`enrich_sensor_sheet_inventory_matching` owns EUI, unique-name, suffix-hint, and placeholder
family resolution; `enrich_sensor_sheet_inventory_rows` owns matched overlays, missing-device
row synthesis, and ordered inventory merging. `enrich_sensor_sheet_rows` owns CSV headers and
projects normalized evidence into output fields and block suggestions. The
`enrich_sensor_sheet` package command composes the direct owners and writes the maintained CSV.
It and `generate_device_block_map` reuse `sensor_sheet_command` for the canonical sensor CSV
and ThingsBoard configuration defaults, page-size/output arguments, expected source failures,
and exit status; their enrichment, mapping, and output policies remain independent. Generic
surrounding and internal whitespace collapse belongs to `scripts.text_values` and is consumed
directly by inventory, KMZ, UgCS, dashboard-attribute, and map-reference code. The focused
`GIS.scripts.text_normalization` owner applies one blank-and-dash placeholder contract directly
to block and other optional GIS fields, alongside distinct EUI-hint and fix-label policy; it no
longer exposes a block-named forwarding alias or re-exports the repository primitive.

### PostGIS GIS reference

`gis.map_catalog_boundaries` and `gis.map_catalog_sensors` are the operational boundary and
field-GPS projections. `gis.map_catalog_gis_archives`, `gis.map_catalog_gis_features`, and
`gis.map_catalog_gis_resources` retain the complete June 24 snapshot and its queryable
placemarks. Use `python -m map.ingestion.cli --store-kind live migrate-gis-reference` only to
repeat or verify the historical migration; downstream workflows read PostGIS.

`map.ingestion.gis_reference_archive` owns KMZ integrity, entry manifests, original binary
payloads, and embedded-resource retention. `gis_reference_kml` parses retained payloads and
composes their summary, `gis_reference_kml_queries` owns document and definition queries over
the shared XML local-name contract, and `gis_reference_feature_records` owns hierarchy,
Placemark metadata, embedded references, and archive resource-path normalization.
`gis_reference_geometry` remains the direct recursive geometry owner. The archive command
consumes those contracts without exposing XML parsing through the ZIP boundary.

### field_capture/

Checked-in planning and validation assets used by
[`Field Capture Schedule.md`](Field%20Capture%20Schedule.md):

- `analyze_drone_schedule_inputs.py` — refreshes the cached field-capture planning inputs
  through the repository JSON artifact writer.
- `drone_schedule_inputs_sources.py` — parses PostGIS sensor and physical-block planning data.
- `drone_schedule_blocks.py` — calibrates drone timing and builds ranked per-block estimates.
- `drone_schedule_cadence.py` — aggregates ranked blocks into tier and weekly-cadence records.
- `IHV_doc.kml` — retained historical planning snapshot, not an operational GIS input.
- `drone_schedule_inputs.json` — cached planning payload consumed by the field-capture notes.
- `metadata_dumps/` — checked-in ExifTool and ffprobe samples used by the planning helper and
  the i360 metadata table builder.
- `roundtrip/` — historical KML roundtrip validation artifacts promoted out of `tmp/`.

See [`field_capture/README.md`](field_capture/README.md) for the asset index.

### qgis/

QGIS project files for visualizing IHV spatial data:

- `qgis/ihv-qgis.qgz` — main project. Its fine-grained read-only block, sensor, marker, photo,
  and dataset layers are filtered views of the live `ihv-cenic` PostGIS database through the
  local Kubernetes tunnel. Sensor block groups expose each sensor separately, friendly sensor
  `label` values and live block names supply the map labels, and the project does not open the
  checked-in GeoPackages.
- `qgis/*.gpkg` — retained import, refactoring, and historical presentation artifacts, not
  operational project data sources.

Start the tunnel and configure encrypted QGIS authentication as described in
[`map/QGIS.md`](../map/QGIS.md) before opening the project.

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

- `scripts/ihv_sorter/` — pipeline that materializes transient parser input from live PostGIS
  boundaries for GPS-based media assignment.
- `metadata/I360_EMBEDDED.csv` — embedded camera metadata cross-referenced with GIS data.
- `field_capture/README.md` — index of the field-capture planning helper, cached inputs,
  checked-in metadata dumps, and roundtrip validation artifacts.
