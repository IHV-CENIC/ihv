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

- [x] Split the STAC query contract from record matching and FeatureCollection assembly so query
  validation has one owner; preserve local search behavior and document the boundary.
  - July 11, 2026: moved query fields, validation, bbox/time normalization, and JSON payload
    serialization into `map.ingestion.stac_query`; local search now imports the query contract
    directly while `map.ingestion.stac` keeps matching and FeatureCollection assembly.

- [x] Split live-catalog SQL parameter and GeoJSON serialization from connection-backed lookup,
  upsert, and audit operations; preserve catalog writes and document the owners.
  - July 11, 2026: moved JSON adapters, GeoJSON serialization, and dataset/boundary/sensor
    parameter builders into `map.ingestion.live_catalog_sql_params`; connection-backed SQL
    operations now consume that owner privately and retain their existing public operations.

- [x] Split STAC report-set metadata construction from catalog registration orchestration so each
  owner has one responsibility; preserve dataset payloads and document the new owner.
  - July 11, 2026: moved report-set metadata assembly, derivative-job grouping, storage URI
    fallback, capture-window defaults, and dataset-ID synthesis into
    `map.ingestion.stac_dataset_metadata`; registration keeps catalog writes and skip summaries.

- [x] Split review-table split-cell schema and formatting from split-row routing so each owner
  has one responsibility; preserve review output and document the new owner.
  - July 11, 2026: moved split-column declarations, blank-cell defaults, and section evidence
    serialization into `map.ingestion.review_table_split_cells`; row routing retains eligibility,
    stable split IDs, and destination decisions.

- [x] Split sorted metadata report record adaptation from S3/report orchestration so
  `metadata_report.py` owns S3 listing and public report operations while a dedicated record
  owner handles current-intake adaptation and embedded-GPS cache annotation; document the new
  ownership boundary and validate sorted-report behavior.
  - July 11, 2026: moved the record adapter and embedded-GPS cache annotation into
    `map.ingestion.sorted_metadata_report_records`; `metadata_report.py` is now 370 lines and
    owns sorted S3 listing, public entrypoints, cache envelope calls, and report payload assembly.

- [x] Split review-action Python S3 configuration from guarded copy/delete operations so client
  timeout, retry, and pool settings have one focused owner; remove the stale private Config
  annotation/import path, document the ownership boundary, and preserve execution behavior.
  - July 11, 2026: moved timeout, retry, pool, and path-style settings into
    `map.ingestion.review_action_s3_config`; guarded Python S3 operations now consume that owner
    directly and retain the existing CLI fallback behavior.

- [x] Split sorted-media mismatch value normalization from row assembly so the row owner keeps
  report traversal and finding decisions while a focused value owner handles coercion, block
  percentages, and split-detail cells; document the boundary and preserve artifact output.
  - July 11, 2026: moved report-cell coercion, block percentages, and split-detail formatting to
    `map.ingestion.sorted_media_tag_mismatch_values`; row and artifact owners now import those
    helpers directly without preserving pass-through exports.

- [x] Bundle sorted-mismatch planning state into one typed context so split-candidate planning
  no longer passes eight coordinated mutable containers through one helper; preserve correction
  plan output and document the state owner.
  - July 11, 2026: added `_SortedMismatchPlanState` so split planning passes one typed mutable
    context while correction-plan payloads and source/destination decisions remain unchanged.
