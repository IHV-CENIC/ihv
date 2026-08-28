# Map Asset Sources

This file records the source-of-truth inputs the map application should use while it is being
built. Map-domain parsing, sorting, classification, GPS/GIS assignment, metadata extraction,
and catalog registration should consolidate under `map/` as modular `map.ingestion` components.
Other repo workflows can reuse those modules when they need the same map rules.

## Boundary Source of Truth

Use `gis.map_catalog_boundaries` as the authoritative operational boundary source. Sorter,
report, and classification jobs query its typed rows directly and do not materialize a KMZ
adapter. `GIS/IHV-2026-06-24.kmz` is the archived migration snapshot, and `GIS/_archive/`
contains older historical assets.

`map.ingestion.geojson_polygon_geometry` owns PostGIS Polygon, MultiPolygon, and
GeometryCollection decoding for direct map reference reads and explicit KMZ exports. Map lookup
projects exterior rings from the shared groups, while KMZ export preserves usable interior
rings.

The table has two non-interchangeable geometry types: `vineyard_block` is a physical block and
`ugcs_route_boundary` is a mission/capture envelope spanning several blocks. Nearest-block,
field planning, and sorter queries use only `vineyard_block`; route envelopes remain available
only as explicit route evidence and frontend overlays.

The complete June 24 snapshot is retained in `gis.map_catalog_gis_archives`, its 228 placemarks
are queryable in `gis.map_catalog_gis_features`, and every embedded resource is stored in
`gis.map_catalog_gis_resources`. No operational consumer should read the checked-in archive.

## Sensor Source of Truth

Use the existing sensor references as the starting point for map sensor identity:

- `gis.map_catalog_sensors` is the canonical field-GPS point and NAVD88 ASL altitude reference.
- `GIS/IHV Sensors.csv` is the maintained, PostGIS-enriched audit/export sheet.
- `dashboard/device_block_map.json` is the normalized bridge from those GIS block assignments
  to telemetry-facing `device_name` and `dev_eui` values.
- `metadata/influxdb device query.csv` is the current InfluxDB device inventory export.
- InfluxDB remains the live/time-series source for sensor readings.
- Live access was reconfirmed on June 13, 2026 through the existing InfluxDB credential
  handoff. The `ihv` bucket is available with no retention expiry and exposes recent soil
  water, soil temperature, soil conductivity, ambient, battery, and uplink-quality measurements
  for map-facing sensor layers.

The map app should not maintain a separate manual sensor registry unless it is backed by an
import from those files and the InfluxDB tag model. Prefer `dashboard/device_block_map.json`
when you need a ready-made join from block labels to telemetry identities, and preserve both
the physical deployment fields and the InfluxDB identity fields so readings can be linked back
to vineyard blocks and nearby capture sessions.

Use the live InfluxDB `dev_eui` tag as the primary telemetry join key and `device_name` as the
human-facing Influx device label. The current checked-in GIS sheet produces 41
coordinate-bearing sensor records, all with `dev_eui` values. The checked-in Influx inventory
export now matches all 41 rows to 25 unique `device_name` values. The current
`map.ingestion.sensors` loader consumes the GIS sheet plus the checked-in inventory export; it
does not import the dashboard map automatically.

The live PostGIS catalog contains 41 operational sensor rows. Thirty-eight nonzero GPS
ellipsoid heights were converted to `altitude_asl_m` in NAVD88 with NOAA GEOID18; the sensor
records retain the raw height, geoid correction, model, and datum. The co-mounted Apogee sensor
derives its coordinates and 62.264 m NAVD88 ASL altitude from ATMOS 41. `EM500-PP-4842` and
`SenseCAP-S2103-CO2-1`, whose source heights were zero placeholders, derive 60.537 m from the
nearby `SenseCAP-S2103-CO2-2` Office reference. All 41 spatial rows therefore have explicit ASL
altitude; the two inventory-only operational devices use `unknown` in the 43-row CSV. The
source-workbook-only `RS485-LS-US915` and `WT201-915M` devices are deployed elsewhere and are
excluded from every operational GIS/map adapter by shared name-and-DevEUI policy. Phase 4 still
owns the map-facing readings query and time-window UI.

## Insta360 Source of Truth

Use existing I360 metadata and map-owned grouping rules for row-video captures:

- Raw Insta360 captures remain in their original storage location and format.
- `.insv` files should be preferred over duplicate exported video when both represent the same
  canonical `VID_YYYYMMDD_HHMMSS_00_NNN` capture.
- `metadata/I360_EMBEDDED.csv` is the starting table for embedded GPS, timestamps, and camera
  metadata.
- `map.ingestion.unsorted_intake_sets` contains the map-owned I360 video-set grouping rules:
  each video is assigned from its own GPS evidence, then adjacent same-day videos with the same
  canonical block become one review/approval/move set. The standalone sorter remains useful for
  operational comparisons while both paths run.

The map catalog should represent I360 captures as route-like assets with capture time, route
geometry when available, block assignment evidence, and links to any generated proxy video,
panorama, frame sample, or 360 viewer asset.

## iPhone Source of Truth

Treat iPhone exports as a first-class RGB capture source:

- Device-labelled upload folders such as `iphone16` normalize to the catalog source `iphone`.
- `.MOV`/`.MP4`/`.M4V` files are phone videos; `.HEIC`/`.HEIF`/`.JPG`/`.PNG` files are phone
  stills.
- A phone video is assigned the `timelapse` modality only when its path or filename explicitly
  contains `timelapse`, `time-lapse`, or `time lapse`.
- `map.ingestion` owns the source normalization and classification rules so iPhone media
  follows the same review, storage, and catalog path as other RGB media.

## Sony A7CR Source of Truth

Treat Sony A7CR stills as a first-class RGB capture source:

- `a7cr` and `Sony A7CR` upload labels normalize to the catalog source `a7cr`.
- A matching `.ARW` and `.HIF` filename stem is one logical still capture and remains bundled
  through review and sorting.
- ExifTool supplies embedded GPS, `DateTimeOriginal`/`CreateDate`, camera make, and camera
  model; capture time is preferred over the S3 upload date when the filename has no date token.
- Ready A7CR captures follow the same single-field, source/day/block grouping policy as iPhone
  and glasses media and never create multi-block split rows.

## Drone Source of Truth

Treat existing drone data as distinct map asset classes:

- Drone RGB still-image folders.
- Drone RGB/video captures.
- Drone multispectral captures.
- Derived rasters such as NDVI or other vegetation-index products.

`map.ingestion.unsorted_intake_paths` and `map.ingestion.unsorted_intake_sets` own the map
intake grouping for drone folder sets and video sets. Mini DCIM folders can contain multiple
logical video sets, so DJI timestamp/index file tokens define the starting Mini set boundary
before downstream GPS, split-candidate, and review routing logic runs. Intake rejects Mini
media without that DJI contract rather than silently grouping it by folder. Use the standalone
sorter output as an operational comparison source, then add catalog fields for raster products,
footprints, flight paths, and derived vegetation-index outputs in the map pipeline.

## Raw and Derived Storage Rules

S3 is the map media/object storage layer. Raw files land first under
`s3://ihv-cenic/IHV_UPLOAD/_unsorted/` and should stay immutable after upload. The map system
should add catalog records, sorted tags/copies, and derived outputs without rewriting source
captures.

Use separate S3 prefixes for:

- Raw source media under `IHV_UPLOAD/_unsorted/`.
- Sorted or categorized views under `IHV/SORTED/BLOCKS/...`.
- Catalog metadata and registration outputs.
- Derived raster products such as COGs and vegetation indices.
- Proxy assets such as thumbnails, frame samples, stitched previews, or 360 viewer outputs.
- 3D assets such as point clouds, meshes, splats, 3D Tiles, and viewer-ready exports.
- Review-queue records for ambiguous captures.

Prefix generation and storage-layout decisions for map assets are part of the map ingestion
contract and should live under `map.ingestion`. Keep only low-level storage plumbing outside
`map/`, and have shared workflows call the map helpers when they need canonical map prefixes.

## Ingestion and Processing Responsibilities

Dagster should become the map ingestion orchestrator once the first manual registration flow is
proven. Each ingestion step should have a clear write target:

- Source discovery starts from `IHV_UPLOAD/_unsorted/`.
- ExifTool and ffmpeg extract image/video timestamps, GPS, camera, and media metadata.
- GDAL and Rasterio inspect geospatial rasters and prepare COG workflows.
- The sorter/organizer uses extracted metadata to copy or tag files into
  `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`.
- Set assembly groups sorted files into logical map datasets.
- Block assignment uses `map.ingestion.spatial_assignment` after metadata extraction to
  validate and intersect sidecar or embedded GPS points with PostGIS-derived polygons. Direct
  footprint and point-policy owners emit the assignment confidence and review evidence.
- Direct GPU OpenDroneMap Jobs are the canonical cluster-backed photogrammetry path for
  orthomosaics, DEMs, and point clouds. Multispectral Jobs request radiometric calibration;
  NDVI and other vegetation-index rasters remain downstream GDAL products derived from the
  calibrated orthophoto. Historical ScaleODM manifests remain operational evidence, not an
  ingestion API or submission route.
- PostGIS receives geometry: block boundaries, sensor points, capture paths, footprints,
  routes, and 3D anchors.
- pgSTAC receives STAC collections/items that point back to S3 assets and PostGIS geometry.
- InfluxDB remains the sensor reading store; ingestion only registers map-facing sensor
  identity and query metadata.
- TiTiler serves registered HTTP(S) COGs directly from S3; broader raster ingestion and
  derivative execution remain open in Phase 3.

## Existing Operational Inputs

The standalone sorter still runs operationally, but map-domain ownership now lives under
`map.ingestion`. Treat the sorter as a source of current behavior to compare against when
validating map outputs, not as the place for new map ingestion decisions.

- `map.ingestion.spatial_assignment` builds bounds, maps GPS points to blocks, records
  nearest-block evidence for no-hit samples, and dispatches the resulting evidence to
  `spatial_footprint_assignment` or `spatial_point_assignment`.
- `map.ingestion.unsorted_intake_sets` groups I360 videos, drone videos, and drone folder-based
  image sets before sorting-candidate generation.
- `map.ingestion.prefixes` derives canonical map storage prefixes.
- `scripts/ihv_sorter` can still be used as an operational comparison source while it remains
  deployed, but new reusable behavior should be promoted to `map.ingestion`.
- `storage/` and GIS/KMZ helper scripts can prepare source files or low-level storage context,
  but they should call map-owned helpers for map-specific block/date/source/set layout rules.

If a map helper is useful outside the map app, expose it as a stable `map.ingestion` API so the
standalone sorter, storage helpers, or field-capture workflows can import the same rule. Only
keep genuinely generic infrastructure outside `map/`.

## Boundary Semantics for Map Planning

Map datasets should store the boundary evidence used for each assignment:

- `boundary_source`: canonical PostGIS boundary-table URI.
- `boundary_revision`: deterministic fingerprint used to invalidate per-set report caches when
  typed PostGIS rows change.
- `block_id`: normalized PostGIS vineyard-block label, such as `B North`, `Ca`, or `H4`.
- `route_boundary_id`: optional UgCS mission-envelope evidence; never a sorting `block_id`.
- `assignment_method`: direct polygon hit, dominant GPS sample, nearest block, manual review,
  or imported sorter result.
- `assignment_confidence`: high, medium, low, or needs review.
- `assignment_evidence`: GPS sample counts, nearest-block distance, route segment, or manual
  note.

These fields let the frontend filter by block while preserving enough evidence to explain why a
file, route, image, or derived product was assigned there.

## Initial Boundary Workflow

1. Query the typed rows in `gis.map_catalog_boundaries` as the current boundary source of
   truth.
2. Decode those PostGIS geometries directly into distinct block and route namespaces.
3. Assign capture assets to blocks from parsed sidecar or embedded GPS point sequences.
4. Mark assets as `needs_review` when GPS is missing, points land outside known polygons, known
   blocks are tied, or `UNKNOWN` samples are at least as common as the strongest known block.
5. Store the boundary source and assignment evidence with the registered dataset; use the
   revision fingerprint in report-cache identity.

## Open Follow-Ups

- Keep `block_id` limited to physical vineyard blocks and use explicit route-boundary fields
  for UgCS mission-envelope evidence.
- Add a checked-in minimal boundary fixture for map ingestion tests after the schema files
  settle.
- Verify end-to-end readings queries for the now-linked GIS sensor identities.
