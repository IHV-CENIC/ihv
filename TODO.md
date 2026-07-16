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

- [x] Remove the one-caller Dagster validation-report facade and document the validation
      asset's file-backed-summary contract.
  - Moved the private report-reader and metadata-summary helpers into
    `dagster_standalone_validation_assets`, their only caller, and deleted the redundant public
    module. The validation guide now states the asset's strictly read-only behavior.

- [x] Move shared AWS CLI command construction from the S3 inventory facade to its direct
      owner.
  - `s3_cli` now owns executable and endpoint selection; inventory, Dagster artifacts,
    temporary extraction, and embedded GPS no longer import inventory internals.
- [x] Replace the sorted ODM pipeline facade with direct planning and registration owners.
  - Removed `map.ingestion.sorted_odm_pipeline`; callers now use direct planning and
    registration owners while the stable Dagster job contract remains unchanged.
- [x] Move ScaleODM transport and task-request construction to their direct client owner; keep
      report execution separate.
  - `scaleodm_client` now owns request adaptation and NodeODM-compatible HTTP creation; the
    submission owner retains report idempotency, summary assembly, and persistence only.

- [x] Remove the remaining uncalled generic report-writer facades; CLI and Dagster persistence
      are canonical.
  - Removed unreferenced unsorted-intake, spatial-classification, and storage-location writers.
    Their CLI and Dagster flows already use shared persistence without changing report output.

- [x] Remove uncalled report-specific JSON writer facades; shared CLI and Dagster writers own
      output persistence.
  - Removed the unreferenced metadata, asset-organization, and derivative writer helpers. CLI
    and Dagster commands already use their shared persistence owners, so report behavior is
    unchanged.

- [x] Remove unused ScaleODM status and request-mode facades from the submission owner.
  - `ScaleODMClient` now exposes only task creation, and `ScaleODMTaskRequest` no longer
    accepts an inert `processing_mode`; the focused boundary test prevents their return.

- [x] Move bounded parallel extractor attachment to the extractor-output owner.
  - `extractor_outputs` now owns eligible-file selection, bounded parallel execution, and
    stable attachment; intake set assembly delegates after building its file records.

- [x] Split public-COG verification and spatial hydration from the sorted ODM pipeline owner.
  - Moved reachability probes, GDAL spatial metadata recovery, and in-place report hydration to
    `sorted_odm_publication`; the pipeline now owns only report planning and registration.

- [x] Remove the implicit `ihv_sorter` import-time bootstrap shim; direct execution owns its
      setup.
  - Package imports are now side-effect free. The CLI continues to own its explicit
    direct-execution bootstrap, and the package-boundary test rejects bootstrap exports.

- [x] Retire dead sorted embedded-GPS helper, cache, and payload modules after the current
      intake-contract consolidation.
  - Removed the unreferenced sorted-only helper, cache, and payload modules. The sorted report
    continues through `sorted_metadata_report_records` and the maintained unsorted-intake
    cache.

- [x] Reinstall the hardened macOS S3 mount LaunchDaemon with
      `sudo ./storage/macos/install.sh --only-s3-mount --install-rclone`; the repository now
      privileged-unmounts and confirms removal of an orphaned macFUSE entry before recreating
      the mountpoint and restarting rclone, but the root-owned installed copy still predates
      that recovery logic.
  - Verified after reinstall: both root-owned helper scripts hash-identically to the
    repository, the system daemon exits successfully, the user mount agent is running, and
    `/Volumes/ihv-s3` is mounted through macFUSE.

- [x] "request/limit ratio advisories" we need to make sure that all of our pod resource
      provisioning respects these ratios from now on, repo-wide; i don't want to have to remind
      us every time we make a new one, find a way for this to be durable
  - Added the repo-wide advisory and strict staged-manifest guard; this clone now uses
    `.githooks/pre-commit` through `core.hooksPath=.githooks`.
  - Raised each of the 51 offending CPU/memory requests to its preserved existing limit. The
    strict repository-wide ratio gate now passes with no findings.

- [x] Perform one-time current-state S3/local parity cleanup, then keep ordinary nightly
  reconciliation report-driven.
  - Backfilled the missing stable S3 apply-report key from the completed, executed June 23
    seven-prefix correction report; direct S3 read-back matched its SHA-256. The next backup-Mac
    dry-run no longer reports an optional-report miss.
  - The backup Mac completed the required non-dry run on 2026-07-16 and wrote
    `/Volumes/ihv-cenic-nvme/.ihv-preupload-reconcile/reports/20260716T205408Z/`
    `preupload-reconcile-report.json`: both reports fetched, `already_reconciled=1950`, and no
    local moves were needed. Ordinary nightly reconciliation remains report-driven.

- [x] Suppress unsupported Ceph response-checksum warnings during direct-S3 pre-upload report
      reads.
  - The direct `:s3:` runtime now disables AWS-specific response-integrity protections only for
    Ceph by default, where the endpoint does not return a checksum the AWS SDK supports. An
    explicit `RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS` setting remains authoritative.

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

- [x] Retire the obsolete block-prefix scaffolder and its stale storage documentation.
  - The helper has no production callers, defaults to removed `ihv/blocks` and `studio/BLOCKS`
    paths, and emits a retired `BLOCKS/<block>/<date>/images/` layout rather than the current
    map storage contract.
  - Removed `storage/scripts/blocks_prefixes.py` and its `storage/README.md` command section;
    the live KMZ and canonical sorted-storage documentation remain the source of truth.
