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

- [x] Keep `map/ingestion/dagster_production_config.py` limited to its declared defaults and
  path API.
  - July 11, 2026: privatized environment readers and source defaults, documented the ownership
    boundary, and added a production-config export regression test.

- [x] Keep `map/ingestion/dagster_guidance.py` limited to its guidance payloads, previews, and
  surface constant.
  - July 11, 2026: privatized canonical pipeline sequence dependencies, added the explicit
    six-item guidance export contract, and added boundary coverage.

- [x] Keep `map/ingestion/dagster_pipeline_results.py` limited to its declared production
  result contracts.
  - July 11, 2026: privatized stage builders, sequence generation, and report serialization
    helpers and added a result-module export-boundary regression test.

- [x] Keep `map/ingestion/dagster_production_summary_asset.py` limited to its stage-8 asset
  declaration.
  - July 11, 2026: privatized result-shaping, guidance, context, and output-metadata helpers
    and added a stage-8 export-boundary regression test.

- [x] Keep `dagster_standalone_outputs.py` and `dagster_review_table_payloads.py` limited to
  their declared operations.
  - July 11, 2026: privatized report-stage and review-table writer dependencies, documented
    both adapter boundaries, and added paired export-contract coverage.

- [x] Keep `map/ingestion/dagster_production_outputs.py` limited to its declared production
  output helpers.
  - July 11, 2026: privatized guidance, pipeline-sequence, stage, and report-output dependencies
    and added an export-boundary regression test.

- [x] Keep `dagster_operator_schemas.py` and `dagster_review_action_config.py` limited to their
  declared schemas and request factory.
  - July 11, 2026: privatized source defaults, schema builders, and the workflow request type
    and added paired configuration export-boundary coverage.

- [x] Keep `dagster_unsorted_intake_parallel.py` and `dagster_sorted_metadata_parallel.py` limited
  to their declared job and op surfaces.
  - July 11, 2026: privatized report, config, preview, intake, metadata, and execution helpers
    across both parallel adapters and added paired export-boundary coverage.

- [x] Keep `map/ingestion/dagster_review_actions.py` limited to the
  `operator_review_actions` asset surface.
  - July 11, 2026: privatized review workflow, configuration, publication, artifact-root,
    standard-library, and Dagster dependencies and added an explicit export contract.

- [x] Keep `map/ingestion/dagster_sorted_mismatch_corrections.py` limited to its correction
  asset and report-publication surface.
  - July 11, 2026: privatized canonical correction and S3-publication dependencies, migrated
    the publisher patch seam, and added an export-boundary regression test.

- [x] Keep `map/ingestion/dagster_defs.py` limited to the public `defs` bundle and
  `load_definitions()` entrypoint.
  - July 11, 2026: privatized Dagster symbols, asset declarations, and assembly helpers,
    preserved the optional `defs` API, and added an explicit entrypoint export contract.

- [x] Keep `map/ingestion/dagster_jobs.py` limited to job definitions by privatizing imported
  run-config and prebuilt-job helpers.
  - July 11, 2026: privatized the five run-config factories and two prebuilt job imports,
    preserved job ordering and schedules, and added an export-boundary regression test.

- [x] Hide standalone Dagster aggregate implementation imports behind private aliases so the
  module exposes only its typed asset set and tuple; document and test the ownership boundary.
  - July 11, 2026: made the four implementation-module imports private in
    `map.ingestion.dagster_standalone_assets`; added an export-surface regression test and
    documented that callers consume the typed aggregate wiring.

- [x] Hide imported implementation helpers behind private aliases across standalone Dagster
  asset declaration modules so each module exposes only its asset declarations; document and
  test the boundary.
  - July 11, 2026: privatized report, schema, preview, configuration, dependency, and output
  imports across the four standalone asset declaration modules; added one export-surface test
  covering all four modules.

- [x] Reduce `scripts/ihv_sorter/set_reports.py` to its canonical
  `build_set_report_record` surface by privatizing helper-module imports and adding an explicit
  export contract.
  - July 11, 2026: privatized the eight specialized report-helper module imports, declared the
    builder in `__all__`, and added a module-contract regression test.

- [x] Keep `scripts/ihv_sorter/reporting.py`'s six section-builder dependencies private and
  enforce its `build_set_report_lines`-only export surface.
  - July 11, 2026: privatized the six section-builder module imports, documented the renderer's
    single public function, and added a module-contract regression test.

- [x] Keep sorter reuse helper modules private in `set_reuse.py` and `set_reuse_index.py`, leaving
  only their declared reuse functions and index type as public exports.
  - July 11, 2026: privatized reuse inventory, fingerprint, refresh-policy, and index imports;
    added a shared export-surface regression test for both reuse modules.

- [x] Keep orchestration sibling modules private in `orchestration_set_processing.py` and
  `orchestration_set_fresh.py` while preserving direct test patch seams and declared
  orchestration exports.
  - July 11, 2026: privatized sibling result/fresh-processing imports, documented both narrow
    module surfaces, and added orchestration export-boundary coverage.

- [x] Keep the nearest-block helper private in `set_report_block_mix.py` and
  `set_report_chunks.py` while preserving their declared report-helper exports.
  - July 11, 2026: privatized nearest-block imports, added the missing explicit export contract
    to `set_report_block_mix.py`, and added boundary coverage for both modules.

- [x] Keep report-emission dependencies private in `orchestration_set_results.py` and
  `reporting_io.py` while preserving explicit test seams and declared I/O exports.
  - July 11, 2026: privatized report-rendering, failure-record, and reuse-path imports, moved the
    three test patch seams to `_append_report_set`, and added I/O export-boundary coverage.

- [x] Reduce `map/ingestion/dagster_production_assets.py` to its production asset declarations and
  pipeline tuple by privatizing imported helper surfaces.
  - July 11, 2026: privatized payload, guidance, context, output, and schema imports while
    preserving the ordered production asset tuple and adding aggregate export-boundary coverage.
