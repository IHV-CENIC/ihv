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

- [x] Split sorted-media scan registration out of `map.ingestion.pipeline` into a dedicated
      owner, update CLI/Dagster callers and contract coverage, and document the boundary.
      - `map.ingestion.pipeline` now owns dataset lifecycle and search operations only.
      - `map.ingestion.sorted_media_registration` owns sorted S3 scanning, classification,
        duplicate detection, review routing, and batch registration summaries.

- [x] Narrow the Dagster run-configuration modules to their declared defaults, helper, and
      run-config APIs by privatizing imported implementation dependencies and adding boundary
      regressions.
      - Added explicit exports and private implementation aliases across the four connected
        configuration modules without changing generated run-config payloads.
      - Added module-boundary regression coverage and clarified helper docstrings.

- [x] Narrow `map.ingestion.dagster_production_stage_schemas` to its public stage-schema
      constants by privatizing field groups, defaults, type mappings, and the schema builder;
      add an export-boundary regression and preserve schema behavior.

- [/] Perform one-time current-state S3/local parity cleanup, then keep ordinary nightly
  reconciliation report-driven.

  ```set -a
  source ~/.config/ihv/upload.env
  set +a
  export AWS_EC2_METADATA_DISABLED=true

  PREUPLOAD_RECONCILE_DRY_RUN=1 \
  PREUPLOAD_RECONCILE_REQUIRED=1 \
  storage/scripts/reconcile_backup_before_upload.py
  ```

- [x] Keep nightly reconciliation fail-closed on the normal sorting-copy report while treating
      sorted-prefix correction reports as an optional, explicitly required path.

- [x] Implement and test nightly backup-machine reconciliation that moves verified processed
      files to canonical local paths and bounds quarantine growth.

- [x] repeat security sweep including the map stack; verify public exposure, authentication,
      and secret handling

- [x] security audit; verify that all publicly-accessible portals are configured to require
      auth and aren't using default credentials

- [x] Narrow `map.ingestion.dagster_production_run_config` to its public run-config builder by
      privatizing imported assembly dependencies and adding an export-boundary regression.
