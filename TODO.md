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

- [/] <https://gitlab.nrp-nautilus.io/nrp/scaleodm/> - implement using cluster scaleodm for
      generating orthomosaics/vegetation indices. - Added the explicit report-driven
      `scaleodm-submit` path and wired the selected sorted M3M dataset to the existing
      `scaleodm` namespace. The selected H4 M3M prefix completed full-quality ODM processing,
      full-resolution COG conversion, HTTPS publication, derived-raster STAC registration, and
      live TiTiler verification. Future direct fallback runs provision one NVIDIA GPU and
      expose `MAP_SCALEODM_ORTHOPHOTO_RESOLUTION`; strict ScaleODM API GPU submission remains
      pending upstream workflow resource/node-selector support.

- [x] Narrow `map.ingestion.dagster_outputs` to its three file-backed output APIs. - Kept JSON,
      pathlib, and typing implementation imports private, added an explicit export contract,
      and covered the boundary without changing summary payloads. - Completed with focused
      Dagster suites, Ruff check/format, and Python compilation clean.

- [x] Narrow Dagster configuration owners to their declared schemas, request factory, and
      runtime settings instead of publishing implementation-only imports. - Privatize Dagster
      type constructors, typing helpers, `os`, and environment readers in
      `map.ingestion.dagster_operator_schemas`, `dagster_review_action_config`, and
      `dagster_step_config`; add boundary regressions without changing generated configs. -
      Completed with 829 passing tests, 10 skipped optional Dagster tests, and clean focused
      Ruff, compilation, Markdown lint, and diff checks.

- [x] Split catalog backend selection out of `map.ingestion.store` into a dedicated owner and
      keep the filesystem `CatalogStore` focused on local persistence. - Added
      `map.ingestion.catalog_backends` for local/live backend selection and kept the optional
      live catalog import out of the filesystem store. - Updated CLI and Dagster callers, added
      the module-boundary regression, and documented the new owner in the classification guide.

- [x] Narrow `map.ingestion.spatial_assignment` to its two assignment-owner APIs and remove
      imported geometry/payload helpers from the module surface. - Keep
      `assign_points_to_block` and `candidate_block_id_for_assignment` as the only supported
      module exports; add a boundary regression without changing assignment output. - Completed
      with private delegated-helper aliases, an explicit `__all__`, and 829 passing tests; the
      separate S3 parity task remains active.

- [/] Perform one-time current-state S3/local parity cleanup, then keep ordinary nightly
  reconciliation report-driven.
  - The prescribed dry-run was attempted from this Codex workspace, which does not expose the
    backup machine's `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` mount; it exited before fetching reports
    or changing local state here. The prior July 13 audit is retained as historical evidence only
    and must not be treated as current parity.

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
