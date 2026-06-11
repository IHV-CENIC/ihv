<!-- working-on: extraction and classification: map/EXTRACTION.md and map/CLASSIFICATION.md should document this pipeline -->

# Map Application TODO

This checklist expands the product and implementation plan from [MAP.md](MAP.md). Estimates
assume one to two people working part time, with existing sensor data and storage
infrastructure available.

## Priority Task

- [ ] it seems we still have pgstac and postgis running on the local machine - let's kill any
      local instances and configure these to only run manually on the local machine (no auto
      launch)

- [x] SCHEMA.md - currently says "App-specific schema examples live here under `map/`, while
      reusable parsing, sorting, GPS assignment, storage, and metadata extraction should stay
      in shared repo modules when they are useful outside the map app" - instead of this, i
      want to consolidate all parsing, sorting, classification, etc. under map/ and make it
      modular/reusable from shared modules when appropriate; eventually the independent sorting
      logic will be replaced by the enhanced workflow we are developing here.
  - June 10, 2026: updated `SCHEMA.md`, `ASSET_SOURCES.md`, `README.md`, and the standalone
    sorter README so `map.ingestion` is the canonical home for map-domain parsing, sorting,
    classification, metadata extraction, GPS/GIS assignment, review routing, and catalog
    registration. The independent sorter is now documented as a legacy bridge.

- [x] finish implementing the ingestion pipeline in dagster in cluster
  - June 10, 2026: added zero-config cluster defaults for sorted-media registration, exposed
    `map_register_sorted_media_scan_job`, added `map_ingestion_pipeline_job`, and added
    `map_ingestion_pipeline_summary` so the implemented intake, extraction report,
    classification/registration, and summary path can be launched from the in-cluster Dagster
    UI without pasted YAML. Refreshed the live `map-dagster-ingestion-code` ConfigMap,
    restarted the webserver before the daemon, and verified the live module exposes the new
    jobs/assets. Full live execution is still deferred until
    `ihv-s3-to-cephfs-nightly-manual-20260610-deadline-rerun` completes.

- [x] track all edits for all records in the catalog for auditability and debugging; a full
      history of changes for each record in PostGIS, pgSTAC, dagster, and anything else that
      modifies the catalog; use a timestamped changelog with created_at and updated_at fields;
      consider using a library like SQLAlchemy-Continuum for automatic versioning in PostGIS if
      this functionality isn't provided by an element currently in our stack; ensure that all
      updates to dataset records, spatial assets, and STAC items are logged with the source of
      the change and the previous state for traceability.
  - [x] add a 'processed-date' field to the dataset schema if it doesn't already exist, and use
        it to track when datasets are registered or updated in the catalog.
- [x] Add the first unsorted S3 intake pass for `IHV_UPLOAD/_unsorted/` that extracts S3 and
      filename metadata, classifies upload sets, and writes sorting/tagging candidates for the
      canonical sorted structure.
- [x] Extend unsorted intake extraction with ExifTool, ffmpeg, GDAL, Rasterio, and sidecar GPS
      parsers before automated copy/tagging.
- [/] extraction and classification: map/EXTRACTION.md and map/CLASSIFICATION.md should
  document this pipeline; anything useful from the existing `scripts/ihv_sorter/` can be
  migrated and expanded here;
  - [x] implement a review queue for edge cases such as missing timestamps, missing GPS,
        ambiguous block assignment, or unknown source type; this will allow us to handle
        exceptions without blocking the entire ingestion pipeline and will provide a way to
        iteratively improve our classification rules based on real-world data quality and edge
        cases.
    - June 10, 2026: unsorted intake reports now include a top-level `review_queue` with stable
      review IDs, categories, priorities, reasons, suggested actions, sorting context, and
      evidence for missing timestamps, missing GPS, pending or ambiguous block assignment, and
      unknown source types. Dagster previews summarize review counts by category.
  - [x] test logic dry-run against a subset of existing unsorted uploads to validate the
        expected metadata outputs and candidate classifications;
    - June 10, 2026: ran a bounded live S3 dry run with `--max-sets 2` from the Dagster
      webserver pod and wrote
      `/var/lib/map-ingestion/reports/unsorted-media-intake-dry-run-20260610.json`. The scan
      saw 115,676 unsorted objects overall, emitted two sampled sets (`I360` and
      `I360/20250826_120921_001`), classified both as `i360_row_video`, and routed both to
      review with `block_assignment_pending` and `missing_gps` categories.
  - [x] when we're confident in the extraction and classification logic, run on the entire
        sorted dataset to generate a full metadata report for the current unsorted uploads; use
        this report to identify edge cases, validate classification rules, and prioritize
        review queue items; it's possible that the existing sorted dataset isn't 'perfect' and
        may contain misclassified items, so this full run will help us understand the
        real-world data quality and edge cases we need to handle (i.e. some sets may have mixed
        blocks but are only sorted under one currently).
    - June 10, 2026: ran the full sorted S3 metadata report from the Dagster webserver pod with
      sidecar content parsing disabled and wrote
      `/var/lib/map-ingestion/reports/sorted-media-metadata-report-full-20260610.json`. The
      report inventoried 45,990 sorted objects totaling 510,855,554,407 bytes. A full sorted
      classification/registration validation pass against
      `/var/lib/map-ingestion/reports/sorted-validation-catalog-20260610/` registered all 53
      grouped sorted sets into the report-local catalog: 26 `drone_multispectral`, 17
      `derived_3d_asset`, and 10 `drone_rgb_image`; 50 are `sorted`, and three remain
      `needs_review` for missing source or unknown sampled-file classification.
  - [x] once we have verified the sorting logic, we can dry-run against the unsorted dataset
        and generate a report of what would be sorted, what metadata was extracted, and what
        would be sent to the review queue; this will help us identify any remaining edge cases
        or misclassifications before we run the actual copy/tagging step.
    - June 10, 2026: ran the full unsorted S3 dry run from the Dagster webserver pod and wrote
      `/var/lib/map-ingestion/reports/unsorted-media-intake-full-20260610.json`. The report
      scanned 115,676 unsorted objects totaling 2,995,359,204,950 bytes and grouped them into
      185 review-needed sets: 96 `i360_row_video`, 51 `drone_multispectral`, 35
      `drone_rgb_video`, and three `drone_rgb_image`. All 185 remain blocked on GPS/GIS-backed
      block assignment and parsed GPS evidence; only two unknown-source review items remain,
      both under `M3M/MISC`.
  - [x] make the validation reports directly usable from the Dagster UI instead of requiring
        `kubectl exec` materialization commands.
    - June 10, 2026: added `map_validation_reports_job`, which launches from Dagster with
      zero-config defaults and writes the full sorted metadata report, full unsorted dry-run
      report, sorted report-local validation catalog, and a combined summary materialization.
      `map/README.md` now documents the Dagster UI path: Jobs → `map_validation_reports_job` →
      Launchpad → Launch Run.
    - June 10, 2026: fixed the first live launch failure: all three parallel validation assets
      failed because Dagster step workers could not find `aws` on `PATH`. The S3 inventory
      helper now resolves the PVC-backed Dagster venv AWS CLI, and the live Dagster pods were
      restarted with the updated manifest and ConfigMap.
    - June 10, 2026: reran `map_validation_reports_job` successfully as Dagster run
      `e511022b-d896-4fa5-94d9-90977a1f3b4f`. It refreshed
      `/var/lib/map-ingestion/reports/sorted-media-metadata-report-full.json`,
      `/var/lib/map-ingestion/reports/unsorted-media-intake-full.json`, and
      `/var/lib/map-ingestion/reports/sorted-validation-catalog/`.
  - [x] assign blocks from parsed sidecar GPS points and checked-in GIS block boundaries before
        automated copy/tagging.
    - June 10, 2026: added `map.ingestion.spatial_assignment` for KML block parsing,
      point-in-polygon checks, nearest-block evidence, and confidence scoring. Unsorted intake
      can now load a block KML directory, turn single-block sidecar GPS evidence into a `ready`
      sorting candidate, and keep multi-block/no-hit evidence in the review queue. Dagster can
      mount `map-dagster-gis-blocks` at `/workspace/GIS/BLOCKS`; keep `parse_sidecar_content`
      enabled for runs that should perform sidecar-based spatial assignment.
  - [x] extract embedded media GPS samples with ExifTool and feed that evidence into the same
        spatial assignment path used for sidecars.
    - June 10, 2026: added `map.ingestion.embedded_gps` for ExifTool latitude/longitude
      parsing, local media extraction, and opt-in S3 media localization. Unsorted intake now
      accepts bounded embedded GPS sampling options and combines embedded and sidecar points
      for block assignment and missing-GPS review decisions.
  - [ ] add ExifTool/ffmpeg/GDAL runtime packaging to the Dagster ingestion image so opt-in
        embedded GPS and future full extractor runs produce live cluster metadata instead of
        only recording planned extractor requirements.
  - [ ] derive capture paths and footprints from sidecar or embedded GPS point sequences, then
        store those geometries with the dataset/spatial records.
  - [ ] only when we have exhaustively tested the extraction, classification, and review logic
        should we run the actual copy/tagging step that moves files into the sorted structure;
        this will minimize the risk of misclassifying or misplacing files in S3, which could
        cause issues for downstream processing and cataloging; we should also have a rollback
        plan in case we discover any issues after the fact.
    - June 10, 2026: not started. The full unsorted dry run still routes all 185 sets to review
      because GPS/GIS-backed block assignment and parsed GPS evidence are not wired in yet, so
      automated copy/tagging would be premature.
- [x] Add a Dagster schedule or sensor that refreshes the `IHV_UPLOAD/_unsorted/` intake report
      for new or changed upload sets.
- [ ] Implement the S3 copy/tagging step that applies approved sorting candidates into
      `IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/<source>/<set>/`.
- [ ] Apply the catalog audit contract to the live PostGIS and pgSTAC writers when those
      writers replace the local JSON catalog store.
- [x] scaffold postgis and pgstac container(s) in ihv-cenic namespace; use latest stable
      versions; use 'ihv-cenic' for db name/user, and use @NRP123ihv for password
- [x] implement dagster and scaffold the ingestion assets for registering datasets, processing
      assets, and publishing assets; align the CLI/API commands with the plan in MAP.md; use
      the defined data contracts for metadata validation; use the defined S3 prefix layout for
      file storage; implement logging and a review queue for edge cases; create fixture
      datasets for testing and development.
- [x] Deploy a running Dagster webserver service in the `ihv-cenic` namespace for the map
      ingestion assets.
- [x] Add an S3 scanner for `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/`; refer to
      scripts/ihv-sorter/
- [x] Parse sorted S3 paths such as
      `IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_.../` into dataset records.
- [x] Add classification logic for I360 row video, drone RGB imagery, drone RGB/video captures,
      drone multispectral sets, and review-needed cases.
- [x] Add batch Dagster jobs or assets that register discovered sorted-media sets
      automatically.
- [x] Create a fresh sorted-media metadata report by scanning all files directly, without
      relying on `_test/unsorted_media_report.json`; parse all objects, extract path/S3/file
      metadata, and link sidecar files where available.
- [x] Make the sorted-media metadata Dagster job zero-config in the UI and surface a readable
      materialization preview so the run page can be inspected without pasting YAML.
- [x] Set up a local macOS LaunchAgent that keeps map service access tunnels running and add
      Quick Access links for Dagster, stac-fastapi, and PostGIS to `map/README.md`.
- [ ] Write live catalog and spatial records to pgSTAC and PostGIS instead of only local JSON
      STAC artifacts.

## Current Asset Inputs

- [x] Treat `GIS/BLOCKS/` and current vineyard KMZ exports as the block-boundary source of
      truth.
- [x] Treat `GIS/IHV Sensors - Sheet1.csv` as the starting sensor deployment reference.
- [x] Treat `metadata/I360_EMBEDDED.csv` as the starting embedded metadata table for Insta360
      I360 captures.
- [x] Treat `metadata/influxdb device query.csv` as the starting InfluxDB device inventory
      export.
- [x] Treat existing drone captures as separate asset classes for RGB images, RGB/video
      captures, and multispectral captures.
- [x] Keep raw files immutable and write sorted/cataloged/derived products beside them or under
      clearly separated S3 prefixes.

## Phase 0: Define Data Contracts

**Rough estimate:** ~1 week.

- [x] Define the shared dataset schema for the current asset classes.
- [x] Include dataset ID, type, modality, time range, bounding box, source, resolution, and
      storage URI.
- [x] Define the spatial asset schema.
- [x] Include geometry, footprint, altitude, capture path, and related dataset references.
- [x] Define the sensor schema.
- [x] Include sensor ID, location, measurement types, InfluxDB tags, and deployment metadata.
- [x] Define the time query schema.
- [x] Include `start_time`, `end_time`, bounding box, modality, and scale.
- [x] Document the rule that every dataset must be queryable by space, time, and modality.
- [x] Define allowed asset classes: `i360_row_video`, `drone_rgb_image`, `drone_rgb_video`,
      `drone_multispectral`, `sensor_timeseries`, `derived_raster`, and `derived_3d_asset`.
- [x] Define processing states: `raw`, `sorted`, `registered`, `derived`, `published`, and
      `needs_review`.
- [x] Define block/route assignment fields, including confidence and evidence source.
- [x] Create example records for I360 video, drone RGB imagery, drone video, drone
      multispectral imagery, sensor time-series, and derived rasters.
- [x] Review the schemas against current captured data and adjust for known edge cases.
- [ ] Define a first-class note/observation schema for point, area, and global notes with text,
      photos, videos, timestamps, authorship, spatial scope, and search fields.
- [ ] Define how notes link to blocks, sensor readings, imagery, 360 captures, and time ranges.

## Phase 1: MVP Foundation

**Rough estimate:** ~1-3 weeks.

- [x] Scaffold Kubernetes PostGIS/pgSTAC services for map metadata.
- [ ] Promote the PostGIS/pgSTAC scaffold into the selected live map environment.
- [ ] Load vineyard field and site boundaries into PostGIS.
- [ ] Load sensor locations into PostGIS.
- [ ] Define tables for capture paths and dataset footprints.
- [x] Confirm S3 prefix layout for raw I360, raw drone, derived COGs, 360 proxy assets, and 3D
      assets.
- [ ] Confirm InfluxDB access for existing sensor time-series.
- [ ] Confirm how InfluxDB device IDs map to field sensor serial numbers and block references.
- [x] Scaffold STAC + pgSTAC for searchable dataset metadata.
- [ ] Promote stac-fastapi from scaffold to the selected live map API environment.
- [x] Define the initial STAC collection structure.
- [x] Define the catalog search contract for block, bounding box, time range, modality,
      processing state, and spatial scale.
- [ ] Register at least one representative I360 capture manually.
- [ ] Register at least one representative drone RGB or video capture manually.
- [ ] Register at least one representative multispectral capture manually.
- [ ] Register at least one representative sensor time-series reference manually.
- [ ] Verify that a dataset can be queried by block/location, time range, modality, and
      processing state through stac-fastapi.
- [x] Document local PostGIS/pgSTAC setup, environment variables, and smoke-test commands.

## Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

- [x] Design the ingestion CLI/API command structure.
- [x] Implement `POST /datasets/register` or equivalent CLI behavior.
- [x] Implement `POST /datasets/{id}/assets` or equivalent CLI behavior.
- [x] Implement `POST /datasets/{id}/process` or equivalent CLI behavior.
- [x] Implement `POST /datasets/{id}/publish` or equivalent CLI behavior.
- [x] Map the ingestion CLI/API units to Dagster assets or jobs.
- [x] Validate required metadata before upload or registration.
- [ ] Implement production Dagster assets or jobs for upload detection, metadata extraction,
      spatial classification, S3 organization, derivative generation, STAC registration, and
      publishing.
- [x] Add an ingest-watcher path for detecting new unsorted S3 uploads.
- [ ] Add a metadata-extractor path that records ExifTool, ffmpeg, GDAL, and Rasterio outputs.
- [ ] Add a spatial-classifier path that assigns blocks, routes, and assignment confidence from
      GIS boundaries and capture geometry.
- [ ] Add an asset-organizer path that writes the canonical `IHV/SORTED/...` S3 layout.
- [ ] Add a derivative-generator path for COGs, thumbnails, frame samples, proxy videos,
      panoramas, and ODM outputs.
- [ ] Add a stac-registrar path that creates or updates pgSTAC records.
- [ ] Add a publish-service path that makes datasets visible or keeps them catalog-only while
      frontend features catch up.
- [ ] Locate or upload raw and processed files in the agreed S3 prefix layout.
- [ ] Sort and categorize files by source, capture date, block or route, and modality.
- [ ] Extract image/video metadata with ExifTool and ffmpeg.
- [ ] Extract or transform raster metadata with GDAL and Rasterio.
- [ ] Categorize Insta360 `.insv` and exported video files as I360 row-video captures.
- [ ] Categorize drone still-image folders as RGB or multispectral capture sets.
- [ ] Categorize drone video files as drone video capture sets.
- [ ] Link M3M-style multispectral sets to derived vegetation-index products when present.
- [ ] Link I360 captures to `metadata/I360_EMBEDDED.csv` records when possible.
- [ ] Link sensor references to `metadata/influxdb device query.csv` and InfluxDB tags.
- [ ] Generate COGs, thumbnails, frame samples, processed panoramas, proxy videos, or ODM
      products when source media requires conversion.
- [x] Create STAC items for registered datasets.
- [ ] Write dataset footprints, routes, and capture geometry to PostGIS.
- [ ] Link sensor IDs, capture paths, and related datasets when available.
- [ ] Add a dry-run mode for previewing how files will be categorized.
- [x] Add logging that records source path, destination path, dataset ID, and publish status.
- [ ] Add duplicate detection for repeated uploads or reprocessed captures.
- [x] Add a review queue for files with missing timestamps, missing GPS, ambiguous block
      assignment, or unknown source type.
- [x] Create small fixture datasets for I360, drone RGB, drone video, drone multispectral, and
      sensor references.
- [ ] Verify newly captured data can be discovered before the frontend is complete.

## Phase 3: Raster Imagery Pipeline

**Rough estimate:** ~1-4 weeks.

- [ ] Ingest drone RGB imagery as Cloud Optimized GeoTIFFs.
- [ ] Ingest drone multispectral imagery as Cloud Optimized GeoTIFFs or source rasters.
- [ ] Create derived NDVI or other vegetation-index rasters from multispectral captures.
- [ ] Use OpenDroneMap for orthomosaic, DEM, point-cloud, or vegetation-index products when
      source captures need photogrammetry processing.
- [ ] Create STAC items for each RGB, multispectral, and derived vegetation-index dataset.
- [ ] Expose imagery through TiTiler tile endpoints.
- [ ] Add MapLibre raster layers for RGB imagery.
- [ ] Add MapLibre raster layers for NDVI or other vegetation-index imagery.
- [ ] Add a frontend control for toggling RGB, multispectral, and vegetation-index layers.
- [ ] Add dataset selection by time.
- [ ] Show dataset footprints on the map.
- [ ] Add a metadata inspection panel or popup.
- [ ] Support map filtering by block, date/time, source device, and modality.
- [ ] Verify map rendering against at least one representative vineyard block.

## Phase 4: Sensor Overlay

**Rough estimate:** ~2-4 weeks.

- [ ] Load or reference the InfluxDB device inventory export.
- [ ] Query sensor locations from PostGIS.
- [ ] Query sensor readings from InfluxDB.
- [ ] Resolve sensor serial numbers, device IDs, and InfluxDB tags into one map-facing sensor
      identity.
- [ ] Add sensor markers to the map.
- [ ] Add sensor popups with current or latest readings.
- [ ] Add time-series charts for selected sensors.
- [ ] Add comparison between current readings and historical windows for the same sensor or
      block.
- [ ] Add selected time-window support for sensor queries.
- [ ] Add a heatmap or interpolation layer for spatial sensor context.
- [ ] Connect sensor overlays to the global time range control.
- [ ] Link selected capture sessions to nearby sensor readings for the same time window.
- [ ] Verify that clicking a sensor or region shows readings for the selected time window.
- [ ] Handle missing, stale, or sparse sensor readings clearly in the UI.

## Phase 5: 360 POV Mode

**Rough estimate:** ~2-4 weeks.

- [ ] Store 360 capture locations and paths in PostGIS.
- [ ] Store raw 360 files, processed panoramas, thumbnails, and proxy video in S3.
- [ ] Register 360 metadata in STAC.
- [ ] Connect 360 records to `metadata/I360_EMBEDDED.csv` and any available GPS/camera
      calibration fields.
- [ ] Add a Pannellum viewer.
- [ ] Add map interaction for selecting a 360 capture location.
- [ ] Find the nearest 360 capture for the selected map location and time.
- [ ] Open the selected capture in the POV viewer.
- [ ] Add navigation along a capture path.
- [ ] Keep the POV viewer linked to map position and selected time.
- [ ] Verify the flow with at least one real 360 capture.

## Cross-Cutting Track: Notes and Observations

**Rough estimate:** ~2-4 weeks after the core map and identity model are stable.

- [ ] Add point-based notes attached to a specific map location.
- [ ] Add area-based notes for selected blocks, multiple blocks, or custom polygons.
- [ ] Add global notes for operational context not tied to one location.
- [ ] Support text, photo, and video attachments for notes.
- [ ] Store note timestamps and make notes visible through time-aware map filtering.
- [ ] Make notes searchable by block, date, author/source, and text.
- [ ] Show note markers or area overlays without obscuring imagery, sensors, or 360 paths.
- [ ] Link notes to nearby sensors, capture sessions, imagery, and vineyard blocks when useful.
- [ ] Verify a field user can create a note on mobile or tablet and rediscover it later from
      the map.

## Phase 6: Unified Time Controller

**Rough estimate:** ~2-3 weeks.

- [ ] Define one global time model for the frontend.
- [ ] Add a time range slider.
- [ ] Add a dataset picker.
- [ ] Add playback mode.
- [ ] Add snap-to-capture-time behavior.
- [ ] Connect MapLibre imagery layers to the global time model.
- [ ] Connect deck.gl sensor layers to the global time model.
- [ ] Connect the 360 POV viewer to the global time model.
- [ ] Connect Cesium 3D scene metadata to the global time model.
- [ ] Connect note visibility and note search to the global time model.
- [ ] Connect metadata panels to the global time model.
- [ ] Verify that changing time updates imagery, sensors, 360 assets, and available datasets
      together.

## Phase 7: 3D Assets

**Rough estimate:** ~3-6 weeks.

- [ ] Store meshes, point clouds, splats, 3D Tiles, and viewer-ready exports in S3.
- [ ] Add metadata and footprints for 3D assets in STAC.
- [ ] Add anchor geometry for 3D assets in PostGIS.
- [ ] Add a Cesium 3D/digital-twin view.
- [ ] Add a Three.js local 3D panel only if a lightweight non-geospatial viewer is needed.
- [ ] Add the ability to open a 3D asset in a side panel.
- [ ] Add an option to overlay a local 3D scene on the map.
- [ ] Add a transition from map view to local 3D scene view.
- [ ] Verify users can discover and load 3D reconstructions for a selected place and time.
- [ ] Defer advanced 3D polish until the core space-time data model is stable.

## MVP Checklist

- [ ] Upload and register I360 row-video captures.
- [ ] Upload and register drone RGB imagery and video.
- [ ] Upload and register drone multispectral captures.
- [ ] Upload and register sensor inventory and InfluxDB time-series references.
- [ ] View imagery on a map.
- [ ] Filter map data by time.
- [ ] Filter map data by block, device/source, and modality.
- [ ] Show sensor locations.
- [ ] Query InfluxDB readings.
- [ ] Click into a 360 POV capture.
- [ ] Find captured assets by block, date, source device, and modality.
- [ ] Confirm ingestion can sort, categorize, register, and expose newly captured data while
      app development continues.

## Suggested Milestone Order

- [ ] S3 + PostGIS/pgSTAC + stac-fastapi catalog foundation.
- [ ] Dagster-aligned dataset ingestion pipeline.
- [ ] Drone RGB, multispectral, and vegetation-index map tiles through TiTiler.
- [ ] Sensor overlays from InfluxDB.
- [ ] 360 POV mode.
- [ ] Global time slider.
- [ ] 3D / 3DGS / NeRF integration.
