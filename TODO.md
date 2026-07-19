# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- thingsboard/chirpstack:
  - generate chirpstack.json: export all sensor configurations and document in this file
  - create CHIRPSTACK.md - document ihv's chirpstack implementation, including all sensors
  - matric sensor parsing - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - earthquake sensor - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - co2 6 transmit rate - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - EM300-DI pulse counter - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - add uv sensor to thingsboard from chirpstack; review product documentation and confirm
    configuration in thingsboard/chirpstack is accurate
  - add rainfall data to soil moisture dashboards

- shade - quantify sunlight dappling
- look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side of
  leaf = less green

## Pending Tasks

- [x] we have updated a lot of code recently, let's make sure it's all pushed live and verified
  - Source verification: `a3503a15abd3c28ba263c72b041103a256c0e68d` matches `main` on both
    GitLab and the GitHub mirror.
  - Public map verification: `/`, `/healthz`, STAC search (12 entries), 44 boundaries, 40
    sensors, and the F NDVI TiTiler tile all returned HTTP 200 in a fresh browser session with
    zero console errors.
  - Local validation passed: `npm run map:typecheck`, `npm run map:build`,
    `npm run lint:markdown`, and 35 focused Python tests for the changed map, GPS, dashboard,
    and macOS installer surfaces.
  - Kubernetes verification: refreshed the map-ingestion, sorter, and failure-logging ConfigMaps;
    rolled both map Dagster Deployments, and matched the mounted owners byte-for-byte to this
    checkout. The post-rollout health Job completed with no launcher-pod issues.

## Maintenance

- [x] Retire storage direct-script import bootstraps.
  - Backup reconciliation and sorted alignment now use canonical `storage.scripts` imports and
    `python -m` entrypoints. The macOS payload installs their package hierarchy, while operator
    docs and regressions keep loose copied Python siblings and path mutation absent.

- [x] Retire stale Job-helper source fallbacks.
  - `check_job.sh` now sources the canonical Splat config owner directly, while the Bash
    CronJob wrapper requires its paired job-resolution helper. The generated ConfigMap,
    operator docs, and direct-source regressions stay synchronized.

- [x] Retire inherited sorted Dagster step-pod settings.
  - Unsorted extraction now directly owns its complete `MAP_UNSORTED_MEDIA_*` contract in code
    and live manifests; the sorted-environment fallback is gone, independent tuning is
    documented, and regressions preserve the existing deployed values.

- [x] Retire the MCP server script facade.
  - Local, container, Kubernetes, launchd, and Supervisor startup now use the canonical
    `python -m ihv.mcp_server` package entrypoint; the delegating script is gone, operator docs
    name the direct command, and a regression protects every runtime command.

- [x] Retire review-action CLI S3 compatibility runtime.
  - The image-required boto3 client now solely owns guarded copy, delete, and rollback actions;
    the CLI dispatcher, runtime selector configuration, and injection hooks are removed, while
    Dagster, operator docs, and direct-owner boundary regressions stay aligned.

- [x] Retire splat CLI dynamic-bootstrap facade.
  - Local scene-config and frame-extraction commands now import their shared package owner
    directly; the path-mutating `runpy` bridge is gone, canonical module commands are
    documented, and a regression protects the boundary.

- [x] Retire operator-script subprocess bootstrap facade.
  - Retry and development diagnostics now import the canonical subprocess owner directly;
    Nextcloud resolves its local root without mutation, build/docs commands declare package paths,
    and a regression protects the removed bridge.

- [x] Retire MCP script-local `sys.path` bootstrap shim.
  - The nine entrypoints now rely on explicit local and container `PYTHONPATH` configuration;
    the path-mutating facade is removed, and a regression protects the script and runtime
    boundary.

- [x] Retire sorter direct-execution bootstrap shim.
  - The standalone sorter and KMZ helper now use the canonical `ihv_sorter` package, both
    production templates include that package root, asset staging omits the path-mutating helper,
    and package/manifest regressions protect the boundary.

- [x] Retire development-script direct-execution bootstrap shim.
  - Migrated four Kubernetes and registry diagnostic modules to canonical
    `python -m scripts.dev...` entrypoints, removed the path-mutating fallback module, updated
    every operator command reference, and added a package-boundary regression.

- [x] Retire ThingsBoard direct-script bootstrap shim.
  - Removed the path-mutating bootstrap from nine command/support modules, documented canonical
    `python -m dashboard.thingsboard...` entrypoints, and added a boundary regression that keeps
    the retired module and fallback imports absent.

- [ ] Reconcile the stale Dagster image-marker regression.
  - `test_dagster_runtime_image_includes_ps_and_sorted_set_pod_cap` expects three
    `20260718-direct-odm-cephfs-handoff` markers, but the unchanged current
    `map/k8s/dagster.yaml` contains none; align the test with the supported manifest contract.

- [x] Retire duplicated GIS direct-script bootstrap shims.
  - Removed both `sys.path`-mutating facades and their fallback imports from eleven GIS modules.
    GIS command documentation now uses canonical `python -m GIS...` entrypoints, and a focused
    boundary regression keeps the removed bootstrap modules and references absent.

- [x] Retire the review-action CLI `CommandRunner` facade.
  - Review-action requests, reports, copy execution, and runtime dispatch now import
    `s3_cli.AwsCliTextRunner` directly. The CLI owner no longer republishes the type, and a
    module-boundary regression keeps the removed compatibility name absent.

- [x] Retire the field-capture service exception facade.
  - The API now imports `FieldCaptureNotFoundError` and `UploadValidationError` from their
    repository and storage owners. `FieldCaptureService` exposes only orchestration, and a
    module-boundary regression keeps both compatibility exports absent.

- [x] Retire raw embedded-GPS point-loader compatibility APIs.
  - The canonical loader contract now requires rich metadata mappings. Removed the unreferenced
    local/S3 raw-point helpers, migrated injected loaders to the mapping shape, and added
    regressions for rejected bare lists and absent exports.

- [x] Retire redundant Makefile S3 target compatibility aliases.
  - `s3-mount` and `s3-unmount` now call their script owners directly. The unreferenced `s3`,
    `s3 mount`, and `s3 unmount` forwarding targets are absent, with dry-run regressions covering
    both the canonical commands and the removed names.

- [x] Retire obsolete `NAMESPACE` failure-log wrapper compatibility fallback.
  - Checked-in and live wrapper workloads use the canonical Downward-API
    `POD_NAMESPACE`; the Bash, Python, and rclone wrappers now ignore the generic alias while
    retaining `K8S_NAMESPACE` for manual operator runs. The generated ConfigMap and focused
    regressions were updated together.

- [x] Retire terminal direct-ODM ScaleODM namespace migration compatibility.
  - Live validation on 2026-07-19 found no active direct-ODM batch Jobs in either namespace;
    the mounted 45-entry approval manifest is terminal (36 completed, 9 failed) and records no
    `scaleodm` job namespace. Removed the source-level fallback, the obsolete cross-namespace
    RBAC manifest, and its stale test; the direct runner uses only the canonical `ihv-cenic`
    namespace and the workspace-upload transition.
  - The already-applied cluster Role/RoleBinding was intentionally left untouched by this
    code-only change; remove that orphaned live resource during an explicitly authorized
    infrastructure reconciliation.

- [x] Make Direct-ODM report publication safe for overlapping Dagster ticks.
  - Every report write now uses a unique same-directory temporary file, atomically replaces the
    target, and cleans up after errors. Concurrent-writer coverage prevents the former shared
    `*.json.tmp` collision from returning.

- [x] Split live catalog asset/product persistence from the public PostGIS store adapter.
  - `live_catalog_related_records` now owns asset/product reads, upserts, and audit mechanics.
    `live_catalog` retains the stable store protocol and delegates to the direct related-record
    owner, with surface and persistence-contract coverage.

- [x] Split I360 segment evidence, adjacency policy, and catalog annotation into focused intake
      owners.
  - `unsorted_i360_segment_evidence` now owns typed ready-capture path, timestamp, and GPS
    normalization; `unsorted_i360_segment_grouping` owns temporal-spatial clusters and catalog
    annotations; and `unsorted_i360_segments` keeps only the stable report-record orchestration.

- [x] Split sorted-set validation assembly from review-finding policy.
  - `metadata_set_validation` now owns grouping, classification, and report summaries;
    `metadata_set_validation_findings` owns typed path, classifier, split-candidate, and spatial
    evidence policy. The report-facing validation API is stable, with direct-boundary coverage.

- [x] Split review-table base-row construction from duplicate and split-row orchestration.
  - `review_table_base_rows` now owns flattened classification, GPS, timestamp, duplicate, and
    destination evidence. `review_table_rows` retains the stable schema, duplicate lookup, split
    fan-out, ordering, and source-row counts; direct-boundary coverage preserves both owners.

- [x] Split sorted-mismatch planning contracts, spatial move assembly, and split-candidate
      routing into direct owners.
  - `sorted_mismatch_contracts` now owns S3 identity and planned-destination contracts;
    `sorted_mismatch_plan_builder` owns ordinary move assembly; and
    `sorted_mismatch_plan_split` owns split-candidate routing. The executor and correction
    service import direct owners, with a regression preventing the mixed planner from returning.

- [x] Split sorted metadata-report assembly from sorted-record adaptation and migrate consumers to
      direct owners.
  - `sorted_metadata_report_assembly` now owns current-intake option translation and embedded-GPS
    cache status; `sorted_metadata_report_adaptation` owns sorted-path, sidecar, and coordinate
    enrichment. The report imports assembly directly, and a regression keeps the former mixed
    facade absent.

- [x] Split Nextcloud WebDAV transport from response parsing and migrate consumers to direct
      protocol ownership.
  - `nextcloud_webdav_protocol` now owns WebDAV entry modeling plus HTTP-date and PROPFIND
    parsing. The client retains authenticated requests, traversal, and downloads; the listing
    CLI imports the entry contract directly, and a regression prevents the mixed facade from
    returning.

- [x] Split Dagster report coordination from local/S3 artifact I/O and migrate map-ingestion
      callers to direct owners.
  - `dagster_artifact_io` now owns local/S3 path, JSON, upload, and retry policy.
    `dagster_report_writers` retains configured report output and fan-out naming; report caches
    and pipeline callers import their direct owner, with an absence regression preventing the
    former mixed facade from returning.

- [x] Split the shared ThingsBoard device-inventory runtime from the telemetry-key CLI and
      migrate device-block/GIS consumers to direct ownership.
  - `thingsboard_device_inventory` now owns authenticated device-page loading, identity
        normalization, attributes, and telemetry collection. The CLI is limited to argument
        parsing, presentation, and exit behavior; GIS and device-block consumers import the
        direct runtime, and a regression prevents the old shared command-module surface from
        returning.
