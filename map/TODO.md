# Map Application TODO

## Priority Task

- [x] in the latest unsorted report, mark accepted all single-block set matches where the gps
      coord fit is >95%; mark in report and process through dagster pipeline
  - July 8, 2026: corrected the predicate to exclude route-boundary rows from "single-block"
    field fits. The latest decisions sheet has 0 canonical field-block single-block matches
    with GPS fit over 95% and 1 route-boundary row (`m3m-2026-06-03-dji-202606031532-007`,
    `Big 2/Still boundary`) that must remain in review. A mistaken approval of that boundary
    row was backed up, cleared, and reversed: 16 objects were restored to
    `IHV_UPLOAD/_unsorted/M3M/DJI_202606031532_007/`, the mistaken sorted prefix
    `IHV_UPLOAD/_sorted_data/BLOCKS/Big 2-Still boundary/2026-06-03/m3m/DJI_202606031532_007/`
    was verified empty, and recovery was recorded at
    `/var/lib/map-ingestion/reports/recovery-big2-boundary-misaccept-20260708T185646Z.json`.
    The decisions CSV backup before clearing is
    `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.pre-big2-clear-20260708T185702Z.csv`.
    Reran Dagster `operator_review_actions_job` as `3c7b0947-dc4d-470c-9161-7b315451afaa`; it
    completed successfully and published corrected reports plus
    `align_local_sorted_to_s3_moves-20260708T185836Z-014.sh`, which supersedes the bad `-013`
    alignment artifact.
  - July 8, 2026: the clarified dominant-field rule exposed a report-generation bug: the split
    candidate builder expanded a >95% one-block field fit into a row every time the ordered GPS
    label changed, so isolated adjacent-block points produced misleading multi-row split
    reviews. Canceled the follow-up review-action run before completion; do not use the
    incomplete local `align_local_sorted_to_s3_moves-20260708T192339Z-015.sh` artifact. The
    next safe step is to regenerate the unsorted review table with the patched split-candidate
    logic, reconcile the decisions CSV against that report, and only then rerun review actions.
  - July 8, 2026: completed the safe rerun with the patched dominant-field split suppression.
    Regenerated the live review table from
    `/var/lib/map-ingestion/reports/unsorted-media-intake-full.json`, producing 394 display
    rows and preserving 397 decision rows. Marked the three newly qualifying dominant
    field-block decisions in
    `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv`, with backup
    `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.pre-dominant-field-gt95-20260708T210844Z.csv`.
    Ran review actions against the scoped 8-row sheet
    `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions-dominant-field-gt95-20260708T210900Z.csv`
    so older unrelated H5 approvals stayed out of this move. Dry-run
    `da79de32-af72-4377-9931-9f6895f13c30` approved 8 candidates and 1,950 operations with 0
    failures; execute run `936acb2c-1851-43dd-8a54-331d32bb2c86` moved all 1,950 operations
    with 0 failures and wrote `align_local_sorted_to_s3_moves-20260708T211012Z-016.sh`.
    Verified exact expected destination keys exist and approved source keys/prefixes are
    absent. The approved set list includes six I360 rows to `Ca`/`Cb`/`Cc`,
    `M3M/DJI_202602081133_001` to `Ca`, and `M3M/DJI_202607031233_004` to `F` based on `100.0%`
    field-block fit with only `Big 3/Still boundary` route-boundary overlap.

- [ ] sorting rules:
  - [ ] i360 will only match with single-blocks (with possible small adjacent-block overlaps);
        i360 will never match with 'big N' boundaries
  - [ ] 'big N' routes are only flown by the m3m for multispectral imaging; don't try to match
        other sources with them; they should only match sets with >50m AGL altitude data
  - [ ] implement these rules and rerun reports so i can verify

- [x] verify that the ingestion pipeline can run end-to-end in the cluster, including S3
      scanning, metadata extraction, classification, review queue handling, S3 copy/tagging,
      and catalog registration; this will involve deploying the Dagster assets for each step of
      the pipeline, configuring them to run in the cluster environment with access to S3 and
      the PostGIS/pgSTAC services, and running test jobs that simulate the ingestion of new
      datasets from unsorted uploads through to catalog registration; verify that the logging,
      review queue, and audit tracking are functioning correctly during these test runs.

- [x] extraction and classification: map/EXTRACTION.md and map/CLASSIFICATION.md should
      document this pipeline; anything useful from the existing `scripts/ihv_sorter/` can be
      migrated and expanded here;
  - [x] implement a review queue for edge cases such as missing timestamps, missing GPS,
        ambiguous block assignment, or unknown source type; this will allow us to handle
        exceptions without blocking the entire ingestion pipeline and will provide a way to
        iteratively improve our classification rules based on real-world data quality and edge
        cases.
  - [x] we also need to run the same intake on the \_sorted/ folder to generate its metadata
        catalog and confirm that it's accurately sorted
  - [x] when we're confident in the extraction and classification logic, run on the entire
        sorted dataset to generate a full metadata report for the current unsorted uploads; use
        this report to identify edge cases, validate classification rules, and prioritize
        review queue items; it's possible that the existing sorted dataset isn't 'perfect' and
        may contain misclassified items, so this full run will help us understand the
        real-world data quality and edge cases we need to handle (i.e. some sets may have mixed
        blocks but are only sorted under one currently).
  - [x] once we have verified the sorting logic, we can dry-run against the unsorted dataset
        and generate a report of what would be sorted, what metadata was extracted, and what
        would be sent to the review queue; this will help us identify any remaining edge cases
        or misclassifications before we run the actual copy/tagging step.
  - [x] make the validation reports directly usable from the Dagster UI instead of requiring
        `kubectl exec` materialization commands.
  - [x] assign blocks from parsed sidecar GPS points and checked-in GIS block boundaries before
        automated copy/tagging.
  - [x] extract embedded media GPS samples with ExifTool and feed that evidence into the same
        spatial assignment path used for sidecars.
  - [x] add ExifTool/ffmpeg/GDAL runtime packaging to the Dagster ingestion image so opt-in
        embedded GPS and future full extractor runs produce live cluster metadata instead of
        only recording planned extractor requirements.
  - [x] fix or replace the temporary build-context upload path so packaged map Dagster images
        can be built reliably when `upload-buildctx` lands on a node that cannot start its
        ConfigMap-backed upload container.
  - [x] derive capture paths and footprints from sidecar or embedded GPS point sequences, then
        store those geometries with the dataset/spatial records.
  - [x] only when we have exhaustively tested the extraction, classification, and review logic
        should we run the actual copy/tagging step that moves files into the sorted structure;
        this will minimize the risk of misclassifying or misplacing files in S3, which could
        cause issues for downstream processing and cataloging; we should also have a rollback
        plan in case we discover any issues after the fact.
  - [x] ensure there is duplicate detection in the ingestion pipeline to prevent repeated
        uploads or reprocessing from creating duplicate records in the catalog or duplicate
        files in S3; this could involve checking for existing dataset records with the same
        source path, filename, capture time, or other unique identifiers before registering a
        new dataset or copying files; if a duplicate is detected, the pipeline should log a
        warning and skip the registration or copy step for that item.
  - [x] ensure that the ingestion pipeline can handle datasets that contain a mix of blocks; we
        need to allow for two potential paths - keep them together as one set with a custom
        block assignment for that should be reused on future similar sets; or split them into
        separate sets by block, which would require making duplicates of any sidecar files for
        each split set; the classification logic should identify mixed-block sets and route
        them to the review queue, where a user can decide whether to keep them together or
        split them; if they are split, the pipeline should create new dataset records for each
        block and copy the files into the appropriate sorted structure for each block, ensuring
        that any shared sidecar files are duplicated as needed;

- [x] Make the sorted-media metadata Dagster job zero-config in the UI and surface a readable
      materialization preview so the run page can be inspected without pasting YAML.

- [x] Set up a local macOS LaunchAgent that keeps map service access tunnels running and add
      Quick Access links for Dagster, stac-fastapi, and PostGIS to `map/README.md`.

- [x] Write live catalog and spatial records to pgSTAC and PostGIS instead of only local JSON
      STAC artifacts.

- [x] Split shared ExifTool GPS text parsing into the sorter GPS parser owner so map ingestion
      and standalone sorter sampling cannot drift.
  - June 29, 2026: moved compact ExifTool lat/lon parsing, expanded Insta360 telemetry parsing,
    and endpoint-preserving GPS point sampling behind a shared sorter parser owner;
    `scripts.ihv_sorter.gps_exiftool` and `map.ingestion.embedded_gps_exiftool` now reuse the
    same parser behavior while keeping their existing public function names.

- [x] Reuse the shared GPS point sampler for sidecar metadata serialization so embedded and
      sidecar GPS caps stay aligned.
  - June 29, 2026: removed the sidecar GPS metadata owner's local point sampler and routed
    serialized sidecar point caps through `scripts.ihv_sorter.gps_parsing.sample_gps_points`,
    with focused coverage proving capped sidecar metadata keeps the first and last points.

- [x] Reuse shared non-zero GPS coordinate coercion for ExifTool metadata CSV rows.
  - June 29, 2026: added `coerce_nonzero_gps_point` to `scripts.ihv_sorter.gps_parsing` and
    reused it from `map.ingestion.embedded_gps_exiftool`, so compact ExifTool output and
    metadata CSV rows reject out-of-range coordinates and `0,0` placeholders through the same
    helper.

- [x] Split ExifTool GPS text parsing into a dedicated sorter parser module so sidecar parsing
      stays focused.
  - June 29, 2026: moved compact ExifTool lat/lon parsing and expanded Insta360 telemetry
    parsing into `scripts.ihv_sorter.gps_exiftool_parsing`, leaving
    `scripts.ihv_sorter.gps_parsing` focused on sidecar parsing plus generic point sampling and
    coordinate coercion.

- [x] Centralize post-processor report payload updates so map ingestion stages share one
      cloning helper.
  - June 29, 2026: added `map.ingestion.report_update_helpers.updated_report_payload` and
    reused it from spatial classification, asset organization, and derivative planning so those
    stages share one top-level report clone/summary/section update path.

- [x] Centralize review-queue report refreshes for map-ingestion post-processors.
  - June 29, 2026: added
    `map.ingestion.report_update_helpers.updated_review_queue_report_payload` and reused it
    from spatial classification and asset organization so replacement sets, review queue rows,
    review summaries, and sorting-status counts are refreshed through one helper.

- [x] Move Python S3 review-action copy/delete execution into the Python S3 runtime owner.
  - June 29, 2026: moved the boto3 copy/tagging and source-delete implementations into
    `map.ingestion.review_action_python_s3`, leaving `map.ingestion.review_action_s3_execution`
    focused on runtime dispatch, rollback, and AWS CLI execution helpers.

- [x] Move AWS CLI review-action execution into the CLI S3 runtime owner.
  - June 29, 2026: moved AWS CLI copy, delete, and rollback command construction into
    `map.ingestion.review_action_cli_s3`, leaving `map.ingestion.review_action_s3_execution` as
    the public Python-vs-CLI runtime dispatcher.

## Phase 0: Define Data Contracts

- [x] Review the schemas against current captured data and adjust for known edge cases.

## Phase 1: MVP Foundation

**Rough estimate:** ~1-3 weeks.

- [x] Load vineyard field and site boundaries into PostGIS.
  - June 13, 2026: added the audited `gis.map_catalog_boundaries` live table and
    `load-boundaries` CLI command, refreshed the live Dagster code, and loaded
    `/var/lib/map-ingestion/gis/IHV-current.kmz` into PostGIS. Verification found 39
    `vineyard_block` rows, zero invalid geometries, and 39 boundary audit entries.
- [x] Load sensor locations into PostGIS.
  - June 13, 2026: added the audited `gis.map_catalog_sensors` live table and `load-sensors`
    CLI command, copied `GIS/IHV Sensors.csv` to the shared Dagster report PVC as
    `/var/lib/map-ingestion/gis/IHV-Sensors.csv`, and loaded 40 coordinate-bearing sensor rows
    into PostGIS. Verification found 40 current rows, 40 distinct map-facing sensor IDs, zero
    invalid geometries, and sensor audit history for both the preliminary and corrected loads.
- [x] Define tables for capture paths and dataset footprints.
  - June 13, 2026: added `gis.map_catalog_capture_paths` and
    `gis.map_catalog_dataset_footprints` to the live catalog schema, mirrored dataset
    `capture_path` and `footprint` GeoJSON into those tables from `LiveCatalogStore`, and
    verified the refreshed live PostGIS schema exposes `LINESTRING` capture-path geometry and
    generic footprint geometry.
- [x] Confirm S3 prefix layout for raw I360, raw drone, derived COGs, 360 proxy assets, and 3D
      assets.
- [x] Confirm how InfluxDB device IDs map to field sensor serial numbers and block references.
  - June 13, 2026: compared the live InfluxDB variable snapshot against `GIS/IHV Sensors.csv`,
    `dashboard/device_block_map.json`, and live `gis.map_catalog_sensors`. The map join key is
    `dev_eui`: all 25 live Influx `dev_eui` values exist in the GIS sheet, 24 live telemetry
    identities are coordinate-bearing and loaded into PostGIS, and the remaining EUI
    `a8404117585fd05d` appears as `SDI-12-LS-US915-6` in Influx but as the unlocated `Apogee`
    row in the GIS sheet.
- [x] Scaffold STAC + pgSTAC for searchable dataset metadata.
- [x] Define the initial STAC collection structure.
- [x] Verify that a dataset can be queried by block/location, time range, modality, and
      processing state through stac-fastapi.
  - June 13, 2026: posted a live stac-fastapi `/search` query against `map-stac-api` with the
    I360 collection, bbox around block H4, a January 7, 2026 datetime window, and
    `ihv:block_id`, `ihv:modality`, and `ihv:processing_state` filters. The API returned the
    registered `i360-20260107-h4-vid-022` item.
- [x] Document PostGIS/pgSTAC setup, environment variables, and smoke-test commands.

## Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

- [x] Design the ingestion CLI/API command structure.
- [x] Implement `POST /datasets/register` or equivalent CLI behavior.
- [x] Implement `POST /datasets/{id}/assets` or equivalent CLI behavior.
- [x] Implement `POST /datasets/{id}/process` or equivalent CLI behavior.
- [x] Implement `POST /datasets/{id}/publish` or equivalent CLI behavior.
- [x] Map the ingestion CLI/API units to Dagster assets or jobs.
- [x] Validate required metadata before upload or registration.
- [x] Implement production Dagster assets or jobs for upload detection, metadata extraction,
      spatial classification, S3 organization, derivative generation, STAC registration, and
      publishing.
  - June 13, 2026: live Dagster currently exposes `map_unsorted_media_review_table_job`,
    `map_unsorted_media_review_actions_job`, `map_sorted_media_metadata_report_job`,
    `map_validation_reports_job`, and `map_ingestion_cluster_smoke_job`. These cover unsorted
    upload intake, sorted metadata reporting, review-table routing, guarded review actions and
    copy/tagging, sorted registration, validation summaries, and cluster smoke validation.
    Derivative generation and a publish-service path were still explicit open items below at
    that point.
  - June 14, 2026: split pure Dagster asset execution payloads into
    `map.ingestion.dagster_asset_payloads`, reducing `dagster_defs.py` from 654 to 459 lines so
    the definitions module owns Dagster declarations instead of report-building internals.
  - June 14, 2026: split live catalog SQL support into `map.ingestion.live_catalog_sql`,
    reducing `live_catalog.py` from 669 to 436 lines so the store adapter owns the public
    catalog API while SQL parameters, lookups, audit insertion, and boundary/sensor/STAC
    upserts live with the SQL helper surface.
  - June 14, 2026: simplified the Dagster definitions surface after the payload split by
    replacing repeated config-schema field construction with one helper, caching the
    unsorted-review defaults once, and removing remaining Dagster test module aliases; this
    reduced `dagster_defs.py` from 459 to 383 lines while preserving the public Dagster jobs.
  - June 14, 2026: centralized repeated Dagster run-config assembly in `dagster_config.py` with
    shared review-oriented unsorted-intake, local sorted-registration, and op-config helpers so
    validation and cluster-smoke jobs use one settings path.
  - June 14, 2026: moved Dagster sorted metadata and unsorted intake report option mapping into
    private payload helpers in `dagster_asset_payloads.py`, leaving the asset output functions
    focused on building reports, writing JSON, and returning payloads.
  - June 14, 2026: moved sorted and unsorted ingestion extractor-output config construction
    into `map.ingestion.extractor_outputs` and repointed sorted metadata preview coverage to
    the Dagster preview owner, leaving the report builders focused on report assembly.
  - June 14, 2026: moved the common scanned-object file-record skeleton into
    `map.ingestion.metadata_report_files`, reducing `metadata_report.py` from 477 to 466 lines
    while sorted metadata and unsorted intake add only their path-specific report fields.
  - June 14, 2026: bundled the sorted metadata file-record settings into a private
    `_FileRecordOptions` value, reducing `metadata_report.py` from 466 to 457 lines while
    sidecar parsing and extractor-output settings flow through one internal report-builder
    object.
  - June 14, 2026: bundled the repeated unsorted intake set-record settings into
    `SetRecordOptions`, reducing `unsorted_intake_sets.py` from 479 to 465 lines while the set
    builder passes one shared settings object through grouped upload record assembly.
  - June 15, 2026: added `map_ingestion_production_pipeline_job` and
    `map.ingestion.dagster_pipeline_results.production_ingestion_result` so Dagster can chain
    unsorted intake through spatial classification, asset organization, derivative planning,
    STAC registration, and publish decisions. The zero-config job writes report artifacts with
    local/catalog-only defaults; operators can switch to `store_kind=live` and
    `catalog_only=false` for intentional live publication.
- [x] Add an ingest-watcher path for detecting new unsorted S3 uploads.
- [x] Add a metadata-extractor path that records ExifTool, ffmpeg, GDAL, and Rasterio outputs.
  - June 14, 2026: added opt-in extractor-output recording for sorted metadata and unsorted
    intake reports. The path records bounded ExifTool, ffprobe, GDAL, and Rasterio outputs when
    `record_extractor_outputs` is enabled and the scanned S3 object keys are available under
    `extractor_local_root`; Dagster and CLI options remain disabled by default.
- [x] Add a spatial-classifier path that assigns blocks, routes, and assignment confidence from
      GIS boundaries and capture geometry.
  - June 14, 2026: added `map.ingestion.spatial_classifier` and the
    `python -m map.ingestion.cli spatial-classify` command to augment existing unsorted intake
    reports from `capture_geometry` and GIS boundaries. The path refreshes spatial assignment,
    route IDs, spatial-record candidates, sorting candidates, and review-queue summaries.
- [x] Add an asset-organizer path that writes the canonical `IHV/SORTED/...` S3 layout.
  - June 15, 2026: added `map.ingestion.asset_organizer` and the
    `python -m map.ingestion.cli asset-organize` command to rewrite ready intake candidates
    into canonical `IHV/SORTED/<block>/<date>/<source>/<set>/` destinations. The path refreshes
    review queues and organization summaries without copying, tagging, moving, or deleting S3
    objects; approval manifests continue to gate actual copy/tagging.
- [x] Add a derivative-generator path for COGs, thumbnails, frame samples, proxy videos,
      panoramas, and ODM outputs.
  - June 15, 2026: added `map.ingestion.derivative_generator` and the
    `python -m map.ingestion.cli derivative-plan` command to emit planned derivative jobs for
    ready organized intake candidates. The report covers COGs, NDVI COGs, thumbnails, frame
    samples, proxy videos, I360 panoramas, and OpenDroneMap outputs with source/destination
    prefixes and required processors, but does not execute GDAL, ffmpeg, I360 stitching, or
    OpenDroneMap work.
- [x] Add a stac-registrar path that creates or updates pgSTAC records.
  - June 15, 2026: added `map.ingestion.stac_registrar` and the
    `python -m map.ingestion.cli stac-register` command to convert ready prepared report sets
    into validated dataset records. The path skips non-ready sets, carries capture geometry,
    route IDs, and planned derivative jobs into the record, and reuses the selected catalog
    store so local runs write STAC JSON while `--store-kind live` upserts PostGIS/pgSTAC.
- [x] Add a publish-service path that makes datasets visible or keeps them catalog-only while
      frontend features catch up.
  - June 15, 2026: added `map.ingestion.publish_service` and the
    `python -m map.ingestion.cli publish-report` command to apply report-driven publish
    decisions after STAC registration. The path can promote selected registered datasets to
    `published` and refresh STAC snapshots, or record catalog-only audit events while leaving
    dataset state unchanged until frontend map features are ready.
- [x] Locate or upload raw and processed files in the agreed S3 prefix layout.
  - June 15, 2026: added `map.ingestion.storage_locations` and the
    `python -m map.ingestion.cli storage-locations` command to write a non-destructive
    storage-location report for prepared ingestion reports. The report locates raw source
    files, planned sorted-copy destinations, and derivative processed-output prefixes in the
    agreed S3 layout; `map_ingestion_production_pipeline_job` now writes the same artifact
    before STAC registration and publish decisions.
- [x] Sort and categorize files by source, capture date, block or route, and modality.
  - June 23, 2026: synchronized this duplicate phase checklist item with the implemented
    unsorted/sorted intake path: classification, spatial assignment, sorting candidates, asset
    organization, sorted mismatch reporting, split-candidate review actions, and adjacent I360
    catalog grouping now share the same report/catalog metadata path without changing
    destinations.
- [x] Extract image/video metadata with ExifTool and ffmpeg.
  - June 23, 2026: synchronized this duplicate phase checklist item with the existing extractor
    outputs, embedded GPS extraction, per-image/per-second media sampling configuration, and
    DJI altitude-summary handling now shared by sorted and unsorted intake.
- [x] Extract or transform raster metadata with GDAL and Rasterio.
  - June 23, 2026: synchronized this duplicate phase checklist item with the opt-in
    extractor-output path that records GDAL and Rasterio metadata. Product generation remains
    tracked separately below.
- [x] Categorize Insta360 `.insv` and exported video files as I360 row-video captures.
- [x] Categorize drone still-image folders as RGB or multispectral capture sets.
- [x] Categorize drone video files as drone video capture sets.
- [x] Link M3M-style multispectral sets to derived vegetation-index products when present.
  - June 24, 2026: derivative planning now mirrors NDVI/vegetation-index jobs into
    `vegetation_index_products` links on multispectral set metadata, STAC registration carries
    those links onto dataset records, and STAC item properties expose
    `ihv:vegetation_index_products` for catalog consumers.
- [x] Link I360 captures to `metadata/I360_EMBEDDED.csv` records when possible.
  - June 24, 2026: I360 sets with parsed embedded GPS points now record
    `i360_embedded_metadata` references to the GPS telemetry rows in
    `metadata/I360_EMBEDDED.csv`; STAC registration carries the reference onto dataset records
    and `ihv:i360_embedded_metadata` item properties.
- [x] Link sensor references to `metadata/influxdb device query.csv` and InfluxDB tags.
  - June 24, 2026: `map.ingestion.sensors.sensor_records_from_csv` now reads the checked-in
    Flux annotated Influx device export, matches `IDB Device Name` or sensor names to
    `device_name` tags, strips parenthetical sensor descriptors for matching, and records
    `influx_device_id`, `influx_bucket`, `influx_tags`, `influx_tag_source`, and
    `source_references` on sensor JSON records. The real files currently load 40
    coordinate-bearing sensors, 36 of them with an Influx tag link.
- [ ] Generate COGs, thumbnails, frame samples, processed panoramas, proxy videos, or ODM
      products when source media requires conversion.
- [x] Create STAC items for registered datasets.
  - June 23, 2026: synchronized this duplicate phase checklist item with
    `map.ingestion.stac_registrar` and the live pgSTAC upsert path.
- [x] Write dataset footprints, routes, and capture geometry to PostGIS.
  - June 23, 2026: synchronized this duplicate phase checklist item with the live catalog
    dataset geometry, capture-path, and audit upsert paths.
- [ ] Link sensor IDs, capture paths, and related datasets when available.
- [x] Add a dry-run mode for previewing how files will be categorized.
- [x] Add logging that records source path, destination path, dataset ID, and publish status.
- [x] Add duplicate detection for repeated uploads or reprocessed captures.
- [x] Add a review queue for files with missing timestamps, missing GPS, ambiguous block
      assignment, or unknown source type.
- [x] Create small fixture datasets for I360, drone RGB, drone video, drone multispectral, and
      sensor references.
- [x] Verify newly captured data can be discovered before the frontend is complete.
  - June 23, 2026: refreshed live Dagster ConfigMaps, restarted the webserver and daemon, and
    reran `operator_review_table_job` as run `8c3d4770-42c0-46ea-8c23-9fa7cc9ec019`. The latest
    unsorted report produced 216 set rows, including 17 ready rows, 199 review rows, 106 rows
    with GPS/altitude metadata, and the revised `average_altitude_m` column.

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
