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

- [x] Retire relay-job wait-helper fallback.
  - Image-push relay completion now uses the canonical Job waiter with its existing four-hour
    timeout; the executable override and duplicate polling diagnostics are gone.

- [x] Retire macOS mode-installer facade scripts.
  - The three mode-specific forwarding installers are gone; macOS operator guidance, templates,
    and recovery text use the canonical `install.sh` flags, with a boundary regression.

- [x] Retire the Splat build-context archive/upload facade.
  - The unreferenced archive-and-delegate wrapper is gone; operator guides use the canonical
    archive uploader directly, and a regression keeps the retired executable absent.

- [x] Retire in-cluster image-builder helper executable overrides.
  - MCP, map, and restart-tools image builds now call the checked-in upload and wait helpers;
    one cross-builder regression keeps configurable executable-path overrides absent.

- [x] Retire map-image registry-probe executable override paths.
  - The frontend and field-capture image builders now use the canonical
    `scripts.dev.gitlab_registry_v2_probe` package module; tests and build guidance prevent the
    executable override from returning.

- [x] Retire sorter PostGIS boundary-export direct-script invocation.
  - Both sorter workloads now run the staged `scripts.ihv_sorter.postgis_boundaries` module;
    ConfigMap regressions and operator guidance keep the export on the package-owned CLI.

- [x] Retire failure-log executable override compatibility paths.
  - Python and shell wrappers now invoke the package-owned persistence and alert modules directly;
    ConfigMap staging, boundary tests, and the operator guide no longer retain the two overrides.

- [x] Retire the top-level sorter import bootstrap.
  - Sorter modules, map consumers, test imports, and operational commands now use
    `scripts.ihv_sorter`.
  - Dagster and Job assets stage the package parent and use only repository roots in
    `PYTHONPATH`; the old top-level `ihv_sorter` import is unavailable.
  - Failure-log helpers now use their `scripts.*` package identities too; the shared ConfigMap
    stages `scripts/__init__.py` and wrapper defaults run the canonical modules.

- [x] Retire MCP operational-script CLI facades.
  - The SSE smoke and Qdrant count probes now use package-owned `python -m ihv.*` commands;
    their direct script paths are absent.
  - The operator runbook and a direct-boundary regression keep both operational commands on the
    canonical `PYTHONPATH=mcp/src` package path.

- [x] Retire value-only embedded-GPS altitude compatibility contract.
  - Embedded-GPS local/S3 loaders, ExifTool parsing, unsorted intake, and summaries now carry
    only provenance-aware altitude samples instead of duplicated raw values.
  - The raw sidecar parser wrapper and value-only helper exports are absent; boundary coverage
    keeps the canonical sample contract in place.

- [x] Retire sidecar GPS value-only altitude compatibility input.
  - The sidecar report owner accepts only provenance-aware parsed samples; its unreferenced
    value-only fallback and public helper surface are gone.
  - A direct boundary regression keeps the retired helper, raw-altitude parameter, and conversion
    import from returning.

- [x] Retire MCP data-preparation script CLI facades.
  - PDF extraction, page chunking, embedding, and Qdrant upsert now use package-owned module
    commands; the retired direct scripts are absent.
  - Pipeline guidance and a direct-boundary regression keep all four stages on canonical
    `PYTHONPATH=mcp/src python -m ihv.*` entrypoints.

- [x] Retire MCP indexing-script CLI facades.
  - Paper, code, image, and video indexer command ownership now lives in the `ihv` package;
    runtime/docs use canonical module paths and the retired script files are absent.
  - Package CLI modules, the GPU ingestion Job, operator guidance, and a direct-boundary
    regression now agree on the canonical `python -m ihv.index_*` commands.

- [x] Retire dashboard coordinate-tool direct-script bootstrap shim.
  - Dashboard-to-GIS coordinate comparison and CSV updates now use canonical package
    entrypoints without runtime repository-path mutation.
  - Removed the direct-file path bootstrap, documented both module commands, and added a
    package-boundary regression.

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
  - The standalone sorter and KMZ helper now use the canonical `scripts.ihv_sorter` package, both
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

- [x] Reconcile the stale Dagster image-marker regression.
  - The runtime-cap regression no longer pins the removed
    `20260718-direct-odm-cephfs-handoff` rollout label; it verifies the supported image-runtime
    and sorted step-pod contract instead.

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
