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
