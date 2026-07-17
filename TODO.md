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

## Pending Tasks

## Maintenance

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
  - `mapCatalogRequests` owns the independent, cookie-free source requests;
    `mapCatalogRecords` owns record construction plus fail-closed selection, ordering, and
    vegetation-index restoration. The hook now owns only cancellable React lifecycle state and
    status updates; frontend type/build and focused regression checks cover the direct boundary.

- [x] Consolidate public-map selection actions and split imagery control ownership.
  - `FeatureSelectionActions` now owns the shared All/None/Invert chrome.
    `DatasetSelectionList` owns catalog selection and vegetation expressions, while
    `ActiveLayerStack` owns persisted drag ordering; focused frontend regressions guard the
    direct owners and absence of duplicate button groups.

- [x] Split the public-map boundary geometry, presentation, and UgCS label placement into
      focused owners.
  - Keep catalog loading, boundary controls, and MapLibre layer synchronization pointed at their
    direct owners; preserve the stable colors, canonical display names, and feature-anchored
    UgCS labels.
  - `mapBoundaryGeometry`, `mapBoundaryPresentation`, and `mapUgcsLabels` now own those three
    concerns respectively; the mixed `mapGeometry` module is removed and guarded by the frontend
    regression suite.

- [x] Consolidate map-ingestion AWS CLI text-command execution behind the documented S3 command
      owner.
  - `s3_cli` now owns the decoded, captured command contract used by inventory, extractor
    materialization, embedded GPS, Dagster report, and review-action owners; operation-specific
    retries and errors remain local.

- [x] Consolidate sorted and unsorted Dagster step-pod runtime settings into documented aggregate
      contracts.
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
