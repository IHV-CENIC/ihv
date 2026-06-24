# Map Application TODO

This checklist expands the product and implementation plan from [MAP.md](MAP.md). Estimates
assume one to two people working part time, with existing sensor data and storage
infrastructure available.

## Priority Task

- [x] simplify/docs: split local sorted alignment inventory loading out of planning
  - June 24, 2026: moved S3 inventory listing, local folder scans, folder-structure parsing,
    S3 URI parsing, and applied prefix-report loading into
    `align_local_sorted_to_s3_inventory`, reducing `align_local_sorted_to_s3_planning` from
    482 to 283 lines and keeping the CLI facade exports intact.

- [x] simplify/docs: split sorted metadata cache tests out of GPS extraction suite
  - June 24, 2026: moved sorted set-report cache path, embedded GPS cache reuse, and
    per-set partial report cache reuse coverage into `test_map_ingestion_sorted_metadata_cache`,
    leaving `test_map_ingestion_sorted_metadata_gps` focused on embedded GPS extraction,
    sidecar short-circuiting, batched loading, and M3M band reuse.

- [x] simplify/docs: split embedded GPS parser and S3 loader tests out of the local extraction suite
  - June 24, 2026: moved ExifTool parser coverage into
    `test_map_ingestion_embedded_gps_exiftool` and S3 download/range-read coverage into
    `test_map_ingestion_embedded_gps_s3`, leaving the original embedded GPS test module
    focused on local extraction behavior and reducing it from 498 to 258 lines.

- [x] simplify/docs: split review-action alignment artifact tests out of the broad workflow suite
  - June 24, 2026: moved review-action local alignment script/import and sequential artifact
    coverage into `test_map_ingestion_review_action_alignment`, and moved shared workflow
    fixture setup into `map_ingestion_review_action_support`, bringing the broad review-actions
    test suite below 500 lines.

- [x] simplify/docs: split local sorted alignment script planning helpers out of the CLI
  - June 24, 2026: moved local sorted alignment planning, S3/local inventory parsing,
    plan CSV writing, apply/prune helpers, and generated shell rendering into sibling helper
    modules, leaving `align_local_sorted_to_s3.py` as the CLI wrapper and preserving the
    existing helper import surface used by tests.

- [x] simplify/docs: split sorted metadata GPS/cache and mismatch tests out of report builder suite
  - June 24, 2026: moved sorted metadata embedded-GPS extraction/cache coverage into
    `test_map_ingestion_sorted_metadata_gps` and validation/mismatch artifact coverage into
    `test_map_ingestion_sorted_metadata_mismatches`, leaving the main sorted metadata test file
    focused on sidecar linking, extractor outputs, CLI output, and preview rendering.

- [x] simplify/docs: split Dagster run-config tests out of the optional entrypoint suite
  - June 24, 2026: moved Dagster report/artifact defaults, sorted and unsorted fan-out
    settings, bad-node recovery, validation-report defaults, and cluster-smoke run-config
    coverage into `test_map_ingestion_dagster_run_config`, bringing the broad optional
    Dagster entrypoint suite below 500 lines.

- [x] simplify/docs: split sorted metadata merge tests out of the report builder suite
  - June 24, 2026: moved sorted metadata per-set split/merge, recursive child-prefix merge,
    overlapping partial de-duplication, and payload summary coverage into
    `test_map_ingestion_sorted_metadata_report_payload`, leaving the main sorted metadata test
    file focused on report construction, extraction evidence, caches, CLI output, and preview
    rendering.

- [x] simplify/docs: split sorted metadata merge and payload aggregation out of report assembly
  - June 24, 2026: moved sorted metadata partial-report merge de-duplication,
    set-validation aggregation, report envelope construction, and top-level summary counts into
    `sorted_metadata_report_payload`, bringing `metadata_report` down to sorted S3 listing,
    per-set report construction, cache use, and JSON writing.

- [x] simplify/docs: split sorted mismatch S3 execution helpers out of correction orchestration
  - June 24, 2026: moved sorted mismatch AWS CLI runtime setup, S3 root parsing, backup prefix
    generation, destination listing, copy/sync/delete, and verification helpers into
    `sorted_mismatch_s3`, bringing `sorted_mismatch_corrections` down to correction workflow
    orchestration, report assembly, and conflict bookkeeping.

- [x] simplify/docs: split ExifTool parsing out of embedded GPS extraction
  - June 24, 2026: moved ExifTool latitude/longitude CSV parsing, GPS metadata CSV parsing,
    and expanded Insta360 telemetry parsing into `embedded_gps_exiftool`, bringing
    `embedded_gps` down to local extraction orchestration, payload normalization, media
    support checks, and embedded GPS summary serialization.

- [x] simplify/docs: split unsorted embedded GPS ownership out of unsorted intake metadata
  - June 24, 2026: moved set-level GPS/altitude aggregation into `gps_metadata_summary` and
    unsorted embedded GPS attachment/cache handling into `unsorted_embedded_gps`, bringing
    `unsorted_intake_metadata` below 500 lines and leaving it focused on file records, sidecar
    parsing, classification, and unsorted file role/media-kind mapping.

- [x] simplify/docs: split sorted split-candidate action planning out of mismatch artifacts
  - June 24, 2026: moved split-candidate action-plan construction, section-index media
    assignment, sidecar-to-media pairing, and shared-media handling into
    `sorted_split_candidate_plan`, bringing `sorted_media_tag_mismatches` below 500 lines and
    leaving it focused on flattened mismatch rows plus JSON/CSV/Markdown artifact output.

- [x] simplify/docs: split I360 adjacent-segment catalog grouping out of unsorted set assembly
  - June 24, 2026: moved catalog-only adjacent I360 segment detection, clustering,
    handoff-distance checks, and group payload construction into `unsorted_i360_segments`,
    bringing `unsorted_intake_sets` below 500 lines and leaving set assembly focused on file
    metadata, classification, spatial assignment, and sorting candidates.

- [x] simplify/docs: split sorted mismatch correction planning out of S3 execution
  - June 24, 2026: moved approved mismatch CSV row planning, split-candidate plan parsing,
    object destination planning, and same-object comparison helpers into
    `sorted_mismatch_plan`, bringing `sorted_mismatch_corrections` below 500 lines and
    leaving it focused on S3 execution, verification, and report writing.

- [x] simplify/docs: split S3 embedded GPS media loading out of local ExifTool parsing
  - June 24, 2026: moved S3 range/full object download orchestration into
    `embedded_gps_s3`, removed an unused private GPS CSV parser wrapper, and brought
    `embedded_gps` below 500 lines so it owns local ExifTool parsing and GPS metadata
    normalization only.

- [x] simplify/docs: split unsorted per-set report cache ownership out of unsorted intake
  - June 24, 2026: moved unsorted per-set report cache schema, path hashing, reads, and
    writes into `unsorted_set_report_cache`, bringing `unsorted_intake` below 500 lines and
    leaving it focused on S3 listing, set construction, merge, and report orchestration.

- [x] simplify/docs: split sorted set metadata extraction out of metadata report
  - June 24, 2026: moved sorted set-level evidence extraction, embedded GPS gating,
    coordinate summaries, GPS evidence file rows, and spatial assignment into
    `sorted_set_metadata`, bringing `metadata_report` below 500 lines and leaving it focused
    on listing, merge, report payload, and summary orchestration.

- [x] simplify/docs: split sorted file-record construction and S3 text loading out of
      metadata report
  - June 24, 2026: moved sorted file-record construction into `sorted_file_records` and the
    shared AWS CLI-backed sidecar text loader into `s3_text_objects`, so sorted and unsorted
    intake no longer import S3 text loading through `metadata_report`.

- [x] simplify/docs: split sorted per-set report cache ownership out of metadata report
  - June 24, 2026: moved sorted per-set report cache reads, writes, path hashing, and
    signature payload construction into `sorted_set_report_cache`, so `metadata_report`
    delegates cache identity to the cache owner instead of carrying report-cache internals.

- [x] simplify/docs: split sorted embedded GPS extraction helpers out of metadata report
      assembly
  - June 24, 2026: moved sorted embedded-GPS extraction, cache-key generation, default
    loaders, and M3M multispectral reuse into `sorted_embedded_gps`, leaving
    `metadata_report` focused on sorted file records, set evidence, and validation assembly.

- [x] simplify/docs: centralize Dagster per-set partial artifact key/path helpers for sorted
      and unsorted fan-out jobs
  - June 24, 2026: moved the duplicated dynamic mapping-key and per-set partial-report path
    construction from the sorted and unsorted parallel Dagster jobs into shared
    `dagster_report_writers` helpers, with focused regression coverage for local and S3
    partial artifact paths.

- [x] sorting: most m3m/mini sets will have at least 1 image from takeoff and landing that
      should be ignored for block assignment; these locations are often near H4/H2 or I; we
      should ignore images with I, H2, or H4 coords in calculations if they account for <1% of
      the set to avoid accidentally classifying sets as 'mixed'
  - June 22, 2026: spatial assignment now excludes `I`, `H2`, and `H4` block hits from the
    block decision when their combined count is strictly below 1% of valid GPS points, while
    preserving those counts in `ignored_block_counts` for report review.

- [x] Move intermediate artifacts/partials to S3 Use S3/object storage for per-set partial
      reports, set caches, and ideally Dagster step outputs. Keep final operator reports on
      the PVC/WebDAV path and publish finished copies to S3. This preserves multi-node fan-out
      and should reduce CephFS small-file latency.
  - June 23, 2026: benchmarked `map-dagster-data-v5` PVC vs S3 from the same Dagster image and
    node. Writing 1,000 small JSON files took 140.816s on PVC vs 34.423s on S3, while three 250
    MiB JSON writes were comparable at 7.373s on PVC vs 6.855s on S3. Dagster unsorted and
    sorted per-set partial reports, embedded GPS caches, and per-set report caches now default
    to `s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/`; final reports still write
    to `/var/lib/map-ingestion/reports` and are copied to the S3 `reports/` root after merge.
  - June 23, 2026: deployed the refreshed Dagster ingestion ConfigMap, restarted webserver and
    daemon sequentially, and verified one-set smoke run `ab13a6c1-69ee-45c0-a755-5751df0933b8`
    wrote its partial report to the S3 artifact root.
  - June 23, 2026: copied the finished unsorted report artifacts from run
    `8c3d4770-42c0-46ea-8c23-9fa7cc9ec019` to the S3 `reports/` root and added automatic
    final-report publishing for future sorted and unsorted Dagster merge steps.
  - Follow-up: move Dagster step outputs/local artifact storage off the PVC once the dynamic
    cross-pod handoff uses an object-storage-backed Dagster IO manager or equivalent shared
    step-output backend.

- [x] refine the sorting logic to distinguish between truly mixed sets and folders that have
  sections of different sets; it's not uncommon for the drone to break a route into multiple
  folders due to battery changes, and we want to group those together as one set if they are
  from the same source, flight and block; we can use timestamps, capture geometry, and other
  metadata to identify these cases and avoid misclassifying them as mixed sets; this will help
  us keep the sorted structure clean and accurate; e.g. if there are two subfolders with
  adjacent timestamps and there are captures from the same block in both (that don't overlap
  more than ~25% of the same block and have otherwise similar capture geometry like alt, image
  vs video, gimbal angle, etc.), we should consider them as one set and mark them as 'split'
  candidates - sorting flow should duplicate the folder in each detected block with duplicated
  sidecar files, and split the images/videos into the appropriate block folders (if there is an
  interstitial image from the start/endpoint circa blocks I or H2/H4, also duplicate that and
  include in both sets); don't limit this to 2 folders, one route may span multiple folders but
  would be contiguous in time and space; in the review table, keep a line for the original
  subfolder 'set'
  - June 23, 2026: added a report-level split-candidate detector for sorted metadata reports.
    It prefers ordered sidecar GPS samples, falls back to embedded GPS, maps points to block
    sections, accepts candidates when revisited block evidence stays at or below the 25%
    overlap threshold, and emits `split_candidate` findings plus flattened split fields in
    `sorted-media-tag-mismatches.*`.
  - June 23, 2026: `sorted-media-tag-mismatches.*` now includes machine-readable
    `split_candidate_plan_json` and `review_action` fields, and accepted split-candidate rows
    are executable through `operator_sorted_mismatch_corrections_job` with per-block media
    copies, duplicated sidecars, destination verification, and source cleanup that preserves
    files assigned to the original block.

- [x] refine sorting logic - some i360 videos are split into multiple files due to battery
      changes or other interruptions; let's try to detect these and group them together if they
      are from the same block and the end of one video is close in time and space to the start
      of the next; we can use timestamps, capture geometry, and other metadata to identify
      these cases and avoid misclassifying them as separate sets
  - June 23, 2026: unsorted intake now tags adjacent ready I360 video segment records with a
    shared catalog group when they share camera folder, capture date, and assigned block, their
    segment starts are within 15 minutes, and the previous segment's last embedded GPS point is
    within 75 meters of the next segment's first point. Sorting behavior is unchanged: each
    segment keeps its own set record and sorting candidate, while `i360_segment_group` carries
    the catalog group ID, member order, and handoff evidence into registration.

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
      `ihv-map-dagster:20260624-boto3-review-actions` with
      `MAP_REVIEW_ACTION_S3_RUNTIME=boto3` and `MAP_REVIEW_ACTION_COPY_WORKERS=32`. Run
      `ec30e6f1-a029-479f-8915-82303396eb34` completed the accepted unsorted review-decision
      apply with 28,238 executed copy/tag operations and zero failures. Generated local
      storage alignment artifacts now use sequential filenames so each run preserves its
      storage-machine move script, log missing local sources as conflicts, and capture
      before/after `folder_structure` snapshots for audit.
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
- [ ] Link M3M-style multispectral sets to derived vegetation-index products when present.
- [ ] Link I360 captures to `metadata/I360_EMBEDDED.csv` records when possible.
- [ ] Link sensor references to `metadata/influxdb device query.csv` and InfluxDB tags.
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
    reran `operator_review_table_job` as run `8c3d4770-42c0-46ea-8c23-9fa7cc9ec019`. The
    latest unsorted report produced 216 set rows, including 17 ready rows, 199 review rows,
    106 rows with GPS/altitude metadata, and the revised `average_altitude_m` column.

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
