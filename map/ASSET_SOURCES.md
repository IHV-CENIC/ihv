# Map Asset Sources

This file records the source-of-truth inputs the map application should use while it is being
built. Map-domain parsing, sorting, classification, GPS/GIS assignment, metadata extraction,
and catalog registration should consolidate under `map/` as modular `map.ingestion`
components. Other repo workflows can reuse those modules when they need the same map rules.

## Boundary Source of Truth

Use the repo's GIS assets as the authoritative boundary source:

- `GIS/BLOCKS/` is the active per-block KML dataset.
- `GIS/IHV 2026-05-26.kmz` is the current checked-in vineyard KMZ export.
- `GIS/_archive/` contains superseded boundary assets for historical reference only.

Do not create a separate map-only copy of the block polygons. The map backend should load from
the same KML/KMZ sources that the sorter and field-planning docs already use.

## Sensor Source of Truth

Use the existing sensor references as the starting point for map sensor identity:

- `GIS/IHV Sensors.csv` maps sensor serial numbers to physical deployment locations.
- `dashboard/device_block_map.json` is the normalized bridge from those GIS block assignments
  to telemetry-facing `device_name` and `dev_eui` values.
- `metadata/influxdb device query.csv` is the current InfluxDB device inventory export.
- InfluxDB remains the live/time-series source for sensor readings.

The map app should not maintain a separate manual sensor registry unless it is backed by an
import from those files and the InfluxDB tag model. Prefer `dashboard/device_block_map.json`
when you need a ready-made join from block labels to telemetry identities, and preserve both
the physical deployment fields and the InfluxDB identity fields so readings can be linked back
to vineyard blocks and nearby capture sessions.

## Insta360 Source of Truth

Use existing I360 metadata and sorter behavior for row-video captures:

- Raw Insta360 captures remain in their original storage location and format.
- `.insv` files should be preferred over duplicate exported video when both represent the same
  canonical `VID_YYYYMMDD_HHMMSS_00_NNN` capture.
- `metadata/I360_EMBEDDED.csv` is the starting table for embedded GPS, timestamps, and camera
  metadata.
- `scripts/ihv_sorter/scan_discovery_sources.py` contains the current standalone I360
  video-set grouping logic and is a migration source for the map ingestion implementation.

The map catalog should represent I360 captures as route-like assets with capture time, route
geometry when available, block assignment evidence, and links to any generated proxy video,
panorama, frame sample, or 360 viewer asset.

## Drone Source of Truth

Treat existing drone data as distinct map asset classes:

- Drone RGB still-image folders.
- Drone RGB/video captures.
- Drone multispectral captures.
- Derived rasters such as NDVI or other vegetation-index products.

The standalone sorter already has discovery behavior for drone folder sets and video sets in
`scripts/ihv_sorter/scan_discovery_sources.py`. The map ingestion plan should migrate or adapt
that source grouping under `map.ingestion`, then add catalog fields for raster products,
footprints, flight paths, and derived vegetation-index outputs.

## Raw and Derived Storage Rules

S3 is the map media/object storage layer. Raw files land first under
`s3://ihv-cenic/IHV_UPLOAD/_unsorted/` and should stay immutable after upload. The map system
should add catalog records, sorted tags/copies, and derived outputs without rewriting source
captures.

Use separate S3 prefixes for:

- Raw source media under `IHV_UPLOAD/_unsorted/`.
- Sorted or categorized views under `IHV_UPLOAD/_sorted_data/BLOCKS/...`.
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
  `IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/<source>/<set>/`.
- Set assembly groups sorted files into logical map datasets.
- Block assignment uses map-owned spatial assignment helpers after metadata extraction,
  borrowing tested GIS primitives from the legacy sorter only until equivalent
  `map.ingestion` modules exist.
- OpenDroneMap handles heavy drone photogrammetry products, including orthomosaics, DEMs, point
  clouds, and vegetation-index outputs where appropriate.
- PostGIS receives geometry: block boundaries, sensor points, capture paths, footprints,
  routes, and 3D anchors.
- pgSTAC receives STAC collections/items that point back to S3 assets and PostGIS geometry.
- InfluxDB remains the sensor reading store; ingestion only registers map-facing sensor
  identity and query metadata.
- TiTiler should serve COGs directly from S3 once raster assets are registered.

## Legacy Code to Migrate or Reuse

The map ingestion work should migrate or wrap these existing modules while the standalone
sorter is still running:

- `scripts/ihv_sorter/kml_blocks.py` parses per-block KML polygons, builds block bounds, maps
  GPS points to blocks, and finds nearest blocks.
- `scripts/ihv_sorter/kmz_source.py` selects the newest KMZ object and extracts polygon
  placemarks into standalone KML files for in-cluster sorting.
- `scripts/ihv_sorter/orchestration.py` exposes `load_block_context()` for loading block
  polygons, bounds, and block order from a KML directory.
- `scripts/ihv_sorter/gps_assignment.py` and `scripts/ihv_sorter/gps_assignment_sets.py` apply
  the loaded block context to media files and media sets.
- `scripts/ihv_sorter/scan_discovery_sources.py` groups I360 videos, drone videos, and drone
  folder-based image sets.
- `storage/scripts/blocks_prefixes.py` derives block/date storage prefixes from the GIS block
  KMLs.

If a migrated helper is useful outside the map app, expose it as a stable `map.ingestion` API
so the standalone sorter, storage helpers, or field-capture workflows can import the same rule.
Only keep genuinely generic infrastructure outside `map/`.

## Boundary Semantics for Map Planning

Map datasets should store the boundary evidence used for each assignment:

- `boundary_source`: `GIS/BLOCKS`, checked-in KMZ, or selected S3 KMZ object.
- `boundary_source_path`: repository path, S3 key, or extracted KML path.
- `boundary_source_version`: file name plus mtime, object version/ETag, or commit reference.
- `block_id`: normalized block label matching the KML stem, such as `B North`, `Ca`, or `H4`.
- `assignment_method`: direct polygon hit, dominant GPS sample, nearest block, manual review,
  or imported sorter result.
- `assignment_confidence`: high, medium, low, or needs review.
- `assignment_evidence`: GPS sample counts, nearest-block distance, route segment, or manual
  note.

These fields let the frontend filter by block while preserving enough evidence to explain why a
file, route, image, or derived product was assigned there.

## Initial Boundary Workflow

1. Load `GIS/BLOCKS/` for local development and tests.
2. In cluster or S3-backed workflows, prefer the newest `IHV*.kmz` under the configured KMZ
   prefix, then extract KML placemarks using the shared KMZ helper.
3. Build block bounds once and reuse them for point-in-polygon checks.
4. Assign capture assets to blocks using existing GPS assignment helpers where possible.
5. Mark assets as `needs_review` when GPS is missing, points land outside known polygons, known
   blocks are tied, or `UNKNOWN` samples are at least as common as the strongest known block.
6. Store the boundary source and assignment evidence with the registered dataset.

## Open Follow-Ups

- Define the exact normalized block ID field name in the map dataset schema.
- Decide whether the map backend should ingest sorter JSON output directly or recompute
  assignments from source media and boundary data.
- Add a small boundary fixture for map ingestion tests after the schema files exist.
