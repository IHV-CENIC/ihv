# Map Application TODO

## Priority Task

- [x] Share standalone sorter source media mapping between local and S3 discovery.
  - June 25, 2026: `scripts.ihv_sorter.scan_discovery` now has matching Mini/M3M
    source-map branches in both `discover_sets()` and `discover_sets_from_s3()`; consolidate
    the repeated child-folder/loose-media mapping shape so local and S3 discovery keep the same
    set-builder inputs as Mini timestamp grouping evolves.
  - June 25, 2026: added shared source-media grouping helpers in
    `scripts.ihv_sorter.scan_discovery`, routed local and S3 Mini/M3M discovery through the
    same child-folder/loose-media partitioning, and covered local/S3 M3M direct-child grouping
    so nested media below a set folder stays ignored.

- [x] Move Mini groupable suffix rules beside the shared DJI capture parser.
  - June 25, 2026: after sharing DJI capture-token parsing, Mini path grouping still keeps its
    own hardcoded `{.jpg,.jpeg,.lrf,.mp4,.srt}` suffix set in `unsorted_intake_paths`; move that
    grouping eligibility into the shared DJI capture-key helper so the token parser and
    groupable-object contract do not drift.
  - June 25, 2026: added `DJI_CAPTURE_GROUP_EXTENSIONS` and `groupable_dji_capture_key()` to
    `map.ingestion.dji_capture_keys`, switched Mini unsorted path grouping to that helper, and
    covered supported media/sidecar suffixes plus excluded `.THM` files in focused tests.

- [x] Share DJI capture-token parsing between map intake and the standalone sorter.
  - June 25, 2026: Mini grouping now exists in both `map.ingestion.unsorted_intake_paths` and
    `scripts.ihv_sorter.scan_discovery_sources`, but each path carries its own
    `DJI_YYYYMMDDHHMMSS[_NNN]` regex and parser; move that map-domain filename rule behind one
    helper so future Mini filename changes do not drift.
  - June 25, 2026: added `map.ingestion.dji_capture_keys`, retargeted Mini unsorted-intake
    grouping and standalone sorter discovery to the shared parser, removed the sorter-local
    Mini parser export, and added direct map/helper plus sorter discovery coverage.

- [x] Centralize standalone sorter video-extension ownership.
  - June 25, 2026: follow-up from Mini `.lrf` sorter discovery; `scripts/ihv_sorter`
    currently defines video suffixes in both discovery and ExifTool parsing, which makes Mini
    extension support easy to update in one path but miss in another.
  - June 25, 2026: removed the duplicate ExifTool `VIDEO_EXTS` definition, moved assignment
    sampling to the discovery-owned suffix set, and added regression coverage proving Mini
    `.lrf` files trigger video-style ExifTool extraction through the shared owner.

- [x] Add Mini timestamp-set discovery to the standalone sorter.
  - June 25, 2026: standalone `scripts/ihv_sorter` discovery still treated each Mini
    subfolder as the set boundary and missed `.lrf` media, unlike the Dagster intake path; align
    that owner so Mini files with matching DJI timestamp/index tokens start as logical sets
    before GPS assignment and reports run.
  - June 25, 2026: changed standalone sorter discovery so Mini media is discovered recursively,
    grouped by actual parent folder plus DJI timestamp/index key, and emitted as
    `mini-timestamp-set` records whose set destination uses the logical capture key. Added
    local/S3 discovery coverage, `.lrf` video discovery/sampling support, and README/CLI
    documentation for the Mini set-boundary contract.

- [x] Group Mini video sets by DJI capture timestamp before folder-level sorting.
  - June 25, 2026: changed unsorted intake grouping so Mini `.lrf`, `.srt`, `.mp4`, and
    `.jpg` files with matching DJI timestamp/index filename tokens form timestamp-keyed
    logical sets inside a shared DCIM subfolder, while M3M folder grouping remains unchanged.
    Added direct and per-set fanout coverage so Dagster discovery can split a Mini folder into
    multiple starting sets before GPS, adjacent-set, split-candidate, and review routing run.

- [x] Share unsorted intake set-record wiring between full and per-set reports.
  - June 25, 2026: moved unsorted intake `SetRecordOptions` assembly, block KML
    loading, embedded GPS loader defaults, and extractor-output config wiring into
    `map.ingestion.unsorted_intake_record_options`, leaving `unsorted_intake` focused on
    report orchestration, object listing, per-set cache use, and merge summaries.

- [x] Split unsorted intake report tests by report-building and filtering/cache ownership.
  - June 25, 2026: follow-up from the set-record wiring split; production
    `unsorted_intake` is back below the 500-line hotspot threshold, but
    `tests/test_map_ingestion_unsorted_intake_report.py` remains 516 lines and should be
    divided without changing report behavior.
  - June 25, 2026: moved processed-copy filtering, ETag reupload, and max-set bounded-run
    coverage into `tests/test_map_ingestion_unsorted_intake_filtering.py`, leaving the original
    report test file focused on report construction, extractor-output recording, spatial
    assignment, and review queue routing; both test files are now below 500 lines.

- [x] Move UgCS route-boundary model/extraction into the shared geometry owner.
  - June 25, 2026: moved UgCS boundary route records and polygon-route extraction into
    `GIS.scripts.ugcs_route_geometry`, so the KML boundary exporter and route-summary row
    builder both depend on the shared geometry owner instead of routing CSV row construction
    through the boundary CLI module.

- [x] Split UgCS route-summary CSV value rendering out of the row builder.
  - June 25, 2026: moved route-summary scalar, timestamp, count-list, compact JSON,
    selected-mapping, and action-cleaning helpers into
    `GIS.scripts.ugcs_route_summary_values`, leaving the row builder focused on selecting
    mission, route, vehicle, and segment fields.

- [x] Share UgCS route coordinate and coverage helpers across boundary and summary exporters.
  - June 25, 2026: moved UgCS coordinate-unit validation, radian/degree normalization,
    KML coordinate rendering, polygon ring closure, route point collection, and block coverage
    rendering into `GIS.scripts.ugcs_route_geometry`, leaving the boundary exporter focused on
    KML files and the route-summary row builder focused on CSV payload shaping.

- [x] Split split-candidate GPS evidence ordering out of the detector module.
  - June 25, 2026: moved ordered sidecar/embedded GPS evidence collection, media capture
    grouping, capture timestamp rendering, and split-file media filtering into
    `map.ingestion.split_candidate_evidence`, leaving `split_candidates` focused on block
    assignment, context outlier filtering, section payloads, and candidate decisions.

- [x] Split review-action copy/move report helpers out of the public S3 facade.
  - June 25, 2026: moved review-action copy/move operation limiting, source-key grouping,
    duplicate-destination allowance, verified-copy execution, source-delete handling, result-row
    shaping, and copy/move summaries into `map.ingestion.review_action_copy_move`, leaving
    `review_action_s3` as the public copy/tagging and rollback request facade.

- [x] Split UgCS route-summary row construction out of the CLI exporter.
  - June 25, 2026: moved route row construction, route-KML link resolution, route metadata
    normalization, and block coverage attribution into `GIS.scripts.ugcs_route_summary_rows`,
    leaving `extract_ugcs_route_summaries` as the source-loading, CSV-column, CSV-writing,
    manifest, and CLI owner.

- [x] Split shared UgCS route source loading out of the route-boundary exporter.
  - June 25, 2026: moved `SourcePayload`, S3 URI parsing, safe path naming, and local/S3
    UgCS JSON loading into `GIS.scripts.ugcs_route_sources` so the boundary and summary CLIs
    share source I/O without routing through the route-boundary exporter; added focused source
    helper tests and documented the UgCS test coverage.

- [x] Split review-action Python S3 client helpers out of the AWS CLI execution module.
  - June 25, 2026: moved the review-action boto3/botocore client cache, source-head helper, and
    client-error decoding into `map.ingestion.review_action_python_s3`, removed the unused
    Python source-head wrapper from `review_action_s3_execution`, and brought the AWS
    CLI-focused execution module below 500 lines.

- [x] Consolidate review-action S3 existing-destination preflight decisions across CLI and
      Python runtimes.
  - June 25, 2026: `map.ingestion.review_action_s3_execution` now routes both AWS CLI and
    Python S3 copy paths through one existing-destination decision helper, preserving
    already-copied, source-already-moved, and same-size duplicate-destination handling without
    maintaining separate branch ladders for each runtime.

- [x] Centralize Dagster step-pod node avoidance parsing and document the sorted/unsorted
      scheduling contract so live bad-node exclusions stay consistent across report jobs.
  - June 25, 2026: `map.ingestion.dagster_config` now normalizes sorted and unsorted
    step-node exclusion lists through one helper, unsorted extraction pods inherit the sorted
    exclusions unless explicitly overridden, the Kubernetes step-executor node-affinity payload
    is built by a named helper, and the Dagster README/tests document the current runtime image
    tag plus the inherited unsorted scheduling behavior.

- [x] sorting:
  - [x] Cache by S3 ETag/size Store embedded GPS results under a stable cache path keyed by
        bucket/key/etag/size. Sorted objects are mostly immutable, so the next run should reuse
        prior extraction for unchanged files instead of downloading them again.
  - [x] Cache whole per-set partial reports Keep a stable per-set cache keyed by a set
        inventory signature: all keys + ETags + sizes. If a set is unchanged, reuse its
        previous partial report and only rerun changed/new sets. Then the full report becomes
        mostly a fast merge.
  - [x] Use sidecar-first short-circuiting Many M3M sets have .MRK / .NAV / .OBS sidecars. If
        sidecar GPS already gives dense per-image/capture coords, we should not download every
        JPG/TIF just to rediscover similar GPS. We can mark embedded extraction as skipped
        because sidecar evidence is authoritative.
  - [x] Avoid duplicate extraction across M3M bands M3M captures often have many TIF bands for
        the same capture point. We can group sibling files by capture timestamp/stem and
        extract one representative, then attach the same coordinate evidence to the group where
        valid.
  - [x] Range-read image headers For JPG/TIF EXIF GPS, try downloading only the first few MB
        via S3 range request and run ExifTool on that. Fall back to full download only if
        needed. This would cut a lot of bandwidth for still images.
  - [x] Batch local ExifTool calls per set Download selected files, then run one ExifTool
        process over many paths instead of one process per file. This helps CPU/process
        overhead, though not network cost.
  - June 22, 2026: sorted metadata runs now cache embedded GPS by S3 bucket/key/ETag/size,
    cache unchanged per-set partial reports by inventory signature, skip redundant embedded
    extraction when sidecar GPS is already available, reuse one M3M multispectral band
    extraction across sibling bands, and range-read still-image headers before falling back to
    full downloads.
  - June 22, 2026: added pod delete RBAC to the map Dagster run-launcher Role so Kubernetes
    step executor cleanup can remove failed or orphaned sorted metadata step pods.
  - June 22, 2026: refreshed the live Dagster ConfigMaps, safe-restarted the webserver and
    daemon, deleted the five orphaned step Jobs from failed run
    `2f7ab523-8284-481c-a863-78c7ed7c42f1`, and launched cache-aware rerun
    `9b5f06f9-5e6d-468c-9964-56f19eda60c5`.
  - June 22, 2026: rerun `9b5f06f9-5e6d-468c-9964-56f19eda60c5` exposed transient
    `NodeNotReady` evictions on two extraction step pods, so sorted metadata step Jobs now get
    a bounded Kubernetes backoff limit before Dagster fails the step.
  - June 22, 2026: sorted embedded GPS extraction now batches local ExifTool parsing per set
    after S3 range/full downloads, and retry-enabled rerun
    `bc216507-bd36-4426-a10c-55f01d001059` completed successfully.
  - June 22, 2026: hardened sorted metadata step fan-out with configurable node exclusions and
    a finite step-pod active deadline so known bad nodes are skipped and stuck pods can be
    recycled through Kubernetes Job backoff instead of requiring manual deletion/relaunch.
  - June 22, 2026: added `operator_sorted_mismatch_corrections_job` so accepted
    `sorted-media-tag-mismatches.csv` rows can be applied through Dagster with conflict backups
    outside `BLOCKS/`, full destination verification, and source-prefix deletion only after
    verified copies.
  - June 22, 2026: applied the accepted sorted-media tag mismatch corrections through Dagster
    run `3f2da513-1451-4e6c-90b6-8d3a91d98a4e`, which completed at `2026-06-23T03:42Z` with 7
    approved rows, 5,669 remaining source objects deleted, and zero remaining source objects.
    Verification run `25144571-5fd6-45b2-a836-3766cde045b4` regenerated
    `sorted-media-tag-mismatches.*` at `2026-06-23T03:57Z` with `flagged_count=0`,
    `ready_set_count=30`, and `review_needed_set_count=0`.
  - June 23, 2026: unsorted and sorted metadata extraction now summarizes DJI altitude from
    SRT/MRK/GPX/CSV sidecars or embedded ExifTool `RelativeAltitude`/GPS altitude, skips I360
    altitude summaries, bumps metadata cache signatures, and adds `average_altitude_m` to the
    unsorted review-table artifacts.
  - Placeholder scan after closeout found documentation references and an unrelated
    `dashboard/DASHBOARD.md` TODO heading, with no sorted metadata code placeholders to clear.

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
    - June 11, 2026: sorted-media metadata reports now include a `set_validation` section that
      groups sorted files by set prefix, classifies each group, and reports ready vs
      review-needed sorted sets with path-metadata and classification finding categories. The
      Dagster preview surfaces those counts directly.
    - June 22, 2026: sorted-media metadata reports now reuse the unsorted-intake GPS evidence
      path for sidecar parsing, embedded GPS fallback, capture geometry, and GIS block
      assignment, then flag `spatial_discrepancy` or `classification_discrepancy` findings when
      extracted evidence disagrees with the current sorted folder classification.
    - June 22, 2026: expanded the sorted-media run so embedded GPS extraction covers every
      eligible image/video in every sorted set by default, keeps every emitted video GPS record
      (`embedded_gps_sample_every=1`), and adds per-set `coordinate_summary` details for source
      counts, GPS evidence files, geometry, and block-assignment evidence.
    - June 22, 2026: sorted metadata merges now regenerate `sorted-media-tag-mismatches.json`,
      `.csv`, and `.md` from the merged `set_validation` findings so those artifacts stay in
      sync with the corrected full report and include actual per-block GPS coordinate counts
      and percentages for each flagged sorted-folder mismatch.
    - June 22, 2026: per-set pod extraction now filters recursive S3 listing results to each
      exact set parent so ancestor folders no longer reprocess child-folder files in duplicate
      pods.
    - June 22, 2026: split the standalone sorted-media metadata Dagster job into dynamic
      Kubernetes step pods: one discover step, one `sorted_metadata_extract_set[...]` step per
      sorted set, and one merge step. `MAP_SORTED_MEDIA_SET_POD_CONCURRENCY` defaults to 12 and
      caps simultaneous set-extraction pods for a single run.
    - June 22, 2026: moved Dagster local artifact storage onto the shared
      `/var/lib/map-ingestion/dagster-storage` PVC path so the per-set Kubernetes step pods can
      load dynamic discovery outputs. Live run `2f7ab523-8284-481c-a863-78c7ed7c42f1`
      discovered 37 sorted media sets, launched 12 concurrent extraction pods, and began
      writing per-set partial reports under the run-specific partial-report folder.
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
    - June 23, 2026: added source, operator-facing media type, first timestamp, and last
      timestamp columns to unsorted review-table CSV/JSON/Markdown artifacts.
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
    - June 24, 2026: added `boto3` to the Dagster ingestion image and configured the live
      `map-dagster-webserver`, `map-dagster-daemon`, and run launcher to use
      `ihv-map-dagster:20260624-boto3-review-actions` with `MAP_REVIEW_ACTION_S3_RUNTIME=boto3`
      and `MAP_REVIEW_ACTION_COPY_WORKERS=32`. Run `ec30e6f1-a029-479f-8915-82303396eb34`
      completed the accepted unsorted review-decision apply with 28,238 executed copy/tag
      operations and zero failures. Generated local storage alignment artifacts now use
      sequential filenames so each run preserves its storage-machine move script, log missing
      local sources as conflicts, and capture before/after `folder_structure` snapshots for
      audit.
    - June 25, 2026: pinned the Dagster runtime image to upstream ExifTool 13.59, updated the
      live image tag to `20260625-exiftool-1359-cache-bump`, made `.insv` extraction prefer
      expanded telemetry tracks over single compact GPS points, and bumped both unsorted
      embedded GPS and per-set report cache schemas so stale no-GPS or one-point I360
      extraction payloads are not reused after deployment.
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
    - June 25, 2026: sorted metadata reporting now invalidates its embedded-GPS and per-set
      report caches for the expanded `.insv` GPS extraction and split-candidate recomputation.
    - June 25, 2026: sorted mismatch reporting no longer treats UgCS route-boundary matches as
      move targets or route-boundary-only sections as split targets; field-block mismatches
      such as H4-to-H5 still surface for review.
    - June 25, 2026: merged sorted reports now suppress split findings when sibling sorted sets
      with the same capture date/source/set name already exist under the candidate field
      blocks.

- [x] Make the sorted-media metadata Dagster job zero-config in the UI and surface a readable
      materialization preview so the run page can be inspected without pasting YAML.

- [x] Set up a local macOS LaunchAgent that keeps map service access tunnels running and add
      Quick Access links for Dagster, stac-fastapi, and PostGIS to `map/README.md`.

- [x] Write live catalog and spatial records to pgSTAC and PostGIS instead of only local JSON
      STAC artifacts.
  - June 11, 2026: sorted-media registration and the CLI can now opt into the live writer with
    `store_kind=live` / `--store-kind live`. Validation and report jobs remain local by default
    to avoid accidental production catalog writes.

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
