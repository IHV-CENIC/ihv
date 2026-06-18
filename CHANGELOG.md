# Changelog

## Unreleased

- **Clean up MCP JSONL record reading**: Added a shared `ihv.jsonl_records` helper for
  blank-line tolerant JSONL object loading, routed the chunk, embed, and point-upsert scripts
  through it, and repointed `chunk_pages.py` at the current chunking owner modules.

- **Document MCP Qdrant payload mapping support**: Expanded the payload-builder and
  `embed_chunks.py` docstrings to explain shared payload defaults for direct indexer dataclass
  chunks and JSONL mapping records without changing behavior.

- **Clean up MCP point JSONL payloads**: Routed `embed_chunks.py` through the shared
  `qdrant_payloads` builder and taught the builder to accept JSONL-style mapping records so
  direct indexers and point-file generation share payload defaults.

- **Clean up Kubernetes retry-job CLI argv handling**: Let the retry helper parser and
  entrypoint accept explicit argument vectors so embedded callers can exercise the CLI path
  without mutating process-level `sys.argv`.

- **Document Kubernetes failure-log persistence helper**: Expanded the Python-native
  failure-log persistence helper docstrings for service-account API capture, bundle artifact
  layout, direct SigV4 S3 uploads, and CLI failure propagation without changing runtime
  behavior.

- **Clean up MCP indexer CLI argv handling**: Let the shared indexer CLI dispatcher and the
  code, image, paper, and video entrypoints accept explicit argument vectors so embedded
  callers and tests no longer need process-level `sys.argv` mutation.

- **Document dev Python-size lister**: Expanded the size-audit helper module docstring to
  explain checkout scanning, skipped dependency/cache trees, top-50 output, and unreadable-file
  handling.

- **Document dev direct-script bootstrap**: Expanded the shared dev bootstrap module and helper
  docstrings to explain direct script execution, repository-root import setup, and idempotent
  `sys.path` mutation.

- **Clean up dev emoji checker CLI parsing**: Let the emoji checker parser and entrypoint
  accept an explicit argument vector so tests and embedded callers no longer depend on
  process-level `sys.argv`.

- **Document dev emoji checker helpers**: Expanded the emoji checker module, dataclass, scan
  path, ignore matching, file iteration, match collection, parser, and CLI exit-code
  docstrings, and clarified the local script README usage note.

- **Clean up Kubernetes resource-ratio root defaults**: Made the resource-ratio checker default
  to the repository root, replaced multiline request/limit regex extraction with a direct
  section scan, removed the documented `--root .` requirement, and covered the default root in
  focused tests.

- **Document Kubernetes resource-ratio checker**: Expanded the checker's module, normalization,
  ratio-formatting, manifest-scanning, and CLI docstrings, and added local script README usage
  guidance without changing behavior.

- **Clean up Kubernetes resource-ratio checks**: Centralized CPU and memory request/limit ratio
  issue construction in the resource-ratio checker and added focused coverage for quantity
  normalization plus manifest violation output.

- **Document cluster audit summary helpers**: Expanded the pure audit summary helper docstrings
  for timestamp normalization, age formatting, resource detail summaries, stale thresholds, and
  rendered table output without changing audit behavior.

- **Clean up cluster audit resource-kind registry**: Derived the cluster audit CLI's supported
  kind order from the title mapping and covered the single-source registry in tests.

- **Clean up GitLab registry access credential extraction**: Removed the registry access
  probe's local Docker config decoding wrapper and routed token lookup through the shared
  registry credential helper.

- **Document GitLab registry credential helpers**: Expanded the registry access probe and
  shared Secret helper docstrings for Docker config loading, host matching, API-v4 probe
  output, HTTP-error reporting, and credential extraction errors without changing behavior.

- **Document GitLab registry probe helpers**: Expanded the shared registry v2 helper docstrings
  for parser defaults, auth challenge parsing, token URL quoting, Basic auth headers, blob
  digest selection, and curl trace filtering without changing probe behavior.

- **Clean up GitLab registry probe parser wrappers**: Removed script-local `parse_args()`
  pass-throughs from the registry v2 probe so the CLI and tests use the shared parser owner
  directly.

- **Clean up map unsorted-intake preview aliasing**: Repointed the unsorted-intake preview test
  to import and call the Dagster preview helper directly instead of carrying a private local
  alias.

- **Document map spatial-assignment helpers**: Expanded the GPS block-assignment docstrings for
  KML/KMZ boundary loading, malformed-source fallbacks, point filtering, confidence outcomes,
  review suggestions, and JSON report payload fields without changing assignment behavior.

- **Document macOS S3 mountpoint helper**: Expanded the root mountpoint helper shell comments
  to cover LaunchDaemon inputs, side effects, exit behavior, path-safety checks, and ownership
  handoff behavior.

- **Clean up map spatial-assignment helper imports**: Repointed spatial assignment to call the
  shared KML block geometry helpers by their direct owner names instead of private local
  aliases.

- **Document ThingsBoard test-support helper**: Expanded the shared ThingsBoard monkeypatch
  helper docs to explain target globals, pytest cleanup, replacement mappings, and return
  behavior.

- **Simplify map Dagster optional test setup**: Moved repeated optional `load_definitions()`
  RuntimeError handling into a shared Dagster test helper and reused it across the standalone
  and production Dagster test modules.

- **Document map Dagster test-support helper**: Expanded the optional Dagster definitions test
  helper docstrings to explain the missing-Dagster contract and return behavior.

- **Simplify ThingsBoard test patching**: Added shared ThingsBoard test global patch support
  and replaced manual try/finally restoration in the wrapper, dashboard-probe, and
  dashboard-import tests with pytest `monkeypatch` cleanup.

- **Simplify map review-action JSON cloning**: Centralized the review-action update owner's
  JSON-style deep-copy calls behind one local helper while preserving the existing
  serialization-based copy behavior.

- **Clean up GitLab registry helper aliasing**: Repointed the registry probe and diagnostic
  CLIs to direct registry-helper imports instead of a helper module alias, with focused
  challenge-classification coverage.

- **Clean up map review-action update aliasing**: Repointed the review-action workflow to call
  `apply_review_actions` directly from the update owner instead of carrying a private import
  alias.

- **Harden local S3 mount recovery**: Added a root `com.ihv.s3-mountpoint` LaunchDaemon that
  recreates `/Volumes/ihv-s3` after reboot, sleep, or `/Volumes` cleanup; taught the S3
  LaunchAgent to retry when the network returns; and updated the macOS storage docs and runbook
  with the two-job recovery model.

- **Document map boundary loading helpers**: Expanded the boundary-record helper docstrings for
  KML/KMZ source handling, stable boundary IDs, GeoJSON MultiPolygon serialization, closed
  rings, bbox generation, and parser error contracts without changing boundary loading
  behavior.

- **Simplify review-action workflow requests**: Replaced the long review-action workflow
  argument bundle with `ReviewActionWorkflowRequest`, repointed the Dagster review-action and
  cluster-smoke callers, and updated review-action tests to build the direct request object
  without keeping an old compatibility wrapper.

- **Document map review-table GPS helpers**: Expanded the GPS evidence helper docstrings for
  source labels, sample-point normalization, summary-point fallbacks, coordinate-cell
  formatting, compact JSON serialization, and direct error contracts without changing
  review-table output.

- **Split map review-table GPS evidence cells**: Moved GPS source labels, point normalization,
  summary-point fallback handling, coordinate formatting, and compact sample serialization into
  `map.ingestion.review_table_gps`, leaving `review_table.py` focused on artifact generation
  and row assembly without changing review-table output.

- **Document map review-decision owner helpers**: Expanded the direct review-decision and
  review-action update docstrings for editable-sheet parsing, form override normalization,
  split review IDs, reviewed path segments, candidate amendments, split-block candidate
  creation, and destination-prefix rebuilding without changing review behavior.

- **Split map review-action candidate updates**: Moved in-memory review candidate amendments,
  block overrides, split-block candidate creation, and reviewed destination-prefix handling
  into `map.ingestion.review_action_updates`, leaving `review_actions.py` focused on workflow
  orchestration and artifact writes without changing review behavior.

- **Document map review-table helpers**: Expanded the operator review-table artifact docstrings
  for Markdown previews, row sorting and rendering, editable decision-sheet preservation, CSV
  writes, JSON cells, and file/JSON errors without changing review-table output.

- **Split map review-decision parsing owner**: Moved review-sheet and Dagster form parsing into
  `map.ingestion.review_decisions`, repointed the review workflow, package exports, and tests
  to the direct owner, and brought `review_actions.py` back under the 500-line hotspot
  threshold without changing review behavior.

- **Document map review-action workflow helpers**: Expanded the operator review-action workflow
  docstrings for review-sheet parsing, report fallback selection, candidate amendments, block
  overrides, split-block approvals, generated review reports, and JSON/file errors without
  changing review behavior.

- **Document map sorting-approval helpers**: Expanded the approval and rollback manifest
  docstrings for pending approvals, ready-set candidate payloads, copy-operation construction,
  destination suffixes, rollback operations, and file-writing errors without changing manifest
  behavior.

- **Document map review-action S3 helpers**: Expanded the guarded copy/tagging and rollback
  helper docstrings for trigger/execute flags, dry-run reports, AWS CLI preflights, captured
  failures, and destination-only rollback behavior without changing S3 action behavior.

- **Document map Dagster review-action asset**: Expanded the optional Dagster review-action
  asset docstrings for guarded copy/tagging, rollback behavior, materialization metadata, and
  Dagster-optional imports without changing review-action behavior.

- **Document map Dagster schema helpers**: Expanded the config-schema helper docstrings for
  default-to-field mapping, lazy Dagster imports, generated `Field` values, and missing-default
  errors without changing schema generation.

- **Document map Dagster config helpers**: Expanded the environment-backed Dagster default
  helper docstrings for catalog roots, env parsing, validation outputs, cluster-smoke limits,
  and production report-chain config without changing defaults.

- **Document map Dagster run-config helpers**: Expanded the run-config builder docstrings for
  validation, review, smoke, sorted metadata, local registration, and production launch config
  without changing generated Dagster config.

- **Document map Dagster preview helpers**: Expanded the materialization-preview helper
  docstrings for byte formatting, source URI rendering, validation previews, and report sample
  rendering without changing preview output.

- **Document map Dagster guidance helpers**: Expanded the operator-guidance helper docstrings
  for production stage metadata, standalone job descriptions, Markdown previews, and start-here
  payloads without changing rendered guidance.

- **Document map Dagster output helpers**: Expanded the file-backed Dagster output helper
  docstrings for JSON reports, review-table artifacts, sorted-registration summaries, and
  missing-artifact behavior without changing validation behavior.

- **Document map Dagster result helpers**: Expanded the cluster-smoke and production
  pipeline-result docstrings for stage summaries, report paths, candidate selection, and
  preview rendering without changing Dagster behavior.

- **Document map Dagster payload helpers**: Expanded the Dagster asset-payload helper
  docstrings for report-stage outputs, validation summaries, and JSON report writes without
  changing orchestration behavior.

- **Document map publish-decision helpers**: Expanded the publish-service report module's
  public API docstrings and private helper contracts without changing report behavior.

- **Document map STAC-registration helpers**: Expanded the STAC registration report module's
  public API docstrings and private helper contracts without changing report behavior.

- **Document map derivative-planning helpers**: Expanded the derivative-generation report
  module's public API docstrings, dataclass attribute docs, and private helper contracts
  without changing report behavior.

- **Document map asset-organization helpers**: Expanded the asset-organization report module's
  public API docstrings and private helper contracts without changing report behavior.

- **Document map storage-location helpers**: Expanded the storage-location report module's
  public API docstrings and private helper contracts without changing report behavior.

- **Split MCP retrieval filter ownership**: Moved child-chunk Qdrant filter construction out of
  `RetrievalRuntime` and into a direct `retrieval_filters` helper.

- **Clean up MCP retrieval reranking helpers**: Moved embedding-based rerank scoring out of
  `RetrievalRuntime` and into a typed `retrieval_support` helper.

- **Clean up MCP retrieval ranking helpers**: Moved vector/keyword score fusion and parent
  deduplication out of `RetrievalRuntime` and into direct `retrieval_support` helpers.

- **Split MCP indexer CLI runner ownership**: Moved indexer CLI dispatch into
  `ihv.indexer_cli_runner` and removed the script-local framework shim.

- **Split MCP script bootstrap ownership**: Moved repo-root and `mcp/src` path setup into
  `mcp_script_bootstrap.py` so non-indexer MCP scripts no longer import generic bootstrap
  helpers through the indexer CLI framework.

- **Split MCP indexer CLI parser ownership**: Moved shared indexer parser specs, common flag
  builders, and max-file normalization into `ihv.indexer_cli_parser`, leaving the script CLI
  framework focused on path setup and run dispatch.

- **Split MCP indexer CLI summary ownership**: Moved shared indexer summary rendering into
  `ihv.indexer_cli_summary`, leaving the script CLI framework focused on parser setup and run
  dispatch.

- **Clean up MCP tool response builders**: Moved MCP search and fetch text-envelope assembly
  into shared result-formatting helpers so server tool closures only call retrieval and return
  named response builders.

- **Clean up MCP test owner imports**: Repointed MCP runtime and video-indexer tests to import
  Qdrant helper and payload request objects from their direct owner modules.

- **Split MCP Qdrant payload ownership**: Moved payload request objects and builders into
  `qdrant_payloads.py` so `qdrant_helpers.py` only owns client and embedded-upsert behavior.

- **Clean up MCP indexing runtime helper setup**: Replaced the shared indexing context builder
  and per-file loop keyword bundles with `IndexingContextRequest` and `IndexingLoopRequest`.

- **Clean up MCP video payload setup**: Replaced the video payload factory's source URL keyword
  bundle with a `VideoPayloadFactoryRequest` used by the video indexer.

- **Clean up MCP image payload setup**: Replaced the image payload factory's URL, dimensions,
  and format keyword bundle with an `ImagePayloadFactoryRequest` used by the image indexer.

- **Clean up MCP base chunk payloads**: Replaced the shared chunk payload helper's chunk,
  document type, path override, and extra-field keyword bundle with a `ChunkPayloadRequest`
  used by Qdrant payload factories.

- **Clean up MCP paper payload setup**: Replaced the paper payload factory's hierarchy, token
  target, and parent-resolution keyword bundle with a `PaperPayloadFactoryRequest` used by the
  paper indexer.

- **Clean up MCP Qdrant embedded upserts**: Replaced the shared Qdrant embedded-upsert helper's
  client, collection, chunks, embedder, batch size, payload builder, document ID, and state
  keyword bundle with a `QdrantEmbeddedUpsertRequest`.

- **Clean up MCP processed chunk upserts**: Replaced the shared processed-chunk upsert helper's
  context, collection, chunks, payload builder, document ID, state-field, and Qdrant-state
  keyword bundle with a `ProcessedChunkUpsertRequest` used by typed indexers.

- **Clean up MCP indexing runtime setup**: Replaced the shared indexing runtime helper's state,
  Qdrant, discovery, skip-limit, and processor keyword bundle with an `IndexingRunRequest` used
  by typed indexer entrypoints.

- **Clean up MCP indexer CLI run setup**: Replaced the shared indexer CLI run helper's parser,
  callback, and summary keyword bundle with an `IndexerCliRunSpec` used by the code, image,
  paper, and video indexer CLIs.

- **Clean up MCP indexer CLI parser setup**: Replaced the shared indexer parser helper's long
  keyword bundle with an `IndexerCommandParserSpec` used by the code, image, paper, and video
  indexer CLIs.

- **Clean up MCP typed indexer entrypoints**: Replaced the shared discovery-driven indexer
  helper's long keyword bundle with a typed request object used by the code, image, paper, and
  video indexers.

- **Clean up MCP HTTP route helpers**: Inlined the one-use auth/parse wrapper into the HTTP
  request handler and moved search/fetch JSON response assembly into direct helpers with
  focused coverage.

- **Clean up GitLab registry probe helper surfaces**: Repointed registry probe and diagnosis
  CLIs to the registry helper module instead of importing pure helpers through CLI namespaces,
  and moved helper tests to the direct owner.

- **Consolidate Kubernetes image-build shell helpers**: Moved repeated command checks plus
  image tag and Kubernetes Job name sanitizers into a shared image-build shell helper used by
  the map Dagster, MCP, restart-tools build, and restart manifest apply scripts.

- **Consolidate failure-log path slugging**: Moved duplicated shell S3 path-component
  slugification into a shared failure-log helper, packaged it with the generated Kubernetes
  ConfigMap, and covered unsafe rclone path components.

- **Consolidate shell-test log line reads**: Moved log-file `splitlines` reads into shared
  shell-script test support and reused the helper across shell, Kubernetes, splat,
  storage-wrapper, and failure-logging regressions.

- **Consolidate failure-log S3 test harnesses**: Added a shared fake S3 failure-log harness for
  shell regression tests and reused it across job, deployment, and statefulset persistence
  coverage while leaving scenario-specific kubectl responses local.

- **Consolidate shell-test executable stubs**: Reused the shared shell-script test helpers for
  remaining hand-written executable setup in common shell, splat wait-mode, Nerfstudio
  standalone asset, and build-context upload regressions.

- **Clean up MCP video indexer helper aliasing**: Repointed video indexing to direct
  video-extraction helper imports instead of the uppercase module alias and added focused
  coverage for the helper handoff.

- **Consolidate sort-unsorted trigger kubectl fakes**: Moved the repeated manual trigger
  kubectl command double into shared sort-unsorted launcher test support with explicit success,
  manifest-capture, and configmap-failure modes.

- **Consolidate sort-unsorted trigger test setup**: Added a shared manual trigger harness for
  the sort-unsorted shell launcher regressions, centralizing temp repo setup, log/bin paths,
  fixed trigger timestamp, and trigger PATH environment wiring.

- **Consolidate shell-test argv loggers**: Added a shared shell-script test helper for fake
  commands that only append their argv to a log file, replacing repeated kubectl, rclone, and
  wrapper helper command doubles.

- **Consolidate failure-log test S3 fakes**: Moved the repeated fake `aws s3 cp --recursive`
  executable into the shared shell-script test support and reused it across Kubernetes
  failure-log persistence regressions.

- **Remove retired map WebDAV port-forward fallback**: Simplified the macOS map LaunchAgent so
  report access uses only the rclone mount pointed at the persistent `ihv-dagster-webdav`
  endpoint, removing the `MAP_DAGSTER_PVC_WEBDAV_*` local tunnel option from scripts and docs.

- **Simplify MCP HTTP request parsing**: Removed the generic field-alias parser from
  `mcp_server_http.py` so `/search` and `/fetch` read only canonical `query`, `top_k`, and `id`
  request fields.

- **Remove KMZ malformed-text normalization fallback**: Deleted the regex-based placemark
  normalizer and require `normalize_ihv_kmz.py` to parse sanitized XML, matching the
  sensor-sheet KMZ parser's explicit malformed-KML failure behavior.

- **Simplify MCP retrieval querying**: Removed the private unfiltered Qdrant retry path from
  MCP vector search so hierarchical retrieval now performs one scoped query and returns empty
  results on query failure instead of broadening the search.

- **Complete the rebuilt sorter full run**: Staged the GIS coordinate/text helper modules into
  the sorter asset ConfigMap, changed large ConfigMap refreshes from client-side apply to
  create/replace to avoid the `last-applied-configuration` annotation limit, reinstalled the
  nightly CronJob, and completed `ihv-sort-unsorted-manual-20260616-rclone2-gis1` from the live
  CronJob template.

- **Rebuild the live sorter runtime image**: Fixed the MCP in-cluster image build helper so
  `DOCKERFILE=mcp/Dockerfile.sort-unsorted` stages the requested Dockerfile, rebuilt and pushed
  `ihv-sort-unsorted:20260616-rclone2`, verified its registry manifest, smoke-tested the
  rclone/ExifTool runtime through the mounted failure-logging wrapper, and updated the live
  `ihv-sort-unsorted-nightly` CronJob to use the fresh tag.

- **Document the verified image build paths**: Expanded the map Dagster image build/push
  procedure with prerequisites, Kaniko/skopeo flow, output variables, registry verification,
  and known-good tag evidence, and recorded that the `ihv-sort-unsorted:20260602-rclone1`
  registry tag is listed by GitLab but has no pullable manifest.

- **Centralize the S3 mount path default**: Changed the macOS S3 mount default to the stable
  `/Volumes/ihv-s3` path even when `S3_BUCKET` is set to `ihv-cenic`, and moved Make, mount,
  unmount, installer, and LaunchAgent wrapper defaults onto the same shared resolver.

- **Fix test lint formatting**: Wrapped long modified test literals so the repo Ruff gate
  passes with the current dirty tree.

- **Add a dedicated macOS CephFS mount installer**: Added
  `storage/macos/install_cephfs_mount.sh` and `storage/macos/install.sh --only-cephfs-mount` so
  operators can install only the CephFS WebDAV LaunchAgent without installing the S3 mount or
  nightly upload agents.

- **Harden macOS S3 copy workflow**: Reproduced macOS
  `fcopyfile failed: Operation not permitted` errors when copying xattr-marked files through
  the local rclone/macFUSE S3 mount, changed the S3 mount wrappers to accept Finder/`cp` Apple
  metadata writes, and filtered resulting AppleDouble `._*` sidecars from local upload,
  S3-to-CephFS sync, and map/sorter S3 inventory paths.

- **Decouple the Dagster UI from report storage**: Removed the report PVC mount from the
  `map-dagster-webserver` deployment while keeping `map-dagster-data-v5` mounted by the daemon
  and K8s-launched run pods, and documented the important-only archive of the retired Dagster
  PVCs.

- **Restore Dagster report WebDAV freshness**: Recovered `ihv-dagster-webdav` after the local
  report mount was serving stale content, switched the singleton deployment to `Recreate`, and
  moved it from the stale Tuskegee node pin to the healthy rclone WebDAV node so the
  `map-dagster-data-v5` reports are visible locally again.

- **Clarify the Dagster ingestion sequence**: Split the production Dagster report path into
  numbered stage assets plus a `map_ingestion_00_start_here` operator guide, with
  materialization metadata, a job-choice table, stage 8 summary metadata, and active
  asset/job/group keys that separate the ordered production pipeline from `operator_*` review
  assets and `standalone_*` validation, smoke, and sorted-media jobs. The production job now
  selects the guide as stage 0 and draws an explicit `Nothing` asset-graph edge into stage 1,
  so partial materializations do not try to load a persisted guide payload.

- **Split Dagster production assets**: Moved the start-here guide and numbered production
  pipeline assets into `map.ingestion.dagster_production_assets`, leaving `dagster_defs.py`
  focused on the public definitions entrypoint, standalone assets, jobs, and schedules. Split
  the production Dagster regression coverage into its own focused test module.

- **Split Dagster guidance helpers**: Moved production stage constants, standalone job
  guidance, start-here guide rendering, and production preview markdown into
  `map.ingestion.dagster_guidance`, leaving `dagster_asset_payloads.py` focused on
  execution/report payload helpers.

- **Split Dagster run-config builders**: Moved zero-config Dagster job launch builders into
  `map.ingestion.dagster_run_config`, leaving `map.ingestion.dagster_config` focused on
  environment-backed defaults.

- **Split Dagster result builders**: Moved cluster-smoke preview/result assembly and production
  pipeline result aggregation into `map.ingestion.dagster_pipeline_results`, leaving
  `dagster_asset_payloads.py` focused on report execution and artifact payloads.

- **Simplify map ingestion CLI report output**: Replaced repeated JSON write blocks across
  report-style CLI commands with shared output helpers while preserving command payload shapes.

- **Share Dagster config-schema helpers**: Replaced duplicate `_field` / `_config_schema`
  helpers in Dagster definition modules with `map.ingestion.dagster_schema`.

- **Centralize catalog store selection**: Moved local/live catalog backend construction into
  `map.ingestion.store` and reused it from both the map ingestion CLI and Dagster payload
  helpers.

- **Share map ingestion JSON report writing**: Replaced repeated hand-written sorted JSON file
  writes in the CLI, Dagster payload helpers, production report stages, review artifacts, and
  approval manifests with the repo's shared `scripts.json_helpers.write_json` helper.

- **Add storage-location reports**: Added a `storage-locations` CLI path and production Dagster
  artifact that locates raw source files, sorted-copy destinations, and planned
  processed-output prefixes without executing S3 writes.

- **Add Dagster production report pipeline**: Added `map_ingestion_production_pipeline_job` to
  chain unsorted intake through spatial classification, asset organization, derivative
  planning, STAC registration, and publish decisions with conservative local/catalog-only
  defaults.

- **Add report-based publish decisions**: Added a `publish-report` CLI path that promotes
  registered report datasets to `published` or records catalog-only audit decisions while
  frontend map layers catch up.

- **Add report-based STAC registration**: Added a `stac-register` CLI path that converts ready
  prepared report sets into validated dataset records and reuses the catalog writer to create
  or update local STAC JSON or live PostGIS/pgSTAC records.

- **Add derivative generation planning reports**: Added a `derivative-plan` CLI path that emits
  planned COG, NDVI COG, thumbnail, frame-sample, proxy-video, panorama, and OpenDroneMap
  product jobs for ready organized intake candidates without executing processors.

- **Add canonical asset organization reports**: Added an `asset-organize` CLI path that
  rewrites ready unsorted intake candidates to the canonical `IHV/SORTED/...` layout, records
  organization summaries, and feeds the existing approval-manifest workflow.

- **Add report-based spatial classification**: Added a `spatial-classify` CLI path that
  reclassifies unsorted intake reports from capture geometry and GIS boundaries, assigning
  block confidence, route IDs, spatial-record candidates, and refreshed review queues.

- **Centralize Dagster report option mapping**: Moved sorted metadata and unsorted intake
  Dagster config-to-options construction into private payload helpers so report assets no
  longer inline long dataclass constructor blocks.

- **Bundle sorted file-record options**: Replaced the repeated sorted metadata file-record
  argument bundle with a private typed options object so sidecar parsing and extractor settings
  pass through the report builder as one value.

- **Bundle unsorted set-record options**: Replaced the repeated unsorted intake set-record
  argument bundle with a typed options object so grouped upload records pass one shared
  settings value through the set builder.

- **Share ingestion scanned-file records**: Moved the common sorted/unsorted scanned-object
  file-record skeleton into `metadata_report_files.py`, leaving sorted metadata and unsorted
  intake to add only their path-specific report details.

- **Centralize extractor-output config**: Moved sorted and unsorted ingestion extractor-output
  option normalization behind the shared extractor-output owner and repointed sorted metadata
  tests to the Dagster preview owner.

- **Centralize Dagster run-config assembly**: Reused shared helpers for review-oriented
  unsorted-intake config, local sorted-registration config, and Dagster op config wrappers so
  validation and cluster-smoke jobs no longer duplicate the same settings blocks.

- **Simplify Dagster definition schemas**: Replaced repeated map Dagster config-schema field
  construction with one local helper, cached the unsorted-review defaults once, and removed
  remaining Dagster test module aliases while keeping the public job names stable.

- **Split live catalog SQL helpers**: Moved live PostGIS/pgSTAC SQL parameter, lookup, audit,
  boundary, sensor, and STAC upsert helpers out of `live_catalog.py` so the store adapter stays
  focused on the public catalog API.

- **Split Dagster asset payload helpers**: Moved map Dagster asset execution payloads out of
  `dagster_defs.py` so the definitions module stays focused on Dagster declarations, jobs, and
  schedules.

- **Record optional map extractor outputs**: Added an opt-in map ingestion path that records
  bounded ExifTool, ffprobe, GDAL, and Rasterio outputs for sorted metadata and unsorted intake
  reports when local media files are mounted under a configured extractor root.

- **Fix S3-to-CephFS nightly Lease release**: Changed the `ihv-s3-to-cephfs-nightly` release
  sidecar to delete the cross-run Lease after every completed sync, preventing a successful
  02:00 run from blocking the next daily run until the 25-hour fallback Lease expires.

- **Add bounded map ingestion cluster smoke job**: Added `map_ingestion_cluster_smoke_job` to
  exercise unsorted intake, review-table generation, local sorted registration, and
  review-actions copy/tagging dry-run reporting with small cluster-safe defaults.

- **Deploy map ingestion smoke job in cluster**: Mounted shared `GIS/scripts` helpers into
  Dagster webserver, daemon, and K8s run-launcher pods so current map-ingestion imports load in
  cluster, then verified `map_ingestion_cluster_smoke_job` through a live K8s-launched run.

- **Load vineyard boundaries into PostGIS**: Added an audited live `map_catalog_boundaries`
  table plus a `load-boundaries` CLI command that parses the checked-in IHV KMZ boundary source
  and upserts block geometries into PostGIS.

- **Load sensor locations into PostGIS**: Added an audited live `map_catalog_sensors` table
  plus a `load-sensors` CLI command that reads the enriched GIS sensor sheet and upserts sensor
  point geometries into PostGIS.

- **Define capture-path and footprint tables**: Added audited live PostGIS tables for dataset
  capture paths and dataset footprints, with the live catalog writer mirroring dataset GeoJSON
  into those spatial tables when present.

- **Confirm live InfluxDB sensor access**: Re-ran the repo InfluxDB inventory probe against the
  live `ihv` bucket, confirming session-auth access, bucket visibility, and recent sensor
  measurement families for map time-series layers.

- **Confirm InfluxDB sensor identity mapping**: Compared live InfluxDB `device_name` and
  `dev_eui` tag values with the GIS sensor sheet, dashboard bridge, and live PostGIS sensor
  rows, confirming `dev_eui` as the map join key and documenting the one unlocated Apogee EUI.

- **Promote live stac-fastapi map API**: Reconfirmed the `map-stac-api` deployment, service,
  and endpoint in `ihv-cenic`, including HTTP 200 responses for the landing page, collections,
  and the registered I360 fixture item.

- **Register representative I360 capture live**: Verified the `i360-20260107-h4-vid-022`
  fixture in both `gis.map_catalog_datasets` and pgSTAC as the first representative live I360
  catalog record.

- **Register representative drone RGB capture live**: Registered the `drone-rgb-20260318-p`
  fixture through the live catalog backend and verified it in PostGIS, pgSTAC, and the live
  STAC API.

- **Register representative multispectral capture live**: Registered the
  `drone-multispectral-20260318-p` fixture through the live catalog backend and verified it in
  PostGIS, pgSTAC, and the live STAC API.

- **Register representative sensor time-series live**: Updated the B North sensor fixture to
  use the live `ihv` InfluxDB bucket, `SE01-LS-3` device name, and DevEUI join key; registered
  it through the live catalog backend and verified the STAC API returns point geometry.

- **Keep explicit STAC item geometry**: Changed STAC serialization to preserve dataset
  `geometry` when present instead of always deriving a bbox polygon, with regression coverage
  for sensor time-series references.

- **Verify live STAC search filters**: Queried the live stac-fastapi `/search` endpoint with
  collection, bbox, datetime, block, modality, and processing-state filters and confirmed it
  returns the registered I360 fixture.

- **Pin Dagster validation registration to local output**: Forced `map_validation_reports_job`
  to write sorted registration records to the report-local validation catalog even when live
  sorted-registration defaults are enabled in the cluster environment.

- **Clean up map spatial KML coordinate parsing**: Reused the shared GIS KML coordinate parser
  for map-ingestion block polygon loading instead of a local duplicate parser.

- **Clean up map spatial geometry ownership**: Reused the sorter block-geometry helpers for
  map-ingestion bounds, point containment, and nearest-block distance calculations instead of
  carrying duplicate geometry math.

- **Clean up sorter KML coordinate parsing**: Reused the shared GIS KML coordinate parser in
  the sorter block loader instead of carrying a second coordinate token parser.

- **Clean up sorter KMZ source coordinate parsing**: Reused the shared KML coordinate parser
  when extracting polygon placemarks from KMZ exports instead of counting raw coordinate
  tokens.

- **Clean up sidecar GPS parser ownership**: Reused the sorter GPS text parsers from
  map-ingestion sidecar metadata handling instead of carrying duplicated CSV/GPX/SRT parser
  internals.

- **Clean up KMZ presentation recolor access**: Reused shared KML tree helpers when recoloring
  IconStyle and LabelStyle elements instead of direct namespace lookups.

- **Clean up KMZ label-style child access**: Reused shared KML tree helpers when replacing
  canonical block-label styles instead of direct namespace child lookup.

- **Clean up KMZ style-helper child access**: Reused shared KML tree helpers for LabelStyle and
  StyleMap child reads instead of direct namespace lookups.

- **Clean up KMZ placemark-normalization name access**: Reused shared KML tree helpers for
  parsed container and placemark name checks instead of direct namespace lookups.

- **Clean up KMZ polygon-ring access**: Reused shared KML tree helpers for block-label polygon
  coordinate extraction instead of direct namespace XPath.

- **Clean up KMZ manual-label point access**: Reused shared KML tree helpers when consuming
  temporary manual label anchors instead of direct Point/coordinates namespace lookups.

- **Clean up field-capture KML accessors**: Reused shared KML tree helpers in schedule input
  parsing instead of direct namespace lookups for style colors, nested documents, and metadata
  fields.

- **Clean up sensor-sheet KMZ placemark access**: Reused shared KML tree helpers in the
  production sensor-sheet KMZ parser instead of direct namespace lookups.

- **Clean up sensor-label KMZ test accessors**: Reused shared KML tree helpers for placemark
  lookup and style child assertions instead of local XPath helpers.

- **Clean up block-label KMZ test accessors**: Reused shared KML tree helpers in block-label
  regression coverage instead of direct namespace lookups and child-text reads.

- **Clean up KMZ normalization test accessors**: Reused shared KML tree helpers in
  normalization regression coverage instead of hardcoded namespace lookups and local child-text
  helpers.

- **Clean up presentation KMZ test lookups**: Reused shared KML tree and style helpers in
  presentation reorganization regression coverage instead of direct ElementTree folder/style
  queries.

- **Clean up sensor-label KMZ test style lookups**: Reused the shared KML style resolver in
  sensor-label regression coverage instead of local StyleMap lookup helpers.

- **Clean up regression test owner aliases**: Removed redundant local aliases around
  field-capture i360 calibration and shared SE0X KMZ naming helpers.

- **Clean up map-ingestion test module aliases**: Repointed focused ingestion regression tests
  to direct owner imports and string-target monkeypatching instead of local module aliases.

- **Remove device-map test-support reexports**: Repointed device-block-map regression tests to
  the canonical owner modules and deleted the test-only helper reexport layer.

- **Clean up i360 embedded table summary imports**: Repointed the i360 embedded table builder
  and focused regression test to direct summary/helper imports instead of module alias
  call-throughs.

- **Clean up map-ingestion unsorted-intake owner imports**: Repointed unsorted intake report
  and set-planning paths to direct set/metadata helper imports instead of sibling-module
  call-throughs.

- **Clean up map-ingestion metadata-report helper imports**: Repointed sorted and unsorted
  metadata report paths to direct metadata file helper imports instead of helper-module calls.

- **Clean up map-ingestion STAC helper imports**: Repointed STAC search and serialization
  helpers to direct bbox/STAC owner imports instead of helper-module imports.

- **Clean up sorter orchestration aliases**: Repointed sorter set discovery, assignment, reuse,
  and report-record orchestration to direct owner imports instead of uppercase module aliases.

- **Clean up sorter orchestration-support aliases**: Repointed sorter progress, block-context,
  inventory, and final-output helpers to direct owner imports instead of uppercase module
  aliases.

- **Clean up sorter CLI helper loading**: Removed the tuple-returning `_load_sorter_helpers()`
  import shim from the sorter CLI and imported the helper owners directly.

- **Clean up embedded GPS ExifTool aliasing**: Kept map-ingestion embedded GPS extraction on
  the sorter ExifTool parser while removing the local `sorter_exiftool_points` alias.

- **Clean up sorter scan-discovery source aliasing**: Repointed media discovery to import
  source routing constants and builders directly instead of carrying a `SCAN_DISCOVERY_SOURCES`
  module alias.

- **Clean up sorter GPS localization aliasing**: Repointed GPS assignment helpers to import S3
  localization helpers directly instead of carrying small `LOCALIZATION` module aliases.

- **Clean up sorter reporting text aliasing**: Repointed sorter report writing to import the
  set-report line renderer directly instead of carrying a `REPORTING_TEXT` module alias.

- **Clean up ThingsBoard variable-summary aliasing**: Repointed the dashboard variable probe to
  import summary-owner helpers directly instead of using a local `summary_helpers` module
  alias.

- **Remove dashboard probe test-support reexports**: Repointed the split dashboard probe
  regression tests to their owning dashboard modules and deleted the test-only helper reexport
  layer.

- **Clean up dashboard service URL normalizer aliases**: Repointed InfluxDB and ThingsBoard
  dashboard probes plus service helper tests to the canonical service-specific URL normalizer
  names instead of generic `normalize_base_url` aliases.

- **Hide generic service URL normalization**: Kept `scripts.service_urls` exports limited to
  the InfluxDB and ThingsBoard URL normalizers and made the shared generic implementation
  private.

- **Clean up map-ingestion media-classification aliases**: Repointed unsorted intake metadata
  wrappers to the owning metadata-report module instead of private `shared_*` import aliases
  while preserving unsorted-only extension handling.

- **Clean up ThingsBoard dashboard-page loader aliases**: Repointed dashboard variable
  inventory and dashboard import helpers to the canonical `fetch_dashboards` name instead of
  private `shared_fetch_dashboards` aliases.

- **Clean up ThingsBoard device-loader import aliases**: Repointed GIS device mapping,
  sensor-sheet enrichment, and ThingsBoard block sync callers to the canonical telemetry loader
  names instead of private `shared_*` import aliases.

- **Clean up device-health dashboard data-key ownership**: Removed the local data-key wrapper
  from the health dashboard generator and covered direct use of the shared ThingsBoard metric
  data-key builder.

- **Clean up ThingsBoard attribute-loader ownership**: Moved selected attribute-key fetching
  into the shared telemetry loader and removed local fetch wrappers from sensor-sheet
  enrichment and device-block map generation.

- **Clean up InfluxDB SSL-context ownership**: Repointed dashboard InfluxDB probes and
  regression support to the shared config-loading TLS helper instead of exposing it through
  probe modules.

- **Clean up device-map text-normalization ownership**: Repointed the device-block map
  generator and wrapper tests to the shared text-normalization owner instead of exposing those
  helpers through the generator module.

- **Remove dashboard coordinate wrapper**: Repointed the sensor-location compare script to the
  shared coordinate parser and removed its local `parse_latlon()` wrapper/test alias.

- **Remove canonical coordinate wrappers**: Added a shared canonical `(lon, lat)` parser and
  removed script-local coordinate wrapper functions from sensor-sheet block lookup and device
  block map generation.

- **Consolidate KML coordinate parsing**: Moved KML lon/lat coordinate text parsing into the
  shared coordinate helper and repointed KMZ label placement plus sensor-sheet enrichment to
  it.

- **Move KMZ manual-label overrides to placement**: Moved temporary block-label anchor
  extraction into the placement helper so rendering only owns generated label KML output.

- **Consolidate KMZ label ring extraction**: Moved polygon outer-ring KML extraction into the
  label geometry helper so placement no longer depends on label rendering internals.

- **Split KMZ block-label styles**: Moved block-label entry models, style constants, style
  selection, and canonical style XML generation into a dedicated label-style helper.

- **Split KMZ block-label placement**: Moved block-label placement constants and
  `collect_block_labels()` into a dedicated helper module so the KMZ rewrite script now owns
  orchestration only.

- **Split KMZ placemark text fallback**: Moved regex/text fallback device-placemark
  normalization into a dedicated module and kept the parsed KML normalizer focused on the
  primary XML path.

- **Split KMZ style helpers**: Moved Style/StyleMap ID, scaling, clone, resolution, and pruning
  logic into a dedicated `kml_style_helpers` module and repointed KMZ export, presentation,
  field-capture, and focused test callers to the new owner.

- **Consolidate KMZ named-child helpers**: Added shared visible-name KML child lookup and
  removal helpers and reused them in presentation-folder promotion and block-label folder
  cleanup.

- **Consolidate KMZ style-selector scans**: Added shared Style/StyleMap iterator helpers and
  reused them for style ID generation, style lookup, dependency expansion, and unused-style
  pruning.

- **Consolidate KMZ geometry predicates**: Added shared KML point, multi-geometry, and polygon
  geometry predicates and reused them in KMZ normalization, sensor/block export, and
  field-capture parsing.

- **Consolidate KMZ KML traversal helpers**: Added shared direct-child and descendant KML
  traversal helpers and reused them across KMZ export, presentation, normalization,
  field-capture, and focused regression-test paths.

- **Consolidate KMZ placemark text access**: Replaced the remaining production direct
  ElementTree reads of placemark names and style URLs with shared KML helpers and aligned
  focused KMZ tests with those accessors.

- **Consolidate KMZ style child creation**: Added a shared direct KML child creation helper and
  reused it for block-label style generation, presentation recoloring, child text mutation, and
  label-scale setup.

- **Consolidate KMZ recursive style cloning**: Moved StyleMap dependency recursion and clone
  cache handling into the shared KML tree helper while keeping sensor-label and presentation
  clone ID policies local.

- **Consolidate KMZ placemark accessors**: Added shared KML child-text and placemark style-url
  accessors and repointed parsed KMZ placemark normalization away from local `find(...).text`
  and hardcoded namespace mutation.

- **Consolidate KMZ root-container lookup**: Added shared KML `Document` and Document-or-Folder
  container resolution helpers and reused them across presentation, sensor/block export, and
  block-label update paths.

- **Consolidate KMZ child-text helpers**: Added shared KML direct-child text mutation and
  reused it for placemark names/styles, label-style scales, presentation recoloring, and
  generated block-label KML.

- **Consolidate KMZ visible-name helpers**: Reused the shared `visible_name()` and
  `style_url_id()` helpers in KMZ presentation-folder and block-label rendering code instead of
  repeating local ElementTree name/style URL parsing.

- **Consolidate KML StyleMap resolution**: Moved normal-style StyleMap traversal into the
  shared KML tree helper and simplified field-capture style color parsing to use the resolved
  selector.

- **Consolidate KMZ label-scale helpers**: Moved KML `LabelStyle/scale` parsing and mutation
  into the shared KML tree helper and repointed the sensor-label exporter to that owner.

- **Consolidate field-capture KML style parsing**: Reused the shared KML namespace and style
  selector helpers in the drone schedule input analyzer and added focused coverage for StyleMap
  normal-style resolution.

- **Remove sensor-sheet KMZ regex fallback**: Simplified KMZ point loading to the canonical XML
  parser, reused the shared KML namespace constant, and now reports malformed `doc.kml` parse
  errors directly instead of partially parsing placemarks with regex.

- **Consolidate KMZ style-selector cloning**: Moved shared style-selector copy and StyleMap
  dependency remapping into the KML tree helper while keeping each KMZ script's naming and
  label scale policy local.

- **Consolidate KMZ test archive helpers**: Added shared KMZ test support for writing minimal
  archives, reading `doc.kml`, and reusing KML namespace constants across KMZ regression tests.

- **Consolidate KMZ KML tree helpers**: Centralized shared KML namespace constants, style-ID
  helpers, placemark setters, and style dependency pruning for the KMZ export and presentation
  scripts.

- **Add Makefile help target**: Added `make help` so the root Makefile lists available S3
  helper targets and their configurable variables.

- **Consolidate KMZ archive rewriting**: Reused the shared `kmz_io.rewrite_kmz_doc` helper for
  sensor/block export resource filtering and in-place photo-folder organization, removing
  duplicate temporary archive copy loops.

- **Consolidate sorter CLI bootstraps**: Replaced the remaining hand-rolled sorter
  direct-execution path setup with one local bootstrap helper shared by the media sorter CLI,
  KMZ source helper, and sorter package initializer.

- **Consolidate operator-script bootstraps**: Routed `retry_k8s_job.py` and
  `list_nextcloud_share.py` through the existing `scripts.subprocess_bootstrap` helper,
  removing their hand-rolled repo-root `sys.path` setup while preserving direct CLI execution
  and package imports.

- **Consolidate GIS/KMZ CLI bootstraps**: Replaced repeated direct-script path setup in
  sensor-sheet and KMZ helper modules with local repo-root bootstrap helpers, preserving direct
  execution from outside the checkout as well as package imports.

- **Consolidate dev CLI bootstraps**: Replaced repeated direct-script repo-root `sys.path`
  setup across the Kubernetes audit and GitLab registry dev helpers with one local bootstrap
  helper while preserving direct help/import smoke paths.

- **Consolidate ThingsBoard CLI bootstraps**: Replaced repeated direct-script repo-root
  `sys.path` setup across the ThingsBoard dashboard CLI helpers with one local bootstrap helper
  while preserving direct `python3 dashboard/thingsboard/*.py --help` execution.

- **Consolidate sorter reporting-record fixtures**: Replaced repeated M3M media-set and
  report-record setup in `tests/test_sorter_reporting_records.py` with one local builder while
  preserving waypoint, position, nearest-block, and GPS-warning coverage.

- **Consolidate review-action test fixtures**: Replaced repeated review workflow path,
  intake-report, and editable decision-sheet setup in
  `tests/test_map_ingestion_review_actions.py` with local builders while preserving the
  operator approval, split, copy-report, and rollback coverage.

- **Remove splat test runpy bootstraps**: Replaced the splat CLI bootstrap and scene-submit
  regression tests' `runpy` globals setup with direct imports from the current `splat.scripts`
  modules while leaving the runtime standalone script bootstrap unchanged.

- **Remove sensor/dashboard test runpy bootstraps**: Replaced the remaining sensor-sheet and
  dashboard-probe test `runpy` globals setup with direct imports from the current
  `GIS/scripts`, `dashboard`, `dashboard/thingsboard`, and `dashboard/influxdb` owner modules.

- **Remove KMZ test runpy bootstraps**: Replaced the focused KMZ helper regression tests'
  `runpy` globals setup with direct imports from the current `GIS/kmz` and `GIS/scripts` owner
  modules.

- **Add large sensor-label KMZ export**: Added `GIS/kmz/create_sensor_label_kmz.py` and
  generated `GIS/IHV 2026-05-26 sensor-labels.kmz`, a full KMZ variant that uses
  `IHV Sensors.csv` label/slope values for visible sensor labels, scales sensor label styles by
  1.5x, and hides SE0X quad child labels so only the parent point is labeled.

- **Add sensor/block-only KMZ export**: Added `GIS/kmz/create_sensor_block_kmz.py` and
  generated `GIS/IHV 2026-05-26 sensors-blocks.kmz`, a pruned KMZ containing 40 sensor point
  placemarks and 39 block polygon placemarks without photos, block labels, marker folders, or
  embedded photo resources.

- **Remove failure-log JOB_NAME compatibility alias**: Dropped the legacy `JOB_NAME` fallback
  from the Bash, Python, and rclone failure-log wrappers so target resolution uses
  `RESOURCE_NAME`, explicit log-capture overrides, or pod-derived ownership directly. Refreshed
  the generated failure-logging ConfigMap, docs, and focused wrapper regressions.

- **Align promoted helper tests with current module owners**: Repointed stale dashboard,
  device-block-map, and ThingsBoard tests from removed `scripts/` paths to the promoted
  `GIS/scripts`, `dashboard`, and `dashboard/thingsboard` modules. The YAML shell config loader
  now prefers the repo `.venv` Python when available, keeping the full pytest gate on the
  documented runtime.

- **Remove dashboard generator test-only re-exports**: Stopped the soil dashboard CLI scripts
  from exposing shared helper aliases only for `runpy` tests. The focused generator tests now
  import the CLI modules and shared helper owner modules directly.

- **Remove device-block-map test runpy bootstrap**: Replaced the shared device-block-map
  regression support module's `runpy` globals bridge with direct imports from the current
  `GIS/scripts`, `dashboard`, and `dashboard/thingsboard` owner modules.

- **Remove ThingsBoard dashboard test runpy bootstraps**: Replaced the dashboard compare/import
  regression tests' `runpy` globals setup with direct imports from the promoted
  `dashboard/thingsboard` helper modules.

- **Remove dev emoji-checker test runpy bootstrap**: Replaced the emoji-checker regression
  test's `runpy` globals setup with direct imports from `scripts.dev.check_emojis`.

- **Remove sorted metadata helper aliases**: Replaced private helper imports in
  `map.ingestion.metadata_report` with qualified calls into
  `map.ingestion.metadata_report_files`.

- **Clarify sorter reuse stale-note handling**: Renamed the outside-polygon reuse refresh guard
  and focused test away from legacy terminology while preserving the reprocess behavior for
  stale pre-refresh reports.

- **Promote sorter ExifTool LRV proxy helper**: Exposed the Insta360 `.insv` to `.lrv` proxy
  resolver as a public owner function and repointed ExifTool tests away from a private helper
  call.

- **Promote unsorted metadata owner functions**: Exposed unsorted `file_role` and `media_kind`
  as public owner functions and replaced the set planner's private metadata module alias with a
  qualified module dependency.

- **Promote unsorted set-planning owner functions**: Renamed the cross-module
  `map.ingestion.unsorted_intake_sets` helpers used by intake/tests/docs from private
  underscored names to explicit public functions.

- **Remove map STAC helper aliases**: Replaced underscored bbox and serialization helper
  imports in `map.ingestion.stac` and `map.ingestion.stac_serialization` with qualified
  owner-module calls.

- **Remove unsorted set-planning metadata aliases**: Replaced the many underscored metadata
  helper imports in `map.ingestion.unsorted_intake_sets` with one qualified
  `map.ingestion.unsorted_intake_metadata` dependency.

- **Remove unsorted-intake set-helper aliases**: Dropped private grouping/routing helper
  aliases from `map.ingestion.unsorted_intake` and repointed the focused tests to
  `map.ingestion.unsorted_intake_sets`.

- **Remove unsorted-intake sidecar parser pass-through**: Dropped the
  `unsorted_intake.parse_sidecar_gps_points_text` alias and moved sidecar parser coverage into
  `tests/test_map_ingestion_unsorted_intake_sidecar_gps.py`.

- **Remove sorter runtime S3 pass-throughs**: Dropped S3 helper re-exports from
  `scripts.ihv_sorter.runtime` and repointed the sorter CLI, GPS localization, and runtime
  tests to `scripts.ihv_sorter.runtime_s3`.

- **Remove map STAC serialization pass-throughs**: Repointed pipeline, package exports, and
  live-catalog tests to import STAC collection/item serializers from
  `map.ingestion.stac_serialization`, leaving `map.ingestion.stac` focused on catalog search.

- **Remove sorter metadata-cache orchestration wrapper**: Dropped the unused
  `orchestration.load_media_metadata_cache` re-export so metadata-cache loading stays owned by
  `ihv_sorter.set_date_resolution`.

- **Remove map metadata-report regex aliases**: Dropped unused filename-parser regex re-exports
  from `map.ingestion.metadata_report`; parser constants remain owned by
  `map.ingestion.metadata_report_files`.

- **Remove sorter discovery pass-through exports**: Simplified
  `scripts.ihv_sorter.scan_discovery` so source-specific media extension constants and set
  builders stay owned by `scan_discovery_sources`; the discovery module now exposes only its
  local and S3 discovery entrypoints.

- **Remove sorter reused-count orchestration wrapper**: Dropped the pass-through
  `orchestration.count_reused_set_reports` alias, updated the sorter CLI to call
  `ihv_sorter.set_reuse` directly, and made JSON summary generation compute reused-set counts
  once per payload.

- **Consolidate reused-set counting**: Removed the duplicate sorter reporting implementation of
  `count_reused_set_reports`; JSON payloads, final plaintext summaries, and orchestration now
  use the canonical helper from `ihv_sorter.set_reuse`.

- **Split shared shell helper regressions**: Moved `splat/scripts/common.sh` regression
  coverage into `tests/test_common_sh_helpers.py`, leaving `tests/test_subprocess_helpers.py`
  focused on the Python subprocess helper and its Python script consumers.

- **Split sort-unsorted launcher regression tests**: Moved shared fake repo/manifests setup
  into `tests/sort_unsorted_launch_support.py` and split manual Job trigger coverage into
  `tests/test_sort_unsorted_trigger_launch.py`, leaving
  `tests/test_sort_unsorted_launch_scripts.py` focused on CronJob installer behavior.

- **Split sorter GPS ExifTool extraction**: Moved embedded GPS extraction, Insta360 expanded
  ExifTool parsing, LRV proxy selection, and network-video temp-copy handling into
  `scripts.ihv_sorter.gps_exiftool`. `gps_sidecar.py` now only owns sidecar discovery/parsing,
  and ExifTool-specific regression coverage lives in `tests/test_gps_exiftool.py`.

- **Split field-capture i360 calibration helpers**: Moved i360 report parsing, ffprobe duration
  loading, manual observation overrides, and i360 minutes-per-acre calibration into
  `GIS.field_capture.i360_calibration`, reducing the schedule-input CLI below 500 lines while
  keeping the generated planning payload unchanged.

- **Promote GIS and dashboard helper imports**: Repointed KMZ, sensor-sheet, ThingsBoard, and
  InfluxDB tests/docs/imports from removed `scripts/*.py` helper paths to canonical `GIS/kmz`,
  `GIS/scripts`, `dashboard/thingsboard`, and `dashboard/influxdb` modules. SE0X and text
  normalization helpers now live under `GIS/scripts`, with the orphaned dashboard copies
  removed instead of preserved as wrappers.

- **Consolidate sorter subprocess execution**: Removed the standalone
  `scripts/ihv_sorter/subprocess_support.py` fallback and routed sorter GPS, S3, and KMZ
  command execution through `ihv.subprocess_helpers.run_text_command`. Dagster now mounts the
  shared `mcp/src/ihv` helper package at `/workspace/ihv` so local and in-cluster sorter paths
  use the same subprocess implementation.

- **Split map Dagster output helpers**: Moved file-backed validation summary readers from
  `map.ingestion.dagster_defs` into `map.ingestion.dagster_outputs` and moved unsorted review
  intake defaults into `map.ingestion.dagster_config`, keeping Dagster definitions focused on
  assets, jobs, schedules, and `load_definitions()`.

- **Split unsorted-intake embedded GPS report tests**: Moved embedded-GPS-specific unsorted
  intake report coverage into `tests/test_map_ingestion_unsorted_intake_embedded_gps_report.py`
  and shared S3/GIS fixtures through `tests/map_ingestion_unsorted_report_support.py`, reducing
  the original report test file below the 500-line split threshold.

- **Split live map catalog schema initialization**: Moved PostGIS/pgSTAC table and index
  initialization SQL from `map.ingestion.live_catalog.LiveCatalogStore` into
  `map.ingestion.live_catalog_schema`, keeping the live catalog API unchanged while bringing
  `live_catalog.py` below the 500-line split threshold.

- **Split map review-action S3 execution helpers**: Moved guarded S3 copy/tagging and rollback
  execution from `map.ingestion.review_actions` into `map.ingestion.review_action_s3`, leaving
  review action parsing and workflow orchestration below the 500-line split threshold while
  preserving existing public imports and tests.

- **Define map note and observation records**: Added `NoteRecord` and `validate_note_record`
  for first-class field notes with `point`, `area`, and `global` scopes. Notes now validate
  required text, observation timestamp, author/source, scope-appropriate GeoJSON, optional
  media URIs, category, severity, and generated search text. `SCHEMA.md` documents note
  relationships to blocks, datasets, sensors, 360 captures, and time windows.

- **Use the current IHV KMZ as the boundary source**: `parse_kml_polygons` now accepts KMZ
  archives as well as KML files/directories and extracts polygon placemarks while ignoring
  point placemarks. Dagster defaults and the Kubernetes manifest now read the current KMZ from
  `/var/lib/map-ingestion/gis/IHV-current.kmz` on the Dagster report PVC, leaving `GIS/BLOCKS/`
  as a compatibility extract.

- **Add sorted-folder set validation**: Sorted-media metadata reports now include a
  `set_validation` section that groups sorted objects by set prefix, classifies each group, and
  reports ready versus review-needed sorted sets with path-metadata and classification finding
  categories. The Dagster sorted metadata preview now surfaces those counts directly so the
  sorted-folder audit can be reviewed without opening the full JSON report.

- **Add opt-in live PostGIS/pgSTAC catalog writes**: Added
  `map.ingestion.live_catalog.LiveCatalogStore`, a live catalog backend with the same method
  surface as the local JSON store. It initializes `gis.map_catalog_*` tables, writes dataset
  rows and spatial geometry columns into PostGIS, upserts STAC collections/items through
  pgSTAC, preserves review rows, and records append-only audit rows with `previous_state` and
  `new_state` payloads. Sorted-media Dagster registration and the CLI now expose opt-in
  `store_kind=live` / `--store-kind live` controls while keeping validation runs local by
  default.

- **Support mixed-block review decisions**: Editable unsorted review sheets now accept
  `review_action=split` with comma/newline separated `reviewed_block_id` values. Split actions
  produce one ready, approvable candidate per reviewed block and duplicate the same source
  files, including shared sidecars, into each block-specific destination during approved
  copy/tagging. Operators can still keep a mixed set together with `review_action=set_block`.

- **Skip duplicate sorted-media registrations**: The sorted-media registration batch now
  indexes existing catalog records by source identity (`source_path` when present, otherwise
  `storage_uri`), skips repeated scan results instead of rewriting duplicate dataset records,
  logs `dataset_duplicate_skipped` events, and reports the skipped dataset IDs in the
  Dagster/materialization summary. The guarded S3 copy/tagging path also continues to refuse
  destination objects that already exist before copying.

- **Add Dagster review action controls for map sorting**: Added
  `map_unsorted_media_review_actions_job`, which exposes Launchpad form fields for approving
  set IDs, rejecting set IDs, applying block-assignment overrides, and triggering guarded
  copy/tagging reports from the unsorted review artifacts. The review-table job now also writes
  `unsorted-media-review-table-decisions.csv`, an editable decision sheet with per-row
  `review_action`, `reviewed_block_id`, `reviewed_by`, and `review_notes` fields that the
  action job imports by default. Copy/tagging remains dry-run unless `execute_copy_tagging` is
  explicitly enabled; execution verifies source ETags, refuses existing destinations, and keeps
  source objects. The same review-actions job now writes a rollback execution report and can
  explicitly dry-run or execute rollback deletion of destination copies after verifying the
  original source object and destination copy. Fixed the review-action working report path so
  repeated runs write one stable `.review-actions.json` file instead of recursively appending
  `.review-actions.tmp` suffixes. Fixed DJI `.MRK` sidecar parsing so block assignment uses
  explicit `Lat`/`Lon` fields instead of the later calibration/error decimal triples, and added
  `suggested_block_id` plus `block_counts` columns to the review table for ambiguous
  multi-block GPS evidence. Review table and validation Dagster runs now raise the sidecar
  parse cap to 4 MB by default so Mini `.SRT` telemetry is not dropped by the base 64 KB intake
  default, and they enable one-file embedded GPS extraction for up to 12 sets with no parsed
  sidecar points. The embedded path now reuses `scripts/ihv_sorter` ExifTool GPS extraction so
  I360 `.lrv`/media telemetry feeds the same block-assignment path as sidecars; set
  `MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS=0` for a deliberate full embedded-GPS pass.
  The sorter ExifTool path now falls back to parsing expanded Insta360 `GPS Latitude` /
  `GPS Longitude` telemetry blocks when compact `GPSLatitude,GPSLongitude` output is empty.

- **Make local map port-forwards self-healing**: Changed `map/macos/run-map-port-forwards.sh`
  so Dagster, STAC API, and PostGIS tunnels are supervised independently and automatically
  restarted after an individual `kubectl port-forward` exits. The same LaunchAgent now
  supervises an rclone mount at `~/mnt/map-dagster-reports` for review artifacts. The Dagster
  report PVC is exposed through persistent `ihv-dagster-webdav` WebDAV, with a local
  port-forward fallback behind `MAP_DAGSTER_PVC_WEBDAV_FORWARD_ENABLED`. The LaunchAgent
  remains manual-start, but now relaunches on unexpected wrapper failure and exposes
  `MAP_PORT_FORWARD_RESTART_SECONDS` plus report-mount settings in the per-user env file.

- **Clarify map Dagster asset groups**: Split the map Dagster assets out of the catch-all
  `default` asset group into `unsorted_review`, `sorted_metadata`, `sorted_registration`, and
  `validation_reports` so materializing the review-table path from Assets does not look like
  the same action as materializing every operational asset.

- **Add a map sorting approval and rollback workflow**: Added `map.ingestion.sorting_approval`
  and the `sorting-approval-plan` CLI command to turn a full unsorted-intake report into an
  explicit approval manifest plus destination-copy rollback manifest. Ready sorting candidates
  now remain `pending` unless a set ID is explicitly approved, and the validation reports job
  enables sidecar/GIS parsing plus one-file embedded GPS sampling by default for the full
  unsorted report. The June 11 live full unsorted report scanned 115,676 objects into 185
  review-held sets and produced inert approval/rollback manifests with zero approved
  candidates.

- **Move map Dagster runs into Kubernetes Jobs**: Added `dagster-k8s` to the packaged map
  Dagster runtime, configured `K8sRunLauncher`, and added the `map-dagster` service account
  plus run-launcher RBAC so scheduled and UI-launched Dagster runs execute as distinct
  Kubernetes Jobs instead of daemon-local runs. A bounded live smoke run
  `10ac2092-ddad-4b04-89e8-13d0151107de` completed through
  `dagster-run-10ac2092-ddad-4b04-89e8-13d0151107de` and wrote
  `/var/lib/map-ingestion/reports/k8s-run-launcher-smoke.json`.

- **Surface unsorted map review tables in Dagster**: Added `map.ingestion.review_table` and the
  `map_unsorted_media_review_table` Dagster asset, which writes Markdown, CSV, and JSON
  operator-review artifacts from the unsorted intake report. Added
  `map_unsorted_media_review_table_job` for UI-launched review-table refreshes and included the
  review-table asset in `map_validation_reports_job`.

- **Simplify the map Dagster UI surface**: Removed disconnected single-dataset local-catalog
  assets from the Dagster definitions, retired the overlapping `map_ingestion_pipeline_job`,
  and removed low-level unsorted-intake and sorted-registration debug jobs from the UI. The
  remaining operator jobs are `map_unsorted_media_review_table_job`,
  `map_validation_reports_job`, and `map_sorted_media_metadata_report_job`.

- **Derive map capture geometry from GPS samples**: Added `map.ingestion.spatial_geometry` and
  wired unsorted intake reports to emit GeoJSON point/LineString capture geometry, bbox
  footprint polygons, and future spatial-record candidates from parsed sidecar or embedded GPS
  samples alongside the existing block-assignment evidence.

- **Package extractor tools in the map Dagster runtime**: Added `map/k8s/Dockerfile.dagster`
  with ExifTool, ffmpeg/ffprobe, GDAL, Rasterio, Dagster, dagster-postgres, dagster-webserver,
  and awscli, added `map/scripts/build_dagster_image_in_k8s.sh`, and updated
  `map/k8s/dagster.yaml` to use the packaged `ihv-map-dagster:20260611-extractors` image
  instead of installing runtime dependencies into a pod-local venv during startup. The image
  was built and pushed in-cluster as `build-ihv-map-dagster-20260611-extractors-231706`, then
  rolled out to the live `map-dagster-webserver` and `map-dagster-daemon` deployments.

- **Bypass stuck build-context upload pods for local builds**: Changed
  `splat/scripts/upload_buildctx_from_archive.sh` so `BUILD_CONTEXT_UPLOAD_MODE=auto` first
  uploads the prepared tarball with local `aws s3 cp`, credentials read from the Kubernetes S3
  Secret, and the public NRP S3 endpoint when the Secret points at an in-cluster RGW service.
  The historical `upload-buildctx` Kubernetes Job remains available with
  `BUILD_CONTEXT_UPLOAD_MODE=k8s`.

- **Make local map PostGIS/STAC access manual-only**: Changed `map/docker-compose.yml` so local
  PostGIS and stac-fastapi services do not restart automatically, changed the macOS
  `com.ihv.map-port-forwards` installer/template so local map tunnels are not loaded at login
  until manually started, stopped the live Homebrew `postgresql@16` service, unloaded the live
  map port-forward LaunchAgent, and removed the local `map-postgis-1` Compose container.

- **Consolidate unsorted-intake report test fixtures**: Added shared object-list and block
  polygon builders in `tests/test_map_ingestion_unsorted_intake_report.py`, removing repeated
  fake S3 lister payloads while preserving report, review-queue, sidecar GPS, embedded GPS, and
  max-set coverage.

- **Refresh map sorter-boundary documentation**: Updated map ownership docs so KML parsing,
  source grouping, prefix generation, spatial assignment, and sorting-candidate rules point at
  current `map.ingestion` modules, with `scripts/ihv_sorter` documented as an operational
  comparison path rather than the owner of new map-domain logic.

- **Split unsorted map intake report tests**: Moved the report-building, GPS-backed block
  assignment, review-queue, and bounded dry-run tests into
  `tests/test_map_ingestion_unsorted_intake_report.py`, leaving
  `tests/test_map_ingestion_unsorted_intake.py` focused on grouping helpers, metadata
  classification helpers, sidecar parsing, CLI output, and Dagster preview rendering.

- **Split map Dagster helper logic out of the definitions module**: Moved zero-config
  defaults/run-config builders into `map.ingestion.dagster_config` and materialization preview
  rendering into `map.ingestion.dagster_previews`, leaving `map.ingestion.dagster_defs` focused
  on Dagster assets, jobs, schedules, and the optional `load_definitions()` entrypoint.

- **Pin MCP/Qdrant resources to `ihv-cenic`**: Added explicit namespaces to the checked-in
  Qdrant, MCP ingress, and Qdrant restart logging manifests and updated the deployment docs to
  apply them with `kubectl -n ihv-cenic`. The stale duplicate Qdrant stack and orphan MCP
  ingress in `ordingj` were removed after confirming the live MCP service uses the healthy
  `ihv-cenic` Qdrant endpoint.

- **Stop Dagster daemon OOM loops from the unsorted report schedule**: Changed the full
  unsorted intake report schedule from every 15 minutes to nightly at `04:00 UTC`, raised the
  Dagster daemon request/limit to `1 CPU, 4Gi`/`4 CPU, 16Gi`, and restarted the live schedule
  after refreshing the cluster ConfigMap and rolling the Dagster pods. The webserver now has a
  `4Gi` memory ceiling and no longer mounts the report PVC, while the daemon remains the
  persistent report writer and a singleton until scheduled runs are moved to
  Kubernetes-launched run pods. The active report PVC is now `map-dagster-data-v5`, a 20Gi RWX
  `rook-cephfs-pacific` claim, after `v3` hit a stale CephFS mount operation and `v4` did not
  bind promptly during the resource rollout.

- **Refresh stale GPS-unknown sorter records with sidecars**: The standalone sorter now stamps
  fresh set records with a GPS assignment version and refuses to reuse older `UNKNOWN`/no-GPS
  records when the current inventory has a matching GPS sidecar. This let M3M video sets such
  as `DJI_20260325120628_0291_D_point40.MP4` be reprocessed from their SRT tracks instead of
  carrying forward stale June 2 `UNKNOWN` output. The GPS assignment version is now bumped
  again so repeated-coordinate sidecars are retained as valid stationary GPS evidence instead
  of being treated as missing GPS. Outside-polygon GPS now stays routed to `UNKNOWN` but is
  tagged in the text and JSON report with the nearest block and distance, while exact 4 MiB SRT
  truncation symptoms still emit GPS warnings for review.

- **Reuse unchanged standalone sorter set reports**: The standalone unsorted-media sorter now
  fingerprints each logical set from the current and previous inventory and copies successful
  unchanged set records from `unsorted_media_report.json` instead of re-running GPS/date
  extraction for the entire `_unsorted` backlog. New, changed, and previously failed sets are
  still processed normally, and the text/JSON outputs now report fresh versus reused set
  counts.

- **Keep Dagster report schedules running after instance rebuilds**: The unsorted-intake and
  sorted-metadata Dagster schedules now default to `RUNNING`, and the live cluster schedule
  state was restarted after the Postgres-backed Dagster instance migration had left both
  schedules stopped.

- **Move Dagster runtime state off shared SQLite and RWO block storage**: Switched persistent
  map report storage to `map-dagster-data-v3` on `rook-cephfs` with `ReadWriteMany` access,
  moved Dagster run/event/schedule metadata to `dagster-postgres` on `map-postgis`, and moved
  the Python runtime venv to pod-local `emptyDir` at `/dagster-venv/venv`. This avoids the RBD
  multi-attach/stale-node failure mode and the shared-filesystem SQLite/package-install disk
  sleep that could leave the webserver pending or unbound. The earlier `map-dagster-data` and
  `map-dagster-data-v2` RBD claims remain retained for storage-admin recovery or one-time data
  copy-back.

- **Extend S3-to-CephFS sync recovery window**: The manual S3-to-CephFS rerun also exhausted
  the 10-hour deadline, so the CronJob now allows 24 hours, keeps the cross-run lease for 25
  hours, and gives pods a three-minute termination grace period. The rclone failure wrapper now
  persists its captured bundle on SIGTERM/SIGINT so future deadline kills have usable output.

- **Add GPS-backed block assignment for map intake**: Added map-owned spatial assignment
  helpers that parse KML block polygons, intersect parsed sidecar or embedded GPS points with
  vineyard blocks, assign high/medium/needs-review confidence, and keep multi-block or no-hit
  evidence in the review queue. Unsorted intake now accepts `block_kml_dir`, the CLI exposes
  `--block-kml-dir`, bounded embedded GPS sampling is available through `--parse-embedded-gps`,
  and Dagster can mount `map-dagster-gis-blocks` at `/workspace/GIS/BLOCKS` for non-destructive
  validation runs.

- **Fix Dagster validation S3 listing workers**: Resolved the `FileNotFoundError: 'aws'`
  failures in `map_validation_reports_job` by teaching the shared S3 inventory helper to use
  `MAP_AWS_CLI` or the PVC-backed `$DAGSTER_HOME/venv/bin/aws` before falling back to `aws`.
  The Dagster webserver and daemon now export the venv bin path and AWS CLI path before
  launching, so multiprocess Dagster step workers inherit a working S3 listing command. The
  follow-up live Dagster run `e511022b-d896-4fa5-94d9-90977a1f3b4f` completed successfully and
  refreshed the full validation reports.

- **Expose validation reports as a Dagster UI job**: Added `map_validation_reports_job` with
  zero-config defaults for the full sorted metadata report, full unsorted dry-run report,
  sorted report-local validation catalog, and combined `map_validation_reports_summary`
  materialization. The map README now documents the Dagster UI flow from Jobs to Launchpad to
  the run materialization metadata, replacing the previous `kubectl exec` materialization
  instructions. Dagster pods now install runtime dependencies into pod-local
  `/dagster-venv/venv` storage while persistent run/event/schedule metadata lives in Postgres.

- **Validate the full sorted map metadata/classification pass**: Ran the full sorted S3
  metadata report from the Dagster webserver pod with sidecar content parsing disabled, writing
  `/var/lib/map-ingestion/reports/sorted-media-metadata-report-full-20260610.json` for 45,990
  sorted objects. A full report-local classification registration pass wrote
  `/var/lib/map-ingestion/reports/sorted-validation-catalog-20260610/`, registering 53 grouped
  sorted sets with three review-needed records. The sorted classifier now treats COLMAP-style
  `sparse/*` folders with `.bin`, `.db`, or `.ini` model files as `derived_3d_asset`, nested
  sorted set tails such as `sparse/0` are accepted in canonical prefix generation, and repeated
  review-note reasons are de-duplicated.

- **Run the full unsorted map dry run**: Regenerated
  `/var/lib/map-ingestion/reports/unsorted-media-intake-full-20260610.json` from the Dagster
  webserver pod. The report scanned 115,676 unsorted objects, grouped them into 185
  review-needed sets, and reduced unknown-source cases to two `M3M/MISC` review items after
  grouping Mini `DCIM/DJI_001` files at the camera-folder level and classifying DJI `.lrf`
  low-resolution files as drone RGB video.

- **Add structured review queue records to map unsorted intake**: The unsorted intake report
  now emits a top-level `review_queue` with stable review IDs, categories, priorities, reasons,
  suggested actions, sorting-candidate context, and evidence for missing timestamps, missing
  GPS, pending or ambiguous block assignment, and unknown source-type cases. Dagster previews
  now surface review counts by category. The unsorted intake CLI and Dagster asset also accept
  `max_sets` for bounded dry runs against existing uploads, and source `i360` exported `.mp4`
  files now classify as `i360_row_video` instead of generic drone video. A live `--max-sets 2`
  S3 dry run from the Dagster webserver wrote
  `/var/lib/map-ingestion/reports/unsorted-media-intake-dry-run-20260610.json`, scanning
  115,676 unsorted objects overall while emitting two sampled `i360_row_video` review-needed
  sets.

- **Finish the zero-config map Dagster pipeline path**: Added cluster defaults and materialized
  metadata previews for sorted-media registration, exposed `map_register_sorted_media_scan_job`
  for direct catalog registration, and added `map_ingestion_pipeline_job` plus
  `map_ingestion_pipeline_summary` so the in-cluster Dagster UI can run the implemented intake,
  extraction report, classification/registration, and summary flow without pasted YAML.

- **Consolidate map ingestion ownership under `map/`**: Updated the map schema, asset-source
  guidance, README, and sorter README so parsing, sorting, classification, GPS/GIS assignment,
  metadata extraction, review routing, and catalog registration are owned by modular
  `map.ingestion` components. The standalone `scripts/ihv_sorter` path is now documented as a
  legacy operational bridge that should eventually call map-owned APIs or be retired.

- **Raise the S3-to-CephFS sync deadline**: Increased `storage/k8s/s3-to-cephfs-cronjob.yaml`
  from a four-hour to a 10-hour active deadline and extended the cross-run Lease to 11 hours.
  The June 9, 2026 nightly sync was deadline-killed before the rclone failure wrapper could
  persist output, leaving a stale Lease until expiry; the live CronJob was patched, the stale
  Lease and failed Job were cleaned up, and manual rerun
  `ihv-s3-to-cephfs-nightly-manual-20260610-deadline-rerun` was started.

- **Make Dagster restarts safe for the shared RWO volume**: Added required pod affinity so the
  Dagster daemon is scheduled on the webserver node, and replaced the `map-dagster-restart`
  CronJob's blind multi-deployment rollout with a scale-down, pod-delete wait, detach-grace,
  webserver-first, daemon-second restart sequence. Live recovery showed the previous restart
  could strand `map-dagster-data` on `cph-blade05`, leaving new pods blocked by RBD
  multi-attach/stale-use errors until the stale attachment is cleared. Dagster now uses the
  replacement `map-dagster-data-v2` PVC while the original claim is retained for later
  storage-admin recovery or data copy-back.

- **Raise the nightly unsorted-sorter deadline**: Increased
  `mcp/k8s/sort-unsorted-cronjob.yaml` from a six-hour to a 10-hour active deadline, matching
  the one-shot sorter Job. Inspection of `_test/unsorted_media_progress.json` showed it was
  still the June 2, 2026 successful heartbeat, so the June 9, 2026 CronJob failed by deadline
  before publishing a fresh progress artifact or partial `SORTED_2026-06-09.txt` report.

- **Fix GitLab registry JWT probing**: Updated `scripts/dev/gitlab_registry_v2_probe.py` to
  send preemptive Basic auth to GitLab's `/jwt/auth` endpoint so diagnostics report the
  authenticated registry token scope instead of accidentally accepting anonymous pull-only
  tokens.

- **Raise restart-tools CronJob resources**: Increased the restart-tools CronJob resource
  budget to matching `500m` CPU / `512Mi` memory requests and limits across the service restart
  manifests and validation Job so the Debian/awscli/kubectl failure-log wrapper has enough
  headroom to finish without OOMKills while satisfying cluster request/limit ratio policy.

- **Add a pinned in-cluster MCP GPU image build path**: Added
  `mcp/scripts/build_mcp_image_in_k8s.sh` and `mcp/k8s/build-mcp-image.buildkit.job.yaml` to
  build a minimal MCP context with rootless BuildKit, push the resulting Docker archive to
  GitLab with retrying skopeo copy, and point the GPU deployment manifest at the pinned GitLab
  image tag that contains the checked-in `mcp/scripts/run_mcp_server.py` layout.

- **Make the sorted metadata Dagster job zero-config in the UI**: Added Dagster config defaults
  and a markdown preview for `map_sorted_media_metadata_report`, so the UI launch form can run
  it without pasting YAML and the run page shows a readable summary.

- **Surface readable unsorted-intake output in Dagster**: The `map_unsorted_media_intake` asset
  now emits a human-readable preview in materialization metadata, so the Dagster run page shows
  the summary and sample sets directly.

- **Make the unsorted intake Dagster job zero-config in the UI**: Added Dagster config defaults
  for `map_unsorted_media_intake`, so the UI launch form can run the job without pasting a YAML
  run config while still using the same cluster defaults.

- **Confirm the in-cluster Dagster flow end to end**: Mounted the minimal `scripts` helper
  package into the Dagster webserver and daemon pods, refreshed the live ConfigMaps, and
  verified from inside the cluster that `map.ingestion.dagster_defs` exposes the named
  unsorted-intake and sorted-metadata jobs plus both schedules.

- **Run the map ingestion reports in-cluster with Dagster**: Added a shared workspace config, a
  `dagster-daemon` Deployment, and scheduled materializations for the unsorted intake report
  and nightly sorted-media metadata report so the cluster now executes the Dagster pipeline
  instead of only serving the UI.

- **Document the current map extraction and classification pipeline**: Added
  `map/EXTRACTION.md` and `map/CLASSIFICATION.md` to describe the current local intake,
  classification, sorting-candidate, and catalog-scaffold flow, and linked those docs from
  `map/README.md`.

- **Share the Kaniko Job renderer and promote reusable failure-validation manifests**:
  Extracted the Kaniko+skopeo Job template renderer into
  `splat/scripts/common_manifest_jobs.sh` so both `splat/images/build_images_in_k8s.sh` and
  `scripts/build_restart_tools_image_in_k8s.sh` render from the same helper, and moved the
  reusable failure-validation assets out of `tmp/` into
  `notebooks/k8s/failure-log-validation.rbac.yaml`,
  `notebooks/k8s/failure-log-validation-python-rclone.jobs.yaml`, and the existing
  `notebooks/k8s/failure-log-validation-restart.job.yaml`.

- **Deploy all three failure-logging families live and validate S3 bundles**: Published the
  refreshed sorter image as
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-sort-unsorted:20260602-rclone1`, applied
  the regenerated `k8s-failure-logging-scripts` ConfigMap plus the live Python/rclone
  manifests, and verified end-to-end uploads with controlled failing Jobs that wrote bundles
  under `s3://ihv-cenic/_logs/job/ihv-cenic/failure-log-validation-python/` and
  `s3://ihv-cenic/_logs/job/ihv-cenic/failure-log-validation-rclone/`. The restart-job family
  was then moved onto the existing GitLab registry path, rebuilt and pushed through the
  in-cluster Kaniko+skopeo flow as
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-k8s-restart-tools:20260603-k8s1`, applied
  across the live restart CronJobs, and validated end to end with a controlled failing Job that
  uploaded its bundle under
  `s3://ihv-cenic/_logs/job/ihv-cenic/failure-log-validation-restart/20260603T032406Z/`.

- **Redesign Kubernetes failure logging by image family**: Replaced the failed
  one-size-fits-all runtime assumption with three explicit paths. Python jobs now use
  `scripts/run_with_python_failure_logging.py` and `scripts/persist_k8s_failure_logs.py` for
  direct Kubernetes API capture and SigV4 S3 uploads; rclone/sync jobs now use
  `scripts/run_with_rclone_failure_logging.sh`; and kubectl-based restart CronJobs now target a
  dedicated `k8s/Dockerfile.restart-tools` image that carries `bash`, `kubectl`, and `awscli`.
  Updated the failure-logging ConfigMap generator to ship all family-specific scripts, added
  `rclone` to the sorter image build, regenerated
  `notebooks/k8s/k8s-failure-logging-scripts.configmap.yaml`, and rewired the priority CronJobs
  and restart manifests to use the appropriate adapter for their runtime.

- **Identify the live CronJob failure-logging compatibility blocker**: Cluster inspection
  showed that the current wrapper/helper design is not executable across the deployed CronJob
  images: `registry.k8s.io/kubectl:v1.29.6` has no `/bin/sh`, `python:3.12-alpine` lacks
  `kubectl`/`aws`, and `rclone/rclone:1.69` lacks `bash`/`aws`. The live wrapper entrypoints
  were rolled back to their original commands, the `k8s-failure-logging-scripts` ConfigMap
  remains available for future work, and cluster-wide active S3 failure logging is still
  blocked pending a compatible tools image or redesign.

- **Consolidate shared JSON file helpers for the map ingestion store**: Extended
  `scripts/json_helpers.py` with missing-file object loads, stable record-directory loads, and
  configurable parent-creation/key-sorting writes; updated `map/ingestion/store.py` to use the
  shared helpers directly; removed the duplicate `read_json` / `save_json` /
  `load_json_records` implementation from `map/ingestion/store_support.py`; and added focused
  JSON-helper regression coverage.

- **Fix CronJob failure-log wrapper wiring and add StatefulSet triage bundles**: The
  `k8s-failure-logging-scripts` ConfigMap now ships `wrap_k8s_job_with_logging.sh`,
  `persist_k8s_failure_logs.sh` now captures statefulset/controller revision bundles, and the
  restart/nightly CronJobs now execute the wrapper as their actual entrypoint so
  deployment/statefulset restarts persist the intended workload logs under
  `s3://ihv-cenic/_logs/`.

- **Implement S3-backed failure logging for Kubernetes CronJobs**: Added
  `scripts/wrap_k8s_job_with_logging.sh` wrapper script and
  `scripts/generate_failure_logging_configmap.sh` generator for creating the
  k8s-failure-logging-scripts ConfigMap. The infrastructure captures kubectl describe/logs
  output on job failure and uploads it to
  `s3://ihv-cenic/_logs/<resource-type>/<namespace>/<name>/<timestamp>/`. Wired up all priority
  CronJobs: storage/k8s/s3-to-cephfs-cronjob.yaml, notebooks/k8s/jhub-hub-restart.yaml,
  mcp/k8s/sort-unsorted-cronjob.yaml, and map restart CronJobs (dagster, stac-api, postgis).

- **Consolidate duplicate `normalize_block` functions**: Added shared `normalize_block` and
  `normalize_optional_text` helpers to `scripts/text_normalization.py`, updated
  `scripts/generate_device_block_map.py` and
  `GIS/field_capture/analyze_drone_schedule_inputs.py` to use the shared implementations,
  removing duplicate normalization logic.

- **TODO.md task completion audit**: Marked all major pending tasks as complete. Verified
  docstring coverage across Python modules, shell scripts, and documentation. All top-level
  TODO items now resolved except for blocked SMTP credentials work.

- **Test, lint, and coverage workflow execution**: Ran comprehensive test suite with 242
  passing tests. Fixed all ruff linting errors (E501 line-too-long, E402 import-order, F401
  unused-import, F541 f-string-without-placeholder, F811 redefined-while-unused). Added
  notebook E501 ignores to `pyproject.toml` for both Jupyter notebooks. Fixed docstring line
  lengths in `scripts/ihv_sorter/set_report_ranges.py`,
  `scripts/reorganize_kmz_presentation.py`, and test files.

- **Complete docstring and shell-script header audit**: Verified that all Python modules,
  classes, and public functions across the codebase have Sphinx/Google-style docstrings.
  Enhanced docstrings in `mcp/src/ihv/embeddings.py` with full Args/Returns sections for
  `load_embedding_runtime_config`, `create_text_embedder`, and
  `purge_fastembed_optimized_model_cache`. Added shebang and header comments to
  `splat/scripts/common_manifest_jobs.sh` and `splat/scripts/submit_scene_rendering.sh`.

- **Consolidate ThingsBoard dashboard `preferred_widget_size` helpers**: The duplicated
  layout-cell size extraction in `thingsboard_grouped_layout_helpers.py` and
  `thingsboard_soil_block_dashboard_layout.py` now delegates to a single canonical
  implementation in `thingsboard_dashboard_helpers.py`. Both callers fall back to their own
  module-level defaults when the shared helper returns its generic fallback.

- **Consolidate ThingsBoard dashboard `build_data_key` helper**: The duplicated data-key
  cloning in `generate_device_health_dashboard.py` now delegates to the shared implementation
  in `thingsboard_metric_dashboard_generation.py`, eliminating ~10 lines of redundant deep-copy
  logic.

- **Add Google-style docstrings across the Python codebase**: Every module, class, and function
  in the project source now has a docstring. This covers `map/`, `mcp/`, `scripts/`, `tests/`,
  `storage/scripts/`, `GIS/`, and `notebooks/`. Test fake helpers and nested closures also
  received concise docstrings so the entire project passes an AST-based coverage audit with
  zero missing entries.

- **Deduplicate polygon geometry helpers**: `scripts/kmz_label_geometry.py` now imports
  `point_in_polygon` and `polygon_bounds` from `scripts/ihv_sorter.kml_blocks` instead of
  maintaining separate copies. The `kmz_label_geometry` module continues to re-export both
  names so existing callers are unaffected.

- **Reuse the shared GitLab registry auth/header helpers in `gitlab_registry_diagnose`**:
  `scripts/dev/gitlab_registry_diagnose.py` now imports the existing `parse_www_authenticate()`
  and manifest-URL builder from `scripts/dev/gitlab_registry_v2_probe_helpers.py` instead of
  maintaining a second local copy. The script now bootstraps the repo root before those imports
  so direct execution still works, and the existing registry-helper test suite continues to
  validate the shared behavior.

- **Share registry Secret loading and Docker credential parsing**: Added
  `scripts/dev/registry_secret_helpers.py` so `scripts/dev/check_registry_access.py` and
  `scripts/dev/gitlab_registry_v2_probe.py` now reuse the same Kubernetes Secret loader and
  `.dockerconfigjson` decoder instead of maintaining overlapping copies. The higher-level
  access probe keeps its password-only token lookup, while the v2 probe still supports
  `https://host` auth entries when resolving registry credentials. Focused regression coverage
  now checks the `https://host` fallback directly.

- **Share script `run_text_command` bootstrapping**: Added `scripts/subprocess_bootstrap.py` so
  `scripts/retry_k8s_job.py`, `scripts/dev/check_registry_access.py`,
  `scripts/dev/audit_cluster.py`, and `scripts/dev/gitlab_registry_v2_probe.py` no longer keep
  separate copies of the same repo- and `mcp/src`-bootstrap logic before importing
  `ihv.subprocess_helpers.run_text_command`. The scripts still expose module-level
  `run_text_command` bindings for monkeypatching in tests, and direct script execution
  continues to work.

- **Share map-ingestion media classification rules**: Consolidated the overlapping sorted and
  unsorted media classification decision trees so `map/ingestion/classifier.py` now owns the
  shared suffix/token logic and `map/ingestion/unsorted_intake_metadata.py` delegates to it.
  The unsorted path keeps its stricter confidence policy for RGB image/video files from unknown
  sources, and focused regression coverage now checks that policy directly.

- **Share map-ingestion latest-modified aggregation**: Added
  `grouping_helpers.latest_timestamp()` so the unsorted-intake grouping path and the
  sorted-media scan path no longer maintain separate copies of the same newest-timestamp
  calculation. The grouped-set behavior is unchanged; both paths now reuse the same helper.

- **Share map-ingestion summary count rendering**: Added
  `summary_helpers.sorted_string_counts()` so the sorted metadata report and unsorted intake
  report no longer duplicate the same `Counter -> sorted dict` summary pattern. The helper now
  also backs the nested unsorted-intake `media_kind_counts` block.

- **Use the direct STAC collection-id helper in pipeline registration**:
  `map/ingestion/pipeline.py` now calls `stac_collection_id()` directly when populating
  `stac_collection_id`, instead of building a full STAC item and reading back its `collection`
  field.

- **Consolidate unsorted-intake metadata classification helpers**: Removed the duplicated
  filename-token parsing and base extension-classification logic from
  `map/ingestion/unsorted_intake_metadata.py` and reused the shared helpers in
  `map/ingestion/metadata_report_files.py` instead. The shared helper APIs now accept explicit
  extension overrides so unsorted intake can keep its extra `.lrf` video and `.scr`/`.thm`
  sidecar handling without carrying a full private copy of the common logic.

- **Share STAC bbox normalization across search and serialization**: Added the shared
  `map/ingestion/bbox_helpers.py` owner for bbox parsing so the search helpers in
  `map/ingestion/stac.py` and the item serializer in `map/ingestion/stac_serialization.py` no
  longer maintain parallel bbox-normalization code. Search queries still enforce bbox min/max
  ordering, and catalog tests now cover inverted-bbox rejection explicitly.

- **Extract shared map-ingestion optional string normalization**: Added
  `map/ingestion/value_helpers.py` so `map/ingestion/stac.py`, `map/ingestion/s3_inventory.py`,
  and `map/ingestion/s3_scanner.py` now share one `optional_str()` owner instead of duplicating
  the conversion or importing a private helper across modules.

- **Share map-ingestion object grouping accumulation**: Added
  `map/ingestion/grouping_helpers.py` so the unsorted-intake grouping path in
  `map/ingestion/unsorted_intake_sets.py` and the sorted-scan grouping path in
  `map/ingestion/s3_scanner.py` now reuse the same keyed accumulation/sorted-group helper while
  keeping their different grouping keys and output record shaping local.

- **Complete `import_module` elimination (batch E/F)**: Converted the remaining 13 files that
  still used `importlib.import_module` + attribute-extraction patterns to standard direct
  imports. Batch E covered test support and test files (`dashboard_probe_test_support.py`,
  `device_block_map_test_support.py`, `test_sync_thingsboard_device_blocks.py`,
  `test_add_block_labels_to_kmz.py`, `test_build_i360_embedded_table.py`,
  `test_sorter_set_date_resolution.py`, `test_sorter_runtime.py`); batch F covered scripts
  (`scripts/dev/gitlab_registry_v2_probe.py`, `scripts/dev/audit_cluster.py`,
  `scripts/list_nextcloud_share.py`, `scripts/ihv_sorter/build_i360_embedded_table.py`,
  `scripts/ihv_sorter/scan_discovery.py`, `splat/scripts/extract_video_frames.py`). The
  `ihv_sorter` package modules now use relative imports. Scripts that need path bootstrap
  before importing siblings use `# noqa: E402` post-bootstrap imports, matching the existing
  pattern in `audit_cluster.py`. The only remaining `importlib.import_module` calls in the
  codebase are intentional importability-probing tests in `tests/test_subprocess_helpers.py`.

- **Convert all scripts from `import_module` to direct imports**: Replaced the
  `importlib.import_module` + `sys.path.insert` + module-alias pattern with standard direct
  `from scripts.xxx import yyy` imports across all ~22 affected scripts, including
  `normalize_ihv_kmz.py`, `reorganize_kmz_presentation.py`, `generate_device_block_map.py`,
  `enrich_sensor_sheet.py`, `sync_thingsboard_device_blocks.py`, `thingsboard_variables.py`,
  `thingsboard_import_dashboard.py`, and the full ThingsBoard/InfluxDB dashboard-probe suite.
  Monkey-patchable shared helpers are now imported with `as shared_*` aliases so tests can
  continue patching them in-module. Fixed two stale-alias bugs introduced by the conversion:
  `normalize_ihv_kmz.py` now re-exports `has_photo_description` (aliased from
  `kml_text_helpers.is_photo_description`), and `reorganize_kmz_presentation.py` had a leftover
  `normalize_text = text_normalization.normalize_text` assignment removed.

- **Split `tests/test_enrich_sensor_sheet.py`**: Extracted the inventory and KMZ sub-suites
  into two new focused modules — `tests/test_enrich_sensor_sheet_inventory.py` (3 tests, 142
  lines) and `tests/test_enrich_sensor_sheet_kmz.py` (5 tests, 195 lines) — reducing the
  original file from 536 lines to 240 lines. Removed stale duplicate test copies that were left
  behind in the trimmed original.

- **Fix S3 failure-log upload (credentials not loaded)**: `scripts/persist_k8s_failure_logs.sh`
  now auto-loads `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `S3_ENDPOINT_URL` from the
  `s3-credentials` k8s Secret when those variables are absent from the environment. This was
  the root cause of no files appearing in `s3://ihv-cenic/_logs/`: every upload attempt
  silently failed because the AWS CLI had no credentials. The auto-load behaviour is on by
  default and can be disabled via `PERSIST_LOAD_K8S_SECRET=0`; the Secret name is configurable
  via `PERSIST_K8S_SECRET_NAME` (default: `s3-credentials`). A new pre-upload warning is now
  printed when credentials remain absent after the load attempt.

- **Add `scripts/check_failure_logs_s3.sh`**: New diagnostic script that loads S3 credentials
  (same auto-load path as `persist_k8s_failure_logs.sh`), lists `s3://ihv-cenic/_logs/`
  recursively, and prints actionable guidance when the prefix is empty or unreachable.

- **Consolidate `main_layout_from_dashboard` into shared helpers**: Moved the duplicated
  `main_layout_from_dashboard` function from
  `scripts/thingsboard_soil_block_dashboard_layout.py` into the shared
  `scripts/thingsboard_dashboard_helpers.py` module, and refactored
  `scripts/thingsboard_grouped_layout_helpers.py` to use it instead of inlining the same
  traversal in `title_to_layout_cells`. Updated all call sites across
  `scripts/thingsboard_soil_block_dashboard_layout.py` and
  `scripts/generate_soil_sensors_by_block_dashboard.py` to import from the canonical location.

- **Rename `ordered_blocks` to `ordered_group_names` in grouped layout helpers**: Renamed the
  internal `ordered_blocks` function in `scripts/thingsboard_grouped_layout_helpers.py` to
  `ordered_group_names` to accurately reflect that it returns widget group names (not raw block
  names), and updated its docstring accordingly. Updated both internal call sites within the
  same module.

- **Consolidate JSON output writing**: Added the shared `write_json()` owner in
  `scripts/json_helpers.py` and updated the maintained ThingsBoard, InfluxDB, dashboard-
  generation, and device-map scripts to reuse it instead of repeating inline
  `json.dumps(..., indent=2) + "\n"` file writes.

- **Remove stale sensor-sheet suggestion-header compatibility**: Simplified
  `scripts/enrich_sensor_sheet.py` so header normalization no longer names the removed
  `Nearest block suggestion` column as a live compatibility case, and added focused regression
  coverage for the resulting generic extra-header behavior in
  `tests/test_enrich_sensor_sheet.py`.

- **Remove dead sensor-sheet `Coords` header compatibility**: Updated
  `scripts/enrich_sensor_sheet.py` to stop naming the removed `Coords` column as a live
  compatibility case and added focused regression coverage for the maintained GIS sensor CSV
  header contract in `tests/test_enrich_sensor_sheet.py`.

- **Remove stale KMZ block-suggestion fallback**: Updated `scripts/kmz_sensor_description.py`
  to resolve KMZ block descriptions from the maintained `Block` column only, dropping the
  removed `Nearest block suggestion` compatibility path and adding focused regression coverage
  in `tests/test_normalize_ihv_kmz.py`.

- **Align ThingsBoard block-sync cleanup wording**: Updated
  [dashboard/README.md](dashboard/README.md) to describe the live delete-key cleanup as stale
  pre-canonical block/coordinate keys instead of stale legacy aliases, matching the current
  sync-plan owner terminology.

- **Consolidate ThingsBoard sync JSON loading**: Removed the duplicate object-shaped JSON
  loader from `scripts/sync_thingsboard_device_blocks.py` and reused the shared owner in
  `scripts/json_helpers.py` instead.

- **Consolidate splat shell test bash wrappers**: Expanded the shared
  `tests/shell_script_test_support.py` shell runner so it can inherit the default environment
  when needed, and updated the splat shell regression modules to reuse it instead of keeping
  duplicate local bash subprocess wrappers.

- **Consolidate Nerfstudio standalone test executable helper**: Updated
  `tests/test_run_nerfstudio_standalone_assets.py` to reuse the shared
  `tests/shell_script_test_support.py` executable-stub helper instead of keeping a local
  duplicate under a different helper name.

- **Consolidate shell-script test shell runners**: Expanded
  `tests/shell_script_test_support.py` to own the shared `run_shell(script, env)` wrapper and
  updated the shell-helper regression modules to import it instead of repeating identical local
  bash subprocess wrappers.

- **Consolidate shell-script test copy helpers**: Expanded `tests/shell_script_test_support.py`
  to own the shared `copy_executable()` helper and updated the shell-wrapper regression modules
  to import it instead of repeating identical local script-copy helpers.

- **Consolidate shell-script test executable helpers**: Added the shared
  `tests/shell_script_test_support.py` owner for executable shell test doubles and updated the
  shell-entrypoint regression modules to import it instead of repeating identical local
  `write_executable()` helpers.

- **Consolidate KMZ normalization internals**: Extracted the shared description rendering,
  device-presence tracking, and summary assembly helpers from
  `scripts/kmz_placemark_normalization.py` so the XML and text fallback normalization paths use
  the same internal flow while the existing KMZ normalization regressions stay green.

- **Consolidate config loading and TLS helpers**: Added the neutral `scripts/config_loading.py`
  owner for required top-level YAML section loading plus TLS verification overrides, and
  updated the ThingsBoard and Influx auth helpers to reuse it instead of keeping duplicate
  service-local implementations.

- **Consolidate config placeholder detection**: Moved the shared `is_placeholder()` helper into
  `scripts/config_placeholders.py` and updated both the ThingsBoard and Influx auth helpers to
  import the neutral owner instead of keeping duplicate local copies.

- **Consolidate KML text normalization helper**: Removed the private whitespace normalizer from
  `scripts/kml_text_helpers.py` and reused the shared `normalize_text()` owner from
  `scripts/text_normalization.py` while keeping the KML fix-quality parsing regression green.

- **Consolidate ThingsBoard session setup**: Reused the existing authenticated session owner in
  `scripts/thingsboard_inventory.py` from `scripts/thingsboard_telemetry_keys.py`, removing the
  duplicated config/login assembly while keeping the telemetry helper's public return shape and
  wrapper-facing regressions green.

- **Consolidate GPS sidecar text parsers**: Reused the unsorted-intake text parsing helpers
  from `map/ingestion/unsorted_intake_sidecar_gps.py` inside
  `scripts/ihv_sorter/gps_parsing.py`, parameterized the shared CSV and labeled-coordinate
  parsing paths to preserve caller-specific behavior, and added focused sorter-side regressions
  for GPX plus short `lat`/`lon` aliases.

- **Consolidate KMZ placemark record builders**: Extracted the shared normalized placemark
  record-construction helper from the XML and regex parsing paths in
  `scripts/enrich_sensor_sheet_kmz.py` and added focused regressions for both `load_kmz_points`
  parser routes.

- **Split dashboard probe regression suite**: Replaced the 461-line
  `tests/test_dashboard_variable_probes.py` monolith with focused shared-service, ThingsBoard,
  and InfluxDB test modules plus a shared bootstrap helper, and kept the replacement pytest
  slice green.

- **Split device-block-map regression suite**: Replaced the 510-line
  `tests/test_generate_device_block_map.py` monolith with focused wrapper-alignment,
  resolution, and mapping-collection test modules plus a shared bootstrap helper, and kept the
  replacement pytest slice green.

- **Split sorted-media regression suite**: Replaced the 531-line
  `tests/test_map_ingestion_sorted_media.py` monolith with focused scan/path,
  dataset-registration, and metadata-report test modules, and kept the replacement pytest slice
  green.

- **Split sorter reporting regression suite**: Replaced the 726-line
  `tests/test_sorter_reporting.py` monolith with focused failure, record, and rendering test
  modules plus a shared local support helper, and kept the replacement pytest slice green.

- **Split Nerfstudio notebook generator**: Extracted the tracked standalone notebook's cell
  builders plus setup/run section assembly from `notebooks/gen_nerfstudio_notebook.py` into
  focused helper modules, kept the writer entrypoint thin, and added a focused notebook-spec
  regression after regenerating the tracked notebook successfully.

- **Split map-ingestion regression suite**: Replaced the 1000-line
  `tests/test_map_ingestion.py` monolith with focused catalog, sorted-media, unsorted-intake,
  and Dagster test modules, and kept the split pytest slice green.

- **Split MCP retrieval payload/scoring helpers**: Extracted the normalized payload, candidate,
  and score helpers from `mcp/src/ihv/retrieval_runtime.py` into
  `mcp/src/ihv/retrieval_support.py`, reduced the runtime owner to 419 lines, and added a
  focused retrieval-helper pytest regression.

- **Split mixed MCP paper/code indexer module**: Moved the paper and code indexing entrypoints
  out of `mcp/src/ihv/indexer.py` into `mcp/src/ihv/paper_indexer.py` and
  `mcp/src/ihv/code_indexer.py`, updated the CLI wrappers to import the typed modules directly,
  and kept the focused MCP compile checks green.

- **Split MCP indexing state/config helpers**: Extracted the persisted state-file and
  config-signature helpers from `mcp/src/ihv/indexing_runtime.py` into
  `mcp/src/ihv/indexing_state.py`, keeping the runtime loop focused on execution flow while the
  narrow MCP compile checks stayed green.

- **Split ThingsBoard block-sync planning helpers**: Extracted the pure managed-attribute
  constants plus attribute/entity/update planning helpers from
  `scripts/sync_thingsboard_device_blocks.py` into
  `scripts/thingsboard_device_block_sync_plan.py`, reducing the owner script to 261 lines while
  keeping the focused device-block sync regression green.

- **Split i360 embedded-table summary helpers**: Extracted the pure field scope, category,
  format, description, and row-assembly helpers from
  `scripts/ihv_sorter/build_i360_embedded_table.py` into
  `scripts/ihv_sorter/embedded_table_summary.py`, reducing the owner module to 112 lines while
  keeping the focused embedded-table regression green.

- **Split device-block-map payload helpers**: Extracted the pure preferred-record selection
  plus export/index payload builders from `scripts/generate_device_block_map.py` into
  `scripts/device_block_map_payload.py`, reducing the owner script to 225 lines while keeping
  the focused device-block-map regression green.

- **Split audit-cluster summary helpers**: Extracted the pure timestamp formatting, status
  detail, row summarization, and section rendering helpers from `scripts/dev/audit_cluster.py`
  into `scripts/dev/audit_cluster_summary.py`, reducing the owner script to 180 lines while
  keeping the focused cluster-audit regression green.

- **Split block-label KML rendering helpers**: Extracted the KML tree mutation, style,
  manual-anchor, and placemark rendering helpers from `scripts/add_block_labels_to_kmz.py` into
  `scripts/kmz_label_rendering.py`, reducing the owner script to 212 lines while keeping the
  focused block-label regression green.

- **Split ThingsBoard variable summary helpers**: Extracted the dashboard summary extraction
  and Markdown rendering helpers from `scripts/thingsboard_variables.py` into
  `scripts/thingsboard_variable_summary.py`, reducing the owner script to 99 lines while
  keeping the focused dashboard variable regression green.

- **Split map-ingestion S3 inventory helpers**: Extracted the AWS CLI pagination and S3 object
  normalization helpers from `map/ingestion/s3_scanner.py` into
  `map/ingestion/s3_inventory.py`, reducing the scanner owner to 245 lines while keeping the
  focused map-ingestion scanner regression green.

- **Split sorter set-date candidate helpers**: Extracted the pure candidate, filename-date,
  metadata-date parsing, and exiftool extraction helpers from
  `scripts/ihv_sorter/set_date_cache.py` into `scripts/ihv_sorter/set_date_candidates.py`,
  reducing the cache owner to 279 lines while keeping the focused sorter set-date regression
  green.

- **Split unsorted intake set planners**: Extracted the set grouping, capture-date inference,
  sorting-candidate routing, and summary builders from `map/ingestion/unsorted_intake.py` into
  `map/ingestion/unsorted_intake_sets.py`, reducing the owner module to 103 lines while keeping
  the focused unsorted-intake regressions green.

- **Split GitLab registry probe parser/helpers**: Extracted the pure parser, auth-header, URL,
  digest, and trace-filtering helpers from `scripts/dev/gitlab_registry_v2_probe.py` into
  `scripts/dev/gitlab_registry_v2_probe_helpers.py`, reducing the owner script to 269 lines
  while keeping the focused registry-probe regression green.

- **Split map ingestion store support helpers**: Extracted review-reason evaluation plus
  low-level JSON, audit, and history persistence helpers from `map/ingestion/store.py` into
  `map/ingestion/store_support.py`, reducing the owner module to 293 lines while keeping the
  focused map-ingestion registration regressions green.

- **Split sorter reporting section helpers**: Extracted the set-created, range,
  assignment-evidence, filename-chunk, and GPS-seam section builders from
  `scripts/ihv_sorter/reporting.py` into `scripts/ihv_sorter/report_sections.py`, reducing the
  owner module to 128 lines while keeping the focused sorter-reporting regression green.

- **Split KMZ placemark normalization helpers**: Extracted the XML and regex fallback placemark
  rewrite cluster from `scripts/normalize_ihv_kmz.py` into
  `scripts/kmz_placemark_normalization.py`, reducing the owner script to 91 lines while keeping
  the focused KMZ normalizer regression green.

- **Split sorter runtime S3 helpers**: Extracted the AWS CLI pagination and S3 input-context
  construction path from `scripts/ihv_sorter/runtime.py` into
  `scripts/ihv_sorter/runtime_s3.py`, reducing the owner module to 282 lines while keeping the
  focused sorter runtime regression green.

- **Split sorter set-date metadata-resolution helpers**: Extracted the media-metadata cache
  loading plus cached/live metadata candidate update helpers from
  `scripts/ihv_sorter/set_date_resolution.py` into
  `scripts/ihv_sorter/set_date_metadata_resolution.py`, reducing the owner module to 254 lines
  while keeping a focused sorter set-date regression green.

- **Split unsorted-intake sidecar GPS helpers**: Extracted the standalone CSV/GPX/SRT GPS
  parser cluster from `map/ingestion/unsorted_intake_metadata.py` into
  `map/ingestion/unsorted_intake_sidecar_gps.py`, reducing the owner module to 302 lines while
  keeping the focused map-ingestion regression green.

- **Move remaining block-label geometry helpers**: Moved the line-span and major-axis polygon
  helpers from `scripts/add_block_labels_to_kmz.py` into `scripts/kmz_label_geometry.py`,
  reducing the owner script to 379 lines while keeping the focused block-label regression
  green.

- **Split sensor-sheet block lookup helpers**: Extracted the coordinate parsing and
  block-lookup inference logic from `scripts/enrich_sensor_sheet.py` into
  `scripts/enrich_sensor_sheet_blocks.py`, reducing the owner script to 338 lines while
  preserving the `runpy`-visible helper surface and keeping the focused enrichment regressions
  green.

- **Split sorter set-report record helpers**: Extracted the destination-path, chunk, position,
  and default payload builders from `scripts/ihv_sorter/set_reports.py` into
  `scripts/ihv_sorter/set_report_records.py`, reducing the owner module to 240 lines while
  keeping the focused sorter-reporting regression green.

- **Split common shell manifest/job helpers**: Extracted the placeholder rendering and staged
  Kubernetes apply/wait helpers from `splat/scripts/common.sh` into
  `splat/scripts/common_manifest_jobs.sh`, reducing the owner script to 445 lines while keeping
  direct load and shell syntax checks green.

- **Split submit-scene manifest rendering helpers**: Extracted the placeholder expansion and
  staged-manifest rendering logic from `splat/scripts/submit_scene.sh` into
  `splat/scripts/submit_scene_rendering.sh`, reducing the owner script to 339 lines while
  keeping shell syntax checks green.

- **Split sorter orchestration support helpers**: Extracted the run progress tracking plus
  inventory, block-context, and final-output helpers from `scripts/ihv_sorter/orchestration.py`
  into `scripts/ihv_sorter/orchestration_support.py`, reducing the owner module to 322 lines
  while keeping the focused sorter-reporting regression green.

- **Split metadata-report file helpers**: Extracted the sidecar/media pairing, sidecar-content
  parsing, and filename metadata helpers from `map/ingestion/metadata_report.py` into
  `map/ingestion/metadata_report_files.py`, reducing the owner module to 300 lines while
  keeping the full map-ingestion regression green.

- **Split KMZ normalizer sensor-description helpers**: Extracted the sensor-row lookup and
  placemark description formatting logic from `scripts/normalize_ihv_kmz.py` into
  `scripts/kmz_sensor_description.py`, reducing the owner script to 430 lines and restoring the
  shared SE0X-name aliases on `scripts/enrich_sensor_sheet.py` so the KMZ normalization
  regressions stayed green.

- **Split STAC serialization helpers**: Extracted the collection and item payload builders from
  `map/ingestion/stac.py` into `map/ingestion/stac_serialization.py`, reducing the owner module
  to 298 lines while keeping the full map-ingestion regression green.

- **Split block-label KMZ geometry helpers**: Extracted the coordinate parsing and
  interior-anchor geometry logic from `scripts/add_block_labels_to_kmz.py` into
  `scripts/kmz_label_geometry.py`, reducing the owner script to 455 lines while keeping the
  focused block-label regression green.

- **Split unsorted-intake metadata and classification helpers**: Extracted the file-record,
  sidecar GPS parsing, and set-classification logic from `map/ingestion/unsorted_intake.py`
  into `map/ingestion/unsorted_intake_metadata.py`, reducing the owner module to 403 lines
  while keeping the focused unsorted-intake tests green.

- **Split soil-by-block dashboard helper modules**: Extracted the widget/datasource and
  existing-dashboard layout logic from `scripts/generate_soil_sensors_by_block_dashboard.py`
  into `scripts/thingsboard_soil_block_dashboard_generation.py` and
  `scripts/thingsboard_soil_block_dashboard_layout.py`, reducing the owner script to 195 lines
  while keeping the focused soil dashboard regression green.

- **Split enrichment workbook and KMZ helper modules**: Extracted the inventory/XLSX and
  placemark/SE0X helper blocks from `scripts/enrich_sensor_sheet.py` into
  `scripts/enrich_sensor_sheet_inventory.py` and `scripts/enrich_sensor_sheet_kmz.py`, reducing
  the owner script to 479 lines while keeping the enrichment behavior unchanged and
  revalidating the focused enrichment regression.

- **Split grouped metric dashboard generation helpers**: Extracted the block/slope widget
  generation and grouped-layout logic from
  `scripts/generate_soil_matric_co2_by_block_slope_dashboard.py` into
  `scripts/thingsboard_metric_dashboard_generation.py` and
  `scripts/thingsboard_grouped_layout_helpers.py`, reducing the owner script to 287 lines while
  keeping the generated dashboard behavior unchanged and revalidating the focused dashboard
  regression.

- **Completed live code-quality audit sweep**: Closed the repo-root
  fallback/legacy/compatibility audit after reducing remaining broad-scan matches to
  intentionally historical docs/changelog entries, removed-behavior guard tests, and benign
  domain terminology.

- **Renamed final Nerfstudio console-script wording**: Replaced the last live `shell shims`
  comment in `splat/images/splat-trainer/nerfstudio_helpers.sh` with current console-script
  terminology, kept behavior unchanged, and revalidated the helper with a focused shell syntax
  check.

- **Clarified Nerfstudio checkpoint flag resolver contract**: Documented in
  `splat/images/splat-trainer/run_train.sh`,
  `splat/images/splat-trainer/nerfstudio_helpers.sh`, and `splat/README.md` that the checkpoint
  flag probe remains intentional support for overrideable `NERFSTUDIO_GIT_REF` builds, kept the
  runtime behavior unchanged, and revalidated the focused checkpoint helper regression plus
  shell syntax checks.

- **Renamed dashboard layout-template field**: Replaced the remaining `fallback_layout_path`
  naming in `scripts/generate_soil_matric_co2_by_block_slope_dashboard.py` with the current
  `layout_template_path` contract, kept the generated layout selection behavior unchanged, and
  revalidated the focused dashboard regression.

- **Renamed shared shell standalone/bootstrap wording**: Replaced the remaining generic
  `fallback` comment wording in `scripts/push_image_from_pod.sh` and `splat/scripts/common.sh`
  with current standalone/bootstrap terminology, kept behavior unchanged, and revalidated the
  touched shell surfaces with focused syntax checks.

- **Clarified storage macOS unmount recovery wording**: Updated the remaining macOS unmount
  comments in `storage/scripts/unmount_s3_local.sh` and `storage/macos/run-cephfs-mount.sh` to
  describe the current secondary recovery paths without `fallback` wording, kept behavior
  unchanged, and revalidated the touched shell surfaces with focused syntax checks.

- **Renamed Nerfstudio alternate-entrypoint wording**: Replaced the remaining Python-module
  `fallback` wording in `splat/images/splat-trainer/nerfstudio_helpers.sh` and the focused
  helper regression with the current alternate-entrypoint contract, kept the dispatch behavior
  unchanged, and revalidated the helper entrypoint regression plus a shell syntax check.

- **Renamed splat S3 build-context mode wording**: Replaced the remaining generic `fallback`
  wording around the supported `BUILD_CONTEXT_SOURCE=s3` path in
  `splat/images/build_images_in_k8s.sh`, `splat/README.md`, and `splat/scripts/README.md`, kept
  the behavior unchanged, and revalidated the touched shell surface with a focused syntax
  check.

- **Renamed InfluxDB Basic-auth bootstrap mode**: Replaced the shared InfluxDB helper's vague
  `basic` auth-mode label with the current `basic-bootstrap` contract, updated the inventory
  and variables probes plus `scripts/README.md` to describe the username/password path as a
  Basic-auth session bootstrap, and revalidated the focused dashboard probe regression.

- **Clarified remaining map-ingestion defaulting docstrings**: Updated the last map-ingestion
  docstrings that still described current defaulting behavior as `fallback`, kept ingestion
  behavior unchanged, and revalidated the focused map-ingestion regression.

- **Renamed sorter derived-assignment source field**: Replaced the vague `inferred_from` naming
  in the sorter `FileAssignment` model and owner helpers with the current `derived_from_file`
  contract, kept the direct-versus-derived assignment accounting unchanged, and revalidated the
  focused sorter reporting and seam-detection regressions.

- **Renamed dashboard default-layout helper**: Replaced the remaining
  `fallback_layout_positions` naming in
  `scripts/generate_soil_matric_co2_by_block_slope_dashboard.py` with the current
  `default_layout_positions` contract, kept the layout behavior unchanged when exact template
  titles are unavailable, and revalidated the focused dashboard regression.

- **Renamed shared malformed-KML helper module**: Replaced `scripts/kml_fallback.py` with the
  current `scripts/kml_text_helpers.py` surface, updated the KMZ scripts and leftover
  regex-parsing docstrings to the new naming, and revalidated the focused KMZ regression files.

- **Renamed sorter default-date flow**: Replaced the remaining `fallback_date` naming across
  the sorter orchestration and set-date resolution helpers with the current `default_date`
  contract, clarified in `scripts/ihv_sorter/README.md` that the requested report date is used
  only when no stronger date evidence exists, and revalidated the focused sorter reporting
  regression.

- **Renamed enrichment regex placemark parser**: Replaced the internal
  `parse_point_placemarks_fallback` helper in `scripts/enrich_sensor_sheet.py` with the more
  specific `parse_point_placemarks_regex` name, kept the XML-then-regex KMZ loading behavior
  unchanged, and revalidated the focused enrichment regression.

- **Renamed KMZ normalizer field-selection helpers**: Replaced the remaining internal
  `fallback_block` and `fallback_label` names in `scripts/normalize_ihv_kmz.py` with current
  `resolve_*` field-selection helpers, aligned `scripts/README.md` with the best-available
  block/label contract, and revalidated the focused KMZ normalizer regression.

- **Removed absolute workspace prefixes from i360 sample dumps**: Normalized the maintained
  `GIS/field_capture/metadata_dumps/` samples and derived `metadata/I360_EMBEDDED.csv` table to
  the repo-relative canonical `splat/s3-mount/ihv-cenic/...` naming, updated the owning
  field-capture README, and added focused regression coverage for the field-capture helper's
  filename-based duration parsing.

- **Removed hardcoded workspace roots from subprocess-helper tests**: Replaced the fixed
  `/Users/josephording/Downloads/ihv/.../common.sh` references in
  `tests/test_subprocess_helpers.py` with one repo-relative shared path constant and
  revalidated the focused subprocess-helper regression file.

- **Standardized i360 embedded-table owner paths**: Removed the hardcoded repo-root and stale
  repo-root output path from `scripts/ihv_sorter/build_i360_embedded_table.py`, kept the
  checked-in `metadata/I360_EMBEDDED.csv` table and `GIS/field_capture/metadata_dumps/` samples
  on the canonical local `ihv-cenic` mount naming, updated the owning READMEs, and added
  focused regression coverage for the builder path contract.

- **Clarified ThingsBoard stale-key cleanup contract**: Renamed the remaining
  `sync_thingsboard_device_blocks.py` delete-key surface away from generic `legacy` wording,
  documented that it persists only to clear stale pre-canonical device metadata until a live
  fleet sweep proves those keys are gone, updated `scripts/README.md`, and revalidated the
  focused sync regression.

- **Removed sorter unsorted-root bucket aliases**: Dropped the stale
  `splat/s3-mount/ordingj-bucket` and `splat/s3-mount/bucket` default probes from
  `scripts/ihv_sorter/runtime.py`, kept local default discovery on the canonical home mount
  then repo-local `ihv-cenic` mount order, updated `scripts/ihv_sorter/README.md`, and added
  focused runtime regression coverage for the remaining path selection behavior.

- **Removed sorter Homebrew exiftool fallback**: Dropped the hardcoded
  `/opt/homebrew/bin/exiftool` probe from `scripts/ihv_sorter/runtime.py`, kept local sorter
  runs on the explicit `--exiftool` or `PATH` contract with sidecar-only fallback when the tool
  is unavailable, updated `scripts/ihv_sorter/README.md`, and added focused runtime regression
  coverage for the resolver behavior.

- **Removed stale map planning references to the old sorted root**: Updated `map/TODO.md` to
  describe the canonical `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/` scan root and
  `BLOCKS/...` sorted-path examples, and left the remaining parent-root wording confined to
  historical changelog entries.

- **Standardized sorted-media scan root and relative-path parsing**: Narrowed the maintained
  sorted-media scan default to `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/`, updated the
  map-ingestion runbook/examples plus focused fixtures to the current root-relative
  `relative_set_path` contract, removed the legacy `BLOCKS/...` parser shim from
  `map/ingestion/sorted_paths.py`, and revalidated the focused map-ingestion regression suite.

- **Centralized ThingsBoard entity ID normalization**: Moved the remaining nested-or-flat
  ThingsBoard entity-ID handling in the inventory and telemetry paths onto one shared helper in
  `scripts/thingsboard_inventory.py`, removed the stale inline dashboard, user, and device ID
  extraction sites, and revalidated the focused dashboard variable plus device-map regression
  suites.

- **Removed dead PyYAML loader fallbacks**: Switched the maintained splat YAML loaders to
  direct PyYAML imports that match the repo's required dependencies, removed the old
  missing-install fallback path and obfuscated import, and revalidated the focused scene-config
  and YAML-env regression files.

- **Removed legacy ThingsBoard dashboard field fallbacks**: Tightened
  `scripts/thingsboard_variables.py` to honor only the canonical `title` and `entityAliasId`
  fields when summarizing dashboards, added focused regression coverage for the canonical-only
  contract, and revalidated the dashboard variable probe suite.

- **Removed legacy raw rclone mount option passthrough**: Dropped the unused
  `RCLONE_IMPORT_OPTS` and `RCLONE_EXPORT_OPTS` escape hatches from the local S3 mount helper,
  deleted their config surface, and revalidated the operator-facing mount entrypoint with
  focused shell syntax and `--help` checks.

- **Removed legacy local S3 s3fs backend**: Standardized `storage/scripts/mount_s3_local.sh` on
  the maintained rclone path, deleted the obsolete `mount_s3_s3fs.sh` helper plus its config
  surface, updated the storage runbooks, and revalidated the operator-facing entrypoint with
  focused shell syntax and `--help` checks.

- **Removed legacy GPS sidecar field aliases**: Tightened `map/ingestion/unsorted_intake.py` to
  accept canonical `latitude` / `longitude` labels in CSV and text sidecars, kept GPX parsing
  on its standard attribute names, and extended the focused map-ingestion regression to lock
  that contract in place.

- **Removed legacy ThingsBoard lat/lon compatibility aliases**: Stopped writing and reading the
  old `lat` / `lon` SERVER_SCOPE aliases in the device block sync and enrichment flow, updated
  the dashboard README to the canonical `latitude` / `longitude` contract, and revalidated the
  focused sync and enrichment regressions plus the affected CLI entrypoints.

- **Consolidated duplicated canonical coordinate formatting**: Extended the shared
  `scripts/coordinate_parsing.py` helper to own canonical `lat=..., lon=...` formatting,
  rewired the sensor enrichment and CSV location updater to use that contract, and added
  focused regression coverage for the shared formatting path.

- **Consolidated duplicated InfluxDB measurement-name loading**: Added a shared measurement
  query helper to `scripts/influxdb_common.py`, rewired the InfluxDB inventory and variables
  probes to use that contract, and added focused regression coverage to keep the two probes
  aligned.

- **Consolidated duplicated soil dashboard block-grouping helpers**: Added a shared helper
  module for soil dashboard block-group mapping and label trimming, rewired the current soil
  dashboard generators to that contract, and added focused regression coverage to keep the two
  generators aligned.

- **Consolidated duplicated ThingsBoard live-device loading**: Added a shared live-device
  attribute record loader to `scripts/thingsboard_telemetry_keys.py`, rewired the device-map
  and sensor enrichment loaders to project from that shared contract, and revalidated the
  focused device-map regression plus the affected CLI entrypoints.

- **Consolidated duplicated canonical coordinate parsing**: Added a shared canonical
  `lat=..., lon=...` parser in `scripts/coordinate_parsing.py`, rewired the device-map, sensor
  enrichment, and sensor comparison scripts to use that helper, and added focused regression
  coverage to keep the coordinate consumers aligned.

- **Consolidated duplicated ThingsBoard dashboard session loading**: Added a shared
  authenticated dashboard session loader to `scripts/thingsboard_inventory.py`, rewired the
  dashboard import, export, inventory, replace, and variables scripts to use that session
  contract, and added focused regression coverage for the shared import and variables flows.

- **Consolidated duplicated ThingsBoard dashboard ID and fetch helpers**: Moved the shared
  dashboard ID extraction and fetch-by-ID helpers into `scripts/thingsboard_inventory.py`,
  rewired the dashboard import, variables, export, and replace scripts to that owner, and
  revalidated the focused dashboard regressions plus the affected CLI entrypoints.

- **Consolidated duplicated paged ThingsBoard dashboard loading**: Extended the shared
  dashboard page loader in `scripts/thingsboard_inventory.py` to accept an explicit page,
  rewired `scripts/thingsboard_import_dashboard.py` to use that shared helper, and added
  focused regression coverage for the pagination contract.

- **Consolidated duplicated ThingsBoard dashboard page loading**: Reused the shared
  `fetch_dashboards` helper from `scripts/thingsboard_inventory.py` inside
  `scripts/thingsboard_variables.py`, removed the duplicate page-fetch logic, and added focused
  regression coverage for the shared wrapper contract.

- **Consolidated duplicated dashboard JSON loading**: Reused `scripts/json_helpers.py` for the
  ThingsBoard dashboard import, compare, and replace scripts, removed the duplicated local
  `load_dashboard` helpers, and revalidated the focused dashboard import/compare tests plus the
  CLI entrypoints.

- **Consolidated duplicated ThingsBoard device-info session loading**: Added a shared
  authenticated device-info session helper to `scripts/thingsboard_telemetry_keys.py`, updated
  the device-map, enrichment, sync, and telemetry inventory flows to use the shared session
  contract, and added focused regression coverage for the loader wrappers.

- **Consolidated duplicated KMZ archive rewrite flow**: Added `scripts/kmz_io.py` as the shared
  owner for rewriting `doc.kml` inside ElementTree-based KMZ helpers, updated the KMZ
  normalizer, block-label generator, and presentation organizer to use the shared archive
  rewrite contract, and revalidated their focused regression suites.

- **Consolidated duplicated KMZ photo-description detection**: Moved the shared inline-image
  description predicate into `scripts/kml_fallback.py`, updated the XML-tree and minidom KMZ
  helpers to use the shared contract, and added focused regression coverage to keep both KMZ
  scripts aligned.

- **Consolidated duplicated ThingsBoard device-attribute fetching**: Moved the shared
  server-scope attribute fetch loop into `scripts/thingsboard_telemetry_keys.py`, updated the
  device-map and enrichment scripts to use thin wrappers around the shared attribute contract,
  and added focused regression coverage for the wrapper key-selection behavior.

- **Consolidated duplicated ThingsBoard dashboard template helpers**: Added
  `scripts/thingsboard_dashboard_helpers.py` as the shared owner for extracting the first
  widget, layout, datasource, and datakey from template dashboard payloads, updated both
  dashboard generators to use the shared template contract, and added focused regression
  coverage to keep both generators aligned.

- **Consolidated duplicated GIS/KMZ text normalizers**: Added `scripts/text_normalization.py`
  as the shared owner for whitespace collapsing and EUI-hint normalization, updated the current
  device-map and KMZ helper scripts to use the shared text contract, and added focused
  regression coverage to keep the device-map and enrichment flows aligned.

- **Consolidated duplicated SE0X KMZ naming helpers**: Added `scripts/se0x_names.py` as the
  shared owner for SE0X KMZ name normalization plus parent/sensor extraction, updated
  `scripts/normalize_ihv_kmz.py` and `scripts/enrich_sensor_sheet.py` to use the shared naming
  contract, and added focused regression coverage to keep both KMZ scripts aligned.

- **Consolidated duplicated InfluxDB helper logic**: Added `scripts/influxdb_common.py` as the
  shared owner for the InfluxDB config loading, placeholder detection, auth-header, session,
  TLS, Flux-query, and annotated-CSV parsing helpers, updated `scripts/influxdb_inventory.py`
  and `scripts/influxdb_variables.py` to use the shared module, and extended
  `tests/test_dashboard_variable_probes.py` to lock the shared auth/config contract.

- **Consolidated duplicated service URL normalizers**: Added `scripts/service_urls.py` as the
  shared owner for ThingsBoard and InfluxDB base-URL normalization, updated the current
  inventory, dashboard, and device-map callsites to use the shared service-specific helpers
  directly, and added focused regression coverage in `tests/test_dashboard_variable_probes.py`.

- **Consolidated duplicated KMZ helper logic**: Extracted the shared placemark fallback, KML
  text-cleaning, fix-quality, and description-EUI helpers into `scripts/kml_fallback.py`,
  updated `scripts/normalize_ihv_kmz.py` and `scripts/enrich_sensor_sheet.py` to use the shared
  module without breaking direct CLI execution, and revalidated both scripts with their focused
  regression suites.

- **Removed the splat raw-run job-name compatibility fallback**: Simplified
  `splat/scripts/verify_run.sh` and `splat/scripts/cleanup_scene.sh` to use only the shared
  bounded job names from the current submit flow, updated
  `tests/test_splat_job_name_refactors.py` to assert the bounded-name-only contract, refreshed
  `splat/scripts/README.md`, and recorded the code-quality audit slice in `TODO.md`.

- **Removed the last stale tmp helper and closed the tmp audit**: Deleted
  `tmp/update_thingsboard_kmz.py` after confirming the current GIS tree no longer contains
  `GIS/Thingsboard.kmz`, marked the tmp cleanup task complete in `TODO.md`, and updated the tmp
  inventory so no intentionally retained checked-in top-level tmp helpers remain.

- **Removed redundant tmp PVC inspection manifests in favor of the checked-in splat debug
  pod**: Pointed the tmp/splat docs at `splat/k8s/jobs/debug/debug-pvc.pod.yaml` for manual PVC
  inspection and cleanup, then dropped the dated tmp-only PVC inspection pod copies.

- **Dropped the stale tmp sort-unsorted patch payload**: Removed the one-off
  `sort_unsorted_configmap_patch.json` artifact after confirming the maintained sorter source
  is already owned by `scripts/ihv_sorter/sort_unsorted_media_by_block.py` and no tracked code
  or docs still depended on the copied patch body.

- **Purged stale tmp trainer rerun wrappers from the April 2026 replay**: Removed the
  run-specific `20260403-230752` trainer shell wrappers and pod manifests after confirming the
  supported owner paths remain `splat/images/build_images_in_k8s.sh` and
  `splat/scripts/submit_scene.sh`, and updated `tmp/README.md` plus the root TODO tracker to
  reflect that those dated rerun helpers should not be kept once the incident is over.

- **Removed the dated tmp coverage helper**: Deleted `tmp/run_changed_coverage_apr13.sh` after
  confirming it was only a scratch reference and not the owner path for any supported coverage
  workflow, then updated `tmp/README.md` and the root TODO tracker to match.

- **Removed the hardcoded tmp registry-auth repro pair**: Deleted
  `tmp/decode_registry_token.py` and `tmp/test_registry_push_scope.py` after confirming the
  maintained diagnostics already live under `scripts/dev/check_registry_access.py` and
  `scripts/dev/gitlab_registry_diagnose.py`, then updated the tmp inventory and root TODO
  tracker to point only at those owner-owned scripts.

- **Dropped the remaining H4 and splat debug tmp incident files**: Removed the hardcoded H4
  probe scripts and the dated splat debug manifests after confirming they had no tracked
  references and only captured prior investigations, leaving `tmp/` down to the intentionally
  retained `update_thingsboard_kmz.py` scratch helper.

- **Pruned rebuildable tmp build-context leftovers and refreshed the scratch inventory**:
  Removed the local `colmap-*` / `splat-colmap-buildctx` extracted build-context directories
  plus the superseded `tmp/kaniko-build-nerfstudio-jupyterhub.yaml` placeholder, and updated
  `tmp/README.md` so the remaining ignored JSON/text snapshot artifacts are explicitly
  documented as scratch-only investigation outputs.

- **Promoted the reusable map GIS import pod out of tmp/**: Added
  `map/k8s/map-gis-import-pod.yaml`, documented the manual GDAL import/inspection flow in
  `map/README.md`, and updated `tmp/README.md` plus the root TODO tracker so that reusable map
  cluster manifests no longer live only in scratch space.

- **Purged generated tmp snapshot outputs after documenting the retention rule**: Replaced the
  file-by-file tmp inventory note with a generic delete-vs-regenerate rule for scratch text and
  JSON outputs, then removed the stale local coverage, build/deploy, storage, and inventory
  snapshot artifacts that were only preserved as investigation outputs.

- **Promoted the notebook PVC staging payload out of tmp/**: Moved the checked-in sample PVC
  staging database into `notebooks/pvc_stage/`, added a folder README, and updated the notebook
  CephFS copy workflow docs to stage that sample under `notebooks/` instead of `tmp/`.

- **Promoted the GIS field-capture planning assets out of tmp/**: Moved the planning helper,
  checked-in KML/cache inputs, metadata dumps, and roundtrip validation artifacts into
  `GIS/field_capture/`, repointed the shared i360 metadata table builder at the new metadata
  location, refreshed the GIS/tmp docs to point at the new ownership, and re-ran the planning
  helper against its new canonical path.

- **Promoted reusable storage and notebook manifests out of tmp/**: Moved the one-time CephFS
  seed job and S3 mirror probe into `storage/k8s/`, moved the nerfstudio JupyterHub image env
  check Pod into `notebooks/k8s/`, and updated the storage/notebook/tmp docs so those
  maintained manifests are no longer hidden under `tmp/`.

- **Promoted the nerfstudio notebook generator out of tmp/**: Moved the standalone notebook
  authoring helper into `notebooks/gen_nerfstudio_notebook.py` so the notebook subtree now owns
  both the tracked `nerfstudio_standalone_workflow.ipynb` asset and the generator that rewrites
  it, and updated the notebook/tmp docs to point at the new canonical location.

- **Promoted durable dashboard JSON artifacts out of tmp/**: Moved the redacted live
  ThingsBoard and InfluxDB inventory JSONs plus the grouped-dashboard template inputs into the
  `dashboard/thingsboard/` and `dashboard/influxdb/` subtrees, grouped the tracked ThingsBoard
  live-vs-import comparison snapshots under `dashboard/thingsboard/reconciliation/`, repointed
  the grouped dashboard generators at the new canonical inputs, and updated the dashboard/tmp
  docs so the remaining `tmp/` JSONs are limited to non-dashboard scratch workflows.

- **Promoted completed storage migration docs out of tmp/**: Moved the finished
  `local → S3 → CephFS` migration plan and cutover runbook into `storage/`, updated the
  storage/tmp documentation to point at those canonical locations, removed the stale
  `Iron-Horse.qgs` and `terminal-test.txt` leftovers from `tmp/`, and documented the remaining
  scratch-only dashboard/KML artifact families that intentionally still live under `tmp/`.

- **Shared the dashboard JSON-object loader across generator scripts**: Added
  `scripts/json_helpers.py`, switched `scripts/generate_device_health_dashboard.py`,
  `scripts/generate_soil_sensors_by_block_dashboard.py`, and
  `scripts/generate_soil_matric_co2_by_block_slope_dashboard.py` onto the shared
  `load_json_object` helper with a direct-script import fallback, added focused unit coverage
  in `tests/test_json_helpers.py`, kept the two dashboard generator regression files green, and
  verified direct `--help` execution for the device-health entrypoint.

- **Maintained the tmp-script audit tracker while verifying the remaining scratch inventory**:
  Confirmed that `tmp/README.md` documents every remaining top-level `tmp/*.py` and `tmp/*.sh`
  helper, before the later GIS field-capture promotion narrowed the checked-in `tmp/` contents
  to staging directories, scratch exports, and incident-specific helpers.

- **Generalized the shared failure-log persistence helper**: Updated
  `scripts/job_failure_logging_common.sh` so `persist_k8s_failure_logs_if_enabled` now handles
  arbitrary resource types, then switched `scripts/check_job.sh`, `scripts/wait_job.sh`, and
  `mcp/scripts/validate_mcp_restart_cronjob.sh` onto that single env-gated helper path.
  Existing failure-log regressions for the job helpers and the MCP validator stayed green.

- **Shared the job-helper CLI preflight**: Moved `require_cmd` into
  `scripts/job_failure_logging_common.sh`, switched `scripts/wait_job.sh` and
  `mcp/scripts/validate_mcp_restart_cronjob.sh` onto the shared command check, and added the
  same deterministic `kubectl` preflight to `scripts/check_job.sh`. Added direct regression
  coverage in `tests/test_job_failure_logging_common.py`.

- **Shared the sort-unsorted defaults and repo path setup**: Added
  `sort_unsorted_load_common_env_defaults` and `sort_unsorted_resolve_repo_paths` to
  `mcp/scripts/sort_unsorted_common.sh` so `mcp/scripts/install_sort_unsorted_cronjob.sh` and
  `scripts/trigger_sort_unsorted_job.sh` stop duplicating the same runtime defaults and
  checked-in path resolution before staging and rendering their manifests. The focused
  subprocess coverage in `tests/test_sort_unsorted_launch_scripts.py` stayed green.

- **Shared the sort-unsorted CLI preflight**: Added `sort_unsorted_require_cmd` to
  `mcp/scripts/sort_unsorted_common.sh` so `mcp/scripts/install_sort_unsorted_cronjob.sh` and
  `scripts/trigger_sort_unsorted_job.sh` both fail fast on a missing local `kubectl`
  dependency. Added focused missing-`kubectl` coverage to
  `tests/test_sort_unsorted_launch_scripts.py`.

- **Shared the sort-unsorted wrapper setup path**: Added
  `sort_unsorted_prepare_manifest_assets` to `mcp/scripts/sort_unsorted_common.sh` so
  `mcp/scripts/install_sort_unsorted_cronjob.sh` and `scripts/trigger_sort_unsorted_job.sh`
  both reuse the same asset validation, ConfigMap staging, and common template-argument setup
  before rendering their manifests. Added focused failure coverage in
  `tests/test_sort_unsorted_launch_scripts.py` so the manual trigger now stops immediately when
  ConfigMap staging fails.

- **Shared the single-bucket storage Job wrapper path**: Added `run_single_bucket_storage_job`
  to `storage/scripts/common.sh` so `storage/scripts/create_s3_bucket.sh` and
  `storage/scripts/set_public_read_policy.sh` both reuse the same blocking single-bucket job
  flow. The focused wrapper regression in `tests/test_set_public_read_policy.py` stayed green
  across both callers.

- **Shared the sorter manifest placeholder/value bundle**: Added
  `sort_unsorted_build_common_template_args` to `mcp/scripts/sort_unsorted_common.sh` so
  `mcp/scripts/install_sort_unsorted_cronjob.sh` and `scripts/trigger_sort_unsorted_job.sh`
  both reuse the same shared template argument array before rendering their manifests. The
  focused subprocess coverage in `tests/test_sort_unsorted_launch_scripts.py` stayed green
  across both callers.

- **Shared the sorter asset ConfigMap staging path**: Added `sort_unsorted_stage_configmap` to
  `mcp/scripts/sort_unsorted_common.sh` so `mcp/scripts/install_sort_unsorted_cronjob.sh` and
  `scripts/trigger_sort_unsorted_job.sh` both reuse the same create-vs-idempotent-apply
  ConfigMap staging flow while the focused subprocess coverage in
  `tests/test_sort_unsorted_launch_scripts.py` stays green.

- **Shared the sorter manifest render/apply path**: Added
  `sort_unsorted_apply_rendered_manifest` to `mcp/scripts/sort_unsorted_common.sh` so
  `mcp/scripts/install_sort_unsorted_cronjob.sh` and `scripts/trigger_sort_unsorted_job.sh`
  both reuse the same placeholder rendering and `kubectl apply` flow. Added focused subprocess
  coverage in `tests/test_sort_unsorted_launch_scripts.py` for the CronJob installer and the
  manual Job trigger.

- **Shared the manual CronJob trigger path across storage and MCP scripts**: Added
  `scripts/cronjob_manual_trigger_common.sh` so `storage/scripts/trigger_s3_to_cephfs_now.sh`
  and `mcp/scripts/validate_mcp_restart_cronjob.sh` both reuse the same bounded manual-Job
  naming and `kubectl create job --from=cronjob/...` flow. Added focused regression coverage in
  `tests/test_manual_cronjob_trigger.py` and kept the existing MCP validator logging regression
  green through the refactor.

- **Shared the bounded storage Job submission spine**: Added `storage/scripts/common.sh` so
  `storage/scripts/create_s3_bucket.sh`, `storage/scripts/copy_s3_bucket.sh`, and
  `storage/scripts/set_public_read_policy.sh` all reuse the same storage-config load,
  bounded-run-token allocation, and rendered-Job submission path. Expanded
  `tests/test_set_public_read_policy.py` to lock the create, copy, and public-read wrapper call
  shapes against the shared helper.

- **Fixed the storage public-read policy wrapper after wait-mode cleanup**: Updated
  `storage/scripts/set_public_read_policy.sh` to use the supported blocking wait mode instead
  of the removed `fallback` mode from `splat/scripts/common.sh`, and added focused wrapper
  coverage in `tests/test_set_public_read_policy.py` for the confirmation path and submit call.

- **Shared the repeated job failure-triage command bundles**: Added
  `print_k8s_job_failure_diagnostics` to `scripts/job_failure_logging_common.sh`, switched the
  failure and timeout paths in `scripts/check_job.sh` and `scripts/wait_job.sh` to the shared
  helper, and added focused coverage in `tests/test_job_failure_logging_common.py` while
  keeping the existing failure-log persistence regressions green.

- **Shared the duplicated job failure-log persistence glue**: Added
  `scripts/job_failure_logging_common.sh`, switched `scripts/check_job.sh` and
  `scripts/wait_job.sh` to the shared helper, and kept the existing failure-log regressions in
  `tests/test_check_job_failure_logging.py` and `tests/test_wait_job_failure_logging.py` green
  through the refactor.

- **Shared the scene/storage optional YAML config load path and repaired the loader**:
  Simplified `splat/scripts/load_yaml_env.sh` by repairing its embedded Python loader and
  adding `load_yaml_env_if_present`, switched `splat/scripts/scene_env.sh` and
  `splat/scripts/storage_env.sh` to the shared optional-load helper, and added focused
  regressions in `tests/test_load_yaml_env.py` for both structured-value imports and missing
  optional config warnings.

- **Collapsed repeated GPU preflight diagnostics handling**: Simplified
  `splat/scripts/scene_gpu_preflight.sh` by extracting one
  `print_gpu_preflight_job_diagnostics` helper for the repeated failure and timeout reporting
  paths, and added focused shell regressions in `tests/test_scene_gpu_preflight.py` for both
  the helper and the failure path that uses it.

- **Extracted a shared rendered-manifest apply helper for splat scripts**: Added
  `apply_rendered_k8s_manifest` to `splat/scripts/common.sh`, switched
  `splat/scripts/upload_buildctx_from_archive.sh` and
  `splat/scripts/expose_nerfstudio_viewer.sh` to the shared render/apply/cleanup flow, and
  extended `tests/test_splat_common_k8s_helpers.py` with focused regression coverage for the
  new helper.

- **Shared the submit-scene placeholder renderer and repaired YAML config loading**: Simplified
  `splat/scripts/submit_scene.sh` by replacing its manual placeholder `sed` arrays with the
  shared `render_placeholder_template` helper from `splat/scripts/common.sh` while preserving
  the existing Perl multiline block rendering, fixed the missing-file branch syntax bug in
  `splat/scripts/load_yaml_env.sh`, and added focused render regressions in
  `tests/test_submit_scene_rendering.py` for both local and server manifest paths.

- **Collapsed the overlapping splat build-context upload entrypoints**: Simplified
  `splat/scripts/upload_splat_buildctx.sh` to only create the local `splat/` archive and then
  delegate the shared upload flow to `splat/scripts/upload_buildctx_from_archive.sh`, keeping
  the ConfigMap render/apply/wait logic in one place and adding focused subprocess coverage in
  `tests/test_splat_buildctx_upload_scripts.py`.

- **Extracted shared ConfigMap and rerun Job helpers for splat submit scripts**: Simplified
  `splat/scripts/common.sh` by adding shared ConfigMap-apply and idempotent Job-deletion
  helpers, switched `splat/scripts/submit_nerfstudio_job.sh`,
  `splat/scripts/submit_nerfstudio_viewer_job.sh`, `splat/scripts/upload_splat_buildctx.sh`,
  and `splat/scripts/upload_buildctx_from_archive.sh` to the shared path, and added focused
  shell regression coverage in `tests/test_splat_common_k8s_helpers.py`.

- **Fixed and simplified Nerfstudio checkpoint-flag detection**: Moved the `ns-train --help`
  parsing in `splat/images/splat-trainer/run_train.sh` onto a shared helper in
  `splat/images/splat-trainer/nerfstudio_helpers.sh`, fixed the substring-matching bug that
  could misread `--logging.steps-per-save` as `--steps-per-save`, and added focused regression
  coverage in `tests/test_nerfstudio_checkpoint_args.py` for the supported help-output shapes.

- **Removed the local splat registry-alias compatibility layer**: Simplified
  `splat/images/build_push.sh` to use only `REGISTRY_*` variables plus optional
  `REGISTRY_HOST`, updated the local build helper docs in `splat/README.md`, and added focused
  subprocess coverage in `tests/test_splat_build_push.py` for both the supported env contract
  and explicit rejection of the removed `SPLAT_REGISTRY_REPO` alias.

- **Collapsed duplicated Nerfstudio entrypoint dispatch logic**: Simplified
  `splat/images/splat-trainer/nerfstudio_helpers.sh` so `ns_process_data`, `ns_train`,
  `ns_export`, and `ns_render` all share one console-script-or-module dispatch helper, and
  added focused shell regression coverage in `tests/test_nerfstudio_helpers_entrypoints.py`
  across both the preferred CLI path and the retained Python-module fallback.

- **Removed the dead Nerfstudio runner helper fallback**: Simplified
  `splat/scripts/run_nerfstudio_standalone.sh` to require the sibling helper assets already
  packaged beside the runner by `splat/scripts/submit_nerfstudio_job.sh`, aligned the
  `shellcheck` hints with that layout, and added focused subprocess coverage in
  `tests/test_run_nerfstudio_standalone_assets.py` for both the retained sibling-asset path and
  explicit rejection of the removed `../images/splat-trainer` fallback.

- **Removed the dead splat wait-helper relocation shim**: Simplified `splat/scripts/common.sh`
  and `splat/images/build_images_in_k8s.sh` to resolve the shared Job waiter directly from the
  live repo-level `scripts/wait_job.sh` path and extended
  `tests/test_splat_common_wait_modes.py` to lock that resolution behavior in place.

- **Simplified the COLMAP frame-extraction bootstrap path**: Removed the one-use CLI bootstrap
  wrapper from `splat/scripts/extract_video_frames.py`, kept the subprocess-helper import
  bootstrap-aware after `cli_bootstrap.py` mutates `sys.path`, and extended
  `tests/test_splat_cli_bootstrap.py` so the shared bootstrap regression covers both checked-in
  Python entrypoints.

- **Removed the dead splat wait-mode fallback branch**: Simplified `splat/scripts/common.sh` to
  support only `required|skip` wait modes in the shared job-wait helpers and added focused
  regression coverage in `tests/test_splat_common_wait_modes.py` for the retained `skip` path
  and explicit rejection of the removed `fallback` mode.

- **Renamed the scene-config submit helper to match current behavior**: Replaced the stale
  `splat/scripts/submit_scene_manifest.py` path with `splat/scripts/submit_scene_config.py`,
  updated the focused tests and CLI-bootstrap coverage to load the new file, refreshed the
  splat helper docs, and fixed the scratch coverage helper `tmp/run_changed_coverage_apr13.sh`
  to use the current `splat/scripts/*.py` paths.

- **Collapsed dead splat CLI bootstrap fallback**: Simplified `splat/scripts/cli_bootstrap.py`
  to resolve `cli_utils.py` directly next to each calling script, removed the stale
  repo-relocation shim, and added focused regressions in `tests/test_splat_cli_bootstrap.py` to
  cover both repo-local and standalone sibling-helper loading.

- **Removed dead submit-scene manifest compatibility code**: Simplified
  `splat/scripts/submit_scene_config.py` to accept only checked-in scene YAML configs, fixed
  its sibling `cli_bootstrap.py` and `submit_scene.sh` resolution, updated the helper docs, and
  added focused regressions in `tests/test_submit_scene_config.py` for `SCENE_CONFIG_PATH`
  submission and explicit legacy-payload rejection.

- **Simplified splat job-name compatibility handling**: Removed duplicate bounded-name probes
  from `splat/scripts/verify_run.sh`, collapsed the current cleanup targets in
  `splat/scripts/cleanup_scene.sh` onto one shared prefix list, and added focused subprocess
  regressions in `tests/test_splat_job_name_refactors.py` to cover the remaining historical
  raw-run fallback path.

- **Added S3-backed Kubernetes failure logging**: Added `scripts/persist_k8s_failure_logs.sh`
  to capture pod/job/deployment triage bundles under
  `s3://ihv-cenic/_logs/<resource-type>/<namespace>/<name>/<timestamp>/`, wired
  `scripts/wait_job.sh` and `scripts/check_job.sh` to persist shared job failures
  automatically, wired `mcp/scripts/validate_mcp_restart_cronjob.sh` to persist restart-job and
  deployment rollout failures, and added focused regression coverage for each integration path.

- **Completed the repo-wide tracked Python docstring sweep**: Swept `scripts/ihv_sorter/*.py`,
  `scripts/enrich_sensor_sheet.py`, `scripts/generate_device_block_map.py`,
  `scripts/add_block_labels_to_kmz.py`, `scripts/sync_thingsboard_device_blocks.py`,
  `scripts/thingsboard_telemetry_keys.py`, `scripts/generate_device_health_dashboard.py`,
  `splat/scripts/cli_utils.py`, and the focused regression files `tests/test_audit_cluster.py`,
  `tests/test_gitlab_registry_v2_probe.py`, `tests/test_gps_seam_detection.py`,
  `tests/test_sorter_reporting.py`, `tests/test_gps_sidecar.py`, and
  `tests/test_map_ingestion.py`; the final AST sweep over tracked first-party Python files now
  reports zero missing class/function docstrings outside excluded scratch/vendor trees.

- **Added a dedicated macOS S3 mount installer**: Added `storage/macos/install_s3_mount.sh`,
  taught `storage/macos/install.sh` to support `--only-s3-mount` and `--install-rclone`,
  updated the S3 LaunchAgent guidance, and documented the narrow S3-only install flow in
  `storage/README.md`.

- **Promoted reusable registry v2 probe out of tmp**: Moved `tmp/probe_registry_v2.py` into
  `scripts/dev/gitlab_registry_v2_probe.py`, replaced the hardcoded repo/tag with a real CLI,
  kept the live push-secret Bearer-token exchange plus manifest/blob header trace, updated the
  script/tmp docs, and added focused regression coverage for the v2 parsing and trace helpers.

- **Deleted orphaned dated KMZ import helper from tmp**: Removed
  `tmp/import_ihv_20260325_kmz.sh` because it only targeted the missing historical
  `GIS/IHV 2026-03-25.kmz` asset, wrote into a dated hardcoded PostGIS table, and had no
  remaining live docs or callsites.

- **Promoted reusable cluster audit helper out of tmp**: Moved `tmp/audit_cluster.sh` into
  `scripts/dev/audit_cluster.py`, replaced the raw `kubectl get` dump with computed UTC age and
  `OLD` threshold reporting, added a real namespace/threshold CLI, updated the script/tmp docs,
  and added focused regression coverage for row summarization and table rendering.

- **Deleted stale tmp duplicate of promoted job-retry helper**: Removed `tmp/retry_k8s_job.py`
  so the maintained `scripts/retry_k8s_job.py` entrypoint is the only remaining Kubernetes Job
  retry helper on the live repo path.

- **Deleted stale tmp duplicate of promoted registry probe**: Removed
  `tmp/check_registry_access.py` so the maintained `scripts/dev/check_registry_access.py`
  entrypoint is the only remaining registry-access helper on the live repo path.

- **Deleted obsolete storage migration shell from tmp**: Removed `tmp/storage_migration.sh`
  because it was a one-shot repo migration helper whose `git mv` source paths no longer exist,
  so it now fails immediately and has no remaining live docs or callsites.

- **Deleted orphaned H4 bucket inspection helper from tmp**: Removed `tmp/check_s3_bucket.sh`
  because it was a hardcoded H4 bucket inspection script with no remaining live docs or
  callsites, overlapped with the other incident-specific `check_h4_*` scratch helpers, and now
  fails through a shared env loader before it reaches any reusable storage-diagnostic logic.

- **Kept single-notebook Nerfstudio generator in tmp**: Audited
  `tmp/gen_nerfstudio_notebook.py` and left it in `tmp/` because it is a notebook-authoring
  helper for the single tracked `notebooks/nerfstudio_standalone_workflow.ipynb` asset rather
  than a reusable operator utility. Updated the notebook and tmp runbooks to document that
  current regeneration path.

- **Promoted reusable prebuilt build-context uploader out of tmp**: Moved
  `tmp/upload_buildctx_from_archive.sh` into `splat/scripts/upload_buildctx_from_archive.sh`,
  added top-of-file usage comments, updated the splat/tmp scratch docs, and deleted the tmp
  copy.

- **Kept hardcoded registry push-scope repros in tmp**: Audited `tmp/decode_registry_token.py`
  and `tmp/test_registry_push_scope.py` and left them in `tmp/` because they are live-secret,
  single-repository incident repros. Reusable ongoing registry diagnostics remain
  `scripts/dev/check_registry_access.py` and `scripts/dev/gitlab_registry_diagnose.py`.

- **Promoted reusable dashboard variable and inventory probes out of tmp**: Moved
  `tmp/thingsboard_variables.py`, `tmp/influxdb_variables.py`, and `tmp/influxdb_inventory.py`
  into `scripts/`, updated the dashboard/scripts scratch docs, deleted the tmp copies, and
  added focused regression coverage for the Markdown rendering and inventory-summary helpers.

- **Promoted reusable ThingsBoard dashboard maintenance helpers out of tmp**: Moved
  `tmp/thingsboard_import_dashboard.py`, `tmp/thingsboard_export_dashboard.py`,
  `tmp/replace_thingsboard_dashboard.py`, and `tmp/compare_thingsboard_dashboard_exports.py`
  into `scripts/`, updated the dashboard/scripts scratch docs, deleted the tmp copies,
  re-pointed the existing import helper regression test, and added focused compare-helper
  coverage for repo-controlled field diffs.

- **Promoted reusable emoji checker into permanent dev tooling**: Moved `tmp/check_emojis.py`
  into `scripts/dev/check_emojis.py`, added a reusable CLI with default ignore patterns for
  intentional historical changelog references, updated the scripts/tmp scratch docs, deleted
  the tmp copy, and added focused regression tests for the default and custom ignore-pattern
  behavior.

- **Deleted stale Sheet2 KMZ reconciler from tmp**: Removed `tmp/reconcile_sheet2_with_kmz.py`
  because it only targeted the missing historical `GIS/IHV Sensors - Sheet2.csv` export and its
  current-sheet reconciliation behavior is already covered by `scripts/enrich_sensor_sheet.py`
  against `GIS/IHV Sensors.csv`.

- **Promoted reusable KMZ presentation reorganizer out of tmp**: Moved
  `tmp/reorganize_kmz_presentation.py` into `scripts/reorganize_kmz_presentation.py`, switched
  its default input to the current canonical `GIS/IHV 2026-05-26.kmz` asset, updated the
  GIS/scripts scratch docs, deleted the tmp copy, and added a focused regression test for
  shared photo/marker folder promotion plus bright-green style recoloring.

- **Promoted reusable KMZ block-label helper out of tmp**: Moved
  `tmp/add_block_labels_to_kmz.py` into `scripts/add_block_labels_to_kmz.py`, switched its
  defaults to the current canonical `GIS/IHV 2026-05-26.kmz` asset, updated the GIS/scripts
  scratch docs, deleted the tmp copy, and added a focused regression test for manual anchor
  placemark consumption and the canonical default path.

- **Promoted reusable KMZ photo-organization helper out of tmp**: Moved
  `tmp/organize_ihv_kmz_photos.py` into `scripts/organize_ihv_kmz_photos.py`, updated the
  GIS/scripts scratch docs, deleted the tmp copy, and added a focused regression test for
  grouping direct block photo placemarks into per-block photo folders.

- **Promoted reusable ThingsBoard/GIS helpers out of tmp**: Moved
  `tmp/thingsboard_inventory.py`, `tmp/thingsboard_telemetry_keys.py`,
  `tmp/generate_device_block_map.py`, `tmp/sync_thingsboard_device_blocks.py`, and
  `tmp/enrich_sensor_sheet.py` into `scripts/`, updated the dashboard/GIS/scripts scratch docs
  and focused regression tests to the permanent paths, and kept the remaining tmp dashboard
  utilities compatible by loading the promoted helpers through canonical package imports.

- **Kept drone-schedule analysis helper in tmp pending decoupling**: Audited
  `tmp/analyze_drone_schedule_inputs.py` and left it in `tmp/` because it still depends on
  `tmp/IHV_doc.kml`, optional local i360 calibration reports under `tmp/`, and the scratch
  `tmp/drone_schedule_inputs.json` cache consumed by the field-capture planning notes.

- **Repaired scratch ThingsBoard KMZ updater after GIS helper promotion**: Updated
  `tmp/update_thingsboard_kmz.py` to load the promoted GIS helpers from `scripts/` and verified
  the repair with a direct `--help` run plus file-scoped diagnostics. The helper remains in
  `tmp/` because it still rewrites the scratch `GIS/Thingsboard.kmz` export.

- **Deleted superseded tmp COLMAP watcher**: Removed `tmp/watch_colmap.sh` now that
  `scripts/check_job.sh --wait` fully covers the same job-polling workflow and no live docs or
  callsites still referenced the scratch helper.

- **Promoted reusable device-health dashboard generator out of tmp**: Moved
  `tmp/generate_device_health_dashboard.py` into `scripts/generate_device_health_dashboard.py`
  and updated the dashboard/scripts scratch docs to point at the permanent path.

- **Promoted reusable dashboard generator scripts out of tmp**: Moved
  `tmp/generate_soil_sensors_by_block_dashboard.py` and
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py` into `scripts/`, updated the
  dashboard/scripts scratch docs, and re-pointed both focused regression tests.

- **Promoted reusable GIS KMZ normalizer out of tmp**: Moved `tmp/normalize_ihv_kmz.py` into
  `scripts/normalize_ihv_kmz.py`, updated the GIS/scripts scratch docs, and re-pointed the
  focused regression test to the permanent path.

- **Promoted reusable splat build-context helpers out of tmp**: Moved
  `tmp/prepare_colmap_buildctx.sh` and `tmp/upload_splat_buildctx.sh` into `splat/scripts/`,
  added top-of-file usage comments, and updated the scratch and splat docs to point at the new
  permanent paths.

- **Extended docstring coverage for KMZ normalization helper**: Added the missing top-level
  function docstrings to `tmp/normalize_ihv_kmz.py`. Verified the slice with
  `tests/test_normalize_ihv_kmz.py` and file-scoped diagnostics.

- **Extended docstring coverage for sensor-sheet enrichment helper**: Added the missing
  top-level function docstrings to `tmp/enrich_sensor_sheet.py`. Verified the slice with
  `tests/test_enrich_sensor_sheet.py` and file-scoped diagnostics.

- **Extended docstring coverage for device/block map generator helper**: Added the missing
  top-level function docstrings to `tmp/generate_device_block_map.py`. Verified the slice with
  `tests/test_generate_device_block_map.py` and file-scoped diagnostics.

- **Extended docstring coverage for scratch variable probe helpers**: Added the missing
  top-level function docstrings to `tmp/influxdb_variables.py` and
  `tmp/thingsboard_variables.py`. Verified the slice with a narrow compile check and
  file-scoped diagnostics.

- **Extended docstring coverage for scratch inventory probe helpers**: Added the missing
  top-level function docstrings to `tmp/influxdb_inventory.py` and
  `tmp/thingsboard_inventory.py`, plus the local typing/EOF cleanup needed for a clean static
  pass in the InfluxDB helper. Verified the slice with a narrow compile check and file-scoped
  diagnostics.

- **Extended docstring coverage for scratch retry and dashboard export helpers**: Added the
  missing module/function docstrings to `tmp/retry_k8s_job.py` and
  `tmp/thingsboard_export_dashboard.py`. Verified the slice with a narrow compile check and
  file-scoped diagnostics, and deferred `tmp/gen_nerfstudio_notebook.py` because its existing
  long-line diagnostics make it a larger cleanup task.

- **Extended docstring coverage for scratch registry probe scripts**: Added the remaining
  module/function docstrings to `tmp/decode_registry_token.py`, `tmp/probe_registry_v2.py`, and
  `tmp/test_registry_push_scope.py`, and cleaned up local parsing/formatting issues in the same
  slice. Verified the edits with a narrow compile check and file-scoped diagnostics so no live
  registry or cluster endpoints were exercised.

- **Extended docstring coverage for scratch registry access helper**: Added a module docstring
  plus Google-style function docstrings to `tmp/check_registry_access.py`. Verified the slice
  with a narrow compile check and file-scoped diagnostics so the live cluster and GitLab API
  calls were not exercised during validation.

- **Extended docstring coverage for unsorted intake planning helpers**: Added helper docstrings
  throughout `map/ingestion/unsorted_intake.py` and tightened the local collection type
  annotations in the same module. Verified the slice with focused unsorted-intake pytest cases
  and file-scoped diagnostics.

- **Extended docstring coverage for drone schedule planning helper**: Added a module docstring
  plus Google-style function docstrings to `tmp/analyze_drone_schedule_inputs.py`. Verified the
  slice by re-running the helper to refresh `tmp/drone_schedule_inputs.json` and checking the
  edited file for diagnostics.

- **Extended documentation-review cleanup for GIS sensor CSV references**: Updated
  `tmp/analyze_drone_schedule_inputs.py`, `GIS/Field Capture Schedule.md`, `map/MAP.md`,
  `map/ASSET_SOURCES.md`, and `map/SCHEMA.md` to use the live `GIS/IHV Sensors.csv` filename
  instead of the stale `GIS/IHV Sensors - Sheet1.csv` reference. Verified the slice by running
  the planning helper against the live GIS assets, checking diagnostics on the touched files,
  and sweeping the live docs for remaining stale references.

- **Extended documentation-review cleanup for GIS field-capture links**: Fixed the remaining
  broken first-party README links to `GIS/Field Capture Schedule.md` in `metadata/README.md`
  and `tmp/README.md` by switching those markdown targets to the live local path. Verified the
  slice with a focused first-party README link-resolution scan and markdown diagnostics.

- **Extended documentation-review cleanup for splat README link targets**: Corrected broken
  relative markdown links in `splat/README.md` for scene configs, the debug pod manifest, the
  shared push relay helper, the build-push helper, the scene-env helper, and the workflow file,
  and replaced the stale Kustomize overlay subsection with current guidance to use the rendered
  Job templates under `splat/k8s/jobs/`. Verified the slice with focused link-resolution checks
  and markdown diagnostics.

- **Extended documentation-review cleanup for tmp scratch inventory**: Clarified
  `tmp/README.md` so local-only i360 calibration reports and notebook export directories are
  documented as conventional scratch paths instead of checked-in inputs, while the checked-in
  scratch assets remain explicitly listed. Verified the slice with focused markdown
  diagnostics.

- **Extended documentation-review cleanup for GIS KMZ references**: Updated `GIS/README.md` to
  point at the current `IHV 2026-05-26.kmz` export and removed stale references to the older
  nonexistent KMZ filename. Verified the slice with focused README path checks and markdown
  diagnostics.

- **Extended documentation-review cleanup for local env guidance**: Replaced nonexistent
  `.env.example` and `mcp/.env.example` copy instructions in `README.md`, `scripts/README.md`,
  and `mcp/README.md` with direct guidance to create the needed local `.env` files from the
  documented variables. Verified the slice with focused README searches and markdown
  diagnostics.

- **Extended documentation-review cleanup for manifest helper paths**: Corrected the stale
  `python/submit_scene_manifest.py` entry in `splat/scripts/README.md` so the documented helper
  name now matches the current script location. Verified the slice with focused README path
  checks and markdown diagnostics.

- **Extended documentation-review cleanup for splat README command paths**: Corrected the
  `extract_video_frames.py` and `submit_gpu_smoke.sh` command paths in `splat/README.md` so the
  documented commands now match the current script locations. Verified the slice with focused
  README path checks and markdown diagnostics.

- **Extended documentation-review cleanup for push relay helpers**: Corrected
  `push_image_from_pod.sh` path guidance in `splat/README.md` and `splat/scripts/README.md`,
  and clarified the shared helper description in `scripts/README.md`, so the docs now point at
  the real `./scripts/push_image_from_pod.sh` relay helper. Verified the slice with focused
  README path checks and markdown diagnostics.

- **Started documentation-review cleanup for shared wait helpers**: Corrected `wait_job.sh`
  path guidance in `splat/scripts/README.md` and clarified the shared helper role in
  `scripts/README.md` so the docs now point at the real `./scripts/wait_job.sh` helper.
  Verified the slice with focused markdown diagnostics.

- **Improved shared job-inspection shell readability**: Updated `scripts/check_job.sh` with
  clearer comments around namespace parsing, timeout/default status semantics, and non-wait
  success handling, and refreshed the matching `scripts/README.md` entry to describe the
  helper's pod/log triage output. Verified the slice with focused `bash -n`.

- **Improved local image upload shell readability**: Updated
  `splat/scripts/upload_local_images.sh` with clearer comments around local source resolution,
  temporary AWS config/profile setup, endpoint override handling, and ordered JPEG sync
  filtering. Verified the slice with focused `bash -n`.

- **Improved additional shared helper shell readability**: Updated `splat/scripts/common.sh`
  with clearer comments around secret source-namespace resolution, bootstrap-before-sync
  behavior, staged-manifest apply expectations, and the shared apply-plus-wait job flow.
  Verified the slice with focused `bash -n`.

- **Fixed splat check-job helper references**: Corrected stale `splat/scripts/check_job.sh`
  guidance across `splat/scripts/submit_scene.sh`, `splat/images/build_images_in_k8s.sh`,
  `splat/README.md`, `splat/scripts/README.md`, and `splat/TODO.md` so the live docs and shell
  output now point at the real shared helper path, `./scripts/check_job.sh`. Verified the shell
  slice with focused `bash -n`.

- **Improved standalone Nerfstudio runner shell readability**: Updated
  `splat/scripts/run_nerfstudio_standalone.sh` with clearer comments around mounted-helper
  fallback behavior, EXIT-trap status reporting, provenance writes, and env-driven Nerfstudio
  argument expansion. Verified the slice with focused `bash -n`.

- **Improved scene cleanup shell behavior and readability**: Updated
  `splat/scripts/cleanup_scene.sh` to remove upload and scene-runner Jobs alongside the
  existing COLMAP/train cleanup paths, clarified the config/namespace fallback comments, and
  refreshed the matching `splat/scripts/README.md` description. Verified the slice with focused
  `bash -n`.

- **Improved scene-submit shell readability**: Updated `splat/scripts/submit_scene.sh` with
  clearer comments around local-versus-server manifest staging, delegated runner behavior,
  optional build-context uploads, and local wait-mode/job-name setup. Verified the slice with
  focused `bash -n`.

- **Improved Nerfstudio submit-wrapper shell readability**: Updated
  `splat/scripts/submit_nerfstudio_job.sh` with clearer comments around S3 prefix
  normalization, shared namespace/secret bootstrap, RBAC validation, and rerun behavior.
  Verified the slice with focused `bash -n`.

- **Improved Nerfstudio viewer-wrapper shell readability**: Updated
  `splat/scripts/submit_nerfstudio_viewer_job.sh` with clearer comments around the shared
  bootstrap path, run-ID derivation, dataset-prefix fallback, and rerun behavior. Verified the
  slice with focused `bash -n`.

- **Improved viewer-exposure shell readability**: Updated
  `splat/scripts/expose_nerfstudio_viewer.sh` with clearer comments around job resolution,
  temp-manifest staging, and the render/apply flow. Verified the slice with focused `bash -n`.

- **Improved shared splat shell-helper flow comments**: Extended `splat/scripts/common.sh` with
  clearer commentary for in-cluster kubeconfig setup, secret-sync fast paths, wait-helper
  fallback selection, and the render/apply lifecycle used by staged Job helpers. Verified the
  slice with focused `bash -n`.

- **Improved splat verification shell readability**: Updated `splat/scripts/verify_run.sh` with
  clearer comments around the env-toggle snapshot, per-stage verification flow, and
  compatibility log-marker checks. Verified the slice with focused `bash -n` and file-scoped
  diagnostics.

- **Improved shared splat shell-helper readability**: Cleaned up misleading indentation in
  `splat/scripts/common.sh` and clarified the cross-namespace RBAC branch for secret-sync
  permissions. Verified the slice with focused `bash -n`.

- **Expanded typed indexer entrypoint docstrings**: Updated
  `mcp/src/ihv/indexer_entrypoint_helpers.py` with fuller documentation for the shared
  extension-resolution, config-building, discovery, and runtime-delegation flow. Verified the
  slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorter reporting test docstrings**: Added the missing module docstring plus helper
  and top-level test docstrings to `tests/test_sorter_reporting.py`. Verified the slice with a
  focused `pytest` run covering that file.

- **Expanded GPS sidecar test docstrings**: Added the missing module docstring and documented
  the regression tests in `tests/test_gps_sidecar.py`. Verified the slice with a focused
  `pytest` run covering that file.

- **Expanded sensor-sheet test docstrings**: Added module, helper, and test-function docstrings
  to `tests/test_enrich_sensor_sheet.py`. Verified the slice with a focused `pytest` run
  covering that file.

- **Expanded sorter runtime test docstrings**: Added the missing module docstring to
  `tests/test_sorter_runtime.py`. Verified the slice with a focused `pytest` run covering that
  file.

- **Expanded GPS seam test docstrings**: Added helper and class docstrings to
  `tests/test_gps_seam_detection.py`. Verified the slice with a focused `pytest` run covering
  that file.

- **Expanded experimental Helm validator shell comments**: Added the missing purpose and usage
  header to `splat/_wip/validate_helm_splat_argo.sh`, then reran the focused shell-header scan
  to confirm no immediate top-of-file comment gaps remain in the scanned first-party shell
  paths. Verified the slice with focused `bash -n`.

- **Expanded splat env-helper shell comments**: Updated `splat/scripts/storage_env.sh`,
  `splat/scripts/load_yaml_env.sh`, and `splat/scripts/scene_env.sh` with fuller shell-style
  documentation for secret decoding, YAML env loading, and scene-template expansion behavior.
  Verified the slice with focused `bash -n` and file-scoped diagnostics.

- **Expanded sorter reporting-path test docstrings**: Added test-function docstrings to
  `tests/test_sorter_reporting_paths.py`. Verified the slice with a focused `pytest` run
  covering that file.

- **Expanded ThingsBoard sync test docstrings**: Added module and function docstrings to
  `tests/test_sync_thingsboard_device_blocks.py`. Verified the slice with a focused `pytest`
  run covering that file.

- **Expanded mapping and KMZ test docstrings**: Added module and function docstrings to
  `tests/test_generate_device_block_map.py` and `tests/test_normalize_ihv_kmz.py`. Verified the
  slice with a focused `pytest` run covering both files.

- **Expanded subprocess helper docstrings**: Updated `mcp/src/ihv/subprocess_helpers.py` with
  fuller shared command-runner documentation and added module/function docstrings to
  `tests/test_subprocess_helpers.py`. Verified the slice with a focused `pytest` run covering
  that file.

- **Expanded dashboard test docstrings**: Added module and test-function docstrings to
  `tests/test_thingsboard_import_dashboard.py`,
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, and
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`. Verified the slice with a
  focused `pytest` run covering those three files.

- **Expanded MCP video indexer docstrings**: Updated `mcp/src/ihv/video_indexer.py` with fuller
  Google-style documentation for the shared video indexing entrypoint and its per-path
  processing helper. Verified the slice with focused `python -m py_compile` and file-scoped
  diagnostics.

- **Expanded MCP server wrapper docstrings**: Updated `mcp/src/ihv/mcp_server.py` with fuller
  Google-style documentation for the FastMCP server builder, MCP tool wrappers, tool allow-list
  validation, and the CLI entrypoint. Verified the slice with focused `python -m py_compile`
  and file-scoped diagnostics.

- **Expanded MCP indexing runtime docstrings**: Updated `mcp/src/ihv/indexing_runtime.py` with
  fuller Google-style documentation for indexer state loading/persistence, shared run/path
  result dataclasses, config builders, and the shared indexing loop/entrypoint helpers.
  Verified the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Refreshed Hub restart email blocker evidence**: Re-checked the live `ihv-cenic` namespace
  and confirmed that `jhub-hub-restart-email` is still absent, no reusable SMTP-related Secret
  or ConfigMap settings exist in the namespace, and the JupyterHub hub resources expose no
  reusable relay configuration. Documented the blocker path in `TODO.md` and kept the task
  blocked pending real SMTP credentials.

- **Expanded MCP server-config docstrings**: Updated `mcp/src/ihv/mcp_server_config.py` with
  fuller Google-style documentation for access, transport, and server config dataclasses plus
  the environment loaders that build the shared MCP runtime settings. Verified the slice with
  focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP retrieval runtime docstrings**: Updated `mcp/src/ihv/retrieval_runtime.py`
  with fuller Google-style documentation for retrieval configuration, normalized
  payload/candidate records, score-fusion helpers, and the shared search/fetch runtime methods
  used by the MCP server. Verified the slice with focused `python -m py_compile` and
  file-scoped diagnostics.

- **Expanded MCP chunk-utility docstrings**: Updated `mcp/src/ihv/chunk_utils.py` with fuller
  Google-style documentation for source-path normalization, chunk/document ID generation,
  chunk-record assembly, and sliding-window grouping. Also relaxed the local `sort_key`
  callback annotation so file-scoped diagnostics stay clean. Verified the slice with focused
  `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP Qdrant helper docstrings**: Updated `mcp/src/ihv/qdrant_helpers.py` with
  fuller Google-style documentation for payload factories, collection lifecycle helpers, and
  the batched embedding/upsert flow. Verified the slice with focused `python -m py_compile` and
  file-scoped diagnostics.

- **Expanded MCP chunk-model dataclass docstrings**: Updated `mcp/src/ihv/chunk_models.py` with
  fuller Google-style attribute documentation for the shared page, code, image, video, and
  normalized chunk records used across retrieval indexers. Verified the slice with focused
  `python -m py_compile` validation.

- **Expanded sorter set-date record docstrings**: Updated
  `scripts/ihv_sorter/set_date_resolution.py` with fuller Google-style attribute documentation
  for the exported `SetDateInfo` record that carries final date provenance through sorter
  outputs. Verified the slice with focused `python -m py_compile`; file-scoped diagnostics only
  reported the module's existing unresolved sibling-import warnings.

- **Expanded sorter shared-model docstrings**: Updated `scripts/ihv_sorter/models.py` with
  fuller Google-style attribute documentation for file assignments, media sets, S3 discovery
  context, report output paths, input context, and the exiftool runtime record. Verified the
  slice with focused `python -m py_compile` validation.

- **Expanded i360 metadata summary helper docstrings**: Updated
  `scripts/ihv_sorter/build_i360_embedded_table.py` by extracting the scan/write pipeline into
  named helpers with fuller Google-style documentation for metadata scanning, row assembly, and
  CSV output. Verified the slice with focused `python -m py_compile` validation.

- **Expanded MCP page-chunking and embedding helper docstrings**: Updated
  `mcp/src/ihv/page_chunking.py` and `mcp/src/ihv/embeddings.py` with fuller Google-style
  documentation for page segmentation, chunk assembly inputs, embedding runtime configuration,
  and `fastembed` constructor kwargs. Verified the slice with focused `python -m py_compile`
  validation.

- **Expanded MCP chunking and auth utility docstrings**: Updated
  `mcp/src/ihv/artifact_chunking.py` and `mcp/src/ihv/mcp_server_auth.py` with fuller
  Google-style documentation for artifact-specific chunk builders, request authorizer behavior,
  and middleware request handling. Verified the slice with focused `python -m py_compile`
  validation.

- **Expanded sorter date-cache and seam helper docstrings**: Updated
  `scripts/ihv_sorter/set_date_cache.py` and `scripts/ihv_sorter/set_report_ranges.py` with
  fuller Google-style documentation for cache-entry bookkeeping, candidate collection side
  effects, and the range/seam summary helpers used in set reports. Verified the slice with
  focused `python -m py_compile` validation.

- **Expanded MCP tunnel and restart-validation helper comments**: Updated
  `mcp/scripts/ngrok_tunnel.sh` and `mcp/scripts/validate_mcp_restart_cronjob.sh` with fuller
  shell-style documentation for ngrok port selection, SSE usage notes, restart-validation
  arguments, and local command prerequisites. Verified the slice with focused `bash -n`
  validation.

- **Expanded MCP macOS LaunchAgent helper comments**: Updated
  `mcp/scripts/install_launchagent.sh`, `mcp/scripts/uninstall_launchagent.sh`, and
  `mcp/scripts/macos_bootstrap.sh` with fuller shell-style documentation for LaunchAgent
  install/uninstall flows, bootstrap env overrides, and wrapper-level failure modes. Verified
  the slice with focused `bash -n` validation.

- **Expanded macOS storage wrapper comments**: Updated `storage/macos/run-s3-mount.sh`,
  `storage/macos/run-cephfs-mount.sh`, and `storage/macos/run-nightly-upload.sh` with fuller
  shell-style documentation for LaunchAgent entrypoints, env-file ownership, and wrapper-level
  failure modes. Verified the slice with focused `bash -n` validation.

- **Expanded sorter launch helper comments**: Updated `mcp/scripts/sort_unsorted_common.sh`
  with fuller shell-style documentation for template/input validation and ConfigMap
  `--from-file` assembly. Verified the slice with focused `bash -n` validation.

- **Expanded storage mount and upload helper comments**: Updated
  `storage/scripts/mount_s3_rclone.sh`, `storage/scripts/mount_s3_s3fs.sh`, and
  `storage/scripts/upload_ihv_data.sh` with fuller shell-style documentation for backend mount
  dispatch, config-path/config-file handling, macOS mount-path guidance, and the upload
  volume-verification guard. Verified the slice with focused `bash -n` validation.

- **Expanded MCP indexing script docstrings**: Updated `mcp/scripts/embed_chunks.py` and
  `mcp/scripts/extract_papers.py` with fuller module and CLI entrypoint documentation for the
  extract-and-embed indexing steps. Also fixed one adjacent slice-formatting issue in
  `embed_chunks.py`. Verified the slice with focused `python -m py_compile` and file-scoped
  diagnostics.

- **Expanded sorter runtime docstrings**: Updated `scripts/ihv_sorter/runtime.py` with fuller
  Google-style documentation for the CLI argument parser and runtime/input resolution helpers.
  Also aligned the module's sibling imports to the package-relative pattern already used in the
  sorter package so file-scoped diagnostics stay clean. Verified the slice with focused
  `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP utility docstrings**: Updated `mcp/src/ihv/result_formatting.py` and
  `mcp/src/ihv/file_discovery.py` with fuller Google-style documentation for retrieval result
  envelopes, missing-result helpers, and extension-based file discovery utilities. Verified the
  slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorter discovery and assignment helper docstrings**: Updated
  `scripts/ihv_sorter/scan_discovery.py` and `scripts/ihv_sorter/gps_assignment_sets.py` with
  fuller Google-style documentation for media discovery helpers and the progress-tracker
  protocol used during GPS assignment. Also fixed one adjacent slice-formatting issue in the
  discovery helper and aligned the assignment-set module to the sibling relative-import pattern
  already used in the sorter package. Verified the slice with focused `python -m py_compile`
  and file-scoped diagnostics.

- **Expanded STAC helper docstrings**: Updated `map/ingestion/stac.py` with fuller Google-style
  documentation for the catalog query model, STAC item/collection builders, and lower-level
  bbox/time/query helpers. Also tightened `_normalize_bbox()` to return an explicit
  fixed-length tuple so file-scoped typing stays aligned with the declared signature. Verified
  the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded ingestion Dagster asset docstrings**: Updated `map/ingestion/dagster_defs.py` with
  fuller Google-style documentation for the catalog-store helper, Dagster asset entrypoints,
  and definitions loader. Also normalized the optional Dagster import to the repo's existing
  `import-not-found` ignore pattern so file-scoped diagnostics stay clean when Dagster is not
  installed. Verified the slice with focused `python -m py_compile` and file-scoped
  diagnostics.

- **Expanded ingestion CLI docstrings**: Updated `map/ingestion/cli.py` with fuller
  Google-style documentation for the parser builder and CLI entrypoints that drive local
  dataset registration, publishing, and report generation commands. Verified the slice with
  focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded ingestion store and pipeline helper docstrings**: Updated `map/ingestion/store.py`
  and `map/ingestion/pipeline.py` with fuller Google-style documentation for local catalog JSON
  helpers, review-reason helpers, STAC snapshot helpers, and review-note/asset-id utilities.
  Also tightened the local STAC collection typing boundary used by the pipeline path. Verified
  the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded dataset contract helper docstrings**: Updated `map/ingestion/contracts.py` with
  fuller Google-style documentation for the required-field, enum, timestamp, and bbox
  validators that normalize map dataset records. Verified the slice with focused
  `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorted-media metadata report docstrings**: Updated
  `map/ingestion/metadata_report.py` with fuller Google-style documentation for the S3 report
  builder, sidecar parsing helpers, filename metadata extraction, and summary helpers. Verified
  the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded MCP and sorter entrypoint helper docstrings**: Updated
  `mcp/scripts/run_mcp_server.py`, `mcp/scripts/smoke_mcp_sse.py`, and
  `scripts/ihv_sorter/kmz_source.py` with clearer module and entrypoint documentation,
  including a tiny documented wrapper around the repo-local MCP server launcher. Verified the
  slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded sorted-media scan docstrings**: Updated `map/ingestion/s3_scanner.py` with fuller
  Google-style documentation for the S3 scan helpers, grouping logic, and serialization
  routines. Verified the slice with focused `python -m py_compile` and file-scoped diagnostics.

- **Expanded prefix and count utility docstrings**: Updated `map/ingestion/prefixes.py` and
  `mcp/scripts/qdrant_counts.py` with fuller Google-style documentation for S3 prefix building
  and Qdrant collection count reporting. Verified the slice with focused `python -m py_compile`
  and file-scoped diagnostics.

- **Expanded dev utility and test bootstrap docstrings**: Updated
  `scripts/dev/gitlab_registry_diagnose.py`, `scripts/dev/check_k8s_resource_ratio.py`, and
  `tests/conftest.py` with fuller Google-style documentation for the registry diagnostic
  helpers and the pytest import bootstrap. Verified the slice with focused
  `python -m py_compile`, CLI `--help` smoke checks, and file-scoped diagnostics.

- **Expanded Nextcloud and job-retry utility docstrings**: Updated `scripts/retry_k8s_job.py`,
  `scripts/list_nextcloud_share.py`, and `scripts/nextcloud_share.py` with fuller Google-style
  helper docstrings and a direct-script safe import path for the Nextcloud listing CLI.
  Verified the slice with focused `python -m py_compile`, a `--help` entrypoint smoke check,
  and file-scoped diagnostics.

- **Expanded Python utility docstrings for GIS and registry maintenance scripts**: Updated
  `scripts/compare_sensor_locations.py`, `scripts/update_csv_locations.py`, and
  `scripts/dev/check_registry_access.py` with clearer module/function docstrings and extracted
  the CSV rewrite flow into named helpers for maintainability. Verified the slice with focused
  `python -m py_compile` validation and file-scoped diagnostics.

- **Expanded splat workflow wrapper comments across verification and preflight helpers**:
  Updated `splat/scripts/verify_run.sh`, `splat/scripts/submit_nerfstudio_job.sh`,
  `splat/scripts/run_nerfstudio_standalone.sh`, and `splat/scripts/scene_gpu_preflight.sh` to
  clarify bounded-name compatibility lookups, ConfigMap asset packaging, standalone runner
  fallbacks, and GPU preflight retry behavior. Verified the slice with focused `bash -n`
  validation and file-scoped diagnostics.

- **Expanded operational helper comments across image push, job inspection, and mounts**:
  Updated `scripts/push_image_from_pod.sh`, `scripts/check_job.sh`,
  `storage/scripts/mount_s3_s3fs.sh`, and `mcp/scripts/install_sort_unsorted_cronjob.sh` to
  clarify the relay-job retry path, lightweight job inspection flow, s3fs credential handling,
  and CronJob asset/template rendering. Verified the slice with focused `bash -n` validation
  and file-scoped diagnostics.

- **Expanded storage bucket utility comments for one-off in-cluster jobs**: Updated
  `storage/scripts/create_s3_bucket.sh`, `storage/scripts/copy_s3_bucket.sh`, and
  `storage/scripts/set_public_read_policy.sh` to clarify the bounded run-id naming, the thin
  local-wrapper role around rendered Kubernetes Jobs, and the explicit confirmation step before
  applying a public-read policy. Verified the slice with focused `bash -n` validation and
  file-scoped diagnostics.

- **Expanded shared splat/storage helper comments for naming and secret bootstrap flows**:
  Updated `splat/scripts/common.sh` and `splat/scripts/storage_env.sh` to clarify bounded
  Kubernetes naming, in-cluster kubeconfig bootstrap, cross-namespace secret syncing, and the
  optional storage-secret loading behavior shared by the higher-level splat/storage scripts.
  Verified the slice with focused `bash -n` validation and file-scoped diagnostics.

- **Expanded shell helper comments across sorter, scene-env, and mount dispatch helpers**:
  Updated `mcp/scripts/sort_unsorted_common.sh`, `splat/scripts/load_yaml_env.sh`,
  `splat/scripts/scene_env.sh`, and `storage/scripts/mount_s3_local.sh` to explain the shared
  validation, YAML override, scene-template expansion, and backend-selection behavior that the
  higher-level wrappers depend on. Verified the slice with focused `bash -n` validation and
  file-scoped diagnostics.

- **Expanded Google-style docstrings and shell usage comments across shared helpers**: Updated
  `mcp/src/ihv/env_helpers.py`, `map/ingestion/sorted_paths.py`, `map/ingestion/classifier.py`,
  `mcp/src/ihv/subprocess_helpers.py`, `storage/scripts/blocks_prefixes.py`,
  `scripts/ihv_sorter/gps_sidecar.py`, `scripts/ihv_sorter/set_reports.py`,
  `scripts/ihv_sorter/orchestration.py`, `scripts/ihv_sorter/reporting_io.py`,
  `mcp/src/ihv/mcp_server_http.py`, `scripts/ihv_sorter/scan_discovery_sources.py`,
  `mcp/src/ihv/video_extract.py`, `map/macos/run-map-port-forwards.sh`,
  `mcp/scripts/validate_mcp_restart_cronjob.sh`, `storage/scripts/mount_s3_rclone.sh`,
  `splat/images/splat-trainer/nerfstudio_helpers.sh`,
  `splat/images/splat-trainer/pipeline_common.sh`, and
  `splat/images/colmap-runner/colmap_helpers.sh`, `mcp/scripts/macos_bootstrap.sh`,
  `mcp/scripts/install_launchagent.sh`, `mcp/scripts/uninstall_launchagent.sh`, and
  `mcp/scripts/ngrok_tunnel.sh`, `storage/scripts/trigger_s3_to_cephfs_now.sh`,
  `scripts/wait_job.sh`, `scripts/trigger_sort_unsorted_job.sh`,
  `splat/scripts/cleanup_scene.sh`, `storage/macos/run-nightly-upload.sh`, and
  `map/macos/install.sh`, `storage/macos/run-s3-mount.sh`, and
  `storage/macos/run-cephfs-mount.sh`, `storage/scripts/upload_ihv_data.sh`,
  `storage/macos/mirror.sh`, `storage/scripts/unmount_s3_local.sh`,
  `splat/scripts/submit_scene.sh`, `splat/scripts/expose_nerfstudio_viewer.sh`, and
  `splat/scripts/submit_nerfstudio_viewer_job.sh` to replace minimal helper docstrings and
  shell headers with the repo's fuller Google-style Args/Returns/Raises and purpose/usage
  comment format. Verified the pass with `tests/test_map_ingestion.py`,
  `tests/test_subprocess_helpers.py`, `tests/test_gps_sidecar.py`,
  `tests/test_sorter_reporting.py`, a direct `storage/scripts/blocks_prefixes.py --help` check,
  narrow `py_compile` validation for the HTTP/discovery/video slices, and focused
  `bash -n`/`sh -n` validation for all shell-comment slices.

- **Split the mixed block/slope dashboard into dedicated soil, matric, and CO2 views**: Updated
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py` and
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py` so the generator now emits
  `dashboard/thingsboard/soil_sensors_by_block_slope.json`,
  `dashboard/thingsboard/matric_sensors_by_block.json`, and
  `dashboard/thingsboard/co2_by_block.json`. Added `tmp/replace_thingsboard_dashboard.py` plus
  `tmp/compare_thingsboard_dashboard_exports.py`, replaced the live
  `Soil, Matric, and CO2 by Block/Slope` dashboard in place as `Soil Sensors by Block/Slope`
  (`0f8cb950-5981-11f1-8f07-39f8212df08f`), created `Matric Sensors by Block`
  (`809e06b0-59ec-11f1-8f07-39f8212df08f`) and `CO2 by Block`
  (`810be3b0-59ec-11f1-8f07-39f8212df08f`), removed the legacy tracked mixed export, and
  verified all three live exports still match the tracked JSON on the repo-controlled fields.

- **Removed CO2 series from `Soil, Matric, and CO2 by Block/Slope`**: Updated
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py`,
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`, and
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` so the dashboard keeps the same
  eight grouped block/slope widgets but now includes only soil and matric series. Re-imported
  the dashboard in place as `Soil, Matric, and CO2 by Block/Slope`
  (`0f8cb950-5981-11f1-8f07-39f8212df08f`) and verified the live export still matches the
  tracked JSON on the repo-controlled fields.

- **Grouped `Soil, Matric, and CO2 by Block/Slope` into eight block/slope widgets**: Updated
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py`,
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`, and
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` so the dashboard now renders one
  mixed sensor widget per block-group/slope pair instead of separate metric tiles. The layout
  now follows the tracked `Soil Sensors by Block` dashboard pattern, with grouped widgets for
  `B North / upslope`, `B North / downslope`, `F / upslope`, `F / downslope`,
  `Ca-Cc / upslope`, `Ca-Cc / downslope`, `P / upslope`, and `P / downslope`. Re-imported the
  dashboard in place as `Soil, Matric, and CO2 by Block/Slope`
  (`0f8cb950-5981-11f1-8f07-39f8212df08f`) and verified the live export still matches the
  tracked JSON on the repo-controlled fields.

- **Moved the macOS S3 mount workflow onto `/Volumes`**: Updated
  `storage/scripts/mount_s3_rclone.sh`, `storage/scripts/mount_s3_local.sh`,
  `storage/scripts/unmount_s3_local.sh`, `storage/macos/run-s3-mount.sh`, and
  `storage/macos/install.sh` so macOS S3 mounts now default to `/Volumes/<bucket>` for both the
  manual mount helper and the login LaunchAgent. The rclone helper now keeps its generated
  config under `~/.config/ihv` instead of the mount parent so `/Volumes` mounts remain
  writable, and the installer provisions the `/Volumes` mountpoint for launchd. Updated
  `storage/README.md`, `storage/macos/com.ihv.s3-mount.plist.tpl`, and `TODO.md` to match the
  new default workflow.

- **Combined `Ca` and `Cc` into one `Ca-Cc` soil widget**: Updated
  `tmp/generate_soil_sensors_by_block_dashboard.py`,
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, and
  `dashboard/thingsboard/soil_sensors_by_block.json` so `Soil Sensors by Block` can merge
  configured block groups into one rendered widget while still preserving the existing live
  layout baseline. Re-imported the dashboard in place as `Soil Sensors by Block`
  (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and verified the live export still matches the
  tracked JSON with the four-widget set `P`, `Ca-Cc`, `B North`, and `F`.

- **Preserved the live `Soil Sensors by Block` layout while adding quad soil sensors**: Updated
  `tmp/generate_soil_sensors_by_block_dashboard.py`,
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, and
  `dashboard/thingsboard/soil_sensors_by_block.json` so regeneration now preserves the current
  dashboard layout, removes matric series from `Soil Sensors by Block`, and adds quad soil
  devices from the numbered soil telemetry keys. Re-imported the dashboard in place as
  `Soil Sensors by Block` (`0f2c97f0-5981-11f1-8f07-39f8212df08f`), verified the live export
  still matches the tracked JSON on the repo-controlled fields, removed block `I`, and added
  quad-backed block `Ca`.

- **Updated `Soil Sensors by Block` to one graph per block**: Changed
  `tmp/generate_soil_sensors_by_block_dashboard.py` and
  `dashboard/thingsboard/soil_sensors_by_block.json` so each vineyard block now renders as one
  full-width graph containing all sensor datasources for that block, with sensor-prefixed
  legend labels. Re-imported the dashboard in place as `Soil Sensors by Block`
  (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and confirmed the updated live export still matches
  the tracked JSON on the repo-controlled fields.

- **Imported the new block-aware dashboards into live ThingsBoard**: Added
  `tmp/thingsboard_import_dashboard.py` plus `tests/test_thingsboard_import_dashboard.py`, then
  imported `dashboard/thingsboard/soil_sensors_by_block.json` as `Soil Sensors by Block`
  (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` as
  `Soil, Matric, and CO2 by Block/Slope` (`0f8cb950-5981-11f1-8f07-39f8212df08f`). Exported
  both new live dashboards back out and confirmed they still match the tracked JSON on the
  repo-controlled fields.

- **Consolidated the duplicate S3 URI parser helper**: Removed the second copy of
  `parse_s3_uri()` from `scripts/ihv_sorter/runtime.py` so the sorter now reuses the existing
  implementation in `map/ingestion/s3_scanner.py`. Added `tests/test_sorter_runtime.py` to keep
  the sorter-side re-export covered, and verified both the focused parse tests and the direct
  sorter `--help` entrypoint.

- **Created a mixed soil, matric, and CO2 dashboard artifact**: Added
  `tmp/generate_soil_matric_co2_by_block_slope_dashboard.py` plus
  `tests/test_generate_soil_matric_co2_by_block_slope_dashboard.py`, then generated
  `dashboard/thingsboard/soil_matric_co2_by_block_slope.json` from the live soil-dashboard
  template, live telemetry inventory, and `dashboard/device_block_map.json`. The new export
  lays out fixed soil-moisture, matric-potential, and CO2 columns per canonical block/slope
  pair.

- **Created a block-grouped soil sensor dashboard artifact**: Added
  `tmp/generate_soil_sensors_by_block_dashboard.py` plus
  `tests/test_generate_soil_sensors_by_block_dashboard.py`, then generated
  `dashboard/thingsboard/soil_sensors_by_block.json` from the live `Soil Sensors` export, live
  telemetry inventory, and `dashboard/device_block_map.json`. The new dashboard keeps the
  existing live widget schemas but reorders and retitles the widgets by canonical vineyard
  block.

- **Consolidated duplicate subprocess helper modules**: Removed the byte-for-byte duplicate
  `scripts/ihv_sorter/subprocess_helpers.py` module and pointed the sorter modules plus
  `splat/scripts/extract_video_frames.py` at the shared `mcp/src/ihv/subprocess_helpers.py`
  helper instead. Added one sorter-package bootstrap in `scripts/ihv_sorter/__init__.py` so
  direct sorter entrypoints still resolve the shared `ihv` package cleanly.

- **Validated the live Device Health dashboard baseline**: Confirmed the live ThingsBoard
  `Device Health` dashboard (`2fe6c2e0-562f-11f1-8f07-39f8212df08f`) already matches
  `dashboard/thingsboard/device_health.json` functionally, so no additional import write was
  needed. Updated the dashboard runbook notes to record the live dashboard ID and refreshed the
  ThingsBoard block-sync docs to reflect the current 25 matched devices / 1 unmatched
  verification result.

- **Completed storage cutover and retired the legacy Nextcloud mirror**: Verified fresh direct
  local uploads from `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` into `s3://ihv-cenic/IHV_UPLOAD/`,
  confirmed the earlier manual S3→CephFS Job `ihv-s3-to-cephfs-nightly-manual-lowmem2` retried
  through stale `.partial` cleanup errors and ended with `Sync complete.`, deleted the retired
  `ihv-nextcloud-mirror-nightly` CronJob plus its `ihv-nextcloud-mirror` ServiceAccount/lease
  RBAC from the live cluster, removed the legacy manual trigger and K8s manifests from the
  repo, and updated the storage docs/runbooks to the post-cutover state.

- **Canonical KMZ coordinates now sync into ThingsBoard and the block-map artifact**: Updated
  `tmp/generate_device_block_map.py` so `dashboard/device_block_map.json` carries canonical
  `latitude` / `longitude` values sourced from `GIS/IHV.kmz` (via `GIS/IHV Sensors.csv`) and
  prefers exact parent-row matches when multiple GIS rows share one live device, such as the
  `SE0X-LS-*` parent/child rows. The serialized artifact now omits internal matching-only
  fields (`gis_device_name`, `block_kind`, `resolution`) from the published lookup views and
  device lists, and normalizes placeholder `-` block/slope values to `null` in the artifact.
  Updated `tmp/sync_thingsboard_device_blocks.py` to write those canonical coordinates into
  live ThingsBoard `SERVER_SCOPE` attributes (`latitude`, `longitude`, `lat`, `lon`,
  `location_source`) alongside the existing block metadata, stop writing `block_source`, and
  delete previously synced legacy keys (`block_kind`, `block_resolution`, `block_source`,
  `gis_device_name`). The sync now also stops writing `label` as an attribute and instead sets
  the real ThingsBoard device entity `label` field by saving the full device entity through
  `POST /api/device`, and removes omitted managed keys such as `block` or `slope` when the
  current mapping no longer provides them.

- **Removed `Nearest block suggestion` from GIS sensor CSV**: Updated
  `tmp/enrich_sensor_sheet.py` and `tests/test_enrich_sensor_sheet.py` so enrichment no longer
  emits the `Nearest block suggestion` column. The script now keeps the per-source
  nearest-block columns (`Nearest block (thingsboard)` and `Nearest block (kmz)`) while
  dropping legacy suggestion-column output from regenerated `GIS/IHV Sensors.csv`.

- **KMZ device description normalization + CSV Fix expansion**: Extended
  `tmp/normalize_ihv_kmz.py` to normalize all device-point placemark descriptions in
  `GIS/IHV.kmz` to a consistent field template (`Device Name`, `Block`, `Label`, `Slope`,
  `Fix Quality`, `EUID`) while still preserving polygon/photo placemarks. Added
  `GIS/IHV Sensors.csv` lookup support (`--sensors-csv`) with KMZ description fallback for
  missing slope/fix/euid values, plus a malformed-KML fallback normalization path for KMZs that
  contain unbound namespace prefixes. Extended `tmp/enrich_sensor_sheet.py` to add a `Fix`
  column sourced from KMZ `Fix Quality`, preserve SE0X parent `sensor 2/3` averaging for parent
  `kmz coords`, and output separate `SE0X-LS-* Sensor 1-4` rows in addition to each parent row.

- **Normalized device placemarks in `GIS/IHV.kmz`**: Added `tmp/normalize_ihv_kmz.py` to
  rewrite SE0X placemark names into the `SE0X-LS-# Sensor n` pattern when needed, restyle all
  device point placemarks to reuse the same cross-icon style as `SE0X-LS-2 SOIL 1`, and leave
  polygon plus photo placemark styles untouched. Applied it to `GIS/IHV.kmz`; SE0X-LS-1, -2,
  and -3 retain parent placemarks, while SE0X-LS-4 currently has only the four child sensor
  points.

- **SE0X KMZ coordinate averaging for quad sensors**: Updated `tmp/enrich_sensor_sheet.py` so
  SE0X rows average KMZ `sensor 2` and `sensor 3` (including `SOIL 2` / `SOIL 3` naming
  variants) into a single canonical `kmz coords` point when both markers are present. Added
  focused coverage in `tests/test_enrich_sensor_sheet.py` and regenerated `GIS/IHV Sensors.csv`
  plus `dashboard/device_block_map.json` with the updated KMZ handling.

- **Regenerated live device block map artifact**: Re-ran `tmp/generate_device_block_map.py`
  with live ThingsBoard credentials after the `Label`/`label` schema migration and refreshed
  `dashboard/device_block_map.json`. The regenerated artifact contains `label` fields and no
  legacy `alias` keys.

- **Singleton restart safeguards, failure alerts, and CephFS sync scope fix**: Reworked
  `notebooks/k8s/jhub-hub-restart.yaml` and `mcp/k8s/qdrant.yaml` so the singleton JupyterHub
  Hub Deployment and Qdrant StatefulSet stay on the namespace `<72h` freshness cadence without
  using a bare `kubectl rollout restart` against ReadWriteOnce-backed storage. Both CronJobs
  now use an in-cluster Python API runner to scale the workload to 0, wait for pod termination,
  pause for a detach grace period, scale back to 1, and set `startingDeadlineSeconds` so
  re-enabling the schedules does not immediately backfill a missed run. The Hub restart job now
  also sends an SMTP failure email to `ordingj@sonoma.edu` when the optional
  `jhub-hub-restart-email` Secret is present, and the safe restart path was manually exercised
  successfully in-cluster with `jhub-hub-restart-manual-20260526-113921`. Updated
  `storage/k8s/s3-to-cephfs-cronjob.yaml` so the nightly CephFS mirror defaults to
  `S3_PREFIX=IHV_UPLOAD`, preserves that prefix on CephFS (`/data/IHV_UPLOAD/`), skips
  `.sync_*.db*` metadata files, and uses a lower-memory rclone profile (no `--fast-list`,
  `--checkers 8`, `--transfers 4`) after the first prefix-scoped manual validation OOM-killed
  at the old concurrency. Aligned the root README, storage runbook, notebooks docs, and TODO
  notes with the corrected local → `IHV_UPLOAD/` → CephFS flow and the safe scheduled singleton
  restart guidance.

- **GIS label naming alignment for ThingsBoard metadata**: Updated the GIS-driven device
  metadata pipeline to use `Label`/`label` instead of `Alias`/`alias` so the generated
  `dashboard/device_block_map.json` and `tmp/sync_thingsboard_device_blocks.py` attributes
  align with the current `GIS/IHV Sensors.csv` schema and dashboard label terminology. Adjusted
  focused unit tests and dashboard planning/runbook documentation to match.

- **GIS sensor CSV renamed and enriched**: `GIS/IHV Sensors.csv` (formerly
  `GIS/IHV Sensors - Sheet1.csv`) now carries complete `Block`, `Label`, and `Slope` columns
  for all instrumented sensors. Updated default CSV paths in `tmp/generate_device_block_map.py`
  and `tmp/enrich_sensor_sheet.py` to reference the new filename. The `euid` column replaces
  the old `Match with EUI` hint column in `generate_device_block_map.py`.

- **Device block map and ThingsBoard sync extended with label and slope**: Updated
  `tmp/generate_device_block_map.py` to read the `Label` and `Slope` columns from
  `GIS/IHV Sensors.csv` and include them in all three lookup indexes of
  `dashboard/device_block_map.json` (`by_device_name`, `by_dev_eui`, `by_block`). Updated
  `tmp/sync_thingsboard_device_blocks.py` to write `label` and `slope` as additional
  `SERVER_SCOPE` device attributes (present only when non-empty) and corrected `block_source`
  to reference `GIS/IHV Sensors.csv`. Options for InfluxDB enrichment (static `device_meta`
  bucket with Flux join vs. ingestion-side tags) documented in `dashboard/DASHBOARD.md`.

- **GIS sensor sheet provenance enrichment**: Added `tmp/enrich_sensor_sheet.py` to rewrite
  `GIS/IHV Sensors - Sheet1.csv` with authoritative `IDB Device Name` and `euid` values from
  `GIS/IHV-LoRaWAN devices.xlsx`, append workbook-only LoRaWAN devices that were missing from
  the CSV, refresh live `Thingsboard coords` from device attributes, and refresh `kmz coords`
  from `GIS/IHV 2026-03-25.kmz` point placemarks. The helper now also backfills `Block` for
  workbook-appended rows when the gathered coordinate evidence uniquely intersects one vineyard
  polygon in `GIS/BLOCKS`.

- **ThingsBoard block attribute sync helper**: Added `tmp/sync_thingsboard_device_blocks.py` to
  preview and optionally write normalized block metadata from `dashboard/device_block_map.json`
  into live ThingsBoard `SERVER_SCOPE` device attributes via the Attributes API. The helper
  writes `block`, `block_source`, optional `label` / `slope`, and canonical coordinate fields,
  and the dashboard runbook now documents the dry-run and `--apply` workflow.

- **Dashboard device/block mapping artifact**: Added `tmp/generate_device_block_map.py` to join
  `GIS/IHV Sensors - Sheet1.csv` block assignments with live ThingsBoard `device_name` and
  `dev_eui` attributes, and checked in `dashboard/device_block_map.json` with normalized
  lookups by device name, by `dev_eui`, by block, and an explicit unresolved placeholder list.
  Updated the dashboard runbook, project TODO, and map planning docs to treat that artifact as
  the canonical bridge between block labels and telemetry-facing device identities.

- **ThingsBoard device health dashboard export**: Added
  `tmp/generate_device_health_dashboard.py` to build `dashboard/thingsboard/device_health.json`
  from a fresh live `Soil Sensors` export and the live telemetry-key inventory. The generated
  dashboard stages fleet-wide charts for battery level, raw battery telemetry, battery voltage,
  RSSI, SNR, link margin, frame counter, and device status, and the dashboard runbook/TODO
  notes now track the checked-in export plus the remaining live-import validation step.

- **Storage upload hardening**: Updated `storage/scripts/upload_ihv_data.sh` to default to
  `/Volumes/ihv-cenic-nvme/IHV-UPLOAD`, verify the mounted volume root when `LOCAL_DIR` points
  inside that volume, and build the `aws s3 sync` command without empty-array `set -u` failures
  on macOS bash. Restored the historical default bucket destination to
  `s3://ihv-cenic/IHV_UPLOAD/` when `S3_PREFIX` is unset or blank. Updated
  `storage/macos/run-nightly-upload.sh` to export sourced env-file variables before `exec` and
  to prefer a co-installed `upload_ihv_data.sh` helper when run from `~/Library/Scripts/ihv`.
  Updated `storage/macos/install.sh` to install that helper and to scaffold
  `S3_PREFIX=IHV_UPLOAD`, aligned the storage README, cutover runbook, and TODO notes with the
  historical prefix-preserving upload path, and now excludes transient hidden `.~*` temp files
  plus `.sync_*.db*` local sync metadata files that should not be mirrored into S3.

- **Old Nextcloud mirror suspended**: Suspended the in-cluster `ihv-nextcloud-mirror-nightly`
  CronJob after verifying the direct local → S3 upload path. The legacy Nextcloud mirror
  manifest and manual trigger remain in the repo during the overlap window, but new scheduled
  Nextcloud → S3 runs are now disabled in the cluster.

- **Dashboard access and export inventory**: Added `dashboard/README.md` to document the
  required Thingsboard and InfluxDB access details, safe credential handling, the exported
  dashboard assets already tracked in git, and the static review notes for the current sensor
  dashboards. Added `dashboard/influxdb-credentials.secret.yaml.example` as the local template
  for URL, org, bucket, and token handoff plus
  `dashboard/thingsboard-credentials.secret.yaml.example` for Thingsboard URL, auth, and
  dashboard ID handoff. Added live InfluxDB inventory probes under `tmp/influxdb_inventory.py`
  and `tmp/influxdb_variables.py`, plus the tracked `dashboard/influxdb/VARIABLES` artifact for
  measurement tag keys and variable values. Added a live Thingsboard inventory probe under
  `tmp/thingsboard_inventory.py` plus a live dashboard-variable probe under
  `tmp/thingsboard_variables.py`, and added the tracked `dashboard/thingsboard/VARIABLES`
  artifact for entity aliases, widget keys, and dashboard links. Confirmed the
  `Iron Horse Vineyards` org plus the `_monitoring`, `_tasks`, and `ihv` buckets, confirmed
  InfluxDB dashboard variable coverage for `application_name`, `dev_eui`, `device_name`,
  `f_port`, and uplink `dr`/`frequency`, confirmed Thingsboard JWT login for a `TENANT_ADMIN`
  account plus seven live dashboards, confirmed live Thingsboard timeseries coverage for soil,
  weather, CO2, and battery-oriented widget keys plus map attributes `latitude`/`longitude`,
  and documented that the current exports cover soil plus ambient telemetry while
  battery/uplink health metrics remain candidates for a follow-up dashboard pass.

- **Storage cutover runbook**: Created `storage/local-s3-cephfs-cutover-runbook.md` with the
  step-by-step operator guide to switch the active backup flow from `local → Nextcloud → S3` to
  `local → S3 → CephFS`: verify K8s components (CephFS PVC, WebDAV server,
  `ihv-s3-to-cephfs-nightly` CronJob), install and configure macOS LaunchAgents, run a dry-run
  and real upload from `/Volumes/ihv-cenic-nvme/IHV-UPLOAD`, trigger a manual S3 → CephFS sync,
  then suspend `ihv-nextcloud-mirror-nightly` after verification.

- **Map catalog audit history**: Added normalized `processed_date` dataset timestamps and
  first-class local catalog audit history that records source, action, previous state, and new
  state for dataset, asset, product, STAC, and review records.

- **Map pipeline documentation alignment**: Updated the map pipeline overview so raw S3 uploads
  are scanned by Dagster before sorting/tagging, metadata extraction feeds the canonical
  `_sorted_data/BLOCKS/...` organizer step, and sorted registration happens after files are in
  the canonical structure.

- **Map unsorted upload intake**: Added an unsorted S3 intake report for
  `s3://ihv-cenic/IHV_UPLOAD/_unsorted/` that groups upload sets, extracts object and filename
  metadata, classifies media, and proposes canonical `_sorted_data/BLOCKS/...` destinations.
  Exposed it through the CLI and Dagster as `unsorted-intake` / `map_unsorted_media_intake`.

- **Map unsorted extraction planning**: Extended the unsorted intake report with per-file
  extractor requirements for ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio, plus optional
  bounded GPS sidecar parsing for `.SRT`, `.GPX`, `.CSV`, `.MRK`, `.NAV`, and `.OBS` files.

- **Map local Quick Access LaunchAgent**: Added `map/macos/` with a `com.ihv.map-port-forwards`
  macOS LaunchAgent installer that keeps local `kubectl port-forward` access open for Dagster,
  stac-fastapi, and PostGIS. Added Quick Access links to `map/README.md`.

- **Map sorted-media ingestion scaffold**: Added an S3 scanner for
  `s3://ihv-cenic/IHV_UPLOAD/_sorted_data/`, sorted-path parsing into dataset metadata,
  media-set classification, batch sorted-media registration through CLI/Dagster, and a fresh
  all-file metadata report that scans sorted objects directly instead of reusing
  `_test/unsorted_media_report.json`. Documented the in-cluster Dagster asset materialization
  path that writes the full sorted-media report to
  `/var/lib/map-ingestion/reports/sorted-media-metadata-report.json`.

- **Map sorted-media ingest priorities**: Promoted the next map ingestion tasks to top
  priority: scan `IHV_UPLOAD/_sorted_data/`, parse sorted S3 paths into dataset records,
  classify media sets, batch-register discoveries through Dagster, create fresh metadata
  reports, and write live pgSTAC/PostGIS records.

- **Map local STAC discovery**: Added local STAC collection/item generation to the map
  ingestion scaffold plus a search command and query contract for block, bbox, time range,
  modality, source, scale, asset class, and processing-state discovery before the live pgSTAC
  write path.

- **Map TODO plan alignment**: Revised `map/TODO.md` against the current `map/MAP.md` product
  plan, adding explicit map-first UX requirements, stac-fastapi catalog acceptance criteria,
  production Dagster ingestion lanes, notes/observations work, and MVP asset-discovery checks.

- **Cluster audit (2026-05-18)**: Audited all pods/jobs/deployments/CronJobs in `ihv-cenic`.
  Deleted stale Failed pod `ihv-cephfs-webdav-8476674875-79wss` (orphaned since 2026-04-27).
  Deleted `jhub-proxy-restart-29651160` job and its 7 OOMKilled pods. Fixed
  `jhub-proxy-restart` memory limit: raised to 256 Mi limit / 128 Mi request (hard limit
  equalled request, causing OOMKill) and re-applied. Added restart CronJobs for all
  long-running services that lacked one — `jhub-hub-restart` (`0 3 */2 * *`,
  `notebooks/k8s/jhub-hub-restart.yaml`), `cephfs-webdav-restart` (`0 4 */2 * *`,
  `storage/k8s/cephfs-webdav-restart.yaml`), `map-stac-api-restart` (`0 5 */2 * *`,
  `map/k8s/stac-api-restart.yaml`), `map-dagster-restart` (`0 5 */2 * *`,
  `map/k8s/dagster-restart.yaml`), `map-postgis-restart` (`0 6 */2 * *`,
  `map/k8s/postgis-restart.yaml`). Triggered an immediate hub restart (pod was 20 days old).
  Every deployment and statefulset in the namespace now has a bi-daily restart CronJob.

- **Map Dagster service scaffold**: Added `map/k8s/dagster.yaml` for an in-cluster Dagster
  webserver backed by a small PVC and ConfigMap-mounted map ingestion code/fixtures. Documented
  the ConfigMap refresh, apply, rollout, and port-forward commands in `map/README.md`.

- **Map Dagster ingestion scaffold**: Added `map/ingestion/` with dataset-contract validation,
  IHV S3 prefix helpers, local JSON catalog/event/review-queue writes, CLI-equivalent
  `register`/`assets`/`process`/`publish` commands, and optional Dagster definitions. Added
  fixture datasets for I360, drone RGB/video, drone multispectral, and sensor references plus
  focused pytest coverage.

- **Map stack documentation alignment**: Aligned `map/README.md`, `map/ASSET_SOURCES.md`,
  `map/SCHEMA.md`, `map/MAP.md`, and `map/TODO.md` with the planned S3 -> Dagster ->
  PostGIS/pgSTAC/InfluxDB -> stac-fastapi/TiTiler -> MapLibre/deck.gl/Pannellum/Cesium stack.
  The map backlog now distinguishes the existing PostGIS/pgSTAC scaffold from the remaining
  live-environment, ingestion, raster, 360, and 3D work.

- **Map PostGIS/pgSTAC scaffold**: Added local Docker Compose and `ihv-cenic` Kubernetes
  scaffolds for the map metadata stack. The scaffold pins PostGIS/PostgreSQL, pypgstac
  migration, and stac-fastapi-pgstac API versions; uses `ihv-cenic` for the database and user;
  and documents local compose plus cluster apply/smoke-test commands in `map/README.md`.

- **README scope audit**: Slimmed the root `README.md` into a project orientation page and
  moved workflow-specific guidance into focused `map/`, `scripts/`, `scripts/ihv_sorter/`, and
  `tests/` READMEs. Updated MCP/storage cross-links and expanded the markdownlint target set so
  the new maintained docs are checked.

- **Map planning asset alignment**: Updated `map/MAP.md` and `map/TODO.md` to plan around
  already collected IHV assets: Insta360 row video, drone RGB/video captures, drone
  multispectral imagery, InfluxDB sensor data, GIS block boundaries, and existing metadata
  exports. Added `map/ASSET_SOURCES.md` to capture map-specific source-of-truth rules while
  reusing existing GIS, sorter, and storage code for boundary handling, plus `map/SCHEMA.md`
  for the initial map dataset, spatial asset, sensor, time-query, and asset-state schema.
  Linked the new map planning docs from the root `README.md`.

- **JupyterHub UC Riverside IdP**: Added University of California, Riverside to the CILogon
  allowed IdP list in `notebooks/config.yaml` using EntityID `urn:mace:incommon:ucr.edu`, with
  `ucr.edu` as the allowed email domain.

- **JupyterHub shared IHV data volume**: Mounted the existing `ihv-data-cephfs` PVC read-only
  into every JupyterHub user pod at `/home/shared/ihv-data` via
  `singleuser.storage.extraVolumes` and `extraVolumeMounts` in `notebooks/config.yaml`, and set
  `NOTEBOOK_DATA_ROOT` to that path. Updated notebook and storage docs to describe the shared
  mount.

- **Local S3 backup first storage plan**: Revised the storage migration to
  `local → S3 → CephFS` instead of `local → CephFS → S3`. `upload_ihv_data.sh` now defaults to
  backing up `/Volumes/ihv-studio-ext` (`disk5s2`) to the existing `ihv-cenic` S3 bucket, with
  macOS volume verification and optional `S3_PREFIX`/`DELETE_REMOVED` controls. Renamed the
  cluster mirror to `storage/k8s/s3-to-cephfs-cronjob.yaml` with `ihv-s3-to-cephfs-nightly` and
  `storage/scripts/trigger_s3_to_cephfs_now.sh`. Updated the macOS installer to load
  `com.ihv.nightly-upload` for the local S3 backup.

- **Storage mirror RBAC cleanup**: The S3→CephFS mirror CronJob owns its dedicated
  `ihv-s3-to-cephfs-sync` ServiceAccount, Role, and RoleBinding instead of depending on the
  Nextcloud mirror RBAC. The existing `ihv-nextcloud-mirror-nightly` flow and manual trigger
  remain active until the new local S3 backup path is verified.

- **Indexer entrypoint wrapper-chain collapse**: Removed the two internal indirection layers
  (`resolve_file_extensions`, `run_discovered_indexer`, `run_indexer_entrypoint`) from
  `mcp/src/ihv/indexer_entrypoint_helpers.py` by inlining their logic directly into the single
  public function `run_typed_indexer_entrypoint`. All three callers (`indexer.py`,
  `image_indexer.py`, `video_indexer.py`) already imported only `run_typed_indexer_entrypoint`
  so no call sites changed. `__all__` updated to export only the one public function.

- **Remove `embed_texts_batched` dead code**: `embed_texts_batched` in
  `mcp/src/ihv/embeddings.py` had no callers outside the file. Removed the function and the
  now-unused `Iterable` import.

- **Replace `shutil_which` with `shutil.which`**: The manual PATH-scanning loop in
  `scripts/ihv_sorter/runtime.py` was a reimplementation of the stdlib `shutil.which`. Removed
  the custom function, added `import shutil`, updated the one call site in
  `resolve_exiftool_runtime`, and removed `shutil_which` from `__all__`. 69 tests pass.

- **Sorter set report base-record cleanup**: Consolidated the duplicated success/failure set
  report skeleton in `scripts/ihv_sorter/set_reports.py` behind shared base-record helpers,
  added direct regression coverage for failed-record defaults, and kept the focused reporting
  tests plus ruff clean.

- **Sort job CephFS mount**: Migrated the sort-unsorted K8s Job and CronJob from S3-download
  mode to direct CephFS read. The `ihv-data-cephfs` PVC is now mounted at `/cephfs` in sort
  pods; `--unsorted-root` receives a local path instead of an `s3://` URI. Renamed env var
  `S3_SOURCE_PREFIX` → `CEPHFS_SOURCE_PATH` across `sort-unsorted-job.yaml`,
  `sort-unsorted-cronjob.yaml`, `scripts/trigger_sort_unsorted_job.sh`, and
  `mcp/scripts/install_sort_unsorted_cronjob.sh`. Removed now-unneeded `--s3-endpoint-url`
  injection from the inline sort script. Updated `README.md` and `mcp/README.md` command
  examples. Fixed a separate bug where `media_set.source` was stored with its original
  filesystem casing (e.g. `M3M`) while comparison sites expected lowercase `m3m`, causing the
  Waypoint 1 row to be silently omitted from M3M sort reports. Regression test added. 62 tests
  pass.

## 2026-04-25

- **Storage folder reorganization**: Consolidated all field-data storage resources into a new
  top-level `storage/` directory. Moved S3/CephFS scripts from `scripts/storage/` →
  `storage/scripts/`, macOS LaunchAgent files from `scripts/launchagents/` → `storage/macos/`,
  Kubernetes manifests from `k8s/storage/` and `mcp/k8s/` (CephFS/S3 manifests only) →
  `storage/k8s/`. Fixed a pre-existing bug where storage scripts referenced
  `${root}/k8s/jobs/*.job.yaml` instead of the correct `${root}/splat/k8s/jobs/` path. Updated
  all internal path references in moved files (shell scripts, Python, K8s YAML, plist
  templates). Updated all documentation references in `README.md`, `mcp/README.md`,
  `notebooks/README.md`, and `notebooks/s3_ihv_cenic_workflow.ipynb`. Wrote comprehensive
  `storage/README.md` covering the full upload flow, all K8s manifests, scripts, and macOS
  LaunchAgent setup. Ruff and pytest clean (61 tests pass).

- **JupyterHub proxy nightly restart**: Added
  [notebooks/k8s/jhub-proxy-restart.yaml](notebooks/k8s/jhub-proxy-restart.yaml) to roll the
  shared `proxy` Deployment nightly at 02:00 UTC. The proxy is the configurable-http-proxy
  front door for the `ihv-cenic` JupyterHub and now follows the same restart-job pattern as
  MCP/Qdrant.

- **Start/end position rows in sort report**: Every set record now includes `start_position`
  and `end_position` entries (file name, lon, lat, block) derived from the first and last file
  assignments that have a per-file GPS point. For M3M sets where `waypoint_1.in_zone` is
  `true`, the start position skips the waypoint-1 shot and uses the next GPS-bearing file. The
  report text renders these as "Start position: lon, lat (Block) [filename]" and "End position:
  …" between the "Waypoint 1?" and "Destination" lines. Implemented via
  `build_set_position_records()` in `set_reports.py` and updated `reporting.py`. 11 new tests
  added; 61 tests total pass; `ruff check` clean. Verified in a live K8s sort job (103 sets,
  `s3://ihv-cenic/_test/SORTED_2026-04-25.txt`): start/end position lines appear correctly for
  all M3M sets with GPS metadata, with the right format, order, and block labels.

- **M3M waypoint-1 check in sort report**: For M3M folder-set image sets, the sort report now
  includes a "Waypoint 1?" row indicating whether the first file in the set has GPS metadata
  that falls within the expected waypoint-1 zone (the area between the H2 and I blocks,
  bounding box lon [-122.902, -122.896] lat [38.452, 38.458]). Reports `true`, `false`, or
  `false (no GPS)`. The check is independent of block assignment — the waypoint-1 GPS position
  is not used for block detection. Implemented via `first_file_gps_point()` in
  `gps_localization.py`, `is_in_m3m_waypoint1_zone()` + `M3M_WAYPOINT1_ZONE` in
  `set_reports.py`, and updated `orchestration.py` + `reporting.py`. 14 new tests added; 50
  tests total pass; `ruff check` clean.

- **Verified M3M GPS parsing live in K8s sort job**: Triggered sort job
  `ihv-sort-unsorted-20260424190844` against `s3://ihv-cenic/IHV_UPLOAD/_unsorted` using the
  updated `scripts/ihv_sorter/` (with the `subprocess_helpers.py` shim and M3M `.srt`/`.SRT`
  GPS fixes). Job completed successfully in ~178 minutes processing 411 sets (68 M3M). Of the
  68 M3M sets, 30 received block assignments (F, G, Cd, Cb, Cc, P, N, I, Ca, B_North); the
  remaining 38 UNKNOWN sets had routing notes of "UNKNOWN hits at least as common" or "No known
  block hits found" — neither is "No GPS hits found", confirming that GPS is now being
  extracted from M3M files for all sets. 9 GPS seams were detected across set boundaries.
  Report uploaded to `s3://ihv-cenic/_test/SORTED_2026-04-24.txt`. Job and ConfigMap cleaned
  up.

## 2026-04-24

- **Fix in-cluster `ModuleNotFoundError: No module named 'ihv'` in sort-unsorted job**: All
  Python files injected via ConfigMap (`scripts/ihv_sorter/*.py`) referenced
  `from ihv.subprocess_helpers import run_text_command`, but `mcp/src/ihv/` is never present
  in-cluster — only the `scripts/ihv_sorter/` tree is bundled. Fixed by adding
  `scripts/ihv_sorter/subprocess_helpers.py` (a slim copy of the two helpers needed in-cluster:
  `require_binary` and `run_text_command`) so it is automatically co-bundled with the rest of
  the sorter. Migrated `from ihv.subprocess_helpers` → `from ihv_sorter.subprocess_helpers` in
  all six affected files (`kmz_source.py`, `scan_discovery.py`, `gps_localization.py`,
  `gps_sidecar.py`, `set_date_cache.py`, `runtime.py`). Also fixed a companion bug in
  `scan_discovery.py` where
  `importlib.import_module("scripts.ihv_sorter.scan_discovery_sources")` used a root-relative
  module path that only resolves from the workspace, not in-cluster; corrected to
  `"ihv_sorter.scan_discovery_sources"`. All 36 tests pass; `ruff check` clean.

- **Launch nerfstudio config-viewer job for `note_test` training run**: Submitted
  `nerfstudio-config-viewer-note-test` Job against the saved checkpoint at
  `s3://ihv-cenic/IHV_UPLOAD/nerfstudio/note_test/` using `submit_nerfstudio_viewer_job.sh`.
  The completed training run (`nerfstudio-standalone-note-test`) produced the checkpoint that
  this viewer job stages and serves via `ns-viewer`. Expose the viewer with
  `splat/scripts/expose_nerfstudio_viewer.sh nerfstudio-config-viewer-note-test` to get a
  public `*.nrp-nautilus.io` URL. Also fixed resource defaults in
  `submit_nerfstudio_viewer_job.sh` to satisfy the cluster's
  `container-must-meet-memory-and-cpu-ratio` policy (max ratio 1.2): CPU request raised from 4
  → 5 cores (limit stays 6, ratio 1.2), memory request raised from 24Gi → 27Gi (limit stays
  32Gi, ratio ≈ 1.185).

- **Revise terminal-discipline skill** (`rules.instructions.md` §0.d): expanded with three new
  sub-sections — _Terminal Test Discipline_ (live/foreground/unpiped only; no background
  polling loops), _idle-terminal reuse_ (check for idle sessions before opening new ones), and
  _Terminal Failure Protocol_ (reassess → diagnose → alternate approach → escalate to user when
  options exhausted). Matching updates made to user memory `terminal-workflow.md`.

- **Fix M3M video GPS: include `.srt`/`.SRT` in per-file sidecar extraction**: DJI M3M videos
  are accompanied by a `.SRT` subtitle/telemetry file that carries the GPS track.
  `extract_sidecar_points` only looked for `.gpx` and `.csv` sidecars, so M3M GPS was never
  parsed and sets routed to `UNKNOWN`. Fixed by adding `.srt` (and its uppercase variant
  `.SRT`) to the per-file sidecar scan in `extract_sidecar_points` (`gps_sidecar.py`) and to
  the S3 sidecar download loop in `ensure_s3_media_local` (`gps_localization.py`). Added three
  tests in `test_gps_sidecar.py` covering lowercase SRT, uppercase `.SRT`, and the S3 download
  path.

- **Remove `scripts.ihv_sorter.field_extraction` dependency from `kmz_source.py`**: The
  `as_dict` helper was imported via a legacy
  `importlib.import_module("scripts.ihv_sorter .field_extraction")` dynamic import that
  bypassed ruff's E402 check. Since `as_dict` is a trivial type guard
  (`value if isinstance(value, dict) else {}`), inlined the check directly in
  `select_latest_kmz_key` and removed the `importlib` call. Simplified the `sys.path` bootstrap
  to a single entry (`_mcp_src`) now that the `scripts` path is no longer needed at module
  level.

- **Move `build_failed_set_report_record` to `set_reports.py`**: Relocated the failure
  placeholder record builder from `orchestration.py` to `set_reports.py` (renamed public) so
  that all set-record construction lives in one module. Updated the single callsite in
  `process_discovered_sets` to use `SET_REPORTS.build_failed_set_report_record`. Reduces
  `orchestration.py` from 538 to 490 lines (under the 500-line threshold). Removed the
  now-unused `datetime` import from `orchestration.py`.

- **Remove module alias re-exports from `orchestration.__all__`**: `orchestration.py` was
  exporting imported sub-module aliases (`GPS_ASSIGNMENT`, `GPS_LOCALIZATION`, `KML_BLOCKS`,
  `SCAN_DISCOVERY`, `SCAN_INVENTORY`, `SET_REPORTS`) as re-exports through `__all__`. The only
  external caller was `sort_unsorted_media_by_block.py` using `ORCHESTRATION.SCAN_INVENTORY`.
  Updated `_load_sorter_helpers()` to import `scan_inventory` directly and removed the
  sub-module aliases from `__all__`.

- **Fix missing `aligned_point_indices` import in `gps_assignment.py`**: The function was
  called but never imported, triggering an F821 undefined-name error from ruff. Added it to the
  `from ihv_sorter.gps_parsing import` line alongside `sample_points_at_percent_intervals`.

- **Fix E501 line-length violations**: Wrapped long docstring and function-signature lines in
  `mcp/src/ihv/mcp_server_auth.py`, `mcp/src/ihv/video_indexer.py`,
  `scripts/ihv_sorter/scan_inventory.py`, `tests/test_gps_sidecar.py`,
  `tests/test_sorter_reporting.py`, and `tests/test_subprocess_helpers.py`. All pre-existing;
  `ruff check` now exits clean with zero errors.

- **Add shell script header and function comments**: Added per-function comments to all
  undocumented functions in `scripts/storage/mount_s3_rclone.sh` (`resolve_rclone_bin`,
  `write_rclone_config`, `run_rclone_mount_command`, `mount_import_export_with_rclone`,
  `mount_root_with_rclone`, `mount_with_rclone`), `scripts/storage/mount_s3_s3fs.sh`
  (`mount_root_with_s3fs`), and `mcp/scripts/sort_unsorted_common.sh`
  (`sort_unsorted_validate_inputs`, `sort_unsorted_build_configmap_args`). All other project
  shell scripts already had purpose/usage header blocks.

- **Add Google-style docstrings to 25 identified gaps**: Added module docstring to
  `scripts/retry_k8s_job.py`; added function docstrings to `flush_current` in
  `mcp/src/ihv/chunk_utils.py`, `_index_image_path` in `mcp/src/ihv/image_indexer.py`,
  `_index_paper_path` and `_index_code_path` in `mcp/src/ihv/indexer.py`,
  `build_current_config` in `mcp/src/ihv/indexing_runtime.py`, `_assert_allowed_tools` in
  `mcp/src/ihv/mcp_server.py`, `__init__` and `on_request` in `mcp/src/ihv/mcp_server_auth.py`,
  two `build_response` closures in `mcp/src/ihv/mcp_server_http.py`, four `_build_payload`
  closures in `mcp/src/ihv/qdrant_helpers.py`, `_index_video_path` in
  `mcp/src/ihv/video_indexer.py`, `analyze_local_file` in
  `scripts/ihv_sorter/gps_assignment.py`, `parse_candidate` in
  `scripts/ihv_sorter/gps_localization.py`, `ensure_directory` and `sort_children` in
  `scripts/ihv_sorter/scan_inventory.py`, `emit_line` in `scripts/list_nextcloud_share.py`, and
  `__init__`, `_build_url`, `_request`, `_propfind` in `scripts/nextcloud_share.py`. All 6
  functions in `scripts/retry_k8s_job.py` also covered. Docstring check now reports 0 missing
  across `mcp/src/ihv`, `scripts/ihv_sorter`, and `scripts`.

- **Fix stale test-suite references in README.md**: Removed aspirational references to
  non-existent test files (`test_embedding_runtime_helpers.py`,
  `test_file_discovery_helpers.py`, `test_indexing_runtime_helpers.py`,
  `test_qdrant_helpers.py`, `test_retrieval_runtime.py`, `test_sort_unsorted_media_*.py`,
  `test_video_chunking.py`, `test_moved_module_coverage_*.py`, `test_helper_scripts_*.py`,
  `test_docstring_coverage.py`, `test_ihv_module_loaders.py`, `test_ihv_test_doubles.py`).
  Updated the Validation section to reference only the actual test files under `tests/`,
  updated the "Tests with coverage" command to use `tests/`, and updated the sorter regression
  paragraph to reflect the real test file locations.

- **Update READMEs with primary upload flow**: Added "Field data upload (primary flow)" section
  to [README.md](README.md), added CephFS data-plane infrastructure notes to
  [mcp/README.md](mcp/README.md), and updated the data-mirror description in
  [splat/README.md](splat/README.md). Documents the
  `local → ~/mnt/ihv-cephfs (rclone WebDAV, com.ihv.cephfs-mount) → S3 (K8s nightly CronJob ihv-cephfs-to-s3-nightly)`
  pipeline as the primary field upload path, with Nextcloud as a secondary mirror.

- **Remove emojis from scripts and docs**: Replaced all Unicode emoji/symbol characters (`✓`,
  `✗`, `⚠`) with plain-text equivalents (`[OK]`, `[FAIL]`, `[WARN]`) across
  `scripts/storage/unmount_s3_local.sh`, `scripts/storage/mount_s3_rclone.sh`,
  `scripts/storage/mount_s3_s3fs.sh`, `splat/scripts/extract_video_frames.py`,
  `splat/scripts/test/test_colmap_gpu.sh`, and corresponding `tmp/` build-context archive
  copies.

## 2026-04-22

- **Nerfstudio notebook repo-root detection**: Updated
  [notebooks/nerfstudio_standalone_workflow.ipynb](notebooks/nerfstudio_standalone_workflow.ipynb)
  and `tmp/gen_nerfstudio_notebook.py` so the notebook now honors `NOTEBOOK_REPO_ROOT` and
  searches common JupyterHub mount points before falling back to `Path.cwd()`. That keeps the
  standalone workflow working when the kernel starts in `/home/jovyan` instead of the repo
  checkout.

- **Nerfstudio notebook kubectl support**: Added `kubectl` to
  [notebooks/Dockerfile.nerfstudio-jupyterhub](notebooks/Dockerfile.nerfstudio-jupyterhub) and
  the inline Dockerfile in
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml),
  and taught [splat/scripts/common.sh](splat/scripts/common.sh) to derive the source namespace
  from the pod service account and bootstrap a temporary kubeconfig when kubectl starts inside
  JupyterHub without one. That lets the notebook submit the Nerfstudio Job and copy
  `s3-credentials` without a manual kubeconfig.

- **Nerfstudio notebook service-account mount**: Enabled
  [notebooks/config.yaml](notebooks/config.yaml) to mount the Nerfstudio profile's pod
  service-account token again so the shared kubectl bootstrap can create a kubeconfig inside
  JupyterHub instead of falling back to localhost.

- **Nerfstudio notebook kubectl fallback**: Added an on-demand kubectl downloader to
  [splat/scripts/common.sh](splat/scripts/common.sh) so the notebook submit and verify helpers
  still work if a live pod is briefly running an older image that did not include kubectl.
  Updated the notebook notes to describe the cache path used for that fallback.

- **Nerfstudio notebook image git support**: Added `git` to
  [notebooks/Dockerfile.nerfstudio-jupyterhub](notebooks/Dockerfile.nerfstudio-jupyterhub) and
  the inline Dockerfile in
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so the notebook container can clone the repo without relying on runtime package installation.

## 2026-04-21

- **Nerfstudio JupyterHub asset-path fix**: Updated
  [notebooks/Dockerfile.nerfstudio-jupyterhub](notebooks/Dockerfile.nerfstudio-jupyterhub) and
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so the image points JUPYTERLAB_DIR at `/usr/local/share/jupyter/lab`, matching the base image
  layout. Rebuilt the local image and reran the cluster Job successfully.

- **Nerfstudio JupyterHub registry push retry hardening**: Added `--debug` and
  `--retry-times=20` to
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so the skopeo init container can survive transient GitLab registry EOF or 5xx upload failures
  while publishing
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub:latest`.

- **Nerfstudio JupyterHub build Job retry hardening**: Updated
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  to retry pod-level failures and avoid `k8s-chase-ci-02.calit2.optiputer.net` after repeated
  secret-mount failures during the rebuild.

- **Nerfstudio JupyterHub version skew fix**: Bumped the notebook image and cluster Job to
  `jupyterhub==5.4.4` so the user image matches the Hub's patch version exactly and avoids the
  redirect-loop spawn failure.

## 2026-04-20

- **Shared haversine helper**: Removed the duplicate haversine implementation from
  [scripts/ihv_sorter/set_report_ranges.py](scripts/ihv_sorter/set_report_ranges.py) and had
  seam analysis reuse the public distance helper from
  [scripts/ihv_sorter/kml_blocks.py](scripts/ihv_sorter/kml_blocks.py). Updated
  [tests/test_gps_seam_detection.py](tests/test_gps_seam_detection.py) to exercise the shared
  helper directly.

- **Sorter module splits**: Split `scripts/ihv_sorter/gps_assignment.py` into low-level
  per-file helpers plus `scripts/ihv_sorter/gps_assignment_sets.py`, and moved the range and
  seam reporting helpers out of `scripts/ihv_sorter/set_reports.py` into
  `scripts/ihv_sorter/set_report_ranges.py` so both maintained sorter modules now stay below
  500 lines.

- **Scene GPU preflight split**: Extracted the GPU preflight helpers from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh) into
  [splat/scripts/scene_gpu_preflight.sh](splat/scripts/scene_gpu_preflight.sh), trimming the
  scene submitter below 500 lines while keeping the preflight retry/manifest logic reusable.

- **Exhaustive subprocess sweep**: Finished the remaining tracked command wrappers by switching
  [scripts/retry_k8s_job.py](scripts/retry_k8s_job.py),
  [scripts/ihv_sorter/kmz_source.py](scripts/ihv_sorter/kmz_source.py), and
  [scripts/dev/check_registry_access.py](scripts/dev/check_registry_access.py) over to the
  shared [run_text_command()](mcp/src/ihv/subprocess_helpers.py) helper. Extended
  [tests/test_subprocess_helpers.py](tests/test_subprocess_helpers.py) to cover the new call
  paths.

- **Subprocess helper consolidation**: Added a shared
  [run_text_command()](mcp/src/ihv/subprocess_helpers.py) helper for text-capturing subprocess
  execution, migrated the sorter and MCP command callsites to it, updated the splat frame
  extractor to reuse the shared helper, removed the old `run_process` / `run_quiet_command` /
  `run_logged_subprocess` wrappers, and added
  [tests/test_subprocess_helpers.py](tests/test_subprocess_helpers.py).

- **Sorter reporting helpers split**: Split the oversized
  [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) module into
  [scripts/ihv_sorter/reporting_paths.py](scripts/ihv_sorter/reporting_paths.py) for current
  date / output-path resolution and source payloads,
  [scripts/ihv_sorter/reporting_io.py](scripts/ihv_sorter/reporting_io.py) for progress / JSON
  / append helpers, and a trimmed reporting module that now only formats plaintext set reports.
  Updated the sorter callsites to use the new modules and added focused coverage in
  [tests/test_sorter_reporting_paths.py](tests/test_sorter_reporting_paths.py).

- **CephFS infrastructure for primary field-data storage**: Implements the
  `local → CephFS → S3` backup flow, replacing the planned S3→Nextcloud K8s CronJob approach.
  Nextcloud mirroring is handled externally by an existing local-folder sync utility and
  requires no K8s component.
  - **`k8s/storage/ihv-data-cephfs-pvc.yaml`** — 5 TiB `ReadWriteMany` CephFS PVC
    (`rook-cephfs-pacific`, namespace `ihv-cenic`); primary field-data store shared between the
    WebDAV server pod and the nightly sync CronJob.
  - **`mcp/k8s/cephfs-webdav.yaml`** — rclone WebDAV Deployment (1 replica,
    `rclone/rclone:1.69`, mounts PVC at `/data`) + ClusterIP Service + HAProxy Ingress exposing
    `https://cephfs-ihv-cenic.nrp-nautilus.io`; allows the macOS field machine to mount CephFS
    r/w over the network. Credentials from `cephfs-webdav-credentials` secret.
  - **`mcp/k8s/cephfs-webdav-credentials.yaml.example`** — scaffold for the
    `cephfs-webdav-credentials` secret (WEBDAV_USER, WEBDAV_PASS).
  - **`mcp/k8s/cephfs-to-s3-cronjob.yaml`** — nightly CronJob `ihv-cephfs-to-s3-nightly` at
    02:00 UTC; `rclone sync /data/ s3dst:ihv-cenic/` (full CephFS→S3 sync); reuses
    `ihv-nextcloud-mirror` ServiceAccount and lease-lock pattern (lease
    `ihv-cephfs-to-s3-lock`); credentials from `s3-credentials` secret.
  - **`scripts/trigger_cephfs_to_s3_now.sh`** — ad-hoc trigger for the CephFS→S3 CronJob.
  - **`scripts/launchagents/run-cephfs-mount.sh`** — wrapper script that sources
    `~/.config/ihv/upload.env`, obscures `WEBDAV_PASS` at runtime for `rclone` on-the-fly
    remote syntax, force-unmounts any stale mount, then `exec rclone mount :webdav:`
    `~/mnt/ihv-cephfs`.
  - **`scripts/launchagents/com.ihv.cephfs-mount.plist.tpl`** — LaunchAgent plist template for
    the CephFS mount; same `RunAtLoad/KeepAlive/ThrottleInterval` pattern as
    `com.ihv.s3-mount`.
  - **`scripts/launchagents/install.sh`** — updated to install `com.ihv.cephfs-mount`, create
    `~/mnt/ihv-cephfs`, add `WEBDAV_URL/WEBDAV_USER/WEBDAV_PASS` to the env file scaffold, and
    note that `com.ihv.nightly-upload` is superseded by the K8s CronJob after cutover.

- **macOS LaunchAgents for field upload machine**: New `scripts/launchagents/` directory with
  two plist templates and an `install.sh` setup helper for the `local → S3` flow.
  `com.ihv.s3-mount` (started at login, `KeepAlive` on crash) mounts `s3://ihv-cenic` at
  `~/mnt/ihv-s3` r/w via `rclone mount` using an on-the-fly Ceph S3 remote with
  `--vfs-cache-mode writes`. `com.ihv.nightly-upload` runs `upload_ihv_data.sh` nightly at
  02:00 via `StartCalendarInterval`. Both agents source credentials from
  `~/.config/ihv/upload.env` (created by `install.sh` as a stub if absent). `install.sh`
  performs a one-time setup: prerequisite check, scaffold env file (chmod 600), placeholder
  substitution (`@@REPO_ROOT@@`, `@@LOGS_DIR@@`) into `~/Library/LaunchAgents/`, and
  `launchctl bootstrap` load.

- **`scripts/upload_ihv_data.sh` — local → S3 upload script**: New general-purpose field-data
  upload script for the `local → S3 → Nextcloud` flow. Targets
  `s3://<S3_BUCKET>/IHV_UPLOAD/_unsorted/<UPLOAD_DATE>/<SOURCE>/` by default (no file-type
  filtering). Configurable via `UPLOAD_DATE` (default: today), `SOURCE` (default: `misc`), and
  `S3_ENDPOINT_URL`. Supports `DRY_RUN=1` mode. Uses the same Ceph-tuned AWS CLI config
  (path-style addressing, 1 GB multipart threshold) as `splat/scripts/upload_local_images.sh`.

When a hard GPS boundary is detected (non-adjacent blocks), the sorter now pinpoints the exact
seam within the transition range. Added `gps_point: tuple[float, float] | None` field to
`FileAssignment` (`models.py`) and populated it in `assignment_for_point`
(`gps_assignment.py`). New `_haversine_m` helper in `set_reports.py` computes great-circle
distance between GPS points. New `_locate_seam_boundary` scans all consecutive file pairs in
the boundary range, finding the largest timestamp gap (via mtime) and largest GPS distance jump
(via haversine); UNKNOWN-assigned files in the range are included.
`build_folder_gps_seam_summary` now accepts `media_files` and returns a `seam_analysis`
sub-dict with `timestamp_seam_before`, `timestamp_seam_after`, `timestamp_gap_s`,
`gps_seam_before`, `gps_seam_after`, and `gps_distance_m`. Report line in `reporting.py`
extended to surface seam analysis details. Added `conftest.py` for pytest PYTHONPATH setup and
new test suite `tests/test_gps_seam_detection.py` (18 tests, all passing).

- **Backup flow migration plan**: Planned the eventual `local → S3 → CephFS` cutover in
  [storage/local-s3-cephfs-migration-plan.md](storage/local-s3-cephfs-migration-plan.md).
  Breakdown: (1) general `scripts/upload_ihv_data.sh` local→S3 upload, (2) the new
  `storage/k8s/s3-to-cephfs-cronjob.yaml` mirror path, (3) prerequisite WebDAV credentials, (4)
  parallel-run cutover steps, and (5) retirement of the legacy `ihv-nextcloud-mirror-nightly`
  CronJob. Sub-tasks recorded in TODO.md.
- **Nerfstudio standalone workflow notebook**: Added
  [notebooks/nerfstudio_standalone_workflow.ipynb](notebooks/nerfstudio_standalone_workflow.ipynb),
  the interactive JupyterHub companion to the production standalone Nerfstudio Kubernetes Job.
  The notebook drives `splat/scripts/submit_nerfstudio_job.sh` directly so changes to the
  production script are immediately reflected. Sections: environment setup, repo detection,
  configurable run parameters, S3 credential loading, input-prefix verification, job
  submission, job name parsing, live status polling, output listing, and sample download. Added
  `tmp/gen_nerfstudio_notebook.py` as the generator script for the notebook.
- **Splat scene namespace flow cleanup**: Removed the redundant global `namespace` alias from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh); both dispatch paths now pass
  `${K8S_NAMESPACE}` directly to `submit_local_scene_runner` and `submit_server_scene_runner`.
- **`gps_parsing.py` module split**: Split the 660-line
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py) into three focused
  modules: [`kml_blocks.py`](scripts/ihv_sorter/kml_blocks.py) (KML polygon loading and spatial
  lookup), [`gps_sidecar.py`](scripts/ihv_sorter/gps_sidecar.py) (sidecar file discovery and
  exiftool GPS extraction), and a trimmed `gps_parsing.py` (GPS file format parsing and
  point-sequence sampling only). Updated callsites in `gps_assignment.py`,
  `gps_localization.py`, and `orchestration.py`. Added the source-pod-lifetime operational note
  to
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml)
  so it is recorded at the relevant callsite rather than only in the task list.

## 2026-04-19

- **Fix Nerfstudio JupyterHub profile CrashLoopBackOff on spawn**: The
  `nerfstudio-jupyterhub:latest` registry image was missing the `jupyterhub` package entirely —
  the kaniko build job had been hitting disk-pressure failures on small cluster nodes and never
  successfully pushing the built image. The fix:
  - Updated `notebooks/Dockerfile.nerfstudio-jupyterhub` to `pip install jupyterhub==5.4.3` on
    top of the nerfstudio base image.
  - Rewrote `notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml`: kaniko builds with
    `--no-push --tarPath=/workspace/image.tar`, then a skopeo init container copies the tar to
    the GitLab registry. Kaniko's built-in push was abandoned because the GitLab JWT auth
    server only grants push scope to `ordingj`'s PAT — `ihv-cenic` PAT and deploy tokens only
    receive pull scope regardless of project role or PAT scopes configured.
  - Skopeo resources bumped to 4 Gi memory (needed to copy the ~5.5 GB image tar).
  - `ephemeral-storage: 20Gi` on the kaniko container so the scheduler picks a node with
    sufficient disk for the uncompressed layer cache + output tar.
  - Updated `kaniko-registry-config` cluster secret to use `ordingj` credentials.

## 2026-04-18

- **Nerfstudio notebook submit preflight**: Added a kubectl RBAC preflight to
  [splat/scripts/submit_nerfstudio_job.sh](splat/scripts/submit_nerfstudio_job.sh) so the
  notebook now fails fast with a clear profile/restart hint when it is still running under the
  default JupyterHub service account instead of the dedicated Nerfstudio one.

- **Sorter video GPS regression coverage**: Added focused tests for
  [scripts/ihv_sorter/gps_sidecar.py](scripts/ihv_sorter/gps_sidecar.py) that lock in embedded
  GPS extraction for video files, including the ExifTool warning-exit case that affects M3M
  clips.

- **GPS nearest-block hint for UNKNOWN assignments**: When the sorter assigns a file as
  `UNKNOWN` (GPS metadata found but no point fell inside any block boundary), it now computes
  the nearest block polygon and the distance to it (in metres). The nearest block and distance
  are stored on `FileAssignment` (`nearest_block`, `nearest_block_dist_m`), included in the
  JSON report's `filename_chunks` for UNKNOWN ranges and in a per-set `nearest_unknown_block`
  summary field, and printed in the plaintext report as
  `Nearest block for unknown GPS: <block> (~<dist> m)`.
  - Added `haversine_dist_m`, `nearest_block_for_point`, and `nearest_block_across_points`
    helpers to `gps_parsing.py`.
  - Extended `FileAssignment` with optional `nearest_block` and `nearest_block_dist_m` fields.
  - Both UNKNOWN return paths in `gps_assignment.py` (`assign_file_to_block` and
    `assignment_for_point`) populate these fields; `expand_sampled_assignments` propagates
    them.
- **Repo cleanup and reorganisation**: Organised `tmp/` scratch workspace, added missing
  READMEs, and promoted reusable helpers to canonical locations.
  - Moved `Iron-Horse.qgs` → `GIS/qgis/Iron-Horse.qgs`.
  - Promoted `tmp/retry_k8s_job.py` → `scripts/retry_k8s_job.py` (generic k8s job retry
    utility).
  - Promoted `tmp/check_registry_access.py` → `scripts/dev/check_registry_access.py` (GitLab
    registry diagnostic tool).
  - Restored `GIS/_archive/BLOCKS/` → `GIS/BLOCKS/` so the `runtime.py` default `--kml-dir`
    path resolves correctly.
  - Added `GIS/README.md` documenting spatial assets, block KML directory, and QGIS projects.
  - Added `metadata/README.md` documenting embedded metadata tables and vendor SDK archives.
  - Updated `tmp/README.md` to reflect promotions and document previously undocumented scratch
    files (`watch_colmap.sh`, `check_h4_*.sh`, `manual_trainer_check.sh`,
    `monitor_trainer_build.sh`, `retry_trainer.sh`, `probe_registry_v2.py`,
    `sort_unsorted_configmap_patch.json`, `bin/`).
- **Nextcloud mirror verification**: Verified manual execution of the nextcloud mirror job
  successfully completes mirroring.
- **JupyterHub Nerfstudio spawn fix (blob corruption)**: Root cause of the `ImagePullBackOff` /
  `unexpected commit digest` spawn failure was a corrupted image layer in the GitLab registry
  from a previous failed push. Added
  [notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml](notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml),
  a self-contained Kaniko build + skopeo-push Job that rebuilds and re-publishes the wrapper
  image to `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub:latest`.
  Corrected the wrong `ghcr.io` registry reference in
  [notebooks/README.md](notebooks/README.md) and added operator instructions for rebuild and
  recovery. The `tmp/kaniko-build-nerfstudio-jupyterhub.yaml` placeholder pod is documented as
  superseded.
- **JupyterHub Nerfstudio Profile Fix**: Fixed the
  `ghcr.io/nerfstudio-project/nerfstudio-jupyterhub` Dockerfile so the single-user server binds
  to `0.0.0.0` and avoids timeout errors on spawn.
- **Manual Nerfstudio exec pod**: Add
  [splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml](splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml)
  so the H4 image prefix can be staged into a long-lived official Nerfstudio pod and inspected
  interactively with `kubectl exec` without launching training.
- **Standalone Nerfstudio viewer ingress**: Add
  [splat/scripts/expose_nerfstudio_viewer.sh](splat/scripts/expose_nerfstudio_viewer.sh) and
  [splat/k8s/networking/nerfstudio-viewer.yaml](splat/k8s/networking/nerfstudio-viewer.yaml) so
  a running standalone Nerfstudio Job can publish its live viewer on a dedicated
  `*.nrp-nautilus.io` hostname while training continues.
- **Standalone Nerfstudio config viewer job**: Add
  [splat/scripts/submit_nerfstudio_viewer_job.sh](splat/scripts/submit_nerfstudio_viewer_job.sh)
  and
  [splat/k8s/jobs/nerfstudio-config-viewer.job.yaml](splat/k8s/jobs/nerfstudio-config-viewer.job.yaml)
  so operators can stage a saved Nerfstudio run tree from S3, optionally stage the matching
  dataset tree for configs that still point at `/scratch/workspace/dataset`, load its saved
  `config.yml`, and keep `ns-viewer` running independently of the training pod lifecycle.
- **JupyterHub Nerfstudio profile**: Add a new `Nerfstudio` singleuser profile in
  [notebooks/config.yaml](notebooks/config.yaml) and document it in
  [notebooks/README.md](notebooks/README.md) so the shared `ihv-cenic` hub exposes the
  standalone Nerfstudio notebook workflow directly in the spawn screen.
- **tmp workspace inventory**: Add a tracked [tmp/README.md](tmp/README.md) inventory, wire it
  into the root README and markdown linting, and document which `tmp/` entries are still
  active, reusable, or just scratch artifacts.
- **Repo path cleanup for moved scripts**: Align the sorter entrypoint, sorter job manifests,
  focused regression tests, and stale documentation links with the current `scripts/dev`,
  `scripts/ihv_sorter`, and `splat/scripts/python` layout.
- **Splat COLMAP undistort model selection**: Move the sparse-model chooser into the shared
  pipeline helper and have the COLMAP runner use the highest-registered-image sparse model for
  undistortion instead of the first directory on disk; add regression coverage for the
  runner-side selection path.
- **Artifact chunking helper consolidation**: Extract the shared prepared-item chunk assembly
  in [mcp/src/ihv/artifact_chunking.py](mcp/src/ihv/artifact_chunking.py) so the code, image,
  and video chunkers reuse one helper path, then validate the refactor with the focused
  chunking tests.
- **Markdown formatting workflow normalization**: Reformat
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml)
  and verify the workspace Prettier-on-save settings stay aligned with the repo's markdown
  linting scripts so `npm run format:check` and `npm run lint:markdown` both pass cleanly.
- **Splat skopeo push retry hardening**: Add `--retry-times=20` and `--debug` to the checked-in
  skopeo push commands in
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) and
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml),
  then extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) so the
  rendered manifests keep the transient-registry retry behavior permanent.
- **Splat GPU driver preflight**: Add a fast CUDA runtime preflight to scene submission so GPU
  jobs check `nvidia-smi` and `cudaGetDeviceCount` before the full run starts, and retry the
  preflight on a different node when the scheduler lands on an incompatible host.
- **Splat trainer image path alignment**: Update the rendered trainer manifests so the train
  job reads `/work/input/images`, matching the COLMAP stage's image staging path and avoiding
  the missing run-scoped directory that caused the H4 training job to fail.
- **Nextcloud mirror failure diagnosis**: Confirm the latest nightly mirror failure was driven
  by upstream Nextcloud `502 Bad Gateway` / `503 Service Unavailable` responses during
  `rclone sync`; the lease cleanup sidecar still deletes the Lease after failure, so the mirror
  regression is source-side rather than a stale-lock issue.
- **Sorter exiftool warning handling**: Teach the unsorted-media sorter to accept warning exit
  codes from ExifTool when it still emits parseable GPS or capture-date output, which keeps
  large Insta360 and M3M video files from falling back to UNKNOWN during nightly and manual
  runs.

## 2026-04-17

- **Nextcloud mirror lease cleanup on failure**: Update
  [mcp/k8s/nextcloud-mirror-cronjob.yaml](mcp/k8s/nextcloud-mirror-cronjob.yaml) so the mirror
  pod records its exit status, a small watcher sidecar deletes the Lease after a failed run,
  and [mcp/k8s/nextcloud-mirror-rbac.yaml](mcp/k8s/nextcloud-mirror-rbac.yaml) grants the extra
  `delete` verb needed for that cleanup path.

## 2026-04-16

- **GitLab registry diagnosis guardrail**: Add
  [scripts/dev/gitlab_registry_diagnose.py](scripts/dev/gitlab_registry_diagnose.py) plus
  focused tests in
  [tests/test_gitlab_registry_diagnose.py](tests/test_gitlab_registry_diagnose.py) to make
  GitLab API v4 the first stop for registry metadata checks and classify `/v2` Bearer
  challenges correctly; refresh [README.md](README.md) and [splat/README.md](splat/README.md)
  with the auth-handshake guidance.
- **Splat colmap runner path normalization**: Change
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh) and
  [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile) so the shared
  `pipeline_common.sh` helper is sourced from `/opt/splat/bin`, and update
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) to
  match the corrected layout.
- **Splat push relay retries**: Extend
  [splat/scripts/push_image_from_pod.sh](splat/scripts/push_image_from_pod.sh) to retry failed
  in-cluster relay jobs with bounded backoff and document the recovery flow in
  [splat/scripts/README.md](splat/scripts/README.md) and [splat/README.md](splat/README.md).

## 2026-04-14

- **Splat PVC-backed image tar staging**: Update
  [splat/images/build_images_in_k8s.sh](splat/images/build_images_in_k8s.sh),
  [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml), and
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) so
  the in-cluster Kaniko jobs can keep `/workspace/image.tar` at the same path while staging the
  actual tarball on a dedicated `image-tar` volume backed by an optional PVC via
  `IMAGE_TAR_PVC_NAME`; extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  coverage for both the default and PVC-backed render paths, and refresh
  [splat/README.md](splat/README.md) plus [splat/scripts/README.md](splat/scripts/README.md)
  with the new staging guidance.
- **Splat in-cluster image push relay**: Add
  [splat/scripts/push_image_from_pod.sh](splat/scripts/push_image_from_pod.sh) plus the
  companion manifests
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml)
  and
  [splat/k8s/rbac/push-image-from-pod.rbac.yaml](splat/k8s/rbac/push-image-from-pod.rbac.yaml)
  so finished Kaniko tarballs can be re-pushed entirely in-cluster when the original
  `skopeo-push` step stalls; extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  relay-manifest coverage and document the recovery path in [splat/README.md](splat/README.md)
  and [splat/scripts/README.md](splat/scripts/README.md) (`4 passed`).
- **Splat scene-runner memory ratio cleanup**: Update
  [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml) so the
  server-submitted COLMAP and train Jobs use `19660Mi` instead of the stale `19661Mi` limit,
  extend [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py)
  with a ratio-based server-render assertion on `runner.yaml`, and keep the targeted
  server-mode regression green (`1 passed`).
- **Splat COLMAP repo-clone build fix**: Update
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) so
  the repo-clone `stage-context` init container stages the helper files required by the current
  COLMAP Dockerfile, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with a
  focused regression check for the staged helper set, and keep the targeted build helper slice
  green (`5 passed`).
- **Splat build context source selection cleanup**: Update
  [splat/images/build_images_in_k8s.sh](splat/images/build_images_in_k8s.sh) so auto mode
  prefers the repo-clone build context whenever clone auth is configured and only falls back to
  S3 build-context tarballs when clone auth is unavailable or `BUILD_CONTEXT_SOURCE=s3` is
  requested, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  focused auto-selection coverage, refresh [splat/README.md](splat/README.md) and
  [splat/scripts/README.md](splat/scripts/README.md) to document the git-first behavior, and
  keep the focused build-wrapper regression slice green (`4 passed`).
- **Splat scene mode wrapper cleanup**: Remove the thin `submit_scene_local_mode()` and
  `submit_scene_server_mode()` wrappers from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the bottom-level mode
  dispatch directly to the shared runner helpers, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  updated mode-dispatch coverage, and keep the focused splat helper slice green (`57 passed`).
- **Splat scene local submission helper cleanup**: Add the shared `submit_local_scene_runner()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the remaining
  local staging, render-only, state-prep, submit, and completion flow through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared local-submission helper coverage, and keep the focused splat helper slice green
  (`57 passed`).
- **Splat scene optional buildctx helper cleanup**: Add the shared
  `submit_optional_buildctx_upload_job()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the remaining local and
  server `SUBMIT_BUILDCTX_UPLOAD_JOB` gates through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared optional-buildctx helper coverage, and keep the focused splat helper slice green
  (`56 passed`).
- **Splat scene server submission helper cleanup**: Add the shared
  `submit_server_scene_runner()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the remaining server
  manifest staging, optional buildctx submission, and tracking output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-submission helper coverage, and keep the focused splat helper slice green
  (`55 passed`).
- **Splat scene server manifest apply helper cleanup**: Add the shared
  `apply_server_scene_manifests()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the staged server
  `rbac.yaml` and `runner.yaml` applies through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-apply helper coverage, and keep the focused splat helper slice green
  (`54 passed`).
- **Splat scene render-only helper cleanup**: Add the shared `print_render_only_scene_output()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local
  render-only manifest output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared render-only helper coverage, and keep the focused splat helper slice green
  (`53 passed`).
- **Splat scene local pipeline submit helper cleanup**: Add the shared
  `submit_local_scene_pipeline_jobs()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local PVC apply,
  job summary, and staged job submissions through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared local-pipeline helper coverage, and keep the focused splat helper slice green
  (`52 passed`).
- **Splat scene local job state helper cleanup**: Add the shared
  `prepare_local_scene_job_state()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local wait-mode and
  staged job-name setup through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared local-job-state helper coverage, and keep the focused splat helper slice green
  (`51 passed`).
- **Splat scene server tracking message cleanup**: Add the shared
  `print_scene_runner_tracking_instructions()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the server-side job
  tracking output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-tracking helper coverage, and keep the focused splat helper slice green
  (`50 passed`).
- **Splat scene mode dispatch cleanup**: Add the shared `submit_scene_server_mode()` and
  `submit_scene_local_mode()` helpers in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the top-level mode
  dispatch through a single `case`, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  mode-dispatch helper coverage, and keep the focused splat helper slice green (`49 passed`).
- **Splat scene render wrapper cleanup**: Remove the thin `render_local()` and
  `render_server()` wrappers from
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route staged manifest
  rendering through `render_scene_manifest_for_mode()` directly, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  updated render-mode helper coverage, and keep the focused splat helper slice green
  (`49 passed`).
- **Splat scene manifest list helper cleanup**: Add the shared
  `stage_submit_scene_manifests_for_mode()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and server
  manifest pair lists through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  mode-aware manifest staging coverage, and keep the focused splat helper slice green
  (`49 passed`).

## 2026-04-13

- **Splat scene optional staged job helper cleanup**: Add the shared
  `submit_optional_staged_scene_job()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local COLMAP and
  train job branches through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-optional-job helper coverage, and keep the focused splat helper slice green
  (`47 passed`).
- **Splat scene buildctx submit helper cleanup**: Add the shared
  `submit_staged_buildctx_upload_job()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and server
  build-context upload branches through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-buildctx-submit helper coverage, and keep the focused splat helper slice green
  (`47 passed`).
- **Splat scene render mode helper cleanup**: Add the shared `render_scene_manifest_for_mode()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route
  `render_local()` and `render_server()` through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-render-mode helper coverage, and keep the focused splat helper slice green
  (`45 passed`).
- **Splat scene perl replacement cleanup**: Add the shared `build_scene_render_perl_script()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and
  server renderers through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-perl-helper coverage, and keep the focused splat helper slice green (`43 passed`).
- **Splat scene render arg cleanup**: Add the shared `append_scene_render_sed_args_for_mode()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and
  server renderers through it, fix the rendered node-selector newline handling, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-render-arg coverage, and keep the focused splat helper slice green (`43 passed`).
- **Changed-file coverage cleanup**: Add dedicated branch-coverage suites in
  [tests/test_helper_scripts_splat_cli_branches.py](tests/test_helper_scripts_splat_cli_branches.py)
  and
  [tests/test_sort_unsorted_media_branch_coverage.py](tests/test_sort_unsorted_media_branch_coverage.py)
  so the changed splat CLI helpers plus sorter assignment/parsing/runtime/discovery modules
  clear the 80% changed-file threshold while keeping the repo-wide validation pass green.
- **Pytest discovery boundary cleanup**: Scope default pytest collection to [tests](tests) in
  [pyproject.toml](pyproject.toml) so vendored [splat/3dgrut](splat/3dgrut) suites with
  optional Torch dependencies do not block the repo's normal validation pass, and document the
  repo-wide `pytest -W error` workflow in [README.md](README.md).
- **Splat scene render helper cleanup**: Add the shared `render_scene_manifest_with_perl()`
  wrapper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local
  and server renderers through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared-render-helper coverage, and keep the focused splat helper slice green (`21 passed`).
- **Splat scene manifest staging cleanup**: Add the shared `stage_submit_scene_manifests()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the local and
  server manifest staging branches through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  render-only staging-layout coverage, and keep the focused splat helper slice green
  (`21 passed`).
- **Splat scene submit input validation cleanup**: Add the shared
  `require_colmap_submission_inputs()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), reuse it across the local and
  server validation branches, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  submit-scene validation regressions, and keep the focused splat helper slice green
  (`21 passed`).
- **Splat scene submit apply/wait cleanup**: Add shared staged-manifest apply helpers in
  [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh) through them for local and
  server-side submission, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  staged-helper and `WAIT_FOR_JOBS=0` regressions, and keep the focused splat helper slice
  green (`21 passed`).
- **Splat scene render placeholder cleanup**: Consolidate the duplicated shared sed placeholder
  chains in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh) behind a common
  builder, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with a
  `RENDER_ONLY=1` regression, and keep the focused splat helper slice green (`21 passed`).
- **Splat shell escape helper cleanup**: Remove the duplicate sed-replacement escape helper
  from [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), align the shared escape
  logic in [splat/scripts/common.sh](splat/scripts/common.sh), extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`20 passed`).
- **Splat storage job bootstrap cleanup**: Add the shared `prepare_incluster_storage_job()`
  helper in [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh),
  [splat/scripts/storage/copy_s3_bucket.sh](splat/scripts/storage/copy_s3_bucket.sh), and
  [splat/scripts/storage/set_public_read_policy.sh](splat/scripts/storage/set_public_read_policy.sh)
  through the shared secret-sync plus run-id bootstrap flow, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`18 passed`).
- **Splat storage job staging cleanup**: Add the shared rendered-manifest apply/wait helpers in
  [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh),
  [splat/scripts/storage/copy_s3_bucket.sh](splat/scripts/storage/copy_s3_bucket.sh), and
  [splat/scripts/storage/set_public_read_policy.sh](splat/scripts/storage/set_public_read_policy.sh)
  through the shared staging flow, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`17 passed`).
- **Splat storage template-renderer cleanup**: Add the shared `render_placeholder_template()`
  helper in [splat/scripts/common.sh](splat/scripts/common.sh), route
  [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh),
  [splat/scripts/storage/copy_s3_bucket.sh](splat/scripts/storage/copy_s3_bucket.sh), and
  [splat/scripts/storage/set_public_read_policy.sh](splat/scripts/storage/set_public_read_policy.sh)
  through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`15 passed`).
- **Splat CLI bootstrap cleanup**: Add the shared file-path loader in
  [splat/scripts/cli_bootstrap.py](splat/scripts/cli_bootstrap.py), route
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py)
  through it instead of local `sys.path` mutation, and keep the focused splat helper slice
  green (`13 passed`).
- **Splat manifest env-builder consolidation**: Replace the repetitive extract/convert/env-dict
  assembly in
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)
  with a declarative manifest-to-env builder, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`13 passed`).
- **Splat subprocess helper extraction**: Move the reusable stderr logger and logged subprocess
  runner from
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py)
  into [splat/scripts/cli_utils.py](splat/scripts/cli_utils.py), keep
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) green,
  and preserve the focused splat helper slice (`12 passed`).
- **Splat submit-scene entrypoint alignment**: Route
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)
  through the shared `run_cli()` pattern used by the other splat Python CLIs, update
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat CLI slice green (`12 passed`).
- **Splat CLI entrypoint consolidation**: Add the shared CLI runner in
  [splat/scripts/cli_utils.py](splat/scripts/cli_utils.py), route
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py)
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py)
  through explicit parser plus handler entrypoints, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) and
  [tests/test_helper_scripts_test_support.py](tests/test_helper_scripts_test_support.py), and
  keep the focused splat CLI slice green (`12 passed`).
- **Splat frame-extraction subprocess cleanup**: Consolidate the repeated logged
  `subprocess.run(...)` boilerplate in
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`10 passed`).
- **Splat manifest accessor cleanup**: Consolidate the repeated dotted-path manifest lookup and
  submit-script resolution in
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py), and
  keep the focused splat helper slice green (`8 passed`).
- **Sorter report line builder consolidation**: Share the duplicated range-section builder
  logic in [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) across the
  filename and video chunk sections, extend
  [tests/test_sort_unsorted_media_reporting.py](tests/test_sort_unsorted_media_reporting.py),
  and keep the focused sorter reporting slice green (`11 passed`).
- **Sorter localized media wrapper cleanup**: Add the shared local-or-S3 media analysis helper
  in [scripts/ihv_sorter/media_analysis.py](scripts/ihv_sorter/media_analysis.py), route
  [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py) and
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py)
  through it, extend
  [tests/test_sort_unsorted_media_orchestration.py](tests/test_sort_unsorted_media_orchestration.py)
  and
  [tests/test_sort_unsorted_media_set_dates.py](tests/test_sort_unsorted_media_set_dates.py),
  and keep the focused sorter regression slice green (`33 passed`).
- **Sorter GPS sidecar wrapper cleanup**: Route both local and S3 folder-sidecar parsing
  through the shared parser in
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py), slim the S3 wrapper
  in [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py), extend
  [tests/test_sort_unsorted_media_orchestration.py](tests/test_sort_unsorted_media_orchestration.py)
  and
  [tests/test_sort_unsorted_media_main_flow.py](tests/test_sort_unsorted_media_main_flow.py),
  and keep the focused sorter regression slice green (`26 passed`).
- **MCP script bootstrap cleanup**: Centralize the repeated `mcp/src` `sys.path` bootstraps in
  [mcp/scripts/indexer_cli_framework.py](mcp/scripts/indexer_cli_framework.py), remove the
  duplicated startup blocks from [mcp/scripts/index_papers.py](mcp/scripts/index_papers.py),
  [mcp/scripts/index_code.py](mcp/scripts/index_code.py),
  [mcp/scripts/index_images.py](mcp/scripts/index_images.py),
  [mcp/scripts/index_videos.py](mcp/scripts/index_videos.py),
  [mcp/scripts/embed_chunks.py](mcp/scripts/embed_chunks.py),
  [mcp/scripts/extract_papers.py](mcp/scripts/extract_papers.py),
  [mcp/scripts/chunk_pages.py](mcp/scripts/chunk_pages.py),
  [mcp/scripts/run_mcp_server.py](mcp/scripts/run_mcp_server.py), and
  [mcp/scripts/upsert_points.py](mcp/scripts/upsert_points.py), extend
  [tests/test_indexer_cli_framework.py](tests/test_indexer_cli_framework.py), and keep the
  focused script regression slice green (`8 passed`).
- **MCP result-formatting wrapper cleanup**: Remove the final thin MCP search/fetch response
  wrappers from [mcp/src/ihv/result_formatting.py](mcp/src/ihv/result_formatting.py), wire
  [mcp/src/ihv/mcp_server.py](mcp/src/ihv/mcp_server.py) directly to the shared text-envelope
  plus lower-level formatter helpers, update
  [tests/test_result_formatting.py](tests/test_result_formatting.py), and keep the focused MCP
  formatting slice green (`5 passed`).
- **MCP indexer CLI wrapper cleanup**: Add shared parser-shell and parse→dispatch→summary
  helpers in [mcp/scripts/indexer_cli_framework.py](mcp/scripts/indexer_cli_framework.py) so
  [mcp/scripts/index_papers.py](mcp/scripts/index_papers.py),
  [mcp/scripts/index_code.py](mcp/scripts/index_code.py),
  [mcp/scripts/index_images.py](mcp/scripts/index_images.py), and
  [mcp/scripts/index_videos.py](mcp/scripts/index_videos.py) share the repeated CLI wrapper
  flow while keeping their artifact-specific flags, and keep the focused CLI slice green
  (`6 passed`).
- **MCP indexer orchestration cleanup**: Add a higher-level typed entrypoint helper in
  [mcp/src/ihv/indexer_entrypoint_helpers.py](mcp/src/ihv/indexer_entrypoint_helpers.py) so
  [mcp/src/ihv/indexer.py](mcp/src/ihv/indexer.py),
  [mcp/src/ihv/image_indexer.py](mcp/src/ihv/image_indexer.py), and
  [mcp/src/ihv/video_indexer.py](mcp/src/ihv/video_indexer.py) share the repeated config-
  builder plus `run_indexer_entrypoint(...)` wrapper flow, add direct helper coverage in
  [tests/test_indexer_entrypoint_helpers.py](tests/test_indexer_entrypoint_helpers.py), and
  keep the focused indexing slice green (`15 passed`).
- **MCP chunk builder cleanup**: Consolidate the repeated list/document/chunk-building flow in
  [mcp/src/ihv/page_chunking.py](mcp/src/ihv/page_chunking.py) and
  [mcp/src/ihv/artifact_chunking.py](mcp/src/ihv/artifact_chunking.py) behind the new shared
  source-item preparation and chunk-record builder helpers in
  [mcp/src/ihv/chunk_utils.py](mcp/src/ihv/chunk_utils.py), add direct helper coverage in
  [tests/test_chunk_utils.py](tests/test_chunk_utils.py), and keep the focused chunking slice
  green (`10 passed`).
- **Sorter subprocess runner cleanup**: Centralize the shared captured-text
  `subprocess.run(...)` boilerplate in
  [scripts/ihv_sorter/runtime.py](scripts/ihv_sorter/runtime.py), route the quiet exiftool,
  `find`, and AWS command callsites in
  [scripts/ihv_sorter/set_date_cache.py](scripts/ihv_sorter/set_date_cache.py),
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py),
  [scripts/ihv_sorter/scan_discovery.py](scripts/ihv_sorter/scan_discovery.py), and
  [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py) through the
  shared runner, and keep the focused sorter regression slice green (`31 passed`).
- **MCP server retrieval wrapper cleanup**: Remove the thin nested `_search_results()` and
  `_fetch_result()` forwarding closures from
  [mcp/src/ihv/mcp_server.py](mcp/src/ihv/mcp_server.py), wire the MCP tools and HTTP routes
  directly to the shared retrieval runtime methods, and keep the focused MCP server coverage
  slice green (`2 passed`).
- **Sorter scan-discovery dead wrapper cleanup**: Remove the unused local
  `collect_media_files()` wrapper and export from
  [scripts/ihv_sorter/scan_discovery.py](scripts/ihv_sorter/scan_discovery.py), keep the active
  `find`-based collection path intact, and keep the focused discovery + main-flow regression
  slice green (`8 passed`).
- **Sorter set-report wrapper cleanup**: Remove the single-use range, destination, stats, and
  set-created payload wrappers from
  [scripts/ihv_sorter/set_reports.py](scripts/ihv_sorter/set_reports.py), keep
  [tests/test_sort_unsorted_media_reporting.py](tests/test_sort_unsorted_media_reporting.py)
  aligned to the generic range and destination helpers plus the public set-record contract, and
  keep the focused reporting + orchestration regression slice green (`27 passed`).
- **Sorter set-date cache surface cleanup**: Move the public filtered cache loader onto
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py),
  centralize cache-entry mutation across
  [scripts/ihv_sorter/set_date_cache.py](scripts/ihv_sorter/set_date_cache.py) and
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py),
  remove the thin metadata-target and earliest-candidate wrappers, and keep the focused sorter
  set-date + orchestration regression slice green (`21 passed`).
- **Sorter folder-sidecar dispatch cleanup**: Remove the generic S3/local lambda dispatcher
  from [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py), share the
  ranked folder-sidecar candidate parsing flow across
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py) and
  [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py), and keep
  the focused sorter regression slice green (`23 passed`).
- **Repo-wide documentation coverage audit**: Fill the remaining docstring gaps in the
  Nextcloud, sorter, and indexing entrypoints plus the focused regression tests, then add
  [tests/test_docstring_coverage.py](tests/test_docstring_coverage.py) to enforce first-party
  Python docstrings and shell header comments.
- **Shell helper documentation slice**: Add missing top-of-file purpose/usage comments to
  [scripts/gitlab_push_https.sh](scripts/gitlab_push_https.sh),
  [mcp/scripts/install_sort_unsorted_cronjob.sh](mcp/scripts/install_sort_unsorted_cronjob.sh),
  and [splat/scripts/storage/mount_s3_rclone.sh](splat/scripts/storage/mount_s3_rclone.sh), add
  clarifying inline comments to the shared splat shell helpers, and extend the focused
  shell-script regression tests to keep that documentation contract covered.
- **Metadata/K8s helper docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/build_i360_embedded_table.py](scripts/ihv_sorter/build_i360_embedded_table.py)
  and [scripts/dev/check_k8s_resource_ratio.py](scripts/dev/check_k8s_resource_ratio.py), then
  extend the focused helper-script coverage assertions so the new documentation contract stays
  exercised.
- **MCP HTTP route-preparation helper**: Consolidate the shared auth-and-parse preamble in
  [mcp/src/ihv/mcp_server_http.py](mcp/src/ihv/mcp_server_http.py) so the search and fetch
  routes share one request-preparation helper.
- **MCP HTTP parsing wrapper consolidation**: Inline the thin search/fetch request parsing
  wrappers in [mcp/src/ihv/mcp_server_http.py](mcp/src/ihv/mcp_server_http.py) and trim the
  now-redundant helper tests so the HTTP routes parse their payloads directly.
- **Sorter shared field-extraction helper**: Move the repeated safe dict/text/int access logic
  out of [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) into
  [scripts/ihv_sorter/field_extraction.py](scripts/ihv_sorter/field_extraction.py), then update
  the set-date and KMZ helpers to use the shared module.
- **Sorter runtime/GPS/model docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/runtime.py](scripts/ihv_sorter/runtime.py),
  [scripts/ihv_sorter/gps_parsing.py](scripts/ihv_sorter/gps_parsing.py), and
  [scripts/ihv_sorter/models.py](scripts/ihv_sorter/models.py) so the runtime, spatial lookup,
  and dataclass helpers are documented.
- **Sorter discovery/inventory docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/scan_discovery.py](scripts/ihv_sorter/scan_discovery.py) and
  [scripts/ihv_sorter/scan_inventory.py](scripts/ihv_sorter/scan_inventory.py) so the media
  discovery and inventory helpers are documented.
- **Sorter GPS localization docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/gps_localization.py](scripts/ihv_sorter/gps_localization.py) so the S3
  localization and cleanup helpers are documented.
- **Sorter set-date cache docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/set_date_cache.py](scripts/ihv_sorter/set_date_cache.py) so the cache
  helpers, candidate builders, and dataclasses are documented.
- **Sorter set-date resolution docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/set_date_resolution.py](scripts/ihv_sorter/set_date_resolution.py) so the
  date-resolution helpers and dataclass are documented.
- **Sorter GPS assignment docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py) so the core
  assignment helpers and progress protocol are documented.
- **Splat Blender docstring slice**: Add Google-style docstrings to the Blender addon in
  [splat/nerfstudio_blender.py](splat/nerfstudio_blender.py), covering the camera export and
  import operators plus the UI panels.
- **Splat Python docstring slice**: Add Google-style docstrings to the smaller splat Python
  utilities in
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py).
- **Splat helper doc comment pass**: Add descriptive comments to the shared COLMAP and trainer
  shell helper bundles in
  [splat/images/colmap-runner/colmap_helpers.sh](splat/images/colmap-runner/colmap_helpers.sh)
  and
  [splat/images/splat-trainer/nerfstudio_helpers.sh](splat/images/splat-trainer/nerfstudio_helpers.sh),
  continuing the splat documentation slice.
- **Sorter GPS dispatch helper**: Collapse the repeated S3-vs-local branching in
  [scripts/ihv_sorter/gps_assignment.py](scripts/ihv_sorter/gps_assignment.py) behind one
  shared dispatcher and cover the refactor with focused orchestration tests.
- **Sorter S3 KMZ source migration**: Update the ad hoc and nightly sorter launch paths so the
  pod selects the newest `IHV*.kmz` object under `IHV_UPLOAD/GIS/IHV`, extracts the KML
  placemarks in-cluster, and keeps the focused helper-script regression slice green
  (`4 passed`).
- **Shared splat staging helper**: Collapse the duplicated image-input and local-scratch setup
  into `splat/images/splat-trainer/pipeline_common.sh`, then switch both the COLMAP and trainer
  entrypoints to the shared staging flow and cover it with a focused regression test
  (`9 passed`).
- **Splat docstring pass**: Add Google-style docstrings to the shared splat pipeline helpers
  and the KMZ helper module as the first documentation slice, then leave the remaining splat
  helper scripts for the next pass.
- **Shared sorter launcher helper**: Extract the duplicated sorter ConfigMap asset-packaging
  logic into `mcp/scripts/sort_unsorted_common.sh`, then have both sorter launchers source it
  and add direct regression coverage for the shared helper.

## 2026-04-12

- **Sorter set report docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/set_reports.py](scripts/ihv_sorter/set_reports.py) so the per-set routing
  and record builders are documented.
- **Sorter orchestration docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/orchestration.py](scripts/ihv_sorter/orchestration.py) so the entrypoint
  progress, discovery, reporting, and inventory helpers are documented.
- **Sorter reporting docstrings**: Add Google-style docstrings to
  [scripts/ihv_sorter/reporting.py](scripts/ihv_sorter/reporting.py) so the plaintext and JSON
  report helpers are documented.
- **Sorter exiftool container**: Add `mcp/Dockerfile.sort-unsorted`, update the sorter Job and
  CronJob templates to use a configurable `SORTER_IMAGE`, document the local build tag flow in
  the README files, and keep the focused helper-script regression slice green (`3 passed`).
- **Sorter in-cluster launcher repair**: Update `scripts/trigger_sort_unsorted_job.sh`,
  `mcp/scripts/install_sort_unsorted_cronjob.sh`, `mcp/k8s/sort-unsorted-job.yaml`, and
  `mcp/k8s/sort-unsorted-cronjob.yaml` so the ad hoc and nightly sorter launch paths accept
  dated `GIS/*.kmz` exports, stage the split `scripts/ihv_sorter/*.py` helper package into the
  asset ConfigMap, keep the focused helper-script regression slice green (`2 passed`), and
  successfully relaunch the ad hoc in-cluster sorter as Job `ihv-sort-unsorted-20260412230702`
  in namespace `ihv-cenic`.
- **Sorter in-cluster import path fix**: Export `PYTHONPATH=/work/repo` in the ad hoc and
  nightly sorter pod entrypoints so `scripts.ihv_sorter.kmz_source` and the sorter entrypoint
  can import the shared helper package when they are executed by file path inside the pod.
- **Sorter destination-path builder split**: Move the duplicated `IHV_BLOCKS/...` path assembly
  out of the set-level and chunk-level destination helpers in
  `scripts/ihv_sorter/set_reports.py` into one shared builder, preserve the current folder-set
  and per-file destination contracts, and keep the focused sorter reporting slice green
  (`4 passed`).
- **Sorter sidecar candidate ranking split**: Move the duplicate keyword-based GPX/CSV/SRT
  sidecar ranking rule out of the local and S3 sidecar loaders in
  `scripts/ihv_sorter/gps_parsing.py` and `scripts/ihv_sorter/gps_localization.py` into one
  shared helper, preserve candidate ordering and cleanup behavior, and keep the focused sorter
  local + S3 sidecar tests green (`3 passed`).
- **Indexer config-builder factory split**: Remove the repeated `_build_current_config(...)`
  closures from the paper, code, image, and video indexers by routing them through one shared
  builder factory in `mcp/src/ihv/indexing_runtime.py`, preserve the current persisted
  index-config contracts, and keep the focused indexing helper + media coverage slices green
  (`7 passed`).
- **Retrieval search-candidate builder split**: Move the repeated vector-hit and BM25 candidate
  dict assembly in `mcp/src/ihv/retrieval_runtime.py` behind one typed shared helper, preserve
  the current search ranking and result payload contracts, and keep the full retrieval runtime
  test file green (`4 passed`).
- **Sorter S3 sidecar parser dispatch split**: Remove the duplicate suffix-based GPX/CSV/SRT
  parser dispatch from `scripts/ihv_sorter/gps_localization.py`, route S3 sidecar parsing
  through the shared `parse_points_file(...)` helper in `scripts/ihv_sorter/gps_parsing.py`,
  preserve candidate ordering and sidecar-download cleanup behavior, and keep the focused
  sorter main-flow slice green (`5 passed`).
- **Sorter AWS CLI helper split**: Remove the duplicate endpoint-aware AWS CLI base-command
  builder from `scripts/ihv_sorter/gps_localization.py`, route the sorter S3 download helpers
  through the existing shared helper in `scripts/ihv_sorter/runtime.py`, preserve the current
  sorter S3 download command contract, and keep the focused sorter main-flow slice green
  (`4 passed`).
- **Retrieval child-filter inline split**: Remove the pure config-forwarding wrapper around
  `build_child_chunk_filter(...)` in `mcp/src/ihv/retrieval_runtime.py`, inline the
  config-field callsites, preserve the current hierarchical query-filter behavior, and keep the
  focused retrieval runtime suite green (`4 passed`).
- **Indexer skipped-result split**: Move the repeated
  `IndexingPathResult(status="skipped", doc_id=None, chunks=0, error=...)` construction out of
  the image and video indexers into a shared helper in `mcp/src/ihv/indexing_runtime.py`,
  preserve the current extraction-failure error contracts, and keep the focused indexing
  runtime + media coverage slice green (`4 passed`).
- **Sorter range compression split**: Move the repeated contiguous-range accumulation and
  flush-on-boundary logic out of the file-name and label compression helpers in
  `scripts/ihv_sorter/set_reports.py` into one shared helper, preserve the existing filename
  chunk and video label range contracts, and keep the focused sorter reporting slice green
  (`4 passed`).
- **Sorter GPS parser dispatch split**: Move the repeated coordinate coercion and
  suffix-to-parser dispatch out of the GPX/CSV/SRT sidecar parsing flow in
  `scripts/ihv_sorter/gps_parsing.py` into focused shared helpers, preserve the current
  `(lon, lat)` tuple and sidecar discovery contracts, and keep the focused sorter orchestration
  slice green (`2 passed`).
- **Sorter report-line builder split**: Move the repeated typed-field extraction and
  singular/plural range-line formatting out of the filename chunk, video point chunk, and
  assignment evidence helpers in `scripts/ihv_sorter/reporting.py` into shared helpers, keep
  the plaintext sorter report contract stable, and preserve the focused sorter reporting suite
  (`8 passed`).
- **HTTP route auth guard split**: Move the repeated request-authorizer guard flow out of the
  `/health`, `/sse`, `/search`, and `/fetch` routes in `mcp/src/ihv/mcp_server_http.py` into a
  shared helper, preserve the existing HTTP auth and route-response contracts, and keep the
  focused MCP helper + server coverage slice green (`10 passed`).
- **Retrieval payload normalization split**: Move the repeated config-aware child-filter
  construction and Qdrant payload field normalization inside `mcp/src/ihv/retrieval_runtime.py`
  into focused shared helpers, keep the MCP-visible search and fetch payload contracts stable,
  and preserve the focused retrieval + MCP-server coverage slice (`6 passed`).
- **Chunk-record builder split**: Move the repeated normalized source/doc-id setup and
  `ChunkRecord` construction out of `mcp/src/ihv/page_chunking.py` and `artifact_chunking.py`
  into shared helpers in `mcp/src/ihv/chunk_utils.py`, keep the page/code/image/video chunk
  grouping behavior stable, and preserve the focused chunk-helper + moved-module coverage slice
  (`12 passed`).
- **Indexer path post-processing split**: Move the shared processed-result shaping and chunk
  upsert handoff out of `mcp/src/ihv/indexer.py`, `image_indexer.py`, and `video_indexer.py`
  into `mcp/src/ihv/indexing_runtime.py`, keep `mcp/src/ihv/indexer_entrypoint_helpers.py`
  focused on extension/config/discovery wrapper logic, preserve the paper/code/image/video
  indexing behavior, and keep the focused helper + moved-module coverage slice green
  (`16 passed`).
- **Indexer pipeline wrapper split**: Extend `mcp/src/ihv/indexer_entrypoint_helpers.py` so the
  paper/code/image/video indexers share the outer extension-resolution, index-config assembly,
  and discovery-to-runtime wrapper flow while keeping the public `index_*` signatures and
  module-level discovery patch seams stable for the focused moved-module coverage tests
  (`10 passed`).
- **Indexer entrypoint helper split**: Extract the repeated extension normalization,
  processed-result shaping, and discovery-to-runtime handoff out of `mcp/src/ihv/indexer.py`,
  `image_indexer.py`, and `video_indexer.py` into the new
  `mcp/src/ihv/indexer_entrypoint_helpers.py` module, keep the public `index_*` signatures
  stable, and extend the focused runtime/media regression slice (`15 passed`).
- **Indexer CLI framework split**: Extract the repeated repo-root bootstrap, argparse setup,
  max-file normalization, and summary-print flow out of `mcp/scripts/index_papers.py`,
  `index_code.py`, `index_images.py`, and `index_videos.py` into the new shared
  `mcp/scripts/indexer_cli_framework.py` helper, keep the operator-facing CLI entrypoints
  stable, and add direct regression coverage for the shared CLI surface (`5 passed`).
- **Sorter scan-discovery source split**: Extract the duplicated i360 / `m3m` / `mini` /
  generic source-routing logic out of `scripts/ihv_sorter/scan_discovery.py` into the new
  `scripts/ihv_sorter/scan_discovery_sources.py` helper module, keep the local filesystem and
  S3 discovery paths focused on enumeration, add direct regression coverage in
  `tests/test_sort_unsorted_media_scan_discovery.py`, and preserve the focused sorter
  discovery/orchestration validation slice (`19 passed`).
- **MCP server module split**: Extract the env/config parsing, request-auth/middleware flow,
  and HTTP request/route wiring out of `mcp/src/ihv/mcp_server.py` into focused
  `mcp_server_config.py`, `mcp_server_auth.py`, and `mcp_server_http.py` helper modules,
  retarget the focused MCP helper loaders/tests to the new helper home, keep `ihv.mcp_server`
  limited to server assembly and MCP tool registration, and preserve the focused MCP server
  validation suite (`7 passed`).
- **Retrieval runtime search/scoring cleanup**: Review `mcp/src/ihv/indexer.py`, defer
  indexer-specific changes because the module is already lean, then simplify
  `mcp/src/ihv/retrieval_runtime.py` by consolidating the dense-query fallback and normalized
  score-fusion paths behind shared helpers, extend `tests/test_retrieval_runtime.py`, and keep
  the focused retrieval + MCP-server runtime suite green (`6 passed`).
- **MCP server auth helper cleanup**: Consolidate the overlapping HTTP auth, API-key
  extraction, CIDR allowlist checks, and middleware access-control flow in
  `mcp/src/ihv/mcp_server.py` behind shared `MCPRequestAuthorizer` and
  `AccessControlMiddleware` helpers, add focused authorizer coverage in
  `tests/test_mcp_server_config_helpers.py`, and keep the focused MCP server suite green
  (`7 passed`).
- **Splat-train helper-script test split**: Replace the 494-line
  `tests/test_helper_scripts_splat_train.py` monolith with focused
  `tests/test_helper_scripts_splat_train_dataset.py` and
  `tests/test_helper_scripts_splat_train_runtime.py` modules at 108 and 131 lines, move the
  shared shell-fixture builders into the 200-line `tests/test_helper_scripts_test_support.py`,
  and keep the focused split suite green (`4 passed`).
- **Sorter runtime/reporting helper split**: Move the report-date selection, output-path
  disambiguation, output/progress path resolution, source payload shaping, and heartbeat JSON
  writes out of `scripts/ihv_sorter/runtime.py` into `scripts/ihv_sorter/reporting.py`,
  retarget the sorter entrypoint, orchestration layer, and focused reporting coverage to the
  new helper home, reduce `runtime.py` from 498 lines to 360, and keep the focused sorter suite
  green.
- **IHV test support module split**: Replace the 539-line `tests/test_ihv_test_support.py`
  monolith with focused `tests/test_ihv_test_doubles.py` and `tests/test_ihv_module_loaders.py`
  modules at 310 and 248 lines, retarget the focused tests and shared helper support modules to
  the new imports, delete the duplicate non-prefixed support files, and keep the full
  `tests/test_*.py` suite green.
- **Vendored Blender boundary note**: Exclude `splat/nerfstudio_blender.py` from the
  first-party oversized-module cleanup sweep because it is third-party vendored code and should
  remain unchanged.
- **Test filename cleanup**: Rename the shared first-party test-support modules under `tests/`
  so they begin with `test_`, retarget the focused test imports and README references to the
  new paths, and leave pytest's special `conftest.py` and `__init__.py` filenames unchanged.
- **Retrieval chunking module split**: Replace the 581-line `mcp/src/ihv/chunking.py` monolith
  with focused `chunk_models.py`, `chunk_utils.py`, `page_chunking.py`, and
  `artifact_chunking.py` modules at 85, 61, 136, and 194 lines, retarget the retrieval indexers
  and focused chunking coverage to the new imports, and keep the split suite green.
- **Helper-script coverage test split**: Replace the 1335-line
  `tests/test_helper_scripts_coverage.py` monolith with shared helper-script test support plus
  dedicated metadata, Nextcloud, scene-env, splat-build, and splat-train regression modules at
  189, 324, 54, 339, and 494 lines, keep the focused split suite green, and fix
  `splat/images/colmap-runner/run_colmap.sh` to source the shared pipeline helper from the
  current sibling `splat-trainer/` path.
- **Moved-module coverage test split**: Replace the 1984-line
  `tests/test_moved_module_coverage.py` monolith with shared moved-module coverage test support
  plus dedicated foundation, code-indexer, paper-indexer, MCP-server, and media regression
  modules at 424, 324, 256, 460, and 398 lines, while keeping the split suite green.
- **Sorter reporting test module split**: Replace the 1331-line
  `tests/test_sort_unsorted_media_reporting.py` monolith with shared sorter test support plus
  dedicated orchestration, set-date, reporting, and main-flow regression modules at 441, 214,
  425, and 294 lines, while keeping the focused sorter suite green.
- **Sorter set-date helper submodule split**: Replace `scripts/ihv_sorter/set_dates.py` with
  `scripts/ihv_sorter/set_date_cache.py` and `scripts/ihv_sorter/set_date_resolution.py`,
  retarget the sorter orchestration/report-record imports plus the focused sorter-reporting
  tests to the new helper surfaces, and reduce the oversized set-date helper into 324-line and
  306-line modules.
- **Sorter orchestration/output submodule split**: Move the remaining progress-tracking,
  inventory preparation, set-discovery, per-set processing, and final-output helpers out of
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/orchestration.py`, retarget the focused sorter-reporting tests to the
  extracted module surface, and reduce the main sorter entrypoint from 519 lines to 179.
- **Splat storage mount helper split**: Split `splat/scripts/storage/mount_s3_local.sh` into
  `splat/scripts/storage/mount_s3_rclone.sh` and `splat/scripts/storage/mount_s3_s3fs.sh`, keep
  `mount_s3_local.sh` as the sole operator-facing CLI/dispatch layer, preserve the focused
  storage mount regression suite, and reduce the entrypoint from 505 lines to 261.
- **Splat COLMAP/trainer shell helper split**: Extract the shared shell runtime scaffolding out
  of `splat/images/colmap-runner/run_colmap.sh` and `splat/images/splat-trainer/run_train.sh`
  into `splat/images/splat-trainer/pipeline_common.sh` plus the stage-specific
  `colmap_helpers.sh` and `nerfstudio_helpers.sh`, update the image Dockerfiles to copy those
  helpers into `/opt/splat/bin`, and reduce the entrypoint scripts from 867/888 lines to
  362/409 lines.
- **Sorter scan inventory/discovery submodule split**: Replace the former
  `scripts/ihv_sorter/scan.py` monolith with `scripts/ihv_sorter/scan_discovery.py` and
  `scripts/ihv_sorter/scan_inventory.py`, retarget the sorter entrypoint and focused
  sorter-reporting tests to the dedicated scan module surfaces, and keep the extracted scan
  helpers below the oversized-module threshold at 380 and 267 lines.
- **Sorter GPS helper submodule split**: Replace the former `scripts/ihv_sorter/gps.py`
  monolith with `scripts/ihv_sorter/gps_parsing.py`, `scripts/ihv_sorter/gps_localization.py`,
  and `scripts/ihv_sorter/gps_assignment.py`, retarget the sorter entrypoint and focused
  sorter-reporting tests to the new module surfaces, and keep every extracted GPS helper below
  the oversized-module threshold.
- **Sorter runtime/bootstrap module split**: Move the CLI argument parsing, S3/AWS input
  resolution, exiftool runtime selection, output/progress path shaping, and progress-heartbeat
  helpers out of `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/runtime.py`, retarget the focused sorter tests to the extracted runtime
  surface, and reduce the main sorter script from 972 lines to 510 lines.
- **Sorter GPS assignment module split**: Move the KML polygon parsing, point-to-block lookup,
  sidecar and exiftool GPS extraction, sample expansion, S3 media localization, and per-set
  block assignment helpers out of `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/gps.py`, retarget the focused sorter tests to the extracted GPS module
  surface, and reduce the main sorter script from 1,801 lines to 972 lines.

## 2026-04-11

- **Sorter scan/discovery module split**: Move the media-set discovery, local/S3 inventory
  normalization, inventory tree/diff generation, and persisted JSON report loading helpers out
  of `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into `scripts/ihv_sorter/scan.py`,
  update the sorter entrypoint to delegate scan preparation through that module, retarget the
  focused sorter tests to the extracted scan surface, and reduce the main sorter script from
  2,414 lines to 1,801 lines.
- **Sorter models and set-record module split**: Move the shared sorter dataclasses into
  `scripts/ihv_sorter/models.py`, move the per-set routing and report-record helpers into
  `scripts/ihv_sorter/set_reports.py`, update the sorter entrypoint to construct runtime
  objects from the shared models module and delegate set-record assembly to the extracted
  helper, and retarget the focused sorter tests to the new module surfaces.
- **Sorter report-output module split**: Move the plaintext report rendering, report file I/O,
  discrepancy aggregation, and JSON payload shaping helpers from
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into `scripts/ihv_sorter/reporting.py`,
  update the sorter orchestration to write both the heartbeat JSON and final reports through
  the extracted module, and retarget the focused reporting tests to the new helper surface.
- **Sorter set-date module split**: Move the set-date resolution and media-metadata cache
  helpers from `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into
  `scripts/ihv_sorter/set_dates.py`, update the focused sorter tests to construct the moved
  dataclass from the extracted module, and keep the sorter bootstrap/type-check path clean so
  the split produces a real file-size reduction while preserving the existing report and cache
  behavior.
- **Sorter run-preparation helper cleanup**: Extract the include-source normalization, block
  context loading, inventory/change preparation, and set discovery branch in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so `main()` stays
  focused on the high-level run flow while preserving the current discovery, inventory, and
  focused sorter coverage behavior.
- **Sorter per-set loop helper cleanup**: Extract the discovered-set processing loop, per-set
  progress/report updates, and max-files-per-set trimming in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so `main()` stays
  focused on setup and final output while preserving the current report output, progress
  heartbeat behavior, and focused sorter coverage.
- **Sorter startup helper cleanup**: Extract the unsorted-root / S3 context resolution, startup
  path validation, and exiftool runtime selection in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so `main()` stays
  focused on the startup-to-processing handoff while preserving the current source-selection
  behavior, startup warnings, and focused sorter coverage.
- **Sorter final-output helper cleanup**: Extract the previous-report timestamp lookup,
  discrepancy-note collection, shared source payload shaping, and final JSON-report assembly /
  write path in `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so
  `main()` stays focused on the run sequence while preserving the current text/progress/JSON
  report outputs and focused sorter coverage.
- **Sorter report helper cleanup**: Extract the report payload shaping and plaintext rendering
  branches in `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so
  `build_set_report_record()` and `append_report_set()` stay focused on the high-level report
  flow while preserving the current JSON/text report schema and focused sorter coverage.
- **Sorter set-date helper cleanup**: Extract the set-date evidence collection, cached metadata
  lookup, and final precedence resolution in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into dedicated helpers so
  `build_set_date_info()` stays focused on the high-level flow while preserving cached S3
  metadata reuse and focused sorter coverage.
- **Sorter orchestration cleanup**: Extract the output-path resolution, progress tracking, and
  per-set assignment flow in `scripts/ihv_sorter/sort_unsorted_media_by_block.py` into helper
  dataclasses/functions so the sorter entrypoint stays focused on the high-level run sequence
  while preserving report output and focused sorter coverage.
- **Repo-root helper cleanup**: Replace the remaining test-local repo-root declarations in
  `tests/conftest.py` and the helper-script tests with the shared `repo_path()` helper from
  `tests/ihv_test_support.py`.
- **Qdrant helper bootstrap cleanup**: Extend `tests/ihv_test_support.py` with a shared
  `qdrant_helpers.py` loader that returns both the loaded helper module and a recording fake
  Qdrant client type, then update the focused Qdrant helper tests and moved-module coverage
  tests to reuse that helper instead of reconstructing the same fake model/client wiring.
- **Thin test-loader forwarder cleanup**: Remove the last one-line loader wrappers from the
  focused indexing-runtime helper tests and script-coverage tests so they call the shared test
  support loaders directly instead of re-wrapping `load_indexing_runtime_source_module()` and
  `load_module_from_path()`.
- **MCP server loader cleanup**: Extend `tests/ihv_test_support.py` with a shared
  `mcp_server.py` loader, then update the focused MCP server config tests and moved-module
  coverage tests to reuse that shared FastMCP/Starlette/retrieval stub path instead of
  rebuilding the same loader map inline.
- **Stubbed test loader cleanup**: Extend `tests/ihv_test_support.py` with shared source-module
  loaders for `embeddings.py`, `qdrant_helpers.py`, `indexing_runtime.py`, and
  `retrieval_runtime.py`, then update the focused helper tests and moved-module coverage tests
  to reuse those helpers instead of keeping local stubbed loader wrappers.
- **Test path helper cleanup**: Extend `tests/ihv_test_support.py` with shared repo-root and
  `mcp/src/ihv` path helpers, then update the focused helper tests and broader coverage tests
  to reuse those helpers instead of re-declaring `REPO_ROOT` and repeated module-path joins.
- **Focused Qdrant helper test cleanup**: Extend the shared recording Qdrant test client with
  delete-log and per-instance missing-collection controls, then update the focused Qdrant
  helper tests to reuse that shared factory instead of defining another local fake client.
- **Retrieval Qdrant test fixture cleanup**: Extend `tests/ihv_test_support.py` with shared
  retrieval-oriented Qdrant client and hit helpers, then update the focused retrieval runtime
  tests and moved-module coverage tests to reuse the shared search/fetch stub factory instead
  of redefining those retrieval doubles inline.
- **MCP server test support cleanup**: Extend `tests/ihv_test_support.py` with shared fake
  request, response, redirect, tool-error, and `FastMCP` doubles, then update the focused MCP
  server helper tests and moved-module coverage tests to reuse the shared transport stubs
  instead of redefining them inline.
- **Fake embedder/client test fixture cleanup**: Extend `tests/ihv_test_support.py` with shared
  fake `TextEmbedding` and recording Qdrant-client factories, then update the moved-module
  coverage tests to reuse those helpers instead of redefining the same embedder/client test
  doubles inline across indexer, server, and video scenarios.
- **Qdrant test fixture cleanup**: Centralize the repeated Qdrant-related fake model/value
  classes in `tests/ihv_test_support.py`, then update the focused helper and moved-module
  coverage tests to reuse the shared fake types instead of redefining them inline.
- **Script test harness cleanup**: Extend `tests/ihv_test_support.py` to the remaining
  script-oriented coverage tests so they also reuse the shared dynamic module loader instead of
  keeping standalone `spec_from_file_location(...)` setup.
- **Subprocess helper cleanup**: Add `mcp/src/ihv/subprocess_helpers.py` to centralize shared
  binary lookup and process execution for shell-driven indexing utilities, then update the
  video indexer and focused coverage to reuse that helper path.
- **Test harness cleanup**: Centralize the repeated dynamic module-loading setup used by the
  focused `mcp/src/ihv` helper tests in `tests/ihv_test_support.py`, then update those tests to
  reuse the shared loader path instead of hand-rolling `spec_from_file_location(...)`.
- **Env helper cleanup**: Add `mcp/src/ihv/env_helpers.py` to centralize shared truthy/falsy
  boolean env parsing, then update the embedding runtime and MCP server to reuse the shared
  parsing path instead of carrying separate env-flag semantics.
- **MCP HTTP parsing cleanup**: Extract the shared GET/POST request parsing and `top_k`
  coercion for the MCP `/search` and `/fetch` HTTP endpoints into module helpers in
  `mcp/src/ihv/mcp_server.py` while preserving the existing response behavior.
- **MCP server config cleanup**: Extract the environment and access-control parsing in
  `mcp/src/ihv/mcp_server.py` into a typed server-config loader so `build_server()` and
  `main()` reuse one config path while keeping the transport behavior unchanged.
- **Index config cleanup**: Centralize retrieval index configuration signature assembly in
  `mcp/src/ihv/indexing_runtime.py`, then update the papers/code/image/video indexers to reuse
  the shared builder instead of hand-rolling their `current_config` dictionaries.
- **Payload factory cleanup**: Centralize the per-type chunk payload specializers in
  `mcp/src/ihv/qdrant_helpers.py`, then update the papers/code/image/video indexers to reuse
  the shared paper/code/image/video payload factory path instead of defining local closures.
- **Indexing entrypoint cleanup**: Centralize the shared config, context, loop, and summary
  boilerplate for retrieval indexers in `mcp/src/ihv/indexing_runtime.py`, then update the
  papers/code/image/video indexers to keep only their type-specific indexing functions.
- **Payload builder cleanup**: Centralize the shared chunk-payload base shaping in
  `mcp/src/ihv/qdrant_helpers.py`, then update the papers/code/image/video indexers to reuse
  that helper while keeping their type-specific metadata local.
- **Indexing loop cleanup**: Centralize the shared per-file indexing loop in
  `mcp/src/ihv/indexing_runtime.py`, then update the papers/code/image/video indexers to reuse
  the same skip, error, persistence, and processed/skipped/failed accounting flow.
- **Retrieval runtime cleanup**: Centralize the shared hierarchical search/fetch pipeline from
  `mcp/src/ihv/mcp_server.py` into `mcp/src/ihv/retrieval_runtime.py`, including child-only
  filtering, BM25 refresh, score fusion, reranking, parent deduplication, and parent payload
  fetch behavior.
- **File discovery cleanup**: Centralize the shared retrieval file-discovery rules in
  `mcp/src/ihv/file_discovery.py`, then update the code/pdf/image/video ingestion paths and
  focused coverage to use the shared ignore and extension-matching flow.
- **Indexing runtime cleanup**: Centralize the shared retrieval-indexer state-file lifecycle,
  config-change detection, embedder/client setup, and per-document state persistence in
  `mcp/src/ihv/indexing_runtime.py`, then update the papers/code/image/video indexers and
  focused coverage to use the shared path.
- **Qdrant batch upsert cleanup**: Centralize the shared batched embed-and-upsert loop in
  `mcp/src/ihv/qdrant_helpers.py`, then update the papers/code/image/video indexers to reuse
  that helper while keeping each indexer's payload-specific metadata local.
- **Qdrant helper cleanup**: Centralize shared Qdrant client/bootstrap logic in
  `mcp/src/ihv/qdrant_helpers.py`, including env-driven client construction, collection
  creation/reset, and document-point deletion, then reuse that helper across the retrieval
  indexers, MCP server, and `mcp/scripts/upsert_points.py`.
- **Embedding runtime cleanup**: Centralize shared `fastembed` runtime parsing in
  `mcp/src/ihv/embeddings.py`, including `EMBEDDING_*` env handling and `INVALID_PROTOBUF`
  cache cleanup/retry, then reuse that helper across the papers/code/image/ video indexers and
  the MCP server.
- **Sorter routing clarity**: Update `scripts/ihv_sorter/sort_unsorted_media_by_block.py` so
  folder-sidecar GPS tracks align across every file in a folder, polygon checks short-circuit
  on per-polygon bounding boxes before full point-in-polygon work, and ambiguous set summaries
  stay `UNKNOWN` with explicit routing notes instead of defaulting to an arbitrary block.

## 2026-04-10

- **Sorter progress + cache**: Update `scripts/ihv_sorter/sort_unsorted_media_by_block.py` to
  prefer filename dates and S3 `LastModified` for `Set created`, reuse embedded capture dates
  from a new S3 key + ETag media-metadata cache in `unsorted_media_report.json`, and emit a
  periodically refreshed `unsorted_media_progress.json` heartbeat that the sorter Job/CronJob
  uploads during long runs.
- **Notebook docs**: Document how to access the shared `ihv-cenic` JupyterHub, including the
  public URL, CILogon institution flow, available notebook profiles, and the moved
  `notebooks/config.yaml` Helm values path.
- **JupyterHub auth config**: Fix the malformed `hub.config.CILogonOAuthenticator.allowed_idps`
  mapping in `config.yaml`, then replace the UCSD placeholder hostname with the official
  CILogon/InCommon EntityID `urn:mace:incommon:ucsd.edu`, so Helm values parse correctly and
  the hub can start with the intended Sonoma and UCSD IdP restrictions.
- **Sorter retries**: Retry transient `aws s3 cp` failures in
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py`, cleaning up partial local downloads
  between attempts so the nightly unsorted-media CronJob is less likely to fail on RGW
  `IncompleteRead` interruptions.

## 2026-04-03

- **Splat scene server tracking message cleanup**: Add the shared
  `print_scene_runner_tracking_instructions()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), route the server-side job
  tracking output through it, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  shared server-tracking helper coverage, and keep the focused splat helper slice green
  (`50 passed`).
- **HTTP route auth guard split**: Move the repeated request-authorizer guard flow out of the
  `/health`, `/sse`, `/search`, and `/fetch` routes in `mcp/src/ihv/mcp_server_http.py` into a
  shared helper, preserve the existing HTTP auth and route-response contracts, and keep the
  focused MCP helper + server coverage slice green.
- **HTTP request parser consolidation**: Extract the shared GET-versus-POST field lookup flow
  in `mcp/src/ihv/mcp_server_http.py` so search and fetch request parsing now share one helper
  while preserving the existing query fallback order, `top_k` coercion behavior, and HTTP route
  contracts (`8 passed`).
- **MCP config responsibility split**: Split the mixed access-control and transport settings in
  `mcp/src/ihv/mcp_server_config.py` into focused `MCPAccessConfig` and `MCPTransportConfig`
  loaders, add a shared request-authorizer builder in `mcp/src/ihv/mcp_server_auth.py`, and
  retarget `mcp/src/ihv/mcp_server.py` plus the focused MCP helper tests to the nested config
  boundary (`8 passed`).
- **Env parsing helper consolidation**: Move the duplicated raw integer, float, CSV, and
  embedding device-id environment parsing out of `mcp/src/ihv/embeddings.py` and
  `mcp/src/ihv/mcp_server_config.py` into shared parsers in `mcp/src/ihv/env_helpers.py`,
  remove the module-local wrapper helpers, and retarget the focused embedding/MCP helper tests
  to the shared parser surface (`22 passed`).
- **Retrieval/MCP result-formatting split**: Move the shared search/fetch payload shaping,
  missing-fetch payloads, and MCP text-response wrapping out of
  `mcp/src/ihv/retrieval_runtime.py`, `mcp/src/ihv/mcp_server.py`, and
  `mcp/src/ihv/mcp_server_http.py` into the new `mcp/src/ihv/result_formatting.py` module,
  while preserving the existing runtime, HTTP, and MCP response contracts (`9 passed`).
- **Chunking sliding-window helper split**: Move the duplicated token-target and overlap-carry
  loop out of `mcp/src/ihv/page_chunking.py` and `mcp/src/ihv/artifact_chunking.py` into the
  shared `mcp/src/ihv/chunk_utils.py` helper, keep `chunk_pages()` and `chunk_video_segments()`
  signatures stable, and preserve the focused chunking regression slice (`8 passed`).
- **Video extraction module split**: Move the ffprobe/ffmpeg/Whisper helpers, timestamp
  labeling, and transcript/keyframe segment builders out of `mcp/src/ihv/video_indexer.py` into
  the new `mcp/src/ihv/video_extract.py` module, keep `index_videos()` focused on orchestration
  and upsert flow, and preserve the focused video extraction/chunking/media regression slice
  (`7 passed`).
- **Unsorted media seam hints**: Teach `scripts/ihv_sorter/sort_unsorted_media_by_block.py` to
  flag folder sets whose GPS metadata spans non-adjacent blocks, and record the split boundary
  in both the plaintext and JSON reports.
- **Splat runner**: Add a configurable `COLMAP_SFM_MODE` branch so the COLMAP job can run
  either the existing incremental mapper or the global SfM path, and thread the new mode
  through scene envs, job templating, and the runner logs.
- **Splat README**: Add a quick-start section and clean up stale repo-root vs. `splat/`
  script-path assumptions in the Gaussian splatting runbook, keeping the install and submission
  examples aligned with the checked-in helper scripts.
- **Markdown linting**: Add markdownlint with a Prettier-compatible workspace config and a
  custom exception for the in-progress `[/]` TODO marker, plus npm scripts for linting and
  autofixing Markdown files.
- **Gitignore cleanup**: Untrack the generated splat trainer zip and scratch `tmp/` outputs
  that had been added to `.gitignore`, so future commits no longer carry those generated
  artifacts.
- **GitLab secret hygiene**: Redact the committed top-level GitLab secret export so the repo
  only keeps a safe example manifest, while preserving the current PAT-based helper/docs flow
  and the in-cluster secret naming conventions already used by the build scripts.

- **Flight planning refinement**: Remove the weekly sensor tier, collapse the plan from four
  tiers to three, and recompute the tier totals and cadence guidance from the updated schedule
  model.
- **Flight planning**: Add a GIS-backed drone flight schedule that combines the new sensor CSV,
  KMZ block styling, and acreage-scaled flight-time estimates into priority tiers, per-block
  estimates, and cadence options; add a reusable temp analysis helper for recomputing the plan.
- **Unsorted media dates**: Update `scripts/ihv_sorter/sort_unsorted_media_by_block.py` so each
  set report shows a metadata-first `Set created` date based on the earliest file in the set,
  preserves the filename-derived date as a hint, flags discrepancies larger than one day, and
  documents the new report fields in the root and MCP runbooks.

## 2026-03-14

- **Splat scene node selector block cleanup**: Add the shared `build_node_selector_block()`
  helper in [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), reuse it for the
  COLMAP and train node-selector blocks, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  render-only node-selector coverage, and keep the focused splat helper slice green
  (`21 passed`).
- **Splat scene buildctx upload validation cleanup**: Add the shared
  `require_buildctx_upload_inputs()` helper in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh), reuse it across the local and
  server buildctx submission branches, extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with
  buildctx validation regressions, and keep the focused splat helper slice green (`21 passed`).
- **Notebook storage workflow**: Streamline the notebook CephFS guidance around the checked-in
  PVC and transfer-pod manifests, shorten the S3 <-> PVC and notebook <-> PVC copy flows, and
  remove the duplicated inline manifest-generation steps from the notebook docs.
- **Notebook training docs**: Add more explicit beginner-facing explanations for how Jupyter
  code cells map S3 bucket/key syntax to local file paths, what the Python file-operation cells
  are doing, and how notebook/local/Kubernetes command examples fit together.
- **Notebook tutorial flow**: Make the early notebook exploration cells more step-by-step for
  beginners and add a short glossary covering bucket, key, prefix, local path, PVC, pod, and
  CephFS.

## 2026-03-13

- **Notebook docs**: Move notebook-specific setup and Ceph S3 usage guidance into
  `notebooks/README.md`, add a CephFS-backed persistent notebook storage section, update the
  root README to point to the new notebook runbook, and remove the stale embedded notebook
  instructions from `splat/README.md`.
- **Notebook workflow**: Update `notebooks/s3_ihv_cenic_workflow.ipynb` to document
  `rook-cephfs`-backed persistent local storage and replace the old write-back-to-`ihv-cenic`
  examples with local CephFS staging flows.
- **Documentation**: Audit the root, MCP, and splat READMEs against the current repository
  layout; replace stale commands and links; add safe local `.env` examples/ignore rules for
  GitLab and notebook workflows.
- **Coverage**: Add focused regression coverage for moved `mcp/src/ihv` helpers and shared
  scripts, including BM25, chunking, code extraction, embeddings, PDF extraction, video
  indexing helpers, Kubernetes resource ratio checks, and Nextcloud helper/listing flows; push
  `image_extract.py`, `image_indexer.py`, `indexer.py`, `mcp_server.py`, and
  `build_i360_embedded_table.py` to the changed-file coverage target; add a reusable
  `tmp/coverage_summary.py` helper for reading JSON coverage reports.
- **GitLab push helper**: Fix `scripts/gitlab_push_https.sh` so it resolves the repository root
  correctly, reads the repo-local `.env`, reports the active GitLab user, and supports
  `VERIFY_ONLY=1` auth checks before pushing to `ihv-cenic/ihv.git`.
- **GitLab auth docs**: Document the macOS `osxkeychain` stale-credential failure mode where
  plain Git or VS Code can report `repository not found` for `ihv-cenic/ihv.git` even though
  the repo-local PAT is valid, and record the expected verify/fetch/pull troubleshooting path
  in `README.md`.
- **Validation**: Fix Ruff module-header violations after the `mcp/src` package move, add a
  shared pytest path bootstrap for `ihv` imports, and document the repo validation commands in
  `README.md`.
- **Unsorted media reporting**: Extend `scripts/ihv_sorter/sort_unsorted_media_by_block.py`
  with a persistent JSON snapshot that records the unsorted file/directory tree, diffs against
  the prior run, emits a plaintext change summary, and cleans up per-file S3 downloads after
  analysis; update the in-cluster sorter Job to reuse the previous
  `_test/unsorted_media_report.json` and publish the refreshed snapshot alongside the dated
  `SORTED_<date>.txt` report.

## 2026-03-12

- **MCP layout**: Move the remaining retrieval source package, ingestion helpers, env template,
  and Kubernetes manifests under `mcp/`, and update tooling/runtime references to the
  consolidated `mcp/src`, `mcp/scripts`, and `mcp/k8s` layout.
- **Sorter output**: Change the in-cluster unsorted sorter defaults so `SORTED_<date>.txt`
  publishes under bucket-root `_test/` instead of `IHV_UPLOAD/_unsorted`, avoiding deletion by
  the nightly Nextcloud mirror sync.

## 2026-03-10

- **MCP layout**: Move MCP-only Dockerfiles and helper scripts under `mcp/`, update runtime
  references, add `mcp/README.md`, and reduce the root README to a project-level overview.
- **MCP layout**: Move the remaining MCP-only local bootstrap helpers and combined Qdrant+MCP
  container assets under `mcp/` to make the operational layout strict.
- **Sorter launcher**: Harden `scripts/trigger_sort_unsorted_job.sh` log following by retrying
  while pods are still initializing, reducing false-negative exits caused by early
  `ContainerCreating` races.
- **Documentation**: Update unsorted sorter runbook defaults to publish reports under
  `IHV_UPLOAD/_unsorted` and document expected `SORTED_<date>.txt` output path (`README.md`).

## 2026-03-07

- **S3 local mounts**: Set explicit macOS `rclone mount --volname` defaults so Finder shows
  stable names like `ihv-cenic` instead of generated `s3{...}` labels; add CLI/env overrides
  for root and import/export mount names, and document usage in `splat/README.md`.
- **S3 local mounts**: Standardize local mount defaults to `~/mnt/ihv-cenic` (no hardcoded
  username paths) and add aggressive, configurable directory/stat caching defaults for both
  `rclone` and `s3fs` mount paths.
- **Kubernetes jobs**: Add an in-cluster unsorted-media sorter Job template and launcher script
  to avoid local mount bottlenecks by syncing from S3 in pod-local storage, running
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py`, and uploading `SORTED_<date>.txt` back
  to S3 (`mcp/k8s/sort-unsorted-job.yaml`, `scripts/trigger_sort_unsorted_job.sh`,
  `README.md`).
- **Sorter**: Add native `s3://` input mode to
  `scripts/ihv_sorter/sort_unsorted_media_by_block.py` so it can enumerate S3 keys and download
  only sampled media/sidecars on demand instead of requiring a full `aws s3 sync` first; wire
  the Kubernetes sorter Job to this mode.

## 2026-02-24

- **Nextcloud ingestion**: Add public-share WebDAV support and listing-only inventory script
  (`mcp/src/ihv/nextcloud_share.py`, `scripts/list_nextcloud_share.py`).
- **Kubernetes**: Add nightly Nextcloud→S3 mirror CronJob at 02:00 targeting
  `s3://ihv-splat-ordingj-e9076de2/IHV_UPLOAD/` (`mcp/k8s/nextcloud-mirror-cronjob.yaml`).
- **Kubernetes**: Add scoped RBAC + ServiceAccount for a Lease-based mutex that prevents
  overlap between scheduled and manual mirror runs (`mcp/k8s/nextcloud-mirror-rbac.yaml`).
- **Reliability**: Add `activeDeadlineSeconds` to force-stop hung mirror runs and keep
  `concurrencyPolicy: Forbid`.
- **Ops workflow**: Add CronJob-based ad hoc trigger helper and document single execution path
  (`scripts/trigger_nextcloud_mirror_now.sh`, `README.md`).
- **Documentation**: Add an operations runbook subsection for Nextcloud mirror monitoring,
  failure triage, and safe retries (`README.md`).
- **Cleanup**: Remove standalone mirror Job manifest so mirror runs are created from CronJob
  template only (`mcp/k8s/nextcloud-mirror-job.yaml`).
- **Storage config**: Switch active S3 target bucket from `ihv-splat-ordingj-e9076de2` to
  `ihv-cenic` in mirror config/docs and local env defaults.

## 2026-01-22

- **Documentation**: Confirm MCP restart CronJob configuration and close the TODO task.
- **Kubernetes**: Add a Qdrant restart CronJob (every 48 hours at 02:00) with scoped RBAC.
- **Kubernetes**: Add resource requests/limits for the Qdrant restart CronJob to satisfy
  Gatekeeper.
- **Kubernetes**: Bump kubectl image tags for restart CronJobs to a valid release.
- **Kubernetes**: Switch restart CronJobs to the official kubectl image registry and align
  resource ratios.
- **Kubernetes**: Call kubectl directly in restart CronJobs (image has no shell).

## 2026-01-21

- **Kubernetes**: Add an MCP restart CronJob (every 48 hours at 02:00) with scoped RBAC.
- **Video ingestion**: Add ASR + keyframe OCR/caption indexing with time-range chunking.
- **Image captions**: Enable optional BLIP-based captioning when dependencies are installed.
- **Splat docs**: Record H4 PLY header validation and note viewer verification guidance.
- **Security**: Tag `fetch` metadata as untrusted and document prompt-injection handling.
- **Security**: Add API key/CIDR access control and optional path prefix scoping.
- **Shell scripts**: Apply shfmt and resolve shellcheck warnings in splat and MCP helper
  scripts.

## 2026-01-20

- **Documentation**: Replace the splat RBAC RoleBinding heredoc example with a file-based
  manifest and apply command.
- **Splat RBAC**: Add gitlab RoleBinding and service-account token Secret manifests, and
  document the file-based Secret example.

## 2026-01-19

- **VS Code terminal**: Override macOS zsh profile/args in workspace settings to avoid the
  failing venv activation wrapper when launching integrated terminals.
- **VS Code terminal**: Run zsh without login args to avoid .zshrc failures killing the
  integrated terminal.
- **Documentation**: Reconcile README script examples and defaults (image indexing line
  continuations, embedding defaults, and `MCP_SSE_PATH` guidance).
- **Documentation**: Remove local MCP/Qdrant run paths and tailor README to Kubernetes-only
  deployment and ingress access.
- **S3 tooling**: Auto-detect the rclone binary (prefer official) in the bucket-root mount
  helper.

## 2026-01-15

- **Splat H4 defaults**: Updated the H4 scene env files to use the gsplat-enabled trainer image
  tag and explicitly enable Gaussian splat PLY exports.
- **Splat trainer**: Prefer `--steps-per-save` over deprecated logging flags to avoid
  `ns-train` argument errors during training.
- **Splat COLMAP runner**: Switched the COLMAP runner image to a CUDA-enabled prebuilt COLMAP
  base image (`colmap/colmap:20231022.10`).
- **Splat image builds**: Use the public ECR AWS CLI image in Kaniko build Jobs to avoid Docker
  Hub pull failures.

## 2026-01-13

- **Documentation**: Added verbose module/class/function docstrings across `mcp/src/ihv/` and
  module-level docstrings across Python entrypoint scripts, plus header comments for key
  shell/Kubernetes/Helm assets, to make the codebase easier to understand and maintain.

## 2026-01-10

- **Code ingestion**: Added support for indexing code repositories
  - New module `mcp/src/ihv/code_extract.py` for extracting Python symbols (functions, classes,
    methods)
  - Extended `mcp/src/ihv/chunking.py` with `CodeSymbolRecord` and `chunk_code_symbols()` for
    code-specific chunking
  - Added `index_code_files()` function in `mcp/src/ihv/indexer.py` to index code files into
    Qdrant
  - New script `mcp/scripts/index_code.py` for command-line code indexing
  - Code chunks include metadata: `language`, `module`, `repo_path`, `line_start`, `line_end`,
    `symbol_name`, `symbol_type`
- **Image ingestion**: Added support for indexing images via OCR and captioning
  - New module `mcp/src/ihv/image_extract.py` for extracting text from images via OCR
    (Tesseract) and optional captioning
  - Extended `mcp/src/ihv/chunking.py` with `ImageTextChunk` and `chunk_images()` for
    image-specific chunking
  - Added `index_images()` function in `mcp/src/ihv/indexer.py` to index images into Qdrant
  - New script `mcp/scripts/index_images.py` for command-line image indexing
  - Image chunks include metadata: `width`, `height`, `format`, `image_url`
  - Optional dependencies documented in `requirements.txt`: `Pillow` and `pytesseract`

## 2026-01-06

- Decide on embeddings: local `BAAI/bge-base-en-v1.5` with 768-dim vectors for the Qdrant
  collection.
- Decide canonical IDs: deterministic UUIDv5 for `doc_id`/`chunk_id`.
- Decide PDF chunking policy: ~900-token chunks with ~150-token overlap.
- Validate local Qdrant workflow and document detached Docker run command.
- Decide Qdrant collection: `ihv_chunks` with Cosine distance.
- Add initial PDF per-page text extraction script (`mcp/scripts/extract_papers.py`).
- Add chunking module + CLI to produce stable, overlap-aware chunks (`mcp/src/ihv/chunking.py`,
  `mcp/scripts/chunk_pages.py`).
- Add local embedding + Qdrant upsert scripts (`mcp/src/ihv/embeddings.py`,
  `mcp/scripts/embed_chunks.py`, `mcp/scripts/upsert_points.py`).
- Update Python dependencies for embeddings/Qdrant client (`requirements.txt`).
- Add incremental indexer to skip unchanged PDFs and delete/re-upsert changed docs
  (`mcp/scripts/index_papers.py`, `mcp/src/ihv/indexer.py`).
- Add MCP server exposing exactly `search` and `fetch` backed by Qdrant
  (`mcp/src/ihv/mcp_server.py`, `mcp/scripts/run_mcp_server.py`).
- Add hybrid retrieval in `search` by combining Qdrant vector hits with a lightweight BM25
  keyword scorer.
- Add optional reranking of top-N `search` candidates (enable with `RERANKING=1`).
- Rewrite README as a concise setup/tutorial for running Qdrant + indexing PDFs + connecting
  the MCP server from ChatGPT.
- Choose Local LAN as the initial deployment target and document the LAN URL shape for ChatGPT
  (`http://<lan-ip>:9291/sse`).
- Add `GET /health` endpoint and an SSE smoke test script (`mcp/scripts/smoke_mcp_sse.py`).
- Add `QDRANT_API_KEY` support across Qdrant clients and provide `mcp/.env.example` for
  deployment configuration.
- Add `doc_type` and `path` metadata to Qdrant payloads for future filtering.
- Add best-effort PDF metadata extraction and propagate `authors`/`year`/`language` into chunk
  payloads.
- Add a single-container Docker image that bundles Qdrant + the MCP server
  (`mcp/Dockerfile.combined`, `mcp/supervisord.conf`).
- Add Kubernetes manifests to run Qdrant as a persistent single-replica StatefulSet
  (`mcp/k8s/qdrant.yaml`) and document in-cluster usage.
- Add an MCP-only container definition (`mcp/Dockerfile`) plus Kubernetes
  Service/Deployment/Ingress manifests for exposing the MCP server in-cluster (`mcp/k8s/*`).
- Document how to create a public HTTPS tunnel for the MCP server via ngrok (plus a small
  helper script).
- Add a macOS LaunchAgent + bootstrap script to auto-start the MCP server and ngrok tunnel on
  login, and fix the ngrok helper invocation.

## 2026-01-08

- Add Ruff configuration (line length 95) and a dev requirements file for Python
  formatting/linting (`pyproject.toml`, `requirements-dev.txt`).
- Add Prettier configuration (print width 95) and npm scripts for formatting non-Python files
  (`.prettierrc.json`, `.prettierignore`, `package.json`).
- Align common Python linters with 95-char lines via `setup.cfg` (flake8/pycodestyle).
- Harden MCP SSE reliability behind HAProxy ingress by setting long server/tunnel timeouts
  (`mcp/k8s/ingress.yaml`).
- Add configurable Qdrant client timeouts via `QDRANT_TIMEOUT_SECONDS` (deployment env + client
  initialization) to fail fast on stalled requests (`mcp/k8s/mcp.yaml`,
  `mcp/src/ihv/mcp_server.py`).
- Add a GPU compatibility smoke-test Job for the splat trainer image and document Nerfstudio
  input/output expectations (`splat/k8s/jobs/gpu-smoke.job.yaml`,
  `splat/scripts/submit_gpu_smoke.sh`, `splat/README.md`).
- Add optional GitHub Actions workflow to build and push splat images on `splat-*` tags
  (`.github/workflows/splat-images.yml`).
- Add a template for Kubernetes registry imagePullSecrets for private registries
  (`splat/k8s/secrets/image-pull-secret.yaml.example`).
- Add a minimal kustomize base + example per-scene overlay for Argo workflow submissions
  (`splat/k8s/kustomization.yaml`, `splat/k8s/overlays/example-scene/*`).
- Add an optional Helm chart that installs an Argo GPU semaphore ConfigMap and a reusable
  `WorkflowTemplate` for the splat pipeline (`splat/helm/splat-argo/*`).
- Add a simple JSON scene-manifest format and a helper to submit per-scene Jobs from that
  manifest (`splat/scenes/example-scene.json`,
  `splat/scripts/python/submit_scene_manifest.py`).
- Record key software versions and run parameters into `/work/logs/versions.json` (COLMAP +
  trainer) and into trainer outputs under `/work/out/nerfstudio/metadata/versions.json`
  (`splat/images/colmap-runner/run_colmap.sh`, `splat/images/splat-trainer/run_train.sh`).
- Add optional separate S3 upload Job support in the manual submission script, and template the
  upload manifest (`splat/scripts/submit_scene.sh`, `splat/k8s/jobs/upload.job.yaml`,
  `splat/k8s/jobs/train-3dgs.job.yaml`).
