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

- [x] Split local video frame-processing mechanics from the Splat CLI entrypoint.
  - `splat/scripts/extract_video_frames.py` combines ffmpeg command construction, ffprobe output
    parsing, and CLI orchestration without direct regression coverage. Move the reusable
    frame-processing contract to a documented owner, retain the operator CLI and output shape,
    add focused boundary tests, and do not leave a compatibility re-export.
  - Completed with `video_frame_processing` owning shared settings validation, ffmpeg/ffprobe
    command construction, parsed probe metadata, and multi-video output naming. The CLI now owns
    only argument handling, progress, and process reporting; focused tests prevent its old
    helper surface from returning.

- [x] Consolidate optional Pillow backend handling and normalize MCP image-extraction docs.
  - `mcp/src/ihv/image_extract.py` repeats optional Pillow availability checks across metadata,
    OCR, captioning, and base64 conversion while retaining older, uneven API docstrings. Keep
    its established public functions and optional-dependency behavior, but route all image
    operations through one documented backend guard and add focused regressions for the direct
    image extraction contract.
  - Completed with `_require_pillow` as the direct optional-backend owner. Metadata, OCR,
    captioning, and base64 conversion retain their established dependency behavior; direct
    regressions guard the single availability branch and the combined OCR fallback.

- [x] Move map KML coordinate-ring extraction to the polygon geometry owner.
  - `map/ingestion/spatial_kml.py` still reaches polygon-sized coordinate extraction through the
    generic ElementTree helper and retains a one-line forwarding wrapper, even though
    `GIS.kmz.kml_polygon_geometry` is the direct ring-parsing owner. Move that contract and its
    map caller directly to the polygon module, retire the tree-helper export and map wrapper,
    and preserve KML/KMZ boundary loading behavior.
  - Completed with `coordinate_rings_from_element` owned by `kml_polygon_geometry`. The map
    loader imports it directly, while the generic tree module exposes no polygon parsing and
    focused regressions protect the absent facade and KML/KMZ boundary results.

- [x] Split normalized KMZ point loading from sensor-sheet matching.
  - `GIS/scripts/enrich_sensor_sheet_kmz.py` combines XML/KMZ point parsing and normalized point
    record operations with sensor-sheet matching, formatting, and SE0X row expansion. Move the
    direct point-source contract to a documented module, update sheet consumers and tests without
    a compatibility re-export, and preserve enrichment output and CLI behavior.
  - Completed with `enrich_sensor_sheet_kmz_points` owning XML/KMZ reads, point normalization,
    de-duplication, and ordering. The sheet matcher retains only matching, rendering, fix-quality,
    and SE0X policy; focused regressions reject the retired parsing surface.

- [x] Split i360 calibration source parsing from planning composition.
  - `GIS/field_capture/i360_calibration.py` combines checked-in report and ffprobe-dump parsing
    with the field-planning calibration policy and summary assembly. Move the file-source
    contract to a documented direct owner, keep the planner-facing builder focused on
    observations and rates, update direct tests without a compatibility re-export, and retain
    the existing cached schedule payload.
  - Completed with `i360_calibration_sources` owning optional report and ffprobe-dump parsing.
    The builder now imports direct evidence records and retains manual overrides, calibration
    policy, and summaries; focused regressions reject the retired parsing surface.

- [x] Consolidate rclone mount command assembly across root and import/export modes.
  - `storage/scripts/mount_s3_rclone.sh` repeats the same command construction, macOS metadata
    flags, daemon handling, and execution across the import, export, and root paths. Move that
    direct contract to one documented helper, retain mode-specific cache/read-only behavior, and
    add source and runtime regressions without changing the operator CLI or mount arguments.
  - Completed with documented config and command builders. Each mode now supplies only source,
    mount path, cache, read-only, and volume-label policy; direct Linux/macOS/daemon regressions
    protect the canonical arguments.

- [x] Retire the label-geometry facade in favor of direct KML polygon and label-anchor owners.
  - `GIS.kmz.kmz_label_geometry` currently mixes reusable KML polygon parsing/math with
    label-only anchor placement, while leaking sorter-owned `polygon_bounds` to its placement
    consumer. Move the generic direct contract into a documented KML polygon module, retain
    only label-anchor behavior in the label owner, update the sorter and label placement callers
    directly, and protect the retired surfaces without changing label output.
  - Completed with `kml_polygon_geometry` owning ring parsing, containment, bounds, and interior
    candidates. The sorter retains named-block lookup, the label owner retains anchors and guide
    lines, and direct regressions reject the retired generic surfaces.

- [x] Split MCP HTTP request processing from route registration.
  - `mcp/src/ihv/mcp_server_http.py` combines request JSON/field parsing, authorization and
    response shaping with FastMCP route registration. Move the reusable HTTP request contract to
    a documented direct module, keep route registration as the server-facing owner, update direct
    tests without a compatibility re-export, and preserve every public route response.
  - Completed with `mcp_server_http_requests` owning authenticated field parsing and search/fetch
    response shaping. `mcp_server_http` is now the 82-line route-registration owner; focused
    tests protect the direct boundary and preserve all existing HTTP response contracts.

- [x] Split parent-aware MCP fetch resolution from the hybrid retrieval runtime.
  - `mcp/src/ihv/retrieval_runtime.py` combines cache-backed hybrid search with the independent
    read-only Qdrant fetch flow that resolves hierarchical parent payloads, enforces path scope,
    and formats the MCP fetch result. Move that fetch contract to a documented direct module,
    keep the runtime's public method as its stable MCP boundary, and add parent/scope/failure plus
    retired-surface regressions without changing search or fetch responses.
  - Completed with a documented `retrieval_fetch` direct owner. The public runtime now delegates
    fetches without retaining Qdrant retrieval calls, while focused coverage preserves child-parent
    promotion, path scope, retrieval-failure behavior, and the retired direct-fetch surface.

- [x] Retire splat image-build local validation and name-cleanup copies in favor of the shared image-build helper.
  - `splat/images/build_images_in_k8s.sh` still defines its own required-environment, Kubernetes
    name, and registry-tag helpers even though `scripts/k8s_image_build_common.sh` is the direct
    owner already used by the MCP, map, and restart image-build commands. Source that owner,
    move the required-environment contract beside its command counterpart, delete the local
    copies, and add source-boundary coverage without changing image-build inputs or outputs.
  - Completed with `k8s_image_require_env` beside the existing command and sanitizer helpers.
    The splat builder now sources the direct owner and retains its same early missing-input exit
    behavior; focused regressions reject local helper definitions.

- [x] Consolidate duplicate COLMAP and Nerfstudio checkpoint schedulers under the pipeline runtime owner.
  - Both stage helpers own nearly identical background PID, bounded-sleep, interval validation,
    and shutdown code even though every image entrypoint already sources `pipeline_common.sh`.
    Move the generic scheduler to that direct runtime owner, keep stage-specific upload behavior
    local, remove the duplicate scheduler definitions, and cover interval/action dispatch plus
    the retired helper surface without changing checkpoint environment-variable behavior.
  - Completed in `pipeline_common.sh`; COLMAP retains its 30-second minimum and direct artifact
    upload, while training retains its 60-second minimum and paired output/log upload action.
    Focused runtime coverage now guards dispatch, shutdown, validation, and the retired stage
    helper scheduler surface.

- [x] Replace the splat shared-shell facade with direct identity, Kubernetes, and manifest owners.
  - The former aggregate helper combined scene naming/config, Kubernetes bootstrap/RBAC, and an
    already-separated manifest Job helper while ten current entrypoints sourced the whole facade.
    Move identity/config and Kubernetes contracts to direct documented scripts, update every
    entrypoint to source explicit owners, delete the aggregate file, and retain shell/runtime
    plus retired-surface regressions.
  - Completed with `scene_identity.sh`, `kubernetes_environment.sh`, and the existing
    `common_manifest_jobs.sh`; direct and indirect callers now source only their owners, and a
    regression keeps the removed aggregate facade absent.

- [x] Split Direct ODM publication and Kubernetes transport from batch-tick coordination.
  - The 744-line batch runner mixes durable approval/tick coordination with Kubernetes Job API
    transport and COG retry, verification, and registration. Move those two direct contracts to
    focused modules, update state-machine consumers without wrapper re-exports, and protect the
    retired runner surfaces with focused publication, state, and source-boundary regressions.
  - `direct_odm_batch_kubernetes` now owns Job-client lifecycle and normalized Job operations;
    `direct_odm_batch_publication` owns bounded publication retries, COG evidence, and catalog
    registration; direct retry/audit and atomic documents have focused owners. The runner is 389
    lines and retains only batch-level coordination plus the download-to-ODM state machine, while
    focused guards reject the old mixed helper surface.

- [x] Split Python failure-log helper invocation from the wrapped-process owner.
  - `run_with_python_failure_logging` currently combines child-process stream/bundle lifecycle
    with the target resolution, package-environment setup, persistence command, and alert
    command. Move the helper-command contract to one direct owner, update the wrapper without
    a compatibility re-export, stage that module in the minimal-image ConfigMap, and retain
    source-boundary plus command-shape regressions.
  - `failure_log_python_commands` now owns target selection and package-mode persistence and
    alert commands. The wrapper retains only process/bundle lifecycle, the generated ConfigMap
    includes the direct owner, and focused regressions protect command shape and the retired
    mixed wrapper surface.

- [x] Split ThingsBoard variable JSON traversal from dashboard-summary ownership.
  - `thingsboard_variable_summary` mixes generic recursive JSON traversal, data-key collection,
    sorting, and bucket normalization with ThingsBoard alias and dashboard reporting. Move the
    traversal contract to a direct owner, update the summary consumer without a re-export, and
    retain focused coverage for nested traversal plus the retired module surface.
  - `thingsboard_variable_traversal` now owns nested JSON, string, and data-key traversal. The
    summary module retains only dashboard-specific reporting and imports the direct owner
    privately; focused coverage rejects the prior mixed surface.

- [x] Consolidate authenticated ThingsBoard dashboard requests on the typed session owner.
  - Dashboard reads, inventory probes, imports, and replacements unpack the same URL, headers,
    and TLS state into long argument lists even after authentication has produced a
    `ThingsBoardSession`. Add one typed authenticated-request boundary, update all dashboard
    consumers directly, and protect the retired loose request contracts with focused tests.
  - `session_request` now owns authenticated REST transport. Dashboard reads, inventory and
    variable probes, imports, replacements, and exports pass one session directly; focused
    regressions preserve the raw-login boundary and typed dashboard-client contract.

- [x] Replace the ThingsBoard device-info session facade with direct typed session ownership.
  - `DeviceInfoSession` duplicates every `ThingsBoardSession` field in a string-keyed mapping,
    and each request helper repeats the same base URL, headers, and TLS arguments. Pass the
    authenticated session through one typed inventory snapshot, update every consumer directly,
    and retain regression coverage for the retired mapping and loader names.
  - `DeviceInventorySession` now retains the canonical authenticated session with its fetched
    device snapshot. Inventory helpers and block sync pass that session directly, while focused
    regressions verify the prior mapping and loader cannot return.

- [x] Consolidate InfluxDB probe request context and document shared session behavior.
  - The bucket/measurement and tag/variable probes each reload config, normalize the URL, choose
    authentication, create TLS state, and repeat Basic-auth session bootstrap before issuing
    long-argument HTTP calls. Move that contract and JSON/Flux transport to one typed direct
    owner, update both coordinators, and retain boundary coverage against facade re-exports.
  - `InfluxRequestContext` now owns request setup, organization selection, and JSON/Flux
    transport. Both probes pass it through their focused query helpers without re-exporting the
    transport surface, and the dashboard guide documents shared one-time session bootstrap.

- [x] Retire the legacy per-video M3M set builder in favor of direct folder-set ownership.
  - The remaining non-Mini branch is called only for M3M, but its legacy helper still emits
    `i360-video-set` records for M3M videos even though the documented contract is one immediate
    child-folder set. Replace that dispatch facade with direct Mini and M3M owners, and protect
    M3M mixed media plus the retired-symbol boundary with focused regression coverage.
  - `scan_discovery` now calls the direct Mini timestamp and M3M folder owners. Mixed M3M child
    media remains in one `folder-set`, and a boundary regression rejects both deleted dispatch
    symbols.

- [x] Retire the ThingsBoard dashboard JSON I/O facade.
  - The device-health, block, and block/slope generators now use `scripts.json_helpers`
    directly. The forwarding module is deleted and a package/source boundary regression keeps
    it from returning.

- [x] Split UgCS route point, boundary, and coverage owners and document their contracts.
  - Move coordinate normalization, polygon boundary extraction, and block-coverage evidence out
    of the mixed geometry module. Update every internal caller directly and retain a regression
    that the retired catch-all import path cannot return.
  - `ugcs_route_points`, `ugcs_route_boundaries`, and `ugcs_route_coverage` now own their
    direct contracts; boundary exports and summary CSVs retain their existing commands and output.

- [x] Reconcile the stale public-map vegetation-guide test with its legend-title owner.
  - The full `pytest -W error` run stopped at `test_map_frontend_stack`: it still expects
    `aria-label="Open vegetation index guide"` in `MapApp.tsx` after the control moved into the
    vegetation-scale title. Update that focused UI guard with the staged frontend slice.
  - The guard now verifies the legend owner's ARIA association, click handler, and current CSS
    hook while rejecting the retired `MapApp` and CSS ownership surfaces.

- [x] Split the Dagster upload watcher's pure core from its Dagster adapter and document
      ownership.
  - The deployed sensor is now the sole Dagster owner. Snapshot/cursor and queue-scaling
    contracts moved to directly tested framework-free modules; the old mixed module was deleted
    rather than preserved as a re-export.

- [x] Consolidate duplicated field-capture Scout-event filtering and document the query
      boundary.
  - The owner and explicit-public predicates remain at their repository entry points; one
    tested, parameterized helper now owns the shared date, type, severity, and source terms.

- [x] Split direct-ODM batch Job rendering into focused manifest, resource-profile, and script
      owners.
  - Moved profile selection and processor-script generation out of the manifest owner, collapsed
    duplicate Job envelopes, and retained manifest, mesh-tiling, and source-boundary regression
    coverage without a legacy re-export.
