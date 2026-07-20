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

## Maintenance

- [x] Retire the unadvertised sorted-registration source override.
  - Keep Dagster sorted-media registration on the canonical `MAP_SORTED_MEDIA_URI` source shared
    with metadata reporting; remove the unreferenced `MAP_REGISTER_SORTED_MEDIA_URI` divergence
    with configuration-boundary coverage.

- [x] Retire map ExifTool runtime environment fallback.
  - Keep the packaged PATH-resolved `exiftool` runtime contract; remove the unadvertised
    `MAP_EXIFTOOL_CMD` fallback while retaining explicit executable and runner injection with
    source-boundary coverage.

- [x] Retire paused ScaleODM task-level S3 overrides.
  - Keep the retained API plan on its deployment-owned S3 contract; remove unreferenced map
    endpoint/region aliases and per-task payload fields with source-boundary coverage.

- [x] Retire sorted-mismatch AWS CLI configuration overrides.
  - Keep the approved-correction job on the shared `MAP_AWS_CLI`/`PATH` command owner; remove
    its unadvertised per-job field and hard-coded Dagster image path with boundary coverage.

- [x] Retire live-catalog psycopg2 JSON-adapter fallbacks.
  - Require the packaged Postgres driver for field-capture and Dagster live-catalog JSON writes,
    remove silent raw-value adaptation, and retain runtime-image and source-boundary coverage.

- [x] Retire the map CLI live-store capability shim.
  - Route boundary and sensor loaders through an explicit live catalog factory instead of probing
    generic catalog backends for optional methods; retain the local-store rejection boundary.

- [x] Retire map-ingestion AWS CLI environment and image-path discovery fallbacks.
  - Keep all map S3 command owners on explicit `MAP_AWS_CLI` or the PATH-resolved `aws` command,
    and route sorted mismatch corrections through that shared owner with boundary coverage.

- [x] Retire generic Dagster artifact and final-report environment aliases.
  - Keep artifact, unsorted, sorted, and review-action paths on their scoped environment contracts;
    remove unreferenced cross-family fallbacks with source-absence coverage.

- [x] Retire the unused Nextcloud public-share client.
  - Remove the unconsumed CLI, URL/parser, and WebDAV client modules after the direct S3/CephFS
    cutover; preserve source-absence coverage without deleting the live secret in this change.

- [ ] Confirm whether the live `nextcloud-share` Secret can be deleted with storage-owner approval.
  - No deployed workload references it, but this repository-only retirement does not infer that
    out-of-band operators no longer use the Secret.

- [x] Retire the legacy `GIS/BLOCKS` KML boundary extract.
  - Move the sorter, PostGIS export, and UgCS summaries to the current KMZ boundary contract,
    delete the duplicate tracked KML files, and retain an absence regression for the old path.

- [x] Retire the map `insta360` source alias.
  - Require canonical `i360` source tokens across intake, metadata, spatial filtering, and review
    policy; retain Insta360 only as the camera-product name in operator documentation.

- [x] Retire the FastMCP tool-registry compatibility fallback.
  - Require the deployed FastMCP v2 API, validate registered tools through its public async
    registry, and remove the stale `tools`/`_tools` inspection path with boundary coverage.

- [x] Retire the I360 segment-grouping facade.
  - Move the ready-record orchestration into its temporal-spatial grouping owner, repoint intake
    and merged-report consumers, and remove the pass-through module with source-absence coverage.

- [x] Retire map-intake segmented Insta360 LRV proxy compatibility.
  - Require canonical capture-level `LRV_..._01_NNN.lrv` objects for map grouping and sidecar
    association while retaining segmented INSV media support.

- [x] Retire segmented Insta360 LRV proxy compatibility lookup.
  - Require the capture-level LRV proxy name across discovery, GPS extraction, and reuse
    fingerprints; remove the unreferenced suffix-preserving legacy candidate.

- [x] Retire legacy Mini non-DJI fallback grouping.
  - Require the shared DJI timestamp/index set contract in the standalone sorter and map intake;
    reject unsupported Mini media instead of silently applying folder/video fallback grouping.

- [x] Retire generic map Postgres and artifact S3 environment aliases.
  - Keep IHV-owned live-catalog, sorter-boundary, and Dagster artifact paths on
    `POSTGRES_*` and `S3_ENDPOINT_URL`; retain `PG*` only where third-party pgSTAC or
    KEDA components require it.

- [x] Retire generic S3 failure-log environment fallbacks.
  - Require `LOG_S3_*` settings across Bash, Python, and rclone failure capture, map the
    nondefault endpoint from the S3 Secret in wrapper manifests, and reuse the shared
    credential owner for manual failure-log inspection.

- [x] Retire the MCP LaunchAgent global-Python fallback.
  - Require the repository virtualenv before installing or starting the local MCP/ngrok pair,
    remove global-interpreter discovery, and retain missing-venv boundary coverage.

- [x] Retire failure-log persistence helper-path overrides.
  - Require the colocated persistence owner through shared failure-log helpers, remove
    `PERSIST_K8S_LOGS_HELPER` from local, MCP, and ConfigMap wrapper paths, and retain
    end-to-end failure-bundle coverage.

- [x] Retire the generic Dagster boundary-source environment alias.
  - Kept scoped unsorted, sorted, validation, and production overrides; removed the shared
    `MAP_BLOCK_KML_DIR` fallback from config owners, manifests, and operator guidance.

- [x] Retire field-capture generic environment fallback aliases.
  - Mapped shared S3 and PostGIS Secret values into field-capture-specific settings for the API,
    migration, and media worker; removed generic runtime fallbacks with boundary coverage.

- [x] Retire local S3 mount rclone binary override and fallback paths.
  - Required the canonical PATH-resolved rclone command used by the macOS installer and
    LaunchAgent, removed private binary probing and CLI overrides, and added Linux root and
    import/export boundary coverage.

- [x] Retire macOS LaunchAgent wrapper checkout fallback paths.
  - Required the installer-owned S3 helper and nightly upload package, preserved direct operator
    CLIs for manual work, and added installed-layout boundary regression coverage.

- [x] Remove the legacy sorter dependency on map-ingestion DJI capture-key staging.
  - Moved Mini capture-key parsing to the sorter owner, repointed map intake, and removed the
    map compatibility asset from sorter ConfigMaps with direct-boundary regression coverage.
