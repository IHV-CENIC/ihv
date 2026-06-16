# Map Application TODO

This checklist expands the product and implementation plan from [MAP.md](MAP.md). Estimates
assume one to two people working part time, with existing sensor data and storage
infrastructure available.

## Priority Task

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
  - [x] verify that the ingestion pipeline can run end-to-end in the cluster, including S3
        scanning, metadata extraction, classification, review queue handling, S3 copy/tagging,
        and catalog registration; this will involve deploying the Dagster assets for each step
        of the pipeline, configuring them to run in the cluster environment with access to S3
        and the PostGIS/pgSTAC services, and running test jobs that simulate the ingestion of
        new datasets from unsorted uploads through to catalog registration; we should also
        verify that the logging, review queue, and audit tracking are functioning correctly
        during these test runs.
    - June 13, 2026: verified the live `map-dagster-webserver` and `map-dagster-daemon` pods
      are healthy and that today's scheduled sorted-metadata and unsorted review-table Dagster
      run Jobs completed in the cluster.
    - June 13, 2026: refreshed `map_unsorted_media_review_actions_job` in the live Dagster
      webserver pod with `trigger_copy_tagging=true` and `execute_copy_tagging=false`; the
      current report has 16 ready candidates, 174 skipped review rows, and zero approved copy
      operations, so no S3 writes were attempted.
    - June 13, 2026: added `map_ingestion_cluster_smoke_job`, a bounded non-destructive Dagster
      job for cluster verification. It samples unsorted intake, writes a smoke review table,
      registers one sorted set into a local smoke catalog, and runs review-actions in
      copy/tagging dry-run mode.
    - June 13, 2026: attempted to launch a live review-actions run through the K8s run
      launcher; the run pod scheduled onto `prp-gpu-2.t2.ucsd.edu` but remained Pending before
      container startup after volume attach, so the validation Job was deleted and the smoke
      job still needs deployment plus a clean run-launcher execution.
    - June 13, 2026: observed `map-stac-api` in `ImagePullBackOff` on a GHCR pull timeout. The
      report-local Dagster smoke path does not require the STAC API pod, but full map-facing
      STAC API validation remains blocked until the image pull recovers or the deployment uses
      an image source that pulls reliably in the cluster.
    - June 13, 2026: deployed the smoke job to the live Dagster code location by adding the
      shared `GIS/scripts` ConfigMap mount required by current map-ingestion and sorter
      imports. Launched `map_ingestion_cluster_smoke_job` through the K8s run launcher as
      `dagster-run-f3495de7-f57a-46d1-9a8f-1add60c912cd`; the run completed successfully in
      73s, sampled 25 unsorted I360 sets, wrote a 25-row review table, registered one sorted
      dataset into the report-local smoke catalog, and executed zero copy/tagging operations
      because no sampled rows were approved or ready.
    - June 13, 2026: cleared the `map-stac-api` `ImagePullBackOff` by rescheduling the pod onto
      `k8s-chase-ci-01.calit2.optiputer.net`; in-cluster `http://map-stac-api:8080/` returned
      HTTP 200 with the IHV STAC catalog. Ran the documented live-catalog fixture registration
      with `--store-kind live`; the fixture dataset `i360-20260107-h4-vid-022` is present in
      `gis.map_catalog_datasets`, visible through pgSTAC/STAC API, and has audit rows in
      `gis.map_catalog_audit`.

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
    - June 11, 2026: sorted-media metadata reports now include a `set_validation` section that
      groups sorted files by set prefix, classifies each group, and reports ready vs
      review-needed sorted sets with path-metadata and classification finding categories. The
      Dagster preview surfaces those counts directly.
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
    - June 11, 2026: wired Dagster review/validation runs to reuse `scripts/ihv_sorter`
      ExifTool GPS extraction for one embedded-media sample when a set has no parsed sidecar
      GPS points, so I360 `.lrv`/media telemetry can feed block assignment without reworking
      the sorter extraction stack. Interactive review refreshes cap this to 12 embedded sets by
      default; set `MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS=0` for the full pass.
    - June 11, 2026: added parsing for expanded Insta360 ExifTool `GPS Latitude` /
      `GPS Longitude` telemetry blocks. Direct probing confirmed
      `VID_20260107_120100_00_023.insv` yields GPS through this parser, while the paired `.lrv`
      proxies sampled by the review job do not expose GPS.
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
    - June 11, 2026: guarded copy/tagging and rollback execution are implemented through the
      review-actions workflow. Broad writes remain opt-in and require explicit approved set IDs
      plus `execute_copy_tagging=true`; rollback deletion separately requires both rollback
      trigger and execution flags.
  - [x] ensure there is duplicate detection in the ingestion pipeline to prevent repeated
        uploads or reprocessing from creating duplicate records in the catalog or duplicate
        files in S3; this could involve checking for existing dataset records with the same
        source path, filename, capture time, or other unique identifiers before registering a
        new dataset or copying files; if a duplicate is detected, the pipeline should log a
        warning and skip the registration or copy step for that item.
    - June 11, 2026: sorted-media batch registration now indexes existing catalog records by
      source identity (`source_path` when present, otherwise `storage_uri`), skips repeated
      scan results with `dataset_duplicate_skipped` events, and reports skipped dataset IDs.
      The guarded S3 copy/tagging path also refuses destination objects that already exist
      before copying.
  - [x] ensure that the ingestion pipeline can handle datasets that contain a mix of blocks; we
        need to allow for two potential paths - keep them together as one set with a custom
        block assignment for that should be reused on future similar sets; or split them into
        separate sets by block, which would require making duplicates of any sidecar files for
        each split set; the classification logic should identify mixed-block sets and route
        them to the review queue, where a user can decide whether to keep them together or
        split them; if they are split, the pipeline should create new dataset records for each
        block and copy the files into the appropriate sorted structure for each block, ensuring
        that any shared sidecar files are duplicated as needed;
    - June 11, 2026: review decisions now support both keep-together and split-block handling.
      `review_action=set_block` keeps a mixed set together under one reviewed block, while
      `review_action=split` with comma/newline separated `reviewed_block_id` values creates one
      ready split candidate per reviewed block and duplicates the same source files, including
      sidecars, into each destination during approved copy/tagging.

- [x] Add a Dagster schedule or sensor that refreshes the `IHV_UPLOAD/_unsorted/` intake report
      for new or changed upload sets.

- [x] Implement the S3 copy/tagging step that applies approved sorting candidates into
      `IHV_UPLOAD/_sorted_data/BLOCKS/<block>/<date>/<source>/<set>/`.
  - June 11, 2026: ready for implementation planning only after the approval manifest has
    explicit approved set IDs. The live June 11 approval manifest currently has zero approved
    candidates, so no broad S3 writes should run yet.
  - June 11, 2026: added `map_unsorted_media_review_actions_job` so Dagster Launchpad forms can
    approve set IDs, reject set IDs, apply operator block overrides, and trigger guarded
    copy/tagging reports from the review artifacts. Copy/tagging remains dry-run unless
    `execute_copy_tagging` is explicitly enabled.
  - June 11, 2026: added an editable
    `/var/lib/map-ingestion/reports/unsorted-media-review-table-decisions.csv` sheet so review
    decisions can be made row-by-row in a table and imported by the review-actions job.
  - June 11, 2026: fixed repeated review-action runs so the amended working report uses one
    stable `.review-actions.json` filename, and removed the recursive `.review-actions.tmp`
    artifacts from the live report PVC.
  - June 11, 2026: fixed DJI `.MRK` GPS parsing so the parser uses explicit `Lat`/`Lon` values
    instead of relative decimal triples. Regenerated the live unsorted review table: 14 rows
    are now ready with assigned blocks, 20 rows have multi-block GPS evidence with
    `suggested_block_id`/`block_counts`, 8 GPS-bearing rows remain outside current polygons,
    and 143 rows still have no parsed GPS.
  - June 11, 2026: completed the guarded copy/tagging surface with rollback execution reports.
    The review-actions Dagster job can now dry-run or execute approved destination copies and
    can separately dry-run or execute rollback deletion of destination copies after source ETag
    and destination-existence preflights. Source objects are never deleted by either path.

- [x] Apply the catalog audit contract to the live PostGIS and pgSTAC writers when those
      writers replace the local JSON catalog store.
  - June 11, 2026: added `map.ingestion.live_catalog.LiveCatalogStore`, which mirrors the local
    catalog store API for live writes. It initializes `gis.map_catalog_*` tables, upserts
    dataset/spatial rows into PostGIS, writes pgSTAC collections/items through pgSTAC
    functions, preserves review rows, and appends the same `previous_state`/`new_state` audit
    payloads to `gis.map_catalog_audit`.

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

- [x] Write live catalog and spatial records to pgSTAC and PostGIS instead of only local JSON
      STAC artifacts.
  - June 11, 2026: sorted-media registration and the CLI can now opt into the live writer with
    `store_kind=live` / `--store-kind live`. Validation and report jobs remain local by default
    to avoid accidental production catalog writes.

## Current Asset Inputs

- [x] Treat `GIS/IHV 2026-05-26.kmz` as the block-boundary source of truth.
  - June 11, 2026: `parse_kml_polygons` now accepts the checked-in KMZ directly and extracts
    polygon placemarks while ignoring point placemarks. Dagster defaults and the Kubernetes
    manifest now point `MAP_BLOCK_KML_DIR` at `/var/lib/map-ingestion/gis/IHV-current.kmz` on
    the Dagster report PVC; `GIS/BLOCKS/` remains a compatibility extract.
- [x] Treat `GIS/IHV Sensors.csv` as the sensor deployment reference.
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
- [x] Define a first-class note/observation schema for point, area, and global notes with text,
      photos, videos, timestamps, authorship, spatial scope, and search fields.
  - June 11, 2026: added `NoteRecord` / `validate_note_record` with `point`, `area`, and
    `global` scopes; required text, observation timestamp, and author fields; optional
    category, severity, media URIs, and search text; and scope-appropriate GeoJSON validation.
- [x] Define how notes link to blocks, sensor readings, imagery, 360 captures, and time ranges.
  - June 11, 2026: documented note relationship fields for `block_id`, `related_dataset_ids`,
    `related_sensor_ids`, and optional `time_range` windows so notes can attach to blocks,
    sensors, imagery, I360 captures, and time-scoped context.

## Phase 1: MVP Foundation

**Rough estimate:** ~1-3 weeks.

- [x] Scaffold Kubernetes PostGIS/pgSTAC services for map metadata.
- [x] Promote the PostGIS/pgSTAC scaffold into the selected live map environment.
  - June 11, 2026: verified `map-postgis` and `map-stac-api` are live and available in the
    `ihv-cenic` namespace, the database exposes the `pgstac` schema, and the in-pod STAC API
    root returns HTTP 200. The old migration Job object is not retained, but the migrated
    schema is present.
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
- [x] Confirm InfluxDB access for existing sensor time-series.
  - June 13, 2026: ran the repo InfluxDB inventory probe against the live
    `https://nrp-thingsboard-influxdb.nrp-nautilus.io` endpoint with the existing credential
    handoff. Session auth succeeded, the `_monitoring`, `_tasks`, and `ihv` buckets were
    visible, and the `ihv` bucket returned recent soil, ambient, battery, and uplink-quality
    measurement families for the previous seven days.
- [x] Confirm how InfluxDB device IDs map to field sensor serial numbers and block references.
  - June 13, 2026: compared the live InfluxDB variable snapshot against `GIS/IHV Sensors.csv`,
    `dashboard/device_block_map.json`, and live `gis.map_catalog_sensors`. The map join key is
    `dev_eui`: all 25 live Influx `dev_eui` values exist in the GIS sheet, 24 live telemetry
    identities are coordinate-bearing and loaded into PostGIS, and the remaining EUI
    `a8404117585fd05d` appears as `SDI-12-LS-US915-6` in Influx but as the unlocated `Apogee`
    row in the GIS sheet.
- [x] Scaffold STAC + pgSTAC for searchable dataset metadata.
- [x] Promote stac-fastapi from scaffold to the selected live map API environment.
  - June 13, 2026: reconfirmed the live `map-stac-api` deployment, service, pod, and endpoint
    in `ihv-cenic`. In-cluster probes through the Dagster webserver pod returned HTTP 200 for
    `/`, `/collections`, and the registered I360 STAC item endpoint.
- [x] Define the initial STAC collection structure.
- [x] Define the catalog search contract for block, bounding box, time range, modality,
      processing state, and spatial scale.
- [x] Register at least one representative I360 capture manually.
  - June 13, 2026: verified the live representative I360 fixture `i360-20260107-h4-vid-022` in
    `gis.map_catalog_datasets` as `i360_row_video` for block `H4` and confirmed pgSTAC contains
    one matching item.
- [x] Register at least one representative drone RGB or video capture manually.
  - June 13, 2026: registered the live `drone-rgb-20260318-p` fixture through
    `--store-kind live`; verified `gis.map_catalog_datasets` stores it as `drone_rgb_image` for
    block `P`, pgSTAC has one matching item, and the live STAC API item endpoint returns
    HTTP 200.
- [x] Register at least one representative multispectral capture manually.
  - June 13, 2026: registered the live `drone-multispectral-20260318-p` fixture through
    `--store-kind live`; verified `gis.map_catalog_datasets` stores it as `drone_multispectral`
    for block `P`, pgSTAC has one matching item, and the live STAC API item endpoint returns
    HTTP 200.
- [x] Register at least one representative sensor time-series reference manually.
  - June 13, 2026: corrected the representative B North sensor fixture to use the live `ihv`
    InfluxDB bucket, `SE01-LS-3` device name, DevEUI `a8404101e35dd92b`, and point geometry;
    registered it with `--store-kind live`; verified it in `gis.map_catalog_datasets`, pgSTAC,
    and the live STAC API as point geometry.
- [x] Verify that a dataset can be queried by block/location, time range, modality, and
      processing state through stac-fastapi.
  - June 13, 2026: posted a live stac-fastapi `/search` query against `map-stac-api` with the
    I360 collection, bbox around block H4, a January 7, 2026 datetime window, and
    `ihv:block_id`, `ihv:modality`, and `ihv:processing_state` filters. The API returned the
    registered `i360-20260107-h4-vid-022` item.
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
