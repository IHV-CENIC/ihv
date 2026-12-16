# GIS

Geospatial reference assets for the Iron Horse Vineyard (IHV) capture area. Before December 13,
2026, this folder was `GIS/`.

## Contents

### Files

`common/gis_files.py` names the archived snapshot and both inventories. The GIS commands,
field-capture planning, and the sensor inventory tools import these names. The ingestion
catalog commands keep their own repository-relative source names, because the catalog stores
them. A file move needs an edit in both places.

- `maps/IHV-2026-06-24.kmz`: archived migration snapshot retained for reproducibility. PostGIS
  holds its complete binary payload, KML, features, styles, schemas, hierarchy, and embedded
  resources under `gis.map_catalog_gis_*`. It is not an operational GIS reference.

- `IHV-2026-06-24 sensors-blocks.kmz`: generated pruned review export. It contains only sensor
  point placemarks and block polygon placemarks. The export drops photos, block labels, marker
  folders, and embedded photo resources.

- `IHV-2026-06-24 sensor-labels.kmz`: generated full KMZ export with sensor labels enlarged and
  renamed from `IHV Sensors.csv`. SE0X quad child placemarks keep their points but hide visible
  labels.

- `ugcs-export-2026-06-24-boundaries/`: generated KML route-boundary extract from the June 24
  UgCS JSON export. It holds one subfolder per source JSON filename. Each subfolder carries a
  `manifest.json` summary and per-mission `route-summary.csv` files, and a
  `route-summary-manifest.json` summarizes those CSV outputs.

- `data/IHV Sensors.csv`: sensor deployment inventory enriched from live PostGIS and
  ThingsBoard. It includes `PostGIS coords`, `Altitude ASL (m, NAVD88)`, `Firmware version`,
  and nearest-block evidence.

- `data/IHV-LoRaWAN Devices.xlsx`: LoRaWAN device workbook that sensor-sheet enrichment reads.

- `_archive/Field Capture Schedule.md`: archived field-day planning notes for drone and
  Insta360 I360 capture runs.

Run the GIS utilities from the repository root with package-module entrypoints. This keeps
shared `GIS`, `dashboard`, `map`, and `scripts` imports explicit and avoids per-script path
bootstrapping.

### Normalize the archived snapshot

The `gis.kmz` commands below are archive/export maintenance tools only. Normalize device
placemark naming and icon styling inside `IHV-2026-06-24.kmz` with
`python3 -m gis.kmz.normalize_ihv_kmz`. The helper does five things:

- rename any SE0X child placemarks that are not already in the `SE0X-LS-# Sensor n` form
- reuse the cross-icon style from `SE0X-LS-2 SOIL 1` for all non-photo point placemarks except
  block-label anchors
- leave polygon and photo placemark styles untouched
- strip trailing `.kml` suffixes from imported block document names
- normalize each device-point description to a fixed field order

That field order is:

- `Device Name:`
- `Block:`
- `Label:`
- `Slope:`
- `Fix Quality:`
- `EUID:`

The helper fills description fields from `IHV Sensors.csv` when available. KMZ descriptions
supply fallbacks for `Slope`, `Fix Quality`, and `EUID`.

Rebuild the `Block Labels` folder of the archived snapshot inside `IHV-2026-06-24.kmz` with
`python3 -m gis.kmz.add_block_labels_to_kmz`. The helper recomputes label placemarks from the
block polygons and preserves the dedicated block-label styles. It consumes any temporary
`<Block> Label Here` point placemarks that we used as one-off manual anchors.

Normalization owns its private container, device-name, style, description, and presence
mutations. `kmz_placemark_roles` classifies device inclusion and style eligibility once before
mutation. Sensor/block and sensor-label exports share that classification. A device marker can
use a protected block-label style: exports retain it while normalization preserves its style.
`kml_text_helpers` owns the payload sanitizer shared by all three commands.

### KMZ geometry and XML owners

KMZ geometry and block-label updates use these modules:

- `common.gis.kml_polygon_geometry` reads coordinate rings from KML elements.
- `common.values.planar_polygon` provides planar containment, GeoJSON-ordered coordinate
  bounds, centroid, and segment distance.
- `gis.kmz.polygon_interior_search` directly owns signed edge distance, polylabel search, and
  sampled target clamping.
- `gis.kmz.kmz_label_geometry` retains label-anchor and guide-line math.
- `gis.kmz.add_block_labels_to_kmz` owns complete block-label updates with private manual
  anchors, placement, label records, styles, and rendering. Point and line records select their
  style. Shared archive I/O retains XML serialization and atomic replacement.

KMZ label placement, sorter polygon prefilters, map boundary and capture records, and public
COG inspection all reuse that coordinate-bounds contract. Each one retains its own parsing and
serialization policy.

Generic ElementTree operations also have direct owners:

- `common.gis.xml_namespaces` owns namespace-independent local tag names shared by KML
  reference parsing and GPX sidecars.
- `common.gis.kml_tree_queries` exposes KML namespaces, normalized names, structural traversal,
  geometry-presence checks, style references, and archive references without mutation.
- `gis.common.kml_tree_mutations` owns child creation, text updates, placemark name/style
  changes, and scope-selected named-element removal.

Presentation replacement selects direct children. Block-label regeneration selects the complete
descendant tree without a rendering-layer deletion wrapper.

`gis.kmz.kmz_io` owns both atomic `doc.kml` archive replacement and the shared ElementTree
parse, mutate, and UTF-8 serialization lifecycle. ElementTree commands carry only their domain
mutation plus any required payload sanitizer or resource-copy filter. The minidom photo
organizer continues to use the raw-payload writer because its XML representation is distinct.

`gis.kmz.kmz_command` owns the complete CLI lifecycle of the ElementTree commands:

- parser construction with the common `--input` and `--output` options
- command-specific argument registration
- input-derived output resolution
- mutation dispatch
- the expected filesystem, archive, and XML error boundary
- exit status and ordered terminal emission

Block-label, normalization, presentation, sensor/block, and sensor-label commands bind directly
to that owner without local command wrappers. They bind their defaults, extra arguments,
mutation functions, result types, and exact operator messages. The minidom photo organizer
retains its separate positional-path and dry-run lifecycle.

### Presentation and review exports

Group direct photo placemarks into per-block `<block> Photos` folders with
`python3 -m gis.kmz.organize_ihv_kmz_photos 'gis/maps/IHV-2026-06-24.kmz'`. The helper moves
photo placemarks that still sit directly under each block `Document` into a dedicated photo
folder. The KMZ then stays easier to browse after new field-photo imports.

Promote per-block presentation folders into shared top-level `Photos` and `Markers` folders
with `python3 -m gis.kmz.reorganize_kmz_presentation`. The helper defaults to the archived
`IHV-2026-06-24.kmz` snapshot. It preserves moved placemark style references by cloning any
required styles to the top level. It can recolor icon/label styles bright green with
`--bright-green` for review-oriented exports.

Create the sensor/block-only review export with `python3 -m gis.kmz.create_sensor_block_kmz`.
The helper reads `IHV-2026-06-24.kmz` and writes `IHV-2026-06-24 sensors-blocks.kmz`. It
retains only device sensor point placemarks and vineyard block polygon placemarks. It prunes
photo placemarks, block-label placemarks, marker folders, unused styles, and embedded photo
resources. Polygon detection and placemark traversal use the shared `kml_tree_queries` owners.
The exporter retains only its sensor, folder, summary, and resource-copy policy.

Create the large sensor-label review export with `python3 -m gis.kmz.create_sensor_label_kmz`.
The helper reads `IHV-2026-06-24.kmz` and loads `Label` and `Slope` values from
`IHV Sensors.csv`. It writes `IHV-2026-06-24 sensor-labels.kmz` and scales sensor label styles
by 1.5x. It assigns no-label styles to SE0X child sensor placemarks, so only each quad parent
shows the visible label.

### UgCS route exports

Extract route boundary polygons from a UgCS JSON export with
`python3 -m gis.ugcs.extract_route_boundaries`. The helper reads a local JSON file/directory or
an S3 prefix. It skips hidden AppleDouble sidecars and waypoint-only routes. It converts
radian-looking UgCS coordinates into KML degrees. It writes one KML file per polygon-bearing
route under a source-filename folder.

Regenerate the June 24 export with:

```bash
python3 -m gis.ugcs.extract_route_boundaries \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output gis/ugcs-export-2026-06-24-boundaries \
  --clean
```

Write route-parameter CSV summaries beside those KML folders with
`python3 -m gis.ugcs.extract_route_summaries`. The helper reads the same UgCS JSON sources and
skips non-mission JSON payloads. It links each row to its generated route KML when the route
has a boundary. It infers covered blocks from the live PostGIS boundary table. It records
vehicle profile, route altitude/speed settings, pattern parameters, waypoint coordinates, and
camera actions.

Both commands use the same deterministic boundary-output planner. Each CSV `route_kml` link
therefore matches the emitted KML path exactly, including duplicate route-name suffixes. Each
command binds its parser factory and export operation directly to the shared `route_cli`
lifecycle. That lifecycle creates a fresh command-specific parser for every invocation before
it resolves sources and emits the final JSON report. Run the boundary export before
regenerating summaries when rebuilding the output directory.

Regenerate the June 24 CSVs with:

```bash
python3 -m gis.ugcs.extract_route_summaries \
  --s3-uri s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --output gis/ugcs-export-2026-06-24-boundaries
```

The route implementation keeps direct ownership boundaries:

- `route_source_arguments.py` owns the shared local/S3 flags and environment-backed defaults.

- `route_cli.py` composes those flags with the common output/coordinate options. It owns
  argument-to-source loading plus the export/report/status lifecycle that both route commands
  share.

- `route_sources.py` owns the source payload contract, JSON filtering, and deterministic
  local/S3 payload loading.

- `route_points.py` retains coordinate-unit and point normalization.

- `route_boundaries.py` extracts polygon-bearing route records.

- `route_outputs.py` owns path sanitization, the shared default output root, and deterministic
  KML paths.

- `route_coverage.py` derives vineyard-block evidence.

For CSV summaries:

- `route_summary_rows.py` owns complete mission-to-row transformation. Segment decoding, action
  filtering, and ordered aggregation stay private within that owner.
- `route_summary_values.py` renders stable JSON, scalar, timestamp, and joined-value cells.

Shared repository owners support both route commands:

- `common.gis.coordinate_parsing` owns compact decimal formatting for coordinates and summary
  cells.

- `common.s3.cli` owns AWS command construction, response validation, and paginated raw-object
  listing.
- `common.values.numeric_values` owns finite-float conversion.
- `common.values.text_values` owns present optional text stripping shared with map ingestion,
  and sorted unique non-empty strings shared with dashboard-variable aggregation.
- `gis.common.kml_tree_mutations` supplies the namespaced child creation and text mutation that
  the boundary KML renderer uses.

The summary-value owner retains blank, scalar, and separator policy. It uses
`common.values.time_helpers.format_unix_timestamp_ms` for whole-second UTC mission timestamps.
The boundary and summary entrypoints retain only command-specific options and rendering. The
shared route CLI delegates canonical operator output to
`common.io.json_helpers.emit_json_report`. No catch-all geometry module sits between them.

### Sensor sheet enrichment

Refresh the sensor sheet enrichment with `python3 -m gis.sensor_sheet.enrich`. The helper uses
`IHV-LoRaWAN devices.xlsx` for inventory identity. It uses live ThingsBoard attributes and
latest telemetry for device coordinates and firmware. It uses `gis.map_catalog_sensors` plus
`gis.map_catalog_boundaries` for field-GPS coordinates, NAVD88 ASL altitude, and
`vineyard_block` geometry. Both nearest-block columns exclude UgCS route boundaries.

Thirty-eight field points carry a measured ASL height. The `Apogee SU-221 UV` device derives
its ASL height and coordinates from the co-mounted ATMOS 41. The `EM500-PP-4842` and
`SenseCAP-S2103-CO2-1` devices had zero placeholders for archived height. They derive the
60.537 m NAVD88 ASL height from the nearby `SenseCAP-S2103-CO2-2` Office reference.

The CSV writes `unknown` for the two operational devices without field points and for
unavailable firmware values. The `RS485-LS-US915` and `WT201-915M` devices sit at another
location. The `EM300-DI` registration has no current or future IHV deployment. The shared
[sensor-inventory policy](../sensors/inventory/sensor_inventory_policy.py) excludes all three
by name or DevEUI. That exclusion covers the operational CSV, PostGIS adapters, dashboard
mapping, and ThingsBoard location sync. The source workbook still retains them. The checked-in
CSV still lists `EM300-DI` until its next live regeneration. The command has no KMZ read or
fallback path.

Automatic block inference uses PostGIS coordinates from direct inventory rows. Per-field
nearest-block suggestions can inspect the other coordinate fields separately.

Focused modules own the enrichment internals:

- `postgis` owns authenticated PostGIS reference loading and lookup construction.
- `reference` combines the ThingsBoard and PostGIS indexes with vineyard geometry and resolves
  each row to its normalized source evidence.
- `inventory_names` owns shared name normalization, family keys, and default descriptions.
- `inventory` owns complete workbook inventory enrichment: filtering, ordered EUI, hint, name,
  and placeholder matching, deployed-name preservation, overlays, missing-device synthesis, and
  stable row merging. Only loading and merging are public.

- `rows` owns CSV headers and projects normalized evidence into output fields and block
  suggestions.

The `enrich` package command composes the direct owners and writes the maintained CSV. It and
`generate_device_block_map` reuse `command` for the canonical sensor CSV and ThingsBoard
configuration defaults, page-size/output arguments, expected source failures, and exit status.
Their enrichment, mapping, and output policies remain independent.

Generic surrounding and internal whitespace collapse belongs to `common.values.text_values`.
Inventory, KMZ, UgCS, dashboard-attribute, and map-reference code consume it directly. The
focused `gis.common.text_normalization` owner applies one blank-and-dash placeholder contract
directly to block and other optional GIS fields. It also owns distinct EUI-hint and fix-label
policy. It no longer exposes a block-named forwarding alias or re-exports the repository
primitive.

### PostGIS GIS reference

`gis.map_catalog_boundaries` and `gis.map_catalog_sensors` are the operational boundary and
field-GPS projections. `gis.map_catalog_gis_archives`, `gis.map_catalog_gis_features`, and
`gis.map_catalog_gis_resources` retain the complete June 24 snapshot and its queryable
placemarks. Use `python -m ingestion.commands.cli --store-kind live migrate-gis-reference` only
to repeat or verify the historical migration. Downstream workflows read PostGIS.

The archive contract has four owners:

- `ingestion.spatial.gis_reference.archive` owns complete archive retention, ZIP manifests,
  embedded resource joins and binary parity.
- `ingestion.spatial.gis_reference.kml` owns KML hierarchy, feature identity, embedded
  references and normalized feature projection.
- `ingestion.spatial.gis_reference.kml_queries` owns document and definition queries over the
  shared XML local-name contract.
- `ingestion.spatial.gis_reference.geometry` owns recursive geometry conversion and coordinate
  counts.

The archive command and catalog save consume the complete archive result. Intermediate KML and
feature projections remain private to archive construction.

The `gis.sensor_sheet.generate_device_block_map` command owns complete row resolution and map
export, including private live-device projection from authenticated snapshots and attributes.
Its two resolved indexes share one ordered field projection. Attribute names take precedence
over device-info names; unusable and non-IHV identities are excluded before matching.
Intermediate matching, selection, and payload helpers are private. Authenticated queries,
coordinate parsing, text policy, and the shared sensor-sheet command parser retain their
owners.

### common/

GIS policy that other areas also read. The GIS commands, KMZ tools, field-capture planning, map
ingestion, and the sensor inventory tools import these modules. They import only the repository
`common` package, and `tests/gis/common/test_gis_common_import_direction.py` guards that rule.
`ugcs/` and `sensor_sheet/` keep the UgCS route and sensor-sheet commands and the helpers that
only those commands use. No GIS command folder imports another, so a helper that two command
folders share belongs here. The same test guards that rule.

- `gis_files.py`: names the checked-in GIS files.
- `text_normalization.py`: placeholder, EUI-hint, and fix-label text policy.
- `kml_style_helpers.py`: KML style selection and style edits for the KMZ tools and the
  field-capture planning inputs.
- `kml_tree_mutations.py`: namespaced KML child creation and text edits for the KMZ tools and
  the UgCS route boundaries.

The format primitives that ingestion also uses are in the repository `common/gis/` folder:
coordinate parsing, XML local names, KML tree queries, and KML polygon rings.

### field_capture/

Checked-in planning and validation assets used by
[`_archive/Field Capture Schedule.md`](_archive/Field%20Capture%20Schedule.md):

- `analyze_drone_schedule_inputs.py`: owns complete planning inputs with private drone timing,
  ranking, tier totals, and cadence policy. It writes the cache through the shared JSON owner.
- `drone_schedule_inputs_sources.py`: loads sensor CSV assignments and live PostGIS block data.
- `IHV_doc.kml`: retained historical planning snapshot, not an operational GIS input.
- `drone_schedule_inputs.json`: cached planning payload for the field-capture notes.

The `metadata_dumps/` directory holds checked-in ExifTool and ffprobe samples for the planning
helper and the i360 metadata table builder. The `roundtrip/` directory holds historical KML
roundtrip validation artifacts promoted out of `tmp/`.

See [`field_capture/README.md`](field_capture/README.md) for the asset index.

### qgis/

QGIS project files for visualizing IHV spatial data:

- `qgis/ihv-qgis.qgz`: main project. Its fine-grained read-only block, sensor, marker, photo,
  and dataset layers filter the live `ihv-cenic` PostGIS database through the local Kubernetes
  tunnel. Sensor block groups expose each sensor separately. Friendly sensor `label` values and
  live block names supply the map labels. The project does not open the checked-in GeoPackages.

- `qgis/*.gpkg`: retained import, refactoring, and historical presentation artifacts, not
  operational project data sources.

Start the tunnel and configure encrypted QGIS authentication as described in
[`map/QGIS.md`](../map/QGIS.md) before opening the project.

### \_archive/

Superseded GIS assets kept for historical reference:

- `BLOCKS/`: archived per-block KML extract.
- `BLOCKS.tar`: tarball of the same data.
- `IHV 2026-03-16.kmz`, `IHV 20260309.kmz`, `IHV_archive.kmz`, `IHV_dupes.kmz`: older vineyard
  boundary exports.
- `Iron-Horse.qgz`: older version of the main QGIS project.
- `IronHorseBlocks2013/`, `IronHorseBlocks2013.tar`: 2013-era block shapefile data.
- `ihv-blocks/`: block shapefile layer (`.shp`, `.dbf`, `.prj`, etc.).

## Related

- `ingestion/sorter/`: pipeline that materializes transient parser input from live PostGIS
  boundaries for GPS-based media assignment.
- `metadata/I360_EMBEDDED.csv`: embedded camera metadata cross-referenced with GIS data.
- `field_capture/README.md`: index of the field-capture planning helper, cached inputs,
  checked-in metadata dumps, and roundtrip validation artifacts.
