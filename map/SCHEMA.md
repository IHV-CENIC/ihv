# Map Data Schema

This is the planning schema for cataloging IHV map assets. The map application is the canonical
home for asset parsing, metadata extraction, sorting/copy decisions, classification, GPS and
GIS assignment, review routing, and catalog registration. Those pieces should live as modular
`ingestion` components that other repo workflows can reuse when appropriate. The older
standalone sorter remains an operational bridge until the enhanced map workflow replaces it.

## Backend Mapping

The schema is split across the planned stack instead of one monolithic database:

- S3 stores raw uploads, sorted/cataloged media, processed products, COGs, thumbnails, 360
  proxies, metadata sidecars, and 3D assets.
- pgSTAC stores STAC collections and items for dataset discovery.
- PostGIS stores spatial source-of-truth entities and relationship geometry, including blocks,
  sensor locations, capture paths, footprints, routes, and anchors.
- InfluxDB stores live sensor readings. The Postgres `chirpstack` schema stores the independent
  live and historical copy. Map records retain the identity fields needed to use either source.
- Dagster ingestion jobs should write to S3, PostGIS, and pgSTAC as separate explicit steps so
  failed processing, catalog registration, and review-queue states can be retried
  independently.

## ChirpStack Sensor History

`ingestion.sensors.migrate` initializes this schema independently from pgSTAC, Field Capture,
and Better Auth.

- `chirpstack.events` retains authenticated integration payloads, event type and identity,
  device/application projections, and merged source provenance.
- `chirpstack.uplinks` projects the ChirpStack uplink contract into indexed columns and retains
  decoded measurements in `object` JSONB. `observed_at_ns` preserves the source timestamp's
  nanosecond identity beyond PostgreSQL's microsecond `timestamptz` precision.
- `deduplication_id` is the ChirpStack UUID for live events and a replay-stable UUIDv5 over
  DevEUI plus nanosecond timestamp for historical rows. Both the UUID and natural device/time
  identity are unique.

Notebook reads use `dev_eui` or `application_name` with an `observed_at` range and extract
decoded values with `object ->> '<field>'`. GIN indexes support decoded-object containment and
source-provenance membership. Device, application, and global-time B-tree indexes keep bounded
time-series and replay-resume queries indexed.

## Pipeline Ownership

Add new ingestion behavior under `map/`, not split between map-specific docs and shared sorter
scripts. The intended ownership model is:

- `ingestion` owns source discovery, path parsing, set assembly, metadata extraction, media
  classification, spatial assignment, sorting candidate generation, review records, catalog
  writes, and STAC/PostGIS registration.
- Shared repo workflows may import stable `ingestion` APIs when they need the same parsing,
  sorting, or classification rules.
- Generic infrastructure helpers that are not map-domain logic, such as JSON persistence,
  Kubernetes launch wrappers, S3 credential handling, or low-level storage utilities, may stay
  outside `map/`.
- `ingestion/sorter` remains the standalone operational sorter while the map pipeline is
  validated. Use it as a comparison source for current behavior, but put new map-domain
  decisions and reusable parsing, grouping, classification, prefix, and spatial-assignment
  rules in `ingestion`.

## Core Dataset Record

Every map-visible asset should have a dataset record for queries by space, time, and modality.

Required fields:

- `dataset_id`: Stable ID for the registered asset or derived product.
- `asset_class`: One of the allowed asset classes listed below.
- `modality`: Human-facing modality, such as `i360`, `rgb`, `video`, `timelapse`,
  `multispectral`, `vegetation_index`, `sensor`, or `3d`.
- `source`: Capture platform or system, such as `I360`, `M3M`, `mini`, `iphone`, `a7cr`,
  `influxdb`, or `derived`. Device-labelled iPhone folders such as `iphone16` normalize to
  `iphone`. Sony A7CR labels normalize to `a7cr`.
- `capture_start`: ISO-8601 timestamp when the capture or sensor query window starts.
- `capture_end`: ISO-8601 timestamp when the capture or sensor query window ends.
- `bbox`: Spatial bounding box when known.
- `storage_uri`: URI for the source file, source prefix, derived product, or catalog pointer.
- `processing_state`: One of the allowed processing states listed below.
- `created_at`: Registration timestamp.
- `updated_at`: Last catalog update timestamp.
- `processed_date`: Last ingestion/catalog processing timestamp for registration, update, or
  publication.

Recommended fields:

- `source_files`: Original files or prefixes that produced the dataset.
- `derived_from`: Dataset IDs for source assets used to create a derived product.
- `i360_embedded_metadata`: Reference to `metadata/I360_EMBEDDED.csv` rows that describe parsed
  I360 embedded metadata categories for the capture.
- `vegetation_index_products`: Planned or available NDVI/vegetation-index product links for a
  multispectral source dataset.
- `stac_collection_id`: STAC collection that owns the dataset item when registered in pgSTAC.
- `stac_item_id`: STAC item ID for catalog lookups and stac-fastapi responses.
- `stac_listed`: `false` keeps the dataset out of public STAC. Pipeline writes then skip its
  item, and a re-registration without the field keeps the saved value. Absent or `true` lists
  the dataset. Any other value fails validation.
- `supersedes`: Dataset IDs of the earlier records of a set that a promoted rerun replaced.
- `superseded_by`: Dataset ID of the promoted rerun that replaced this record. The record stays
  in the catalog, unlisted, and its assets stay in S3. Its STAC item moves to the archive
  collection `<collection>-superseded` with the same field in its properties.
- `superseded_at`: UTC time of the promotion that replaced this record.
- `block_id`: Normalized vineyard block label when assigned.
- `route_id`: Route or capture path ID when the dataset spans a path.
- `device_id`: Camera, drone, or sensor device identifier.
- `operator`: Optional field operator or upload source.
- `resolution`: Spatial, temporal, or media resolution when available.
- `tags`: Lightweight labels for search and filtering.
- `review_notes`: Notes for ambiguous, incomplete, or manually corrected records.
- `public_asset_uri`: Explicit browser-loadable `http://` or `https://` URL for the primary
  STAC asset when the internal `storage_uri` is an S3, database, or service reference.
- `media_type`: Optional STAC asset media type, such as
  `image/tiff; application=geotiff; profile=cloud-optimized` for a COG.

STAC item serialization in `ingestion.catalog.stac.items` prefers `public_asset_uri` only when
it uses HTTP(S). It never guesses a public URL from an internal `s3://` or `influxdb://`
reference. This keeps catalog-only records honest while allowing QGIS and other clients to open
published assets directly.

## Catalog Audit History

Every catalog mutation must preserve enough history to explain what changed, when it changed,
and what previous state was overwritten.

Local JSON catalog writes use two audit surfaces that mirror the live PostGIS/pgSTAC behavior:

- `logs/ingestion_events.jsonl`: operational ingestion events for registration, processing,
  publishing, asset attachment, and review queue writes.
- `logs/catalog_audit.jsonl` plus `catalog/history/<record_type>/<record_id>.jsonl`:
  timestamped record history with `created_at`, `updated_at`, `source`, `record_type`,
  `record_id`, `action`, `previous_state`, and `new_state`.

The live catalog writer stores the same audit payload shape in `gis.map_catalog_audit` while
upserting dataset rows in `gis.map_catalog_datasets`, dataset capture paths in
`gis.map_catalog_capture_paths`, dataset footprints in `gis.map_catalog_dataset_footprints`,
and STAC collections/items through pgSTAC. If SQLAlchemy becomes the PostGIS write layer, use
SQLAlchemy-Continuum or an equivalent append-only version table instead of replacing this
history with update-only rows.

## Boundary Record

`gis.map_catalog_boundaries` stores live physical blocks and UgCS mission envelopes. These
PostGIS rows are the operational reference. The original KMZ was a one-time migration source.
`boundary_type=vineyard_block` identifies physical blocks used by nearest-block, planning, and
sorting logic. `boundary_type=ugcs_route_boundary` identifies capture envelopes such as Big 1–4
that span several blocks and can only be route evidence. Each row stores a stable
`boundary_id`, human `boundary_name`, source URI, bbox, original JSON record, and PostGIS
geometry. Boundary upserts append `boundary_loaded` or `boundary_updated` rows to
`gis.map_catalog_audit`.

## Complete GIS Reference Archive

The one-time June 24 KMZ migration is retained without data loss in three live tables:

- `gis.map_catalog_gis_archives` stores the original archive and `doc.kml` byte payloads,
  SHA-256 hashes, ZIP manifest, hierarchy, styles, style maps, and schemas.
- `gis.map_catalog_gis_features` stores every placemark with its container path, description,
  extended data, raw placemark XML, and 3D PostGIS geometry.
- `gis.map_catalog_gis_resources` stores every embedded file payload and per-entry hash,
  including resources not referenced by a normal KML `href`.

An atomic migration replaces a snapshot's feature/resource projections and appends a
`gis_reference_migrated` or `gis_reference_updated` audit row. Operational GIS reads use the
boundary and sensor projection tables rather than reopening the archive.

## Spatial Asset Record

Spatial asset records describe PostGIS-backed geometry linked to a dataset. Live dataset
capture paths are stored in `gis.map_catalog_capture_paths` as `LineString` geometries keyed by
`dataset_id`. Live dataset footprints are stored in `gis.map_catalog_dataset_footprints` as
footprint geometries keyed by `dataset_id`. Each upsert stores the source URI, block ID, bbox,
original JSON geometry record, and a matching audit row in `gis.map_catalog_audit`.

Required fields:

- `spatial_asset_id`: Stable ID for the geometry record.
- `dataset_id`: Dataset this geometry describes.
- `geometry_type`: `point`, `line`, `polygon`, `multipolygon`, or `bbox`.
- `geometry`: GeoJSON-compatible geometry or a pointer to one.
- `geometry_source`: GPS metadata, KML/KMZ, sidecar file, manual draw, sorter output, or
  derived footprint.

Recommended fields:

- `footprint`: Polygon footprint for raster, video, or 3D assets.
- `capture_path`: Line geometry for I360 row video, drone video, and flight routes.
- `altitude_m`: Altitude when known.
- `heading_deg`: Heading or camera bearing when known.
- `block_id`: Block assignment from the shared GIS boundary source.
- `assignment_confidence`: `high`, `medium`, `low`, or `needs_review`.
- `assignment_evidence`: GPS sample counts, nearest-block distance, route segment, source
  report, or manual note.

## Note / Observation Record

Notes are map records for field observations, operator corrections, and contextual events that
need to be rediscovered by space, time, and text search.

Required fields:

- `note_id`: Stable note identifier.
- `scope`: `point`, `area`, or `global`.
- `text`: Human note text.
- `observed_at`: ISO-8601 timestamp for when the observation applies.
- `author`: Person, system, or import source that created the note.

Spatial fields:

- `geometry`: GeoJSON `Point` for `point` notes, `Polygon` or `MultiPolygon` for `area` notes,
  and omitted or null for `global` notes.
- `block_id`: Optional normalized vineyard block label.
- `related_dataset_ids`: Dataset IDs for imagery, I360 captures, rasters, 3D assets, or
  time-series records the note describes.
- `related_sensor_ids`: Sensor IDs or serial numbers relevant to the observation.
- `time_range`: Optional `{start_time, end_time}` object when the note applies to a window
  rather than one instant.

Search and attachment fields:

- `media_uris`: Optional list of photo, video, audio, or document attachment URIs.
- `category`: Optional operational category such as `irrigation`, `disease`, `canopy`,
  `equipment`, `weather`, or `operator_review`.
- `severity`: `info`, `low`, `medium`, `high`, or `critical`. Defaults to `info`.
- `tags`: Optional labels for filtering.
- `search_text`: Normalized searchable text derived from note text, category, author, and
  optional tags.
- `created_at` / `updated_at`: Catalog timestamps for audit and synchronization.

### Protected Field-Capture Records

The private field-capture API uses dedicated PostGIS tables rather than expanding the public
catalog contract. A verified Better Auth `sub` becomes `owner_id` on every record, and every
parent session/event lookup is constrained by that owner before the API generates an S3
presigned URL.

- `gis.field_capture_sessions`: User-owned capture windows with start/end timestamps and JSON
  metadata.
- `gis.field_capture_track_points`: Timestamped WGS84 `Point` GPS samples, accuracy, altitude,
  heading, and speed linked to a session.
- `gis.field_capture_events`: Point-backed `note` and `scout_observation` records, with text,
  severity, timestamp, optional session link, and JSON metadata.
- `gis.field_capture_media`: S3 bucket/key identities, declared media type/size, SHA-256 when
  supplied, processing state, and an eventual editable transcript. The client never chooses the
  stored key.
- `gis.field_capture_media_jobs`: Durable `process_media` work records. The job metadata keeps
  the selected STT endpoint and model but never its API key. A worker reads any endpoint
  credential only from its environment. The initial internal Canary endpoint does not require
  an application API key. KEDA polls queued/running records to scale the worker and the GPU
  adapter from zero. An expired worker lease is returned to `queued` for safe retry.

Media begins as `awaiting_upload`, becomes `processing_queued` only after S3 `HeadObject`
confirms its declared size, and eventually moves to `processed` or `failed`. These records are
private operational data. No public STAC, TiTiler, or MapLibre endpoint may expose them without
an explicitly authorized private-workspace query layer.

## Sensor Record

Sensor records join PostGIS physical deployment references with InfluxDB identity.
`gis.map_catalog_sensors` stores live sensor locations. The enriched `gis/data/IHV Sensors.csv`
sheet reads its `PostGIS coords` and `Altitude ASL (m, NAVD88)` from those canonical rows. The
CSV loader accepts only `PostGIS coords`, stores a PostGIS point geometry, links matching rows
to the `metadata/influxdb device query.csv` `device_name` tag export, and appends
`sensor_loaded` or `sensor_updated` audit rows to `gis.map_catalog_audit`. The August 4, 2026
refresh populated `record.influx_device_id` on all 41 of the live catalog's 41 spatial rows.
The other-location `RS485-LS-US915` and `WT201-915M` identities are excluded before ingestion
by both name and DevEUI. The four newly reconciled EM500 CO2 devices are keyed by their
matching `device_name` and `dev_eui` tags. The map-facing readings query remains Phase 4 work.

Required fields:

- `sensor_id`: Stable map-facing sensor ID.
- `serial_number`: Field sensor serial number when available.
- `altitude_asl_m`: Orthometric altitude above sea level in meters, referenced to NAVD88.
- `altitude_vertical_datum`: `NAVD88` whenever `altitude_asl_m` is present. Migrated records
  also retain `source_gps_ellipsoid_height_m`, `geoid_height_m`, and `altitude_geoid_model`.
  Reference-derived records instead retain `altitude_status` and
  `altitude_reference_sensor_id`.
- `influx_device_id`: InfluxDB `device_name` tag value for display and dashboard parity.
- `location`: Point geometry for the sensor.
- `measurement_types`: Soil moisture, temperature, EC, microclimate, or other readings.
- `deployment_start`: Timestamp or date when the deployment begins.

Recommended fields:

- `deployment_end`: Timestamp or date when the deployment ends, if known.
- `block_id`: Vineyard block associated with the deployment.
- `dev_eui`: LoRaWAN device EUI used as the primary join key across GIS rows, ThingsBoard
  attributes, PostGIS sensor points, and InfluxDB tags when available.
- `influx_bucket`: InfluxDB bucket or database.
- `influx_measurement`: InfluxDB measurement name.
- `influx_tags`: Tags required to query the sensor.
- `postgis_feature_id`: Optional PostGIS feature ID for the sensor location geometry.
- `source_reference`: `gis/data/IHV Sensors.csv`, `sensors/data/device_block_map.json`,
  `metadata/influxdb device query.csv`, or another import source.

### Probe Depth History

`gis.map_catalog_probe_depths` stores the installed depth of each soil probe as change points.
Each row has `dev_eui`, `probe_channel`, `effective_from`, and `depth_cm`. Quad nodes use
channels 1–4, and a single probe uses channel 0. A depth applies from its `effective_from` time
until the next row of the same probe. The first deployment starts at `'-infinity'`, so a lookup
takes the latest row of the probe with `effective_from <= time`. The primary key
`(dev_eui, probe_channel, effective_from)` makes overlapping periods impossible. Checks reject
an uppercase or short DevEUI, a channel outside 0–4, and a depth that is not a positive finite
number.

The repository file `sensors/data/probe_depths.json` is the source of this table. The public
API image and the readings export read the same file. To record a redeployment:

1. Run
   `python3 -m sensors.inventory.probe_depth_record record --dev-eui <DevEUI> --channel <0-4> --effective-from <UTC time> --depth-cm <cm>`.
   Add `--device-name <name>` for a probe that the file does not list.
2. Commit the changed file.
3. Deploy the new public API image and the new Dagster image.
4. In a Dagster Pod, run
   `python -m ingestion.commands.cli --store-kind live load-probe-depths`.

The command validates the whole file before it writes. A time that is not later than the last
change of the probe fails, and the file stays as it was. The command keeps the key order and
the file mode. The loader inserts new changes and updates changed depths, with
`probe_depth_inserted` or `probe_depth_updated` audit rows. A table lock lets only one load run
at a time. The loader never deletes a row. It lists the rows that only the catalog has in
`catalog_only`.

To correct a wrong depth, edit `depth_cm` in the file and load it again. The loader updates the
row. To correct a wrong time, edit `effective_from` in the file and load it again. The old row
then stays in `catalog_only`, and catalog lookups disagree with the API until it goes. Removing
that row deletes stored data, so the data owner must approve each removal first.

## Time Query

All map layers should accept the same time query shape.

Required fields:

- `start_time`: ISO-8601 query start.
- `end_time`: ISO-8601 query end.

Optional filters:

- `bbox`: Spatial bounding box.
- `block_id`: Vineyard block.
- `asset_class`: Allowed asset class.
- `modality`: Map layer modality.
- `source`: Capture source or system.
- `scale`: `point`, `block`, `multi_block`, or `global`.
- `processing_state`: Raw, sorted, registered, derived, published, or review state.

The local ingestion scaffold now supports this search shape before the live pgSTAC path is
wired in. The CLI accepts `start_time`, `end_time`, `bbox`, `block_id`, `asset_class`,
`modality`, `source`, `scale`, and `processing_state`, and returns a STAC FeatureCollection.

## Initial STAC Collections

The first catalog structure maps each allowed map asset class to one STAC collection:

- `ihv-i360-row-video`
- `ihv-drone-rgb-imagery`
- `ihv-drone-rgb-video`
- `ihv-drone-multispectral`
- `ihv-sensor-timeseries`
- `ihv-derived-rasters`
- `ihv-derived-3d-assets`

## Allowed Asset Classes

- `i360_row_video`: Insta360 row-drive captures, usually `.insv` or exported video.
- `drone_rgb_image`: RGB still imagery or image folders intended for visual context. The class
  keeps its historical name for compatibility. `source` identifies whether the media came from
  a drone, iPhone, or another camera.
- `drone_rgb_video`: RGB video captures, including iPhone video and time-lapse media. The class
  keeps its historical name for compatibility. IPhone time-lapse sets use
  `modality: "timelapse"`.
- `drone_multispectral`: Multispectral drone source data.
- `sensor_timeseries`: InfluxDB-backed sensor readings or query references.
- `derived_raster`: COGs, NDVI, vegetation indices, orthomosaics, DEMs, and other rasters.
- `derived_3d_asset`: Meshes, point clouds, Gaussian splats, NeRF-derived assets, and related
  products.

## Processing States

- `raw`: Source file or prefix has been observed but not organized.
- `sorted`: Source has been grouped by date, source, block, route, or modality.
- `registered`: Dataset has a catalog record.
- `derived`: One or more derived products exist.
- `published`: Dataset is visible to the app.
- `needs_review`: Dataset has missing or ambiguous metadata that requires human review.

A video route that crosses block boundaries or stays outside the blocks may have no `block_id`.
After spatial review, set `processing_state` to `registered` and attach
`reviewed_spatial_scope` with `status: "accepted"`, `kind: "mixed_route"` or
`"outside_blocks"`, and the S3 URI and SHA-256 of the review evidence. Keep the timed
`capture_path` and `source_metadata.spatial_segments`. The review policy accepts a mixed route
only when its segments name at least two blocks, and an outside route only when all segments
are outside the blocks. The marker is copied into the public STAC properties. It does not claim
raster coverage or assign the route to one block.

## Example Records

### I360 Row Video

```json
{
  "dataset_id": "i360-20260107-h4-vid-022",
  "asset_class": "i360_row_video",
  "modality": "i360",
  "source": "I360",
  "capture_start": "2026-01-07T12:01:00Z",
  "capture_end": "2026-01-07T12:31:00Z",
  "bbox": null,
  "storage_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/",
  "processing_state": "registered",
  "block_id": "H4",
  "source_files": ["VID_20260107_120100_00_022.insv"]
}
```

### Drone RGB Imagery

```json
{
  "dataset_id": "drone-rgb-20260318-p",
  "asset_class": "drone_rgb_image",
  "modality": "rgb",
  "source": "M3M",
  "capture_start": "2026-03-18T17:00:00Z",
  "capture_end": "2026-03-18T17:45:00Z",
  "bbox": null,
  "storage_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/P/2026-03-18/m3m/images/",
  "processing_state": "sorted",
  "block_id": "P"
}
```

### Drone Multispectral Derived Raster

```json
{
  "dataset_id": "ndvi-20260318-p",
  "asset_class": "derived_raster",
  "modality": "vegetation_index",
  "source": "derived",
  "capture_start": "2026-03-18T17:00:00Z",
  "capture_end": "2026-03-18T17:45:00Z",
  "bbox": null,
  "storage_uri": "s3://ihv-cenic/IHV_UPLOAD/derived/rasters/P/2026-03-18/ndvi.tif",
  "processing_state": "derived",
  "block_id": "P",
  "derived_from": ["drone-multispectral-20260318-p"]
}
```

### Sensor Time-Series

```json
{
  "dataset_id": "sensor-timeseries-b-north-202604",
  "asset_class": "sensor_timeseries",
  "modality": "sensor",
  "source": "influxdb",
  "capture_start": "2026-04-01T00:00:00Z",
  "capture_end": "2026-04-30T23:59:59Z",
  "bbox": [-122.894511299, 38.461896796, -122.894511299, 38.461896796],
  "storage_uri": "influxdb://ihv/sensors/SE01-LS-3",
  "processing_state": "registered",
  "block_id": "B North",
  "influx_bucket": "ihv",
  "influx_device_id": "SE01-LS-3",
  "dev_eui": "a8404101e35dd92b",
  "geometry": {
    "type": "Point",
    "coordinates": [-122.894511299, 38.461896796]
  }
}
```

### iPhone Time-Lapse

```json
{
  "dataset_id": "iphone-timelapse-20260712-h4",
  "asset_class": "drone_rgb_video",
  "modality": "timelapse",
  "source": "iphone",
  "capture_start": "2026-07-12T10:00:00Z",
  "capture_end": "2026-07-12T10:30:00Z",
  "bbox": null,
  "storage_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-07-12/iphone/Time-Lapse/",
  "processing_state": "registered",
  "block_id": "H4",
  "source_files": ["IMG_1475.MOV"]
}
```

## Known Edge Cases

- I360 captures may have both `.insv` source files and exported video duplicates. When embedded
  GPS parsing succeeds, source records link to the matching `metadata/I360_EMBEDDED.csv` GPS
  telemetry field records. Planned I360 panorama derivative jobs use
  `required_tool: i360_media_sdk` and record a `processing_contract` for the
  `ihv-i360-media-sdk-stitch` adapter. The contract groups common dual-lens `_00_`/`_10_` raw
  tracks as one MediaSDK segment before concat-copying multiple stitched segments. Expected
  outputs live under the job destination prefix as `stabilized.mp4` plus
  `metadata/stabilized.ffprobe.json`, `metadata/stabilized.exiftool.json`, and
  `metadata/stabilized.telemetry-attachment.json` and `metadata/stabilized.validation.json`.
  The complete ExifTool-expanded source metadata is gzip+base64 encoded in the attachment,
  embedded in the MP4 XMP description, and read back before the validation sidecar confirms
  equirectangular shape, source identity, attachment integrity, and available GPS/motion
  metadata categories. A bounded operator proof or retry may add `source_files`, containing
  `.insv` paths relative to `source_prefix`. This limits the download Job to those exact raw
  objects. A planned panorama row also carries `source_total_size`, the total source bytes of
  its set, when the sorting report gives one. The stitch Job selects its CPU and memory class
  from it.
- iPhone exports may contain `.MOV` videos, `.HEIC`/`.HEIF`/`.JPG`/`.PNG` stills, and
  time-lapse videos. Time-lapse is a modality only when the source path or filename contains an
  explicit `timelapse`, `time-lapse`, or `time lapse` marker. An otherwise identical `.MOV`
  remains ordinary `video`.
- Some captures may have timestamps but no usable GPS.
- Some GPS samples may fall outside known block polygons.
- A route or folder may span multiple blocks and need segment-level assignments.
- Known block counts may tie, or `UNKNOWN` samples may be as common as the strongest known
  block.
- Sensor serial numbers, deployment labels, and InfluxDB tag values may not use the same
  identifier.
- Multispectral source data and derived vegetation-index products remain separate assets.
  Source records carry `vegetation_index_products` links when derivative jobs are known.
