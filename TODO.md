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

- [x] Remove residual `map.ingestion` package-namespace imports after the package-level lazy facade
      retirement and keep internal callers on explicit owning submodules.

- [x] Remove residual `ihv_sorter` package-namespace imports after bootstrap re-export retirement
      and keep sorter callers on explicit module owners.

- [x] Remove the `map.ingestion.dagster_cluster_smoke_payloads` imported-helper facade and retain its
      payload API.

- [x] Remove the `map.ingestion.dagster_cluster_smoke` imported-helper facade and retain its smoke
      API.

- [x] Remove the `map.ingestion.cli` imported-helper facade and retain its entrypoint API.

- [x] Remove the `map.ingestion.dagster_validation_reports` imported-helper facade and retain its
      summary API.

- [x] Remove the `map.ingestion.dagster_previews` imported-helper facade and retain its preview API.

- [x] Remove the `map.ingestion.dagster_production_payloads` imported-helper facade and retain its
      production payload API.

- [x] Remove the `map.ingestion.asset_organizer` imported-helper facade and retain its organization
      API.

- [x] Remove the `map.ingestion.dagster_asset_payloads` imported-helper facade and retain its
      payload API.

- [x] Remove the `map.ingestion.unsorted_intake` imported-helper facade and retain its intake API.

- [x] Remove the `map.ingestion.metadata_report` imported-helper facade and retain its report API.

- [x] Remove the `map.ingestion.unsorted_set_report_cache` and
      `map.ingestion.sorted_set_report_cache` artifact-helper pass-throughs and retain their
      per-set cache APIs.

- [x] Remove the `map.ingestion.unsorted_embedded_gps_cache` artifact-helper pass-throughs and retain
      its cache API.

- [x] Remove the `map.ingestion.sorted_embedded_gps_cache` artifact-helper pass-throughs and retain
      its cache API.

- [x] Remove the `map.ingestion.embedded_gps_exiftool` pass-through helpers and retain its parser
      API.

- [x] Remove the `map.ingestion.embedded_gps_local` pass-through helpers and retain its local
      extraction API.

- [x] Remove the `map.ingestion.sorted_embedded_gps` pass-through helpers and retain its
      extraction API.

- [x] Remove the `map.ingestion.sorted_embedded_gps_payload` pass-through helpers and retain its
      payload API.

- [x] Remove the `map.ingestion.embedded_gps` altitude-helper pass-throughs and retain its GPS
      contract API.

- [x] Remove the `map.ingestion.s3_scanner` pass-through helper attributes and retain its scanner
      API.

- [x] Remove the `map.ingestion.unsorted_embedded_gps` pass-through imports and retain only its
      orchestration API.

- [x] Remove the `map.ingestion.embedded_gps_s3` pass-through exports and patch tests against the
      canonical local extraction owner.

- [x] Audit remaining facade and shim surfaces and record verified retirement gates for active
      compatibility boundaries.

- [x] Remove stale Dagster asset/schema compatibility aliases and point production assets at
      canonical owners.

- [x] Remove Dagster standalone asset pass-through exports and retain aggregate wiring ownership.

- [x] Remove the review-action rollback pass-through and call the CLI owner directly.

- [x] Remove the ihv_sorter package bootstrap re-export and retain the direct owner.

- [x] Remove the review-action copy-group callback shim and map the canonical executor directly.

- [x] Remove the sorter KML parser re-export and import the canonical map owner directly.

- [x] Remove sorter date-metadata re-exports and import the metadata owner directly.

- [x] Remove the sorter discovery file-collection re-export and use its direct owner.

- [x] Remove review-artifact column constant re-exports and retain defining owners.

- [x] Remove the KMZ label-rendering namespace re-export and retain its helper owner.

- [x] Remove the KMZ test-helper namespace re-export and import the canonical owner.

- [x] Remove the Dagster production summary asset re-export and retain aggregate wiring.

- [ ] Retire legacy review-table decision keys after persisted decision CSVs are migrated to
      `review_row_id`-only rows and the migration is verified against the report PVC.
  - July 11, 2026: live decision CSV has 218 rows, including one legacy `Ignore` row without
    `review_row_id`; the cluster-smoke decision CSV has 125 rows without `review_row_id`; do not
    remove the fallback until retained decisions are migrated.
- [x] Remove the ambiguous set-id-only review-table fallback while preserving `set_id` plus
      `relative_set_path` migration support for the remaining legacy row.
  - July 11, 2026: all 218 live decision rows include `relative_set_path`, so no current row
    requires ambiguous set-id-only matching.
- [x] Retire dated full-report discovery now that Dagster publishes the stable
      `unsorted-media-intake-full.json` source path.
  - July 11, 2026: the live `ihv-cenic` report PVC contained the stable report with a
    `2026-07-11 04:17:57Z` modification time; Dagster defaults already target that path.
- [ ] Retire source-key matching for processed copy reports after old reports without ETags leave
      the operational retention window.
  - July 11, 2026: current `sorting-copy-report.json` has ETags on all 1,950 operations, but
    retained `sorting-copy-report-preflight.json` has 28,238 operations without ETags and
    `cluster-smoke-sorting-copy-report.json` has 10 operations without ETags.
- [ ] Retire the CVAT/SAM3 compatibility shim after native Nuclio cutover and a live function
      smoke test.
  - July 11, 2026: `cvat-sam3-shim` is 1/1 in `ihv-cenic`; the cluster exposes no Nuclio
    resource types, so native cutover and the live function smoke gate are not met.

- [x] Remove the unused `ihv_sorter` package bootstrap compatibility alias and retain the
      canonical direct-script bootstrap owner.

- [x] Remove the review-action S3 dispatcher `CommandRunner` compatibility re-export and import
      the type from its defining CLI runtime.

- [x] Remove the `map.ingestion` package-level lazy compatibility facade and point callers at
      owning submodules.

- [x] Remove redundant embedded-GPS parser compatibility re-exports and point callers/tests at
      the shared parser owner.

- [x] Remove the `review_action_s3` compatibility facade and point callers, tests, and docs at
      the direct review-action report owner.

- [x] Publish the Dagster sorted-media mismatch apply report to the S3 report root so the
      backup machine can pull it directly before its local upload.
- [x] Update the sorted-media Dagster report pipeline to use current unsorted intake logic and
      regenerate the live report.
