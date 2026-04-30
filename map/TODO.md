# Map Application TODO

This checklist expands the implementation plan from [MAP.md](MAP.md). Estimates assume one to
two people working part time, with existing sensor data and storage infrastructure available.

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
      clearly separated prefixes.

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

## Phase 1: MVP Foundation

**Rough estimate:** ~1-3 weeks.

- [ ] Stand up or identify the PostGIS database for map metadata.
- [ ] Load vineyard field and site boundaries into PostGIS.
- [ ] Load sensor locations into PostGIS.
- [ ] Define tables for capture paths and dataset footprints.
- [ ] Confirm object storage layout for raw I360, raw drone, derived COGs, 360 proxy assets,
      and 3D assets.
- [ ] Confirm InfluxDB access for existing sensor time-series.
- [ ] Confirm how InfluxDB device IDs map to field sensor serial numbers and block references.
- [ ] Stand up STAC + pgSTAC for searchable dataset metadata.
- [ ] Define the initial STAC collection structure.
- [ ] Register at least one representative I360 capture manually.
- [ ] Register at least one representative drone RGB or video capture manually.
- [ ] Register at least one representative multispectral capture manually.
- [ ] Register at least one representative sensor time-series reference manually.
- [ ] Verify that a dataset can be queried by location and time range.
- [ ] Document local setup, environment variables, and smoke-test commands.

## Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

- [ ] Design the ingestion CLI/API command structure.
- [ ] Implement `POST /datasets/register` or equivalent CLI behavior.
- [ ] Implement `POST /datasets/{id}/assets` or equivalent CLI behavior.
- [ ] Implement `POST /datasets/{id}/process` or equivalent CLI behavior.
- [ ] Implement `POST /datasets/{id}/publish` or equivalent CLI behavior.
- [ ] Validate required metadata before upload or registration.
- [ ] Upload raw and processed files into the agreed object storage layout.
- [ ] Sort and categorize files by source, capture date, block or route, and modality.
- [ ] Categorize Insta360 `.insv` and exported video files as I360 row-video captures.
- [ ] Categorize drone still-image folders as RGB or multispectral capture sets.
- [ ] Categorize drone video files as drone video capture sets.
- [ ] Link M3M-style multispectral sets to derived vegetation-index products when present.
- [ ] Link I360 captures to `metadata/I360_EMBEDDED.csv` records when possible.
- [ ] Link sensor references to `metadata/influxdb device query.csv` and InfluxDB tags.
- [ ] Generate COGs, tiles, thumbnails, frame samples, or proxy assets when source media
      requires conversion.
- [ ] Create STAC items for registered datasets.
- [ ] Write dataset footprints, routes, and capture geometry to PostGIS.
- [ ] Link sensor IDs, capture paths, and related datasets when available.
- [ ] Add a dry-run mode for previewing how files will be categorized.
- [ ] Add logging that records source path, destination path, dataset ID, and publish status.
- [ ] Add duplicate detection for repeated uploads or reprocessed captures.
- [ ] Add a review queue for files with missing timestamps, missing GPS, ambiguous block
      assignment, or unknown source type.
- [ ] Create small fixture datasets for I360, drone RGB, drone video, drone multispectral, and
      sensor references.
- [ ] Verify newly captured data can be discovered before the frontend is complete.

## Phase 3: Raster Imagery Pipeline

**Rough estimate:** ~1-4 weeks.

- [ ] Ingest drone RGB imagery as Cloud Optimized GeoTIFFs.
- [ ] Ingest drone multispectral imagery as Cloud Optimized GeoTIFFs or source rasters.
- [ ] Create derived NDVI or other vegetation-index rasters from multispectral captures.
- [ ] Create STAC items for each RGB, multispectral, and derived vegetation-index dataset.
- [ ] Expose imagery through TiTiler tile endpoints.
- [ ] Add MapLibre raster layers for RGB imagery.
- [ ] Add MapLibre raster layers for NDVI or other vegetation-index imagery.
- [ ] Add a frontend control for toggling RGB, multispectral, and vegetation-index layers.
- [ ] Add dataset selection by time.
- [ ] Show dataset footprints on the map.
- [ ] Add a metadata inspection panel or popup.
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
- [ ] Add selected time-window support for sensor queries.
- [ ] Add a heatmap or interpolation layer for spatial sensor context.
- [ ] Connect sensor overlays to the global time range control.
- [ ] Link selected capture sessions to nearby sensor readings for the same time window.
- [ ] Verify that clicking a sensor or region shows readings for the selected time window.
- [ ] Handle missing, stale, or sparse sensor readings clearly in the UI.

## Phase 5: 360 POV Mode

**Rough estimate:** ~2-4 weeks.

- [ ] Store 360 capture locations and paths in PostGIS.
- [ ] Store 360 assets in object storage.
- [ ] Register 360 metadata in STAC.
- [ ] Connect 360 records to `metadata/I360_EMBEDDED.csv` and any available GPS/camera
      calibration fields.
- [ ] Add a Pannellum or Marzipano viewer.
- [ ] Add map interaction for selecting a 360 capture location.
- [ ] Find the nearest 360 capture for the selected map location and time.
- [ ] Open the selected capture in the POV viewer.
- [ ] Add navigation along a capture path.
- [ ] Keep the POV viewer linked to map position and selected time.
- [ ] Verify the flow with at least one real 360 capture.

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
- [ ] Connect 3D scene metadata to the global time model.
- [ ] Connect metadata panels to the global time model.
- [ ] Verify that changing time updates imagery, sensors, 360 assets, and available datasets
      together.

## Phase 7: 3D Assets

**Rough estimate:** ~3-6 weeks.

- [ ] Store meshes, point clouds, and splats in object storage.
- [ ] Add metadata and footprints for 3D assets in STAC.
- [ ] Add anchor geometry for 3D assets in PostGIS.
- [ ] Add a Three.js viewer layer.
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
- [ ] Confirm ingestion can sort, categorize, register, and expose newly captured data while
      app development continues.

## Suggested Milestone Order

- [ ] PostGIS + object storage + STAC catalog.
- [ ] Dataset ingestion pipeline.
- [ ] Drone RGB, multispectral, and vegetation-index map tiles through TiTiler.
- [ ] Sensor overlays from InfluxDB.
- [ ] 360 POV mode.
- [ ] Global time slider.
- [ ] 3D / 3DGS / NeRF integration.
