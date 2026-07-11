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

- [x] Retire legacy review-table decision keys after persisted decision CSVs are migrated to
      `review_row_id`-only rows and the migration is verified against the report PVC.
  - July 11, 2026: migrated all 11 active retained decision CSVs on the report PVC; the live
    file has 218 rows, the cluster-smoke file has 125 unique rows, and all active rows now have
    `review_row_id`. Ten timestamped backups preserve the pre-migration CSVs.
- [x] Remove the ambiguous set-id-only review-table fallback while preserving `set_id` plus
      `relative_set_path` migration support for the remaining legacy row.
  - July 11, 2026: all 218 live decision rows include `relative_set_path`, so no current row
    requires ambiguous set-id-only matching.
- [x] Retire dated full-report discovery now that Dagster publishes the stable
      `unsorted-media-intake-full.json` source path.
  - July 11, 2026: the live `ihv-cenic` report PVC contained the stable report with a
    `2026-07-11 04:17:57Z` modification time; Dagster defaults already target that path.
- [x] Retire source-key matching for processed copy reports after old reports without ETags
      leave the operational retention window.
  - July 11, 2026: regenerated `sorting-copy-report-preflight.json` with ETags on all 28,238
    dry-run operations and `cluster-smoke-sorting-copy-report.json` with ETags on all 10
    dry-run operations; preserved both pre-regeneration backups.
- [x] Keep the current CVAT/SAM3 workaround as the active annotation path; revisit native Nuclio
      only if cluster support is added in the future.
  - July 11, 2026: `cvat-sam3-shim` is 1/1 in `ihv-cenic`; the cluster exposes no Nuclio
      resource types and there is no current plan for a native cutover or live Nuclio smoke gate.
  - The deployed workaround remains the supported active path; native Nuclio is a future revisit,
    not pending work.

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
