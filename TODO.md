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

- [x] Split per-set unsorted-intake file enrichment from capture and spatial analysis.
  - `unsorted_intake_set_record_files` now owns per-file/GPS enrichment, while
    `..._set_record_analysis` owns the derived capture, classification, spatial, split, and
    sorting payloads. `unsorted_intake_set_records` only assembles the stable report envelope;
    focused direct-owner regressions guard the boundary.

- [x] Split soil-dashboard entry discovery from quad-device enrichment.
  - `thingsboard_soil_block_entry_discovery` now owns template resolution, grouping, and soil
    eligibility; `..._quad_entries` owns datasource cloning and numbered telemetry expansion.
    Generator and layout consumers import direct owners, with a focused absence regression.

- [x] Split map-ingestion altitude samples from summary aggregation.
  - `altitude_samples` now owns finite-value coercion, provenance, and reference classification;
    `altitude_summaries` owns report and weighted set aggregation. Sidecar, embedded-GPS, and
    spatial consumers import direct owners, with a focused no-compatibility-module regression.

- [x] Split sorter S3 media localization from GPS sidecar parsing.
  - `s3_media_localization` now owns virtual paths, object-key construction, retrying downloads,
    and temporary staging. Orchestration, inventory, and media analysis import it directly;
    `gps_localization` retains only point discovery, with a focused absence regression.

- [x] Split ThingsBoard session and dashboard clients from the inventory CLI.
  - `thingsboard_api` now owns authenticated sessions, REST transport, and nested entity IDs;
    `thingsboard_dashboards` owns dashboard reads and dashboard IDs. Every production consumer
    imports a direct owner, while the inventory script retains only redacted report and CLI work.

- [x] Split sorted metadata-report options into a direct configuration contract.
  - `metadata_report_options` now owns the immutable settings dataclass. CLI, Dagster,
    record-building, extractor, and test consumers import that direct owner; report orchestration
    no longer re-exports the options, with a focused absence regression and map architecture note.

- [x] Split macOS installer mechanics and mode summaries from CLI coordination.
  - `install_macos_support` now owns prerequisite, launchd, filesystem, and copied-payload
    effects; `install_macos_summary` owns mode-specific next steps. `install.sh` retains only
    option parsing, selected-agent policy, environment loading, and direct-owner coordination.

- [x] Split Bash Kubernetes failure-log capture and upload ownership.
  - `k8s_failure_log_capture`, `failure_log_k8s_credentials`, and `failure_log_aws_upload` now
    own resource artifacts, optional Secret lookup, and AWS CLI transport. The CLI only
    coordinates them; all command checks use the direct path owner, and the regenerated
    ConfigMap plus focused regression prevent an incomplete mounted helper set.

- [x] Split ThingsBoard grouped-layout source, ordering, and placement ownership.
  - `thingsboard_grouped_layout_source` now owns tolerant title, coordinate, and size reading;
    `..._order` owns layout-derived group sequence; and `..._placement` owns exact and default
    grid placement. The metric generator imports those direct modules and the former mixed
    layout-position module is removed with a focused absence/behavior regression.

- [x] Split sort-unsorted asset staging from manifest deployment helpers.
  - `sort_unsorted_common` now owns only shared defaults and checked-in paths;
    `sort_unsorted_asset_configmap` validates/packages source assets, and
    `sort_unsorted_manifest` renders, patches, and applies the deployment template.
  - Both manual and scheduled launchers source the direct owners. Dynamic regressions retain
    ConfigMap staging, manifest rendering, and node-avoidance coverage without a shared facade.

- [x] Split map-ingestion dataset and note validation into direct owners.
  - Replaced the mixed `contracts.py` module with `dataset_contracts`, `note_contracts`, and
    `validation`; catalog/STAC/live-store and path-classification consumers now import only
    their direct owner.
  - Documented the boundary and added a regression that verifies both narrow export surfaces
    and the absence of a compatibility module.

- [x] Split I360 capture discovery from general sorter source discovery.
  - `scan_discovery_i360` now owns canonical capture keys, LRV proxy candidates, and preferred
    I360 video-set construction; `scan_discovery_sources` retains suffix, Mini, drone, and
    generic-folder policy.
  - Sorter traversal, ExifTool GPS extraction, and reuse inventory import their direct owner;
    focused regressions guard output and prevent I360 exports from returning to the generic
    module.

- [x] Split ThingsBoard dashboard export readers from strict template extraction.
  - `thingsboard_dashboard_templates` now owns required payload traversal and first
    widget/datasource/data-key extraction; `thingsboard_dashboard_helpers` retains tolerant
    layout, title, and size readers for existing-dashboard reuse.
  - Generated builders and focused regressions import direct owners; dashboard/test docs and
    the changelog describe the internal boundary without changing generated dashboard output.

- [x] Split backup pre-upload reconciliation regression coverage by report, unsorted-source,
      sorted-prefix, and CLI ownership.
  - `test_preupload_reconcile_reports`, `..._unsorted`, and `..._sorted` now own direct report
    retrieval plus local reconciliation behavior; `test_reconcile_backup_before_upload` owns
    CLI and installed-agent integration only.
  - Updated the test guide and changelog without changing backup-machine behavior.

- [x] Split the oversized map-ingestion Dagster production regression suite by public surface,
      pipeline wiring, and payload ownership.
  - `test_map_ingestion_dagster_production_surfaces`, `..._pipeline`, and `..._payloads` now
    own export checks, optional-definition/run-config/guidance coverage, and file-backed report
    plus cluster-smoke execution while retaining shared Dagster test support.
  - Updated the test guide and changelog without changing map-ingestion production behavior.

- [x] Split the oversized map-ingestion Dagster regression suite by surface, artifact, and
      Kubernetes ownership.
  - `test_map_ingestion_dagster_module_surfaces`, `..._definitions`, `..._artifacts`, and
    `..._k8s` now own export/definition, file-backed artifact/preview, and Kubernetes runtime
    coverage while retaining the shared optional-Dagster support.
  - Updated the test guide and changelog without changing map-ingestion production behavior.

- [x] Split backup pre-upload reconciliation by report, unsorted-source, and sorted-prefix
      ownership.
  - Removed the mixed `preupload_reconcile_actions` module; the backup-machine CLI and
    installer now import/copy direct report, unsorted-source, and sorted-prefix owners.
  - Preserved direct-S3 report access, optional sorted-mismatch behavior, dry-run semantics,
    and conflict quarantine policy; focused regressions guard each owner surface and installer
    payload.

- [x] Split sorted metadata-report inventory policy into a direct owner.
  - `sorted_metadata_report_inventory` now owns normalized S3 source handling, scannable-object
    filtering, derivative exclusion, extractor-media limits, and set-path discovery for full
    reports, selected-set extraction, and Dagster fan-out.
  - `metadata_report` retains only public entrypoints, per-set cache routing, and payload
    assembly; focused direct-owner regressions guard filtering, limits, and nested-set
    isolation.

- [x] Split unsorted intake batch assembly from per-set record construction.
  - Move file extraction, GPS, spatial assignment, and sorting-candidate construction to a
    direct per-set owner; retain grouped iteration, set limits, and intake-object filtering.
  - Update the focused ownership regression and internal extraction documentation without
    changing the public intake-report contract.

- [x] Split selected-ODM source and COG product contracts from plan orchestration.
  - Move ready-M3M validation, deterministic dataset IDs, and public-COG product construction
    to a direct contract owner; retain selection and report assembly in the planner.
  - Route Dagster defaults and focused tests through the direct owner, without compatibility
    exports from the planner.

- [x] Split optional extractor recording from local tool execution and aggregation.
  - `extractor_recording` now owns mounted/S3-temporary input selection and concurrent record
    attachment, while `extractor_execution` owns commands, Rasterio inspection, decoding, and
    summaries. Every intake and sorted-report caller imports its direct owner; the obsolete
    mixed module is removed and guarded by focused regressions.

- [x] Split public-map catalog requests, record normalization, and React lifecycle ownership.
  - `mapCatalogRequests` owns the independent, cookie-free source requests; `mapCatalogRecords`
    owns record construction plus fail-closed selection, ordering, and vegetation-index
    restoration. The hook now owns only cancellable React lifecycle state and status updates;
    frontend type/build and focused regression checks cover the direct boundary.

- [x] Consolidate public-map selection actions and split imagery control ownership.
  - `FeatureSelectionActions` now owns the shared All/None/Invert chrome.
    `DatasetSelectionList` owns catalog selection and vegetation expressions, while
    `ActiveLayerStack` owns persisted drag ordering; focused frontend regressions guard the
    direct owners and absence of duplicate button groups.

- [x] Split the public-map boundary geometry, presentation, and UgCS label placement into
      focused owners.
  - Keep catalog loading, boundary controls, and MapLibre layer synchronization pointed at
    their direct owners; preserve the stable colors, canonical display names, and
    feature-anchored UgCS labels.
  - `mapBoundaryGeometry`, `mapBoundaryPresentation`, and `mapUgcsLabels` now own those three
    concerns respectively; the mixed `mapGeometry` module is removed and guarded by the
    frontend regression suite.

- [x] Consolidate map-ingestion AWS CLI text-command execution behind the documented S3 command
      owner.
  - `s3_cli` now owns the decoded, captured command contract used by inventory, extractor
    materialization, embedded GPS, Dagster report, and review-action owners; operation-specific
    retries and errors remain local.

- [x] Consolidate sorted and unsorted Dagster step-pod runtime settings into documented
      aggregate contracts.
  - `MediaStepPodSettings` now carries each job's full execution contract; both run-config
    builders consume it directly, retain inherited unsorted defaults, and support explicit
    empty-node overrides.

- [x] Consolidate the public map's MapLibre source and layer payloads behind documented typed
      factories, eliminating unchecked synchronization casts while preserving the existing map
      rendering contract.
  - `mapConfig.ts` now owns checked raster, GeoJSON, boundary, and sensor specifications;
    `useMapLayerSync` only updates sources, visibility, and draw order.

- [x] Consolidate UgCS route-boundary output planning so the KML exporter and CSV summaries
      share one deterministic path and duplicate-name policy.
  - `ugcs_route_outputs` now owns source-folder sanitization, route-name suffixing, and the
    polygon-route plan consumed by both exporters.

- [x] Split the oversized React/MapLibre frontend shell into documented data, map-runtime,
      control, and overlay owners.
  - `MapApp.tsx` now composes the dedicated catalog, map-runtime/layer-sync, control, and
    overlay owners while retaining the public map's persistence and interaction contracts.
