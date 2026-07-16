# IHV - TODO Tasklist

<!-- working-on: Perform one-time current-state S3/local parity cleanup, then keep ordinary nightly reconciliation report-driven. -->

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

- [/] Perform one-time current-state S3/local parity cleanup, then keep ordinary nightly
  reconciliation report-driven.
  - The prescribed dry-run was attempted from this Codex workspace, which does not expose the
    backup machine's `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` mount; it exited before fetching
    reports or changing local state here. The prior July 13 audit is retained as historical
    evidence only and must not be treated as current parity.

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
