# Code analysis pipeline

December 20, 2026. Request: the `$code` workflow. Baseline: `c2a9cbab8`.

The first run builds layer 1 of our code analysis for Python: a symbol index, a reference
graph, and an orphan report. The second run adds layer 2, which turns these facts into review
batches and a decisions log. [Layer 2 review](#layer-2-review) records it.

## Commands

```sh
python3 -m dev.analysis.code_index
python3 -m dev.analysis.orphans
```

`dev/analysis/analysis.toml` holds the settings. The output goes to `tmp/analysis/`.
[dev/README.md](../../../../dev/README.md#code-index-and-orphan-report) describes the files and
their fields.

## Design

- **No parallel system.** The index reads the files that `dev.tools.python_sources` selects, so
  it skips `tmp/` and the files that `.gitattributes` marks with `ihv-lint-exclude`. Module
  names and `from` imports come from `dev.tools.python_source_facts`, which now has the public
  helpers `module_name`, `package_parts`, and `from_import_module`.
- **Two passes.** `python_symbols.read_module` reads each module once. It keeps the symbols and
  the raw names that the code uses, with Python's scope rules. `symbol_table.SymbolTable` then
  resolves each name through imports, re-exports, star imports, sibling modules, and the
  members of our base classes.
- **Unknown types.** The index does not infer types. An attribute of an object of unknown type
  becomes the callee `?.name`, which keeps each symbol with that name live. A December 20 test
  without this fallback found 482 more orphan trees. A test without the fallback for strings
  that are one identifier found 9 more, and one of them, `TiTilerAlphaTests`, is loaded by
  name.
- **Text files.** Dockerfiles, manifests, shell scripts, Makefiles, and other configured text
  files are callers named `text:<path>`. A name in a text file can start in the folder of that
  file or in a folder above it.
- **Two searches.** The orphan report searches once from the production entrypoints, without
  entering test files, and once from all entrypoints. Production code that only the second
  search reaches is `test-only`.
- **Unique IDs.** A second definition of a name in one body adds `@<line>` to its ID and names
  the first ID in `variant_of`. The orphan graph links the two. The repository has no such
  definition today.

## Verification

| Check                                                                  | Result                                                                                 |
| ---------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Failing tests first                                                    | 9 failed before the round 1 fixes, and 5 before the round 2 fixes                      |
| `tests/dev/analysis` and `tests/dev/tools/test_python_source_facts.py` | 51 passed                                                                              |
| Ruff                                                                   | clean                                                                                  |
| `python -m dev.checks.check_mypy`                                      | Success on all three groups                                                            |
| Live index on `96fb50f71`                                              | 18,591 symbols, 102,420 references, 45,178 calls, 0 failed files, about 8 s            |
| Orphan report                                                          | 57 rows, about 0.5 s                                                                   |
| Self references                                                        | 76 recursive references                                                                |
| Entry checks                                                           | No row is a `__main__` module, a script, a notebook, or a registered function          |
| Container modules                                                      | `vision.cvat.cvat_shim`, `vision.sam3_shim.app`, and `map.field_capture.main` are live |

The first live run had 28 orphans. It ran before the production search stopped at test files.
In that run, CI files and `analysis.toml` named test modules, so all code that those tests
import counted as production code. The current report has 57 rows: 6 `unreachable` with high
confidence, 3 `test-only` with high confidence, and 48 `test-only` with medium confidence.

## Orphans of December 20

We checked each row with `git grep` outside `tests/`, the Markdown files, and the change logs.
One row is wrong. The layer 2 review decides what to do with each of the others.

| Category    | Confidence | Symbol                                                                                     | Members | Check                                                |
| ----------- | ---------- | ------------------------------------------------------------------------------------------ | ------- | ---------------------------------------------------- |
| test-only   | medium     | `common.config.environment:parse_float`                                                    | 0       | `gis/sensor_sheet` uses its own `parse_float`.       |
| test-only   | medium     | `common.config.environment:parse_positive_int`                                             | 0       | No other non-test file names it.                     |
| test-only   | medium     | `common.config.environment:parse_csv_ints`                                                 | 0       | No other non-test file names it.                     |
| test-only   | medium     | `common.gis.coordinate_parsing:parse_first_kml_coordinate_point`                           | 0       | No other non-test file names it.                     |
| test-only   | medium     | `dev.checks.pytest_timeout_policy`                                                         | 9       | No other non-test file names it.                     |
| test-only   | medium     | `dev.tools.source_closure`                                                                 | 6       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.contracts.note_contracts:validate_note_record`                                  | 0       | No other non-test file names it.                     |
| test-only   | high       | `ingestion.contracts.note_contracts:_validate_geometry`                                    | 0       | No other non-test file names it.                     |
| test-only   | high       | `ingestion.contracts.note_contracts:_validate_media_uris`                                  | 0       | No other non-test file names it.                     |
| test-only   | high       | `ingestion.contracts.note_contracts:_note_search_text`                                     | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.dagster.diagnostics.admitted_queue.preflight:run_preflight.DelayedClock.now`    | 0       | Wrong: `patch.object` installs it at runtime.        |
| unreachable | high       | `ingestion.dagster.standalone.assets:StandaloneDagsterAssetSet.review_table_job_assets`    | 0       | No other non-test file names it.                     |
| unreachable | high       | `ingestion.dagster.standalone.assets:StandaloneDagsterAssetSet.sorted_metadata_job_assets` | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.kubernetes.splat_training_image`                                                | 1       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.odm.direct.prepared_metadata_retry:MetadataRetryApproval`                       | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.odm.direct.prepared_metadata_retry:queue_prepared_metadata_retry`               | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.odm.survey.area_sources:persist_qualified_survey_source`                        | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.sorter.scan.inventory_reports:describe_inventory_change`                        | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.spatial.assignment.best_fit:is_weak_route_boundary_best_fit`                    | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.spatial.boundary_clip_cog`                                                      | 1       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.storage.prefixes:processed_prefix`                                              | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.pipeline:attach_boundary_clip`                                        | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.splat_cohort_composition:hold_tiles`                                  | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.splat_colmap_inputs:point_tracks`                                     | 0       | Only test-only `splat_patch_planning` code calls it. |
| unreachable | high       | `ingestion.workflows.splat_colmap_inputs:metric_frame`                                     | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.splat_execution_budget:incremental_mapping_budget`                    | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.splat_execution_budget:gpu_compute_budget`                            | 0       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.splat_feature_binding`                                                | 5       | Only test-only `splat_validation_cache` imports it.  |
| test-only   | medium     | `ingestion.workflows.splat_geometry:projection_fingerprint`                                | 0       | Only test-only `splat_validation_cache` calls it.    |
| test-only   | medium     | `ingestion.workflows.splat_patch_planning:select_patch_views`                              | 3       | No other non-test file names it.                     |
| test-only   | medium     | `ingestion.workflows.splat_validation_cache`                                               | 9       | No other non-test file names it.                     |
| test-only   | medium     | `k8s.nodes.cluster_node_exclusions:constrain_cpu_job_nodes`                                | 1       | No other non-test file names it.                     |
| test-only   | medium     | `k8s.waggle.waggle_queue_archive`                                                          | 6       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.dragino_numeric_codec_types`                                           | 3       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.history_recovery:Sdi12HistoryEntry`                                    | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.history_recovery:dragino_time_range_query`                             | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.history_recovery:dragino_uplink_interval_command`                      | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.history_recovery:decode_sdi12_history`                                 | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.history_recovery:decode_sdi12_observation`                             | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.chirpstack.local_archive.config_edit:patch_gateway_backend_config`                | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.dashboard.thingsboard.thingsboard_template_payloads:first_widget_payload`         | 0       | No other non-test file names it.                     |
| unreachable | high       | `sensors.influxdb.matric_response:decode_matric`                                           | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.influxdb.public_api.decoded_measurements:decode_value`                            | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.influxdb.sensor_csv_analysis:read_sensor_csv`                                     | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.influxdb.sensor_export_files:write_sensor_export`                                 | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.influxdb.sensor_export_files:write_sensor_exports`                                | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.purpleair.source:fetch_local_sample`                                              | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.purpleair.telemetry`                                                              | 2       | No production import of the module.                  |
| test-only   | medium     | `sensors.purpleair.telemetry_values:parse_sensor_timestamp`                                | 0       | Only test-only code calls it.                        |
| test-only   | medium     | `sensors.thingsboard.gdd.block_telemetry:daily_means_from_rows`                            | 0       | No other non-test file names it.                     |
| test-only   | medium     | `sensors.thingsboard.rainfall.contract:desired_calculated_fields`                          | 0       | No other non-test file names it.                     |
| unreachable | high       | `splat.images.splat-trainer.runtime.prepared_cache:save_native_cache`                      | 0       | No other non-test file names it.                     |
| test-only   | medium     | `splat.scripts.colmap_ba_input:detach_prior_summary`                                       | 0       | No other non-test file names it.                     |
| test-only   | medium     | `storage.recovery.mirror.postgres_table_fingerprint:table_fingerprint`                     | 0       | No other non-test file names it.                     |
| unreachable | high       | `tests.ingestion.intake.test_spatial_classifier:_h4_kml`                                   | 0       | No other non-test file names it.                     |
| test-only   | medium     | `vision.scripts.cvat_instance_export_to_yolo:convert_export`                               | 0       | `main` does not call it.                             |
| test-only   | medium     | `vision.scripts.cvat_semantic_export_to_yolo:convert_export`                               | 0       | `main` does not call it.                             |

## Review

Two review rounds checked the diff on two separate axes: our standards, and the request.

Round 1, standards. We moved the package and `from` import helpers into
`dev.tools.python_source_facts`, shared the attribute chain, decorator, and base class code,
and moved the command and JSON Lines helpers into `code_index`. We added a schema check,
renamed `script` to `runs_on_import`, and made the `__main__` guard check exact. The reader now
skips each form that sets `__all__` and binds the names of `except*`, `:=`, and `match`. An
unknown configured entrypoint stops the report, and a bare file name must name one module. One
finding was wrong: `tests/dev/analysis/__init__.py` exists.

Round 1, request. Two blockers are fixed: a name in a text file resolves from the folder of
that file, and each symbol ID is unique. The call graph keeps recursive calls, `dead_callers`
holds only resolved references, a `%%bash` cell stays blank, and records keep the full
docstring. The pytest name rules are settings, and two new test files test the reader and the
symbol table directly.

Round 2, standards, on snapshot `e05ceb3ac7530fa7`. The only blocker was the missing records,
which this commit adds. We fixed these follow-ups:

- the docstrings of `_ancestors`, `read_jsonl`, `write_jsonl`, and `current_commit`
- one `matches` function for all settings patterns, with case on every platform
- `_inert` is gone, and `members` is now `member_counts`
- the reader tests use `module_name`, and new tests cover `module_name`, `package_parts`, and
  `from_import_module`
- shorter sentences in the module docstring of `orphans`

These stay as judgement calls for later: one module for the `text:` and `?.` record forms and
the command helpers, the shared branch of `_prefixes` and `_file_of`, the two loops of
`_member`, and `build_index`, which changes the records of the reader.

Round 2, request. There was no blocker. We fixed these follow-ups, each with a test that failed
first:

- The members of a class that a body defines again reach the members of the first definition.
- A `%%time`, `%%timeit`, `%%capture`, or `%%prun` cell keeps its Python body. The round 1 fix
  had made the whole cell blank.
- Each text reference has the kind `text`, and a text file gives no `?.name` callee.
- A test class reaches the test methods that it inherits from our classes.
- `pytest_*` methods of a plugin class are hooks.

The TODO task holds the other follow-ups: a `languages` setting, decorator names through
imports, and folder matches in text files only for names that look like code. Today, 17 text
references resolve only through a folder of the text file. 7 of them are real: four failure
logging scripts name `persist_k8s_failure_logs`, and `training-worker.sh` names three
`gsplat_extension` symbols. The other 10 name files or hosts, such as `dagster.yaml`, and reach
only packages that are live anyway.

We did not run a third round. Each round 2 change answers one finding and has a test that
failed first, and the live report kept the same 57 rows.

## Limits

- The index does not infer types. An attribute call keeps each symbol with that name live.
- Code that a test or a framework installs at runtime, as `patch.object` does, has no
  reference.
- An import by a computed name, such as `importlib.import_module(name)`, has no reference.
- The line numbers of a notebook count the lines of its code cells, not its JSON lines.

## Layer 2 review

December 20, 2026. Request: start the layer 2 review batches for the 57 orphans. Baseline:
`ea568b3bc`.

### Layer 2 commands

```sh
python3 -m dev.analysis.code_index
python3 -m dev.analysis.orphans
python3 -m dev.analysis.review_batches
python3 -m dev.analysis.decisions record SUBJECT... --decision KIND --reason TEXT
python3 -m dev.analysis.decisions approve SUBJECT...
python3 -m dev.analysis.decisions summary
```

### Layer 2 design

- Each symbol record has a `source_hash`: the first 16 hex digits of the SHA-256 hash of its
  lines. The index schema is now 2. A command that reads an index of schema 1 asks for a new
  index.
- `dev/analysis/decisions.jsonl` is the tracked log. It only grows, and the latest line of a
  subject wins. Git merges it with the `union` driver, so the lines of two clones stay.
- A decision settles an orphan while the category and the source hash stay the same. A changed
  orphan goes back to the review. A decision whose subject is no longer an orphan is closed.
- Each decision starts as `proposed`. The kinds `remove`, `move`, `wire`, and `fix-index`
  change code, so they wait for our approval. `approve` refuses a decision about older code.
- `review_batches` puts at most 8 pending orphans in a batch and keeps a folder whole when it
  fits. Each entry shows the facts, the test files that reach the orphan, at most 40 source
  lines, and the record command.

### Layer 2 verification

- `tests/dev/analysis`: 57 passed. Before the review fixes, 11 new or changed tests failed.
- Ruff check and Ruff format are clean. `dev.checks.check_mypy` is clean on 1330 files.
- The live run on `ea568b3bc` with this diff found 18,639 symbols, 102,680 references, no
  failures, and the same 57 orphans: 3 test-only high, 48 test-only medium, and 6 unreachable
  high.
- `review_batches` wrote 9 batches of 6, 8, 7, 8, 2, 8, 7, 8, and 3 orphans. Only
  `ingestion/workflows` spans two batches, because it has 10 orphans.

### Layer 2 code review

One review checked snapshot `ca32c18be6c811be` on two axes: our standards, and the request.

Request blockers. We fixed each one with a test that failed first:

- `plan_batches` split a folder when a subfolder sorted between its files. It now sorts by
  folder first.
- `approve` accepted a decision about older code. It now refuses it and asks for a new review.
- `record --approved` let a review approve its own decision. That flag is gone. The batch
  header names the kinds that wait for our approval.

Request follow-ups that we fixed:

- `record` refuses a subject that the index no longer holds. This catches an old orphan report.
- The summary counts the settled decisions that wait for our approval.
- `.gitattributes` gives the log the `union` merge driver.

Standards findings that we fixed:

- `approve_decisions` has Args and Returns, and three long sentences are now shorter.
- One `python_code` function in `code_index` gives the Python source of a tracked file to the
  index and to the batch entries. We did not add a `symbol_lines` function. The index splits
  each file one time, and the slice is one expression.
- `DECISIONS` is now `DECISION_KINDS`, and `CHANGES_CODE` lists the kinds that wait for our
  approval. The type alias is now `LatestDecisions`.
- An entry keeps the case of the orphan reason after its first letter. `str.capitalize` made
  the other letters lower case.
- `write_jsonl(append=True)` replaces a copy of its code in `decisions`. `_Context` is now
  `_EntryWriter`.

The TODO task holds these follow-ups:

- Hash the code without its format and docstring, so that a format change does not reopen a
  decision.
- Check each line of the log when we read it. A line without a key now stops with `KeyError`.
- Give a clear error when `analysis.toml` has no `[review]` table.
- Build the symbol map in one place, and read the manifest one time in `record`.
- Show the imports of a module entry, and share the member rule of `_test_callers` with the
  orphan report.

We did not run a second review round. Each change answers one finding, each behavior change has
a test that failed first, and the live report kept its 57 orphans.

### Orphan decisions of December 20

Three reviewers read the 9 batches in parallel, three batches each. Each proposal names its
evidence: the callers, the commit that removed the last caller, and the documents and TODO
tasks that plan a use. We checked a sample of each reviewer with `git grep` and `git log -S`.
The sample held, with one gap: `tests/common/values/test_numeric_values.py` also imports
`sensors.purpleair.telemetry`, so we added it to that reason.

We recorded all 57 decisions as `proposed` on the index of `e8e93096d`. Each reason ends with
the confidence of the review. The log now holds 30 `keep`, 18 `remove`, 6 `move`, and 3 `wire`
decisions. `decisions summary` reports 0 pending orphans and 27 decisions that wait for our
approval, and `review_batches` now writes no batch.

These decisions wait for our approval before any code changes. Run
`python3 -m dev.analysis.decisions summary` for the reasons in `tmp/analysis/decisions.md`.

| Decision | Confidence | Subject                                                                                    |
| -------- | ---------- | ------------------------------------------------------------------------------------------ |
| remove   | high       | `common.gis.coordinate_parsing:parse_first_kml_coordinate_point`                           |
| remove   | high       | `ingestion.dagster.standalone.assets:StandaloneDagsterAssetSet.review_table_job_assets`    |
| remove   | high       | `ingestion.dagster.standalone.assets:StandaloneDagsterAssetSet.sorted_metadata_job_assets` |
| remove   | medium     | `ingestion.kubernetes.splat_training_image`                                                |
| remove   | high       | `ingestion.sorter.scan.inventory_reports:describe_inventory_change`                        |
| remove   | high       | `ingestion.spatial.assignment.best_fit:is_weak_route_boundary_best_fit`                    |
| remove   | medium     | `ingestion.storage.prefixes:processed_prefix`                                              |
| remove   | high       | `sensors.chirpstack.dragino_numeric_codec_types`                                           |
| remove   | low        | `sensors.chirpstack.history_recovery:dragino_uplink_interval_command`                      |
| remove   | high       | `sensors.dashboard.thingsboard.thingsboard_template_payloads:first_widget_payload`         |
| remove   | high       | `sensors.influxdb.matric_response:decode_matric`                                           |
| remove   | high       | `sensors.influxdb.sensor_export_files:write_sensor_export`                                 |
| remove   | high       | `sensors.influxdb.sensor_export_files:write_sensor_exports`                                |
| remove   | medium     | `sensors.purpleair.source:fetch_local_sample`                                              |
| remove   | medium     | `sensors.purpleair.telemetry`                                                              |
| remove   | medium     | `sensors.purpleair.telemetry_values:parse_sensor_timestamp`                                |
| remove   | high       | `sensors.thingsboard.gdd.block_telemetry:daily_means_from_rows`                            |
| remove   | high       | `tests.ingestion.intake.test_spatial_classifier:_h4_kml`                                   |
| move     | medium     | `ingestion.odm.survey.area_sources:persist_qualified_survey_source`                        |
| move     | medium     | `sensors.influxdb.public_api.decoded_measurements:decode_value`                            |
| move     | medium     | `sensors.influxdb.sensor_csv_analysis:read_sensor_csv`                                     |
| move     | high       | `sensors.thingsboard.rainfall.contract:desired_calculated_fields`                          |
| move     | medium     | `vision.scripts.cvat_instance_export_to_yolo:convert_export`                               |
| move     | medium     | `vision.scripts.cvat_semantic_export_to_yolo:convert_export`                               |
| wire     | low        | `ingestion.workflows.splat_execution_budget:incremental_mapping_budget`                    |
| wire     | medium     | `splat.images.splat-trainer.runtime.prepared_cache:save_native_cache`                      |
| wire     | low        | `splat.scripts.colmap_ba_input:detach_prior_summary`                                       |

These `keep` decisions have low confidence, because a plan or a gate keeps them and no caller
is due: `ingestion.contracts.note_contracts:_note_search_text`,
`ingestion.contracts.note_contracts:_validate_geometry`,
`ingestion.contracts.note_contracts:_validate_media_uris`,
`ingestion.contracts.note_contracts:validate_note_record`,
`ingestion.workflows.splat_colmap_inputs:metric_frame`,
`ingestion.workflows.splat_execution_budget:gpu_compute_budget`.

Two findings of the review are outside the orphan report:

- The mcp repository imports three parsers of `common/config/environment.py`, and the index
  reads only this repository. The `keep` decisions settle them, but the index could read the
  files that `ihv-dependencies.json` of the mcp repository lists.
- `splat/BASELINE.md:76` says that a current launcher packages `splat_feature_binding`. No
  image ships it now.

### Mentions and the decisions log

After the decisions commit, the orphan report gave `medium` confidence to all 57 orphans. The
reasons in `dev/analysis/decisions.jsonl` name each orphan, and the name mention count read the
log as a tracked file. The count now leaves out the configured decisions log, as it leaves out
the change logs. A test failed first, and the live report is back to 3 test-only `high`, 48
test-only `medium`, and 6 unreachable `high` orphans. The decisions stay settled, because the
confidence is not a fact that a decision uses.

### Our approvals of December 20

We reviewed the 27 code-changing decisions one at a time. We approved 21 and kept 6. Each
approval is a line with the status `approved` in `dev/analysis/decisions.jsonl`.

| #   | Subject                                                                                    | Our decision                              |
| --- | ------------------------------------------------------------------------------------------ | ----------------------------------------- |
| 1   | `common.gis.coordinate_parsing:parse_first_kml_coordinate_point`                           | remove                                    |
| 2   | `ingestion.dagster.standalone.assets:StandaloneDagsterAssetSet.review_table_job_assets`    | remove                                    |
| 3   | `ingestion.dagster.standalone.assets:StandaloneDagsterAssetSet.sorted_metadata_job_assets` | remove                                    |
| 4   | `ingestion.kubernetes.splat_training_image`                                                | remove                                    |
| 5   | `ingestion.sorter.scan.inventory_reports:describe_inventory_change`                        | remove                                    |
| 6   | `ingestion.spatial.assignment.best_fit:is_weak_route_boundary_best_fit`                    | remove                                    |
| 7   | `ingestion.storage.prefixes:processed_prefix`                                              | remove, tests use the production path     |
| 8   | `sensors.chirpstack.dragino_numeric_codec_types`                                           | remove                                    |
| 9   | `sensors.chirpstack.history_recovery:dragino_uplink_interval_command`                      | keep                                      |
| 10  | `sensors.dashboard.thingsboard.thingsboard_template_payloads:first_widget_payload`         | remove                                    |
| 11  | `sensors.influxdb.matric_response:decode_matric`                                           | remove                                    |
| 12  | `sensors.influxdb.sensor_export_files:write_sensor_export`                                 | remove                                    |
| 13  | `sensors.influxdb.sensor_export_files:write_sensor_exports`                                | remove                                    |
| 14  | `sensors.purpleair.source:fetch_local_sample`                                              | keep, LAN diagnostic                      |
| 15  | `sensors.purpleair.telemetry`                                                              | keep, with the LAN diagnostic             |
| 16  | `sensors.purpleair.telemetry_values:parse_sensor_timestamp`                                | keep, the LAN reader calls it             |
| 17  | `sensors.thingsboard.gdd.block_telemetry:daily_means_from_rows`                            | remove                                    |
| 18  | `tests.ingestion.intake.test_spatial_classifier:_h4_kml`                                   | remove                                    |
| 19  | `ingestion.odm.survey.area_sources:persist_qualified_survey_source`                        | keep, owns the checkpoint path            |
| 20  | `sensors.influxdb.public_api.decoded_measurements:decode_value`                            | move to test support                      |
| 21  | `sensors.influxdb.sensor_csv_analysis:read_sensor_csv`                                     | remove, tests use `AnalysisCache.read`    |
| 22  | `sensors.thingsboard.rainfall.contract:desired_calculated_fields`                          | move to its test                          |
| 23  | `vision.scripts.cvat_instance_export_to_yolo:convert_export`                               | remove, tests call `convert_trial_export` |
| 24  | `vision.scripts.cvat_semantic_export_to_yolo:convert_export`                               | remove, tests call `convert_trial_export` |
| 25  | `ingestion.workflows.splat_execution_budget:incremental_mapping_budget`                    | wire, as a Splat task after a design read |
| 26  | `splat.images.splat-trainer.runtime.prepared_cache:save_native_cache`                      | wire, as a new TODO task                  |
| 27  | `splat.scripts.colmap_ba_input:detach_prior_summary`                                       | keep, for the CASPAR path                 |

Notes for the code changes:

- Decision 4 leaves `splat/k8s/rbac/gpu-worker.rbac.yaml` without a user in the repository.
  That module was the only code that set the `splat-gpu-worker` ServiceAccount on trainer Jobs.
  By our choice, the Dagster trainer Jobs must run as that account. The GPU idle guard can then
  read its own Pod. `splat/TODO.md` holds that requirement in the Dagster worker task.
- Decision 10 moves the empty-template check to `chart_widget_template_parts`, because only the
  removed reader tested that error.
- Decisions 12 and 13 move any check of the old writer tests that the streaming tests lack.
- Decision 25 first replaced the fixed mapping deadline before the wait of `splat/TODO.md:1166`
  ends, by our choice. The design read then made it a Splat task. See
  [Applied decisions of December 20](#applied-decisions-of-december-20).

### Applied decisions of December 20

We applied the approved decisions in three commits.

| Commit      | Decisions                 | Changes                                                                                                                                                                                                             |
| ----------- | ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `151706c50` | 1 to 7, 18                | Remove six `common` and `ingestion` functions, `ingestion/kubernetes/splat_training_image.py` and its test, and the test helper `_h4_kml`. Three storage tests assert `dataset_storage_prefix` with `product_name`. |
| `daecae7f5` | 8, 10 to 13, 17, 20 to 22 | Remove seven `sensors` subjects. `decode_value` moves to `tests/support/decoded_measurement_test_support.py`, and the rainfall tuple moves to its test module.                                                      |
| `3a39cf77a` | 23, 24                    | Remove the two `convert_export` wrappers. The tests call `convert_trial_export`.                                                                                                                                    |

Tests keep the guarantees of the removed code on the production paths:

- The export file tests run through `export_sensor_selection`. They check the values in each
  format, UTC text, formula text, and exclusive output. They also check the empty column
  contract, numbered Excel parts, and one workbook at the limit. No test covered the format
  rejection of the publisher before. A mutation of the workbook limit fails two of these tests.
- The CSV analysis tests read through `AnalysisCache.read`.
- The local-day check runs on `ksts_daily_means_from_rows`.
- The empty-template check runs on `chart_widget_template_parts`.
- The isolated public API payload test calls `decode_reading`, because the deployed image does
  not hold test support.

Decision 25 became a Splat task after a design read, by our choice:

- The COLMAP runner has no native cooperative stop. `colmap mapper` runs until the Job deadline
  (`splat/images/colmap-runner/colmap_reconstruction_helpers.sh:433`).
- The budget counts scheduling inside its deadline. Our phase deadline starts at the Pod, and
  scheduling has a separate wait.
- With its defaults the budget gives 4,800 s. The mapping deadline is 28,800 s.
- The snapshots go to `/scratch`, an `emptyDir`. A Pod that reaches its deadline loses them.

The task is in `splat/TODO.md`, next to the task of decision 26.

After the changes, `decisions summary` shows 41 orphans, 3 pending, 0 changed, and 19 closed.
The 3 pending orphans are new: `tile_origins`, `tile_boxes`, and `tile_name` in
`vision/label_studio/tiles.py`, from the tile work in progress. Commit 7901cf87a changed
`dev.checks.pytest_timeout_policy`, so we recorded its `keep` again at the new source hash.

Ruff, Mypy, and the focused tests passed for each commit. The first commit passed 501 tests and
292 Dagster tests. The second passed 1,872 `sensors` tests, and the third passed 38 vision
script tests. `make lint` passed, and `tests/dev` passed with 455 tests. CI pipeline 99113 on
`3a39cf77a` passed lint, build, test, and titiler-cases.

### Tile orphans of December 20

Index commit: `c67251e26`. `review_batches` wrote one batch with the 3 pending orphans of
`vision/label_studio/tiles.py`: `tile_origins`, `tile_boxes`, and `tile_name`. Commit 05f0a468b
added them for our tile decision. In tracked code, only
`tests/vision/label_studio/test_tiles.py` calls them.

The module runs outside tracked code:

- `tmp/tasks/yolo/label-studio-pilot-1220/gen_tiles_pod.py` packs `tiles.py` into the
  `TILES_PY` environment variable of a Pod, and the Pod runs it with `exec`. Pod
  `ls-pilot-tiles-1220` cut the 12 pilot frames into 420 tiles.
- `gen_subtiles_pod.py` packs it the same way, with size 512 and overlap 128. It cut 72
  sub-tiles.
- The in-progress tile task in `vision/TODO.md` and the "Leaf and cluster tiles" section of
  `vision/README.md` document the module.

The index cannot see a caller that reads the file as text in an untracked folder. We approved
`wire` for all three. A new subtask of the vision tile task asks for a repo stage that imports
the module from an image, in place of the pilot Pods. No code changed in this review.

We also approved the recurring review step. The Analysis checklist in `TODO.md` now runs
`review_batches` and `decisions` after each refresh. After this review, `decisions summary`
shows 41 orphans, 0 pending, 0 changed, 19 closed, and 0 waiting for our approval.

## Duplicate groups

December 20, 2026, third `$code` run. Baseline: `34eb59e07`, with a clean tree.

`python3 -m dev.analysis.duplicates` adds the duplicate groups to layer 1. It writes
`tmp/analysis/duplicates.jsonl`. [dev/README.md](../../../../dev/README.md#duplicate-report)
describes the fields.

### Duplicate design

- **No parallel system.** `dev.tools.python_maintainability` now owns all three detectors. The
  cross-name scan moved there from `dev/analysis/cross_name_similarity.py`, which we removed.
  It runs only when `analyze_python_files` gets `CrossNameThresholds`, so the audit command
  keeps its speed.
- **Nested functions.** `FunctionRecord` has an `end_line`. A function never pairs with a
  function nested in it. In the old cross-name output, 13 of 22 pairs were of this kind, such
  as `_allocator_peaks` and its inner `read`. The audit command uses the same check for its
  same-name pairs. Its count went from 49 to 48 only because the removed script was one member
  of a pair.
- **Join to the index.** A member is the index symbol with the same file, name, and `end_line`
  whose span starts at or before the `def` line. The index starts a symbol at its first
  decorator. A function that the index does not hold stops the command.
- **One graph.** Exact, same-name, and cross-name links form one graph, and each connected part
  is a group. The two equal SAM3 `sha256` functions and four near copies are one group with
  `common.io.file_hashes:sha256_file`.
- **Stable IDs.** The `group_id` hashes the sorted member symbol IDs. It stays when a member
  moves in its file. A new member of a group, or a move to another module, gives a new ID. So a
  decision key on the whole group can reopen the 12-member `main` group often. The
  shared-module step must choose its decision key first, such as one pair or one member and its
  `body_hash`.
- **Syntax only.** The three detectors compare tokens and syntax, so names count. A detector
  that replaces identifiers before it compares is a follow-up.
- **Speed.** The Jaccard index counts the shared shingles without a union set. The command
  parses each file once. The live run takes about 7 s. The two old commands took about 19 s.

### Duplicate verification

| Check                                                                                       | Result                                                                |
| ------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| Failing tests first                                                                         | Both new test modules failed on the missing interfaces                |
| `tests/dev/analysis` and `tests/dev/tools`                                                  | 190 passed                                                            |
| `tests/dev` and the 6 other test files that import the changed modules, on the commit index | 502 passed                                                            |
| `make lint` on the commit index                                                             | Passed, with Mypy on 1,331 files                                      |
| Code review on two axes                                                                     | No standards violation. We fixed 3 doc gaps, 2 names, and the records |
| Ruff                                                                                        | clean                                                                 |
| `python -m dev.checks.check_mypy`                                                           | Success on all three groups                                           |
| Live run before the commit                                                                  | 21 groups of 64 functions, 0 failed files, about 7 s                  |
| Second live run                                                                             | Same bytes                                                            |
| Members                                                                                     | Each is a function or method of the index, in one group               |
| Pairs                                                                                       | No pair links a function to a function nested in it                   |
| Test code                                                                                   | No member                                                             |

The commit index is our private Git index for the commit. So the contract tests read the new
files, and the removed script is gone from the tracked files.

### Groups of December 20

All 21 groups are `similar`. The one exact pair joins the hash group through near links.

| Group              |   Size | Theme                                                                 |
| ------------------ | -----: | --------------------------------------------------------------------- |
| `dup-103590bd5aa8` |     12 | Command `main` functions, linked by same-name pairs of 0.686 to 0.857 |
| `dup-2f5e71a52e62` |      9 | `parse_args` functions, 5 of them in `storage/recovery/`              |
| `dup-9095a906b2db` |      6 | File SHA-256 helpers, with `common.io.file_hashes:sha256_file`        |
| 18 more groups     | 2 to 3 | Pairs, such as the 4 `depth_prior` and `sky_losses` overlay pairs     |

The `depth_prior` and `sky_losses` modules of the Splat trainer share 4 groups, and
`depth_prior_prepare` and `sky_mask_prepare` share 2. The shared-module proposals can group the
groups by module pair.

### Our duplicate decisions of December 20

- We approved the duplicate report in the Analysis refresh step of `TODO.md`. The step runs
  `python3 -m dev.analysis.duplicates` after `orphans`. It checks that each member is a
  function or a method of the index, in one group only.
- A duplicate decision keys on one member or one pair, not on the `group_id`. The decisions log
  uses member keys. The subject is the member `symbol_id`, so the commands stay as they are for
  orphans. The decision stays settled while the member keeps its `body_hash`. A new near copy
  then opens only its own review. The 12-member `main` group needs 12 member decisions. With
  pair keys, it needs 16, one for each pair.

### Duplicate decisions in the log

Baseline: `7fa4b8251`, with a clean tree.

`dev/analysis/decisions.py` now holds one settings record for each report. The record names the
decision kinds, the kinds that wait for our approval, and the facts that settle a decision. The
orphan facts are the category and the source hash. The duplicate fact is the member
`body_hash`. One function finds the state of each subject: `new`, `changed`, or `settled`.

- The orphan commands and functions keep their arguments, so `review_batches` did not change.
- `body_hash` leaves out docstrings, comments, and format. A format change does not reopen a
  duplicate decision.
- The duplicate kinds are `keep`, `merge`, and `fix-index`. `merge` and `fix-index` wait for
  our approval.
- `summary` leaves out a report that has no file, so an output folder with only `orphans.jsonl`
  gives the orphan section only.

| Check                                                  | Result                                                                                                    |
| ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| Failing tests first                                    | The new tests failed on the missing functions                                                             |
| `tests/dev/analysis`                                   | 71 passed, with no change to the contracts of the orphan decision tests                                   |
| Code review on two axes                                | No blocker. We moved the new tests to `test_decisions.py`, removed `summary_markdown`, and fixed 5 smells |
| Ruff and `python -m dev.checks.check_mypy`             | clean                                                                                                     |
| Live orphan section against the code of `7fa4b8251`    | Same text                                                                                                 |
| Live duplicate section                                 | 64 members, 64 pending                                                                                    |
| `record --report duplicates` with a wrong kind or name | Exit 2, and the log did not change                                                                        |

The orphan summary test now writes its changed facts to the fixture files and reads them with
`summary_text`, because `main` no longer calls `summary_markdown`.

### CI of the duplicate commits

CI pipeline 99122 on `f631eb7d4` and pipeline 99123 on `6b3ea56d8` passed lint, build, test,
and titiler-cases.

### Duplicate review batches

Baseline: `6b3ea56d8`, with a clean tree.

`review_batches` writes `review/duplicates-*.md` when `duplicates.jsonl` is in the output
folder. A batch holds whole groups in report order, with at most `batch_size` pending members.
A group never splits, because a reviewer must see the copies that a decision is judged against.
So the 12-member `main` group is a batch by itself. Each group shows a table of all members,
with the members of the same body, and the latest decision of each with its reason. Its links
follow. Each pending member then has an entry with its place, signature, docstring, name
mentions, state, source, and record command.

The orphan entries and the duplicate entries share one source reader, so both warn when the
source changed after the index.

| Check                                               | Result                                                                                                                 |
| --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Failing tests first                                 | The 2 new tests failed on the missing function                                                                         |
| `tests/dev/analysis`                                | 74 passed                                                                                                              |
| Code review on two axes                             | No blocker. We added the reasons of decided members, one pending rule, a test of a changed member, and 3 clearer names |
| Ruff and `python -m dev.checks.check_mypy`          | clean                                                                                                                  |
| Live orphan batches against the code of `6b3ea56d8` | Same text                                                                                                              |
| Live duplicate batches                              | 8 batches, 64 entries, each group whole                                                                                |

### Near copies with other names

Baseline: `992ca95a0`, with a clean tree.

The cross-name scan compared only the body tokens, so two copies with other value names shared
few three-token shingles and failed the Jaccard check. Now
`dev.tools.python_source_facts.renamed_tokens` numbers each name in a body in the order of its
first use. Keywords, builtins, and attributes after `.` stay. The scan compares each pair on
the body tokens and on the renamed tokens, and links the pair when one comparison passes. The
score is the higher one. Renaming keeps the token count, so one sort by length serves both
comparisons.

We measured three ways on the tree of `992ca95a0` before we wrote the change:

| Scan                                   | Cross-name pairs | Lost | Added |
| -------------------------------------- | ---------------: | ---: | ----: |
| Body tokens only (before)              |               10 |    0 |     0 |
| Each name replaced by one token        |               63 |    2 |    55 |
| Names numbered in order of first use   |               20 |    3 |    13 |
| Body tokens or numbered names (chosen) |               23 |    0 |    13 |

One token for all names links bodies that only share a shape, so most of its 55 pairs are
noise. Numbered names alone lose 3 pairs, because a moved statement changes the order of first
use. An example is `_file_sha256` and `prepared_cache.sha`, with a Jaccard index of 0.435 after
renaming. The chosen scan keeps the old pairs and adds the 13 pairs of numbered names.

#### Groups against the groups of the morning

The morning file had 21 groups of 64 functions. We ran the old scan on the current tree to
split the effect of the scan from the code that we added since the morning:

| Run                    | Groups | Functions | Links |
| ---------------------- | -----: | --------: | ----: |
| Morning file, old scan |     21 |        64 |       |
| Current tree, old scan |     22 |        66 |    59 |
| Current tree, new scan |     32 |        89 |    72 |

The old scan on the current tree finds 1 more group, `_header` and `_duplicate_header` of
`dev/analysis/review_batches.py`, which we added in the batch commit. The new scan keeps all 22
groups and all their members. It adds these:

| Group              | Members                                                                              | Weakest link |
| ------------------ | ------------------------------------------------------------------------------------ | -----------: |
| `dup-25373038ecd1` | The hash group, which was `dup-9095a906b2db`, and `shared_media_records.file_digest` |        0.884 |
| `dup-ba07cc866b84` | `_split_block_plans`, `_lineage_markers`, `_split_sections`, and `telemetry_devices` |        0.861 |
| `dup-626705488adb` | `organize_unsorted_report_assets` and `classify_unsorted_report_spatially`           |        0.911 |
| `dup-6791790eaba5` | `sorted_media_set_relations._counts` and `kml._geometry_counts`                      |        0.923 |
| `dup-59577c7fefeb` | `verify_field_capture_migration._matches` and `shared_media_rounds._contains`        |        0.898 |
| `dup-9efc403feed9` | `run_status_operation` and `run_history_verification` of the EM500 scripts           |        0.891 |
| `dup-c7bcc57c59b9` | `bool_env` and `int_env` of `common/config/environment.py`                           |        0.883 |
| `dup-af9187f8e180` | `load_mask` and `load_array` of two SAM3 trial scripts                               |        0.873 |
| `dup-5ad2c3703394` | `prepare_job` and `import_job` of `vision/semantic_launcher/jobs.py`                 |        0.865 |
| `dup-57b633266482` | `_string_values` and `_numeric_values` of `sensors/purpleair/api_telemetry.py`       |        0.852 |
| `dup-495ebad0d15e` | `candidates._duplicate_metadata` and `copy_report._duplicate_result_fields`          |        0.800 |

In one old group, `dup-1e3490bc8385`, a link rose from 0.873 to 0.905. We read the source of 3
new groups, and they are real near copies. `_matches` and `_contains` are one Kubernetes
manifest matcher in two packages. The 4 members of `dup-ba07cc866b84` read a key, require a
list, and keep the items of one type. `bool_env` and `int_env` are sibling readers of one
module. The other new groups wait for the review batches. The hash group has a new `group_id`,
because a member joined it. The decisions key on members, so no settled decision opens again.

A run of `duplicates` takes 11 s, against 7 s before. `review_batches` now writes 11 duplicate
batches for 89 pending members. The hash group is batch 3.

The renamed comparison has these limits. A local that has the name of a builtin, such as `id`
or `type`, keeps its name. The names of keyword arguments and modules get numbers, although
they are part of an interface, like attributes. Soft keywords such as `match` and `case` get
numbers too.

#### Code review of the near copies

Snapshot: the diff of the 9 files against `992ca95a0`, sha256 `d078607be9af…`. The Standards
reviewer found no hard violation. The Intent reviewer found one blocker: no test showed that a
pair of the body tokens stays when the renamed comparison fails. We fixed it, and took these
fixes:

- A new test pairs two bodies whose first statement moved. It fails when the scan compares the
  renamed tokens only. The test of renamed names fails when the scan compares the body tokens
  only.
- `renamed_tokens` keeps an f-string conversion after `!`, such as `!r`. Python 3.12 and later
  read it as a name. The live groups did not change.
- A test checks that the renamed tokens of a function with a docstring have the count of its
  body tokens.
- `_TokenView` is a named tuple, `renamed_tokens` has its arguments in its docstring, and the
  README names it among the source facts.

We kept the name `renamed_tokens`, the loop over the two views, and the rule in the docstring,
the README, and the settings file, because each serves another reader. The limits above stay as
follow-ups.

| Check                                                    | Result                                                 |
| -------------------------------------------------------- | ------------------------------------------------------ |
| Failing tests first                                      | Both new tests failed: missing function, no pair found |
| Each new scan test against a scan of one view            | Fails                                                  |
| `tests/dev`                                              | 475 passed                                             |
| Tests outside `tests/dev` that import the changed module | 161 passed                                             |
| `make lint`, with Mypy                                   | passed, Mypy on 1331 files                             |
| Old scan on the current tree                             | 22 groups, all kept by the new scan                    |
| Live report after the review fixes                       | Same file                                              |

### Review of the hash group

Baseline: `327e4205b`. We reviewed the 7 members of `dup-25373038ecd1`, which was
`dup-9095a906b2db` before `file_digest` joined it. We also recorded the 3 groups that hold only
SAM3 trial scripts, by our decision of December 9 to keep those scripts.

| Member                              | Decision | Evidence                                                                                                       |
| ----------------------------------- | -------- | -------------------------------------------------------------------------------------------------------------- |
| `common.io.file_hashes:sha256_file` | keep     | The shared owner. The splat-trainer runtime layer copies it, and 5 runtime modules import it                   |
| `gsplat_extension:_file_sha256`     | keep     | `Dockerfile.runtime-base` runs this file alone in `/tmp/gsplat-check` during the base build, without `common/` |
| `prepared_cache:sha`                | merge    | The runtime layer has `common/io/file_hashes.py`, and all callers pass a `Path`. Waits for our approval        |
| `shared_media_records:file_digest`  | keep     | It opens through `open_regular`, which refuses a link or a file that is not regular                            |
| `derive_sam3_i360_p_v2_dirt:sha256` | keep     | SAM3 trial script. Its Job loads it from a ConfigMap                                                           |
| `refine_sam3_i360_canopy:sha256`    | keep     | SAM3 trial script of the July 24 refine ConfigMap                                                              |
| `train_cvat_semantic_trial:sha256`  | keep     | `vision/TRIALS.md` keeps it as a trial asset with the exact archive, settings, and run identity                |

The SAM3 groups are `dup-af9187f8e180` (`load_array` and `load_mask`), `dup-0457584bbb8e`
(`masks_to_binary` and `union_masks`), and `dup-a52f61a177f7` (the `main` of the two SAM3
verifiers). All 6 members are `keep`.

The `merge` of `prepared_cache.sha` keeps the interface of `sha256_file`, so it needs no design
review. When we apply it, the CPU cache stage of the approved `save_native_cache` wire decision
must also carry `common/io/file_hashes.py`. The test
`tests/splat/images/test_prepared_cache_timing.py` loads `prepared_cache.py` from its path, so
it must find `common` on the import path.

`decisions summary` now shows 89 duplicate members: 76 pending, 0 changed, and 1 that waits for
our approval. A group with no pending member leaves the batches, so `review_batches` now writes
9 duplicate batches.

### Applied merge of the cache hash

We approved the `merge` of `prepared_cache.sha` on December 20. `prepared_cache.py` and
`shared_cached_entrypoint.py` now import `common.io.file_hashes.sha256_file`, and `sha` is
gone. The runtime layer of `Dockerfile.runtime` already copies `common/io/file_hashes.py`, and
the entrypoint already imports `depth_prior`, which uses it. The shared function reads 1 MiB
chunks instead of 16 MiB chunks. The digest is the same.

| Check                                                | Result                                         |
| ---------------------------------------------------- | ---------------------------------------------- |
| `tests/splat/images` before and after                | 222 passed                                     |
| Import of `prepared_cache` from the image layout     | The shared function gives the `hashlib` digest |
| `decisions summary` after `code_index`, `duplicates` | 87 members, 76 pending, 2 closed, 0 waiting    |

The hash group is now `dup-d5f292db502e`, with 5 members that are all `keep`. `file_digest`
left the group, because its only link went to `sha`. Its `keep` decision stays in the log and
applies again if it joins a group with the same body.

### Review of the pending duplicates

Baseline: `b5e7fb514`. Three reviewers each read 3 of the 9 frozen batches, and they proposed a
decision with evidence for every one of the 76 pending members. They changed nothing. We
checked 6 of their `keep` facts and every `merge` pair against the source, and then recorded
all 76 decisions.

| Batches | Members | `keep` | `merge` | What most `keep` decisions rest on                                  |
| ------- | ------: | -----: | ------: | ------------------------------------------------------------------- |
| 1 to 3  |      28 |     28 |       0 | Same-name `main` and `parse_args` bodies that only set up argparse  |
| 4 to 6  |      24 |     20 |       4 | Parallel functions in one module, and code that runs as source text |
| 7 to 9  |      24 |     16 |       8 | Files that an image build copies alone, and different policies      |

`decisions summary` now shows 87 duplicate members: 0 pending, 0 changed, 2 closed, and 12 that
wait for our approval.

#### Shared-function candidates

| Candidate      | Groups                                 | Target                                                                    | Design verdict                                                       |
| -------------- | -------------------------------------- | ------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Sorted counts  | `dup-6791790eaba5`                     | The existing `common.values.summary_values.sorted_string_counts`          | No new interface. Both modules already import `common`               |
| Manifest match | `dup-59577c7fefeb`                     | New `common.io.kubectl.manifest_contains(actual, expected)`               | The deletion test passes, and both callers already import the module |
| DA3 loader     | `dup-7c79b87a9d20`, `dup-22722c43d199` | New `runtime/da3_model.py` with `da3_predictor(weights, output)`          | Deep: 2 arguments hide about 30 lines                                |
| Overlay reader | `dup-975c4221cc65`, `dup-d22837ad9ed9` | New `runtime/training_overlay.py` with `read_overlay` and `fit_to_render` | Moderate: each caller passes 3 strings for 4 checks. The weakest     |

- **Sorted counts.** `sorted_media_set_relations._counts` also strips and drops blank text, but
  each of its rows holds a constant or a checked, stripped value. So the output stays the same.
- **Manifest match.** The two copies differ only in argument order. The map caller passes the
  expected object first, so its call must swap the arguments.
- **DA3 loader.** The prepare scripts run only from untracked Job generators that paste named
  files into `/tmp/tool`. Each generator needs one more file, and the future repo stage must
  ship the module.
- **Overlay reader.** The depth prior is an opt-in path outside our kept training profile. The
  receipt contract also lives in the two prepare scripts that write it, so a deeper module
  could own both writing and reading the receipt. A merge reaches training only after a new
  runtime image build.

Another session works in `splat/images/splat-trainer/runtime/` on splat/TODO.md item 1115. It
stays out of the DA3 and overlay files, and we tell it before we start either merge.

#### Findings of the review

- Same-name links between argparse-only bodies make up 3 of the reviewed groups. The decisions
  settle them while their bodies stay the same.
- The report links two copies of `sorted_string_counts` but not the helper. The one-statement
  rule leaves the helper out, so other hand-written counters can hide the same way.
- `copy_report` leaves out the `duplicate_classification` that `candidates.py:320` writes. No
  test says whether the copy report should show it.
- `depth_prior.install` reads a relative overlay path from the working folder, but `sky_losses`
  reads it under the scene folder.
- No tracked run context of `ingestion/workflows/splat_feature_binding.py` exists, although
  `splat/BASELINE.md` says the recovery workers package it.
- "Name mentions in other files" counts every use of a common name, such as 2529 for `read`. It
  does not count callers.

### Applied merges of December 21

We approved candidates 1 to 3 on December 21 and left the overlay reader open. Each merge has
its own commit and keeps the behavior of the code.

| Candidate      | Commit      | Change                                                                                       |
| -------------- | ----------- | -------------------------------------------------------------------------------------------- |
| Sorted counts  | `ebfb4d6f3` | `_counts` and `_geometry_counts` call `sorted_string_counts`                                 |
| Manifest match | `3ad18d084` | New `common.io.kubectl.contains_manifest(live, manifest)` with 2 tests. Both copies are gone |
| DA3 loader     | this commit | New `runtime/da3_model.py`. Both prepare scripts call `da3_predictor` with their output key  |

- `sorted_string_counts` counts `str(value)` without a filter, as `_geometry_counts` did. The
  old `_counts` also dropped blank text, but each relation row holds `combination` or
  `duplicate_tracking`, and a classification that is a constant or a stripped, checked value.
  So both reports keep their counts.
- The proposed name `manifest_contains(actual, expected)` did not say which object holds the
  other. The function is `contains_manifest(live, manifest)`. The field-capture check passed
  the expected object first, so its call now swaps the arguments.
- The DA3 prepare scripts run only from the untracked Job generators
  `tmp/tasks/splat/drone-depth-prior-1216/make_prepare_job.py` and
  `tmp/tasks/splat/sky-mask-stage-1218/make_qualify_job.py`. Both now also write `da3_model.py`
  into `/tmp/tool`. A future repo stage must ship it too.
- After the push, `decisions summary` shows 79 duplicate members: 0 pending, 0 changed, 10
  closed, and 4 that wait for our approval. The body of `depth_prior_prepare:main` changed only
  in its call of `da3_predictor`, so we recorded `keep` for it again.
- Another session works on splat/TODO.md item 1115 in the same runtime folder. Before the DA3
  merge we sent it the list of files, and it had no open edits in them.

| Check                                                      | Result                                                                                               |
| ---------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| Tests of both count modules, before and after              | 87 passed                                                                                            |
| New `contains_manifest` tests before the function          | 6 failed on the missing function                                                                     |
| `tests/common/io/test_kubectl.py` and the caller tests     | 228 passed                                                                                           |
| `tests/splat/images`, before and after the DA3 merge       | 245 passed                                                                                           |
| Both prepare scripts from a `/tmp/tool` layout             | `--help` runs. Without `da3_model.py` the import fails                                               |
| `tests/dev` and `make lint` with Mypy, on the commit index | 475 passed, lint passed                                                                              |
| Code review on two axes                                    | No code blocker. We took a `Literal` type for the DA3 output, clearer loop names, and 3 record fixes |

### Applied overlay receipt merge

On December 21 we chose option D for the overlay reader: one module writes and checks the
receipt of each training overlay. We want to keep the depth prior available and to add other
overlays later. A new overlay needs one `OverlayKind`, one `write_receipt` call, and one
`read_overlay` call.

| Part          | Change                                                                                                         |
| ------------- | -------------------------------------------------------------------------------------------------------------- |
| Module        | New `ingestion/workflows/splat_training_overlay.py`: `OverlayKind`, `DEPTH_PRIOR`, `SKY_MASK`, and 2 functions |
| Depth adapter | `depth_prior_prepare` writes with `write_receipt`, and `depth_prior.install` reads with `read_overlay`         |
| Sky adapter   | `bind_training_inputs` of `splat_ground_admission` writes, and `sky_losses.install` reads                      |
| Images        | `Dockerfile.runtime` and `stage_colmap_context.sh` copy the module                                             |

- The receipts keep their format. Each frame record keeps its fields in the same order. At the
  top level, `manifest_sha256` now comes after the facts. One test per adapter reads a receipt
  in the stored form, as the prepare steps wrote it on December 17 and 18.
- `write_receipt` takes the split of each view from the manifest and hashes each file. It
  writes nothing for a missing training view, a view outside the manifest, a file outside the
  overlay, or a field that the receipt owns. Before, only the trainer checked a receipt, when a
  run started. The sky writer cannot miss a view: `_sky_mask` already stops the binding at a
  view without a sky record.
- The module is in `ingestion/workflows/`, next to `splat_execution_budget.py` and
  `splat_ply.py`, which the trainer image already copies. The COLMAP runner context copies the
  `splat_*` workflow modules. The module needs only the standard library and
  `common.io.file_hashes`.
- The `fit` closures stay in each installer. They fit a value to the rendered view, which is a
  render step and not part of the receipt. We recorded `keep` for them.
- The `sky_masks_inferred` receipt of `sky_mask_prepare` stays as it is. It binds each mask to
  an image digest, not to a scene manifest, and the binding stage checks it.
- The decisions CLI accepts `approve` only before the code changes. So the 2 closed
  `read_overlay` members keep their `merge` proposal, and this section holds our approval.
- Training gets the change only after a new build and digest pin of the splat-trainer runtime
  and COLMAP runner images. The untracked Job generator
  `tmp/tasks/splat/drone-depth-prior-1216/make_prepare_job.py` now also writes the module and
  its package files into `/tmp/tool`.
- The relative overlay path still has 2 rules. `depth_prior` reads it from the working folder,
  and `sky_losses` reads it under the scene folder.
- Another session works in the same runtime folder. Before the merge we sent it the list of
  files, and it had no open edits in them.
- The review found a folder candidate. `ingestion/workflows/` holds about 12 `splat_*` modules
  next to general workflow owners, so `ingestion/workflows/splat/` could own them.

| Check                                                             | Result                                                                                                                                 |
| ----------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| New overlay tests before the module                               | Collection failed on the missing module                                                                                                |
| New overlay tests after the module                                | 12 passed                                                                                                                              |
| Caller and image tests, before and after                          | 81 passed, then 85: 8 rejection tests moved to the 12 shared tests                                                                     |
| Image checks before the 2 copy lines                              | 2 failed: the runtime import check and the COLMAP archive run                                                                          |
| `tests/splat/images` and `tests/ingestion/workflows`              | 659 passed                                                                                                                             |
| `make mypy` on the final tree                                     | No issues in 1338 source files                                                                                                         |
| `depth_prior_prepare.py` from the `/tmp/tool` layout              | `--help` runs, and the module imports from the staged copy                                                                             |
| `decisions summary` after the refresh                             | 77 duplicate members: 0 pending, 0 changed, 12 closed, 0 waiting                                                                       |
| `tests/dev` on the final tree                                     | 495 passed                                                                                                                             |
| Ruff, Prettier, markdownlint, and `git diff --check` on our files | Passed                                                                                                                                 |
| Code review on two axes                                           | No blocker. We took the file key of the kind in both writers, one coverage check, full module names in 4 docstrings, and clearer names |

## Robust decisions log

December 21, 2026, `$code` run. Baseline: `adb06a681`. The Layer 2 code review left three
follow-ups for the decisions log. We did all three, each with a test that failed first. The
first run failed 14 tests, and the review fixes added 3 more failures.

- **Code hash.** Each symbol record has a `code_hash`. It hashes the syntax tree of the symbol
  without positions, comments, statements that are only a string, and fields that are `None` or
  empty. An orphan decision keys on `category` and `code_hash`, not on `source_hash`. So an
  edit of only a docstring, a comment, or the format keeps the decision. The empty fields stay
  out, so a newer Python with a new empty AST field, such as `type_params` in 3.12, keeps each
  hash. `source_hash` stays, because a review batch uses it to see that a file changed after
  the index. The index schema is now 3.
- **Log lines.** `load_decisions` checks each line. A line must be a JSON object with the seven
  keys as text, a known report, its facts, a known decision, and a known status. A bad line
  stops `decisions` and `review_batches` with exit code 2, the file, and the line number.
- **Settings.** `load_config` names a missing table or setting, such as `'review'`, and
  `parse_command` turns that into exit code 2.

We moved the log to the new key one time. Each orphan line whose `source_hash` matched the
current index got the current `code_hash`: 54 lines. The other 48 lines are superseded history
and subjects that are no longer orphans. They got `null`, so such a subject comes back for a
new review. Only the hash key changed in the 102 orphan lines. The 99 duplicate lines stayed
the same. After the move, `decisions summary` showed the same counts as before: 36 orphans, 0
pending, 0 changed, and 24 closed.

Checks: `tests/dev/analysis` passed 89 tests, and `make lint` passed. The live index took 9.4 s
for 18,841 symbols.

### Review of the robust log

One review read the frozen diff on two axes. We fixed these findings in the slice:

- A list in a log key gave a `TypeError` traceback. The check now asks for text first.
- The hash depended on the AST fields of the Python that built the index. Empty fields now stay
  out of the hash, and a test removes `type_params` to act as an older Python.
- One docstring sentence had 30 words, and one README list read as three items.
- The test of a settled orphan passed even if its edit matched nothing. It now checks that
  `source_hash` changed.
- The `decisions` commands had no test of their exit code 2 for a bad line. They have one now.

We left these findings as they are:

- `load_decisions` reads the lines itself, because `read_jsonl` gives no line numbers.
- `python_symbols.py` has 560 lines and `code_index.py` has 609. A split by ownership is a
  separate task.
- A setting with the wrong type, such as `review = 3`, still gives a `TypeError`.

### CI of the robust log

Push pipeline 99210 for `adb06a681` shows failed, but its tests passed. The test job ran 9,370
main tests and 292 Dagster tests, and its log ends with `Job succeeded`. Then the runner could
not delete its Pod: `etcdserver: mvcc: database space exceeded`. GitLab did not get the result
and stopped the job at its 30 min limit. GitLab made no pipeline for `82a589da5`. Pipeline
99218 for the next commit, `c42506a73`, holds both commits. It passed lint, build, test, and
titiler-cases.

## Index gaps of December 21

December 21, 2026, `$code` run. Baseline: `a841dc49e`. The December 20 review left four index
gaps. We closed each with a test that failed first.

- **Decorators.** A decorator name resolves through the import that binds it, without a guess
  from a star import. `@fixture` after `from pytest import fixture` is `pytest.fixture`, and
  `@pt.fixture` after `import pytest as pt` is too. A local or built-in decorator keeps its
  source text. On the live index, 529 decorator lists changed, such as `dataclasses.dataclass`
  and `dagster.asset`. No orphan changed, because the patterns already matched those names.
- **Folder matches.** A name in a text file that resolves only through a folder of that file
  now counts only when each part of the name resolves. Of the 33 folder matches, only the 3
  `gsplat_extension` names in `training-worker.sh` resolve whole. The other 14 references named
  files, keys, or hosts, such as `dagster.yaml`, `persist_k8s_failure_logs.sh`, and
  `chirpstack.git`. They are gone, and no orphan appeared.
- **The mcp repository.** The new `dependents` setting names `../mcp`. The index reads the
  imports of its tracked Python files, and each file is a caller `text:../mcp/<path>`. Its
  tests are test callers. A path without a Git repository is a failure of the index. The live
  run gave 63 references, also to `k8s.images.image_push_pipeline` and `tests.support`. The
  three parsers of `common.config.environment` that mcp imports are no longer orphans, so their
  `keep` decisions are closed.
- **One module for the record forms.** `dev/analysis/records.py` holds the forms `text:<path>`
  and `?.<name>`, the JSON Lines and manifest helpers, and `parse_command`.
  `dev/analysis/settings.py` holds the settings. `code_index.py` has 357 lines, down from 609.
  A live run gave the same symbols, references, orphans, and duplicates as before the move, in
  another file order.

| Check                | Result                                                                         |
| -------------------- | ------------------------------------------------------------------------------ |
| Failing tests first  | 5 tests in 4 files                                                             |
| `tests/dev/analysis` | 94 passed                                                                      |
| Ruff and Mypy        | clean, Mypy on 1,337 files                                                     |
| Orphans              | 36 before, 33 after: 3 test-only high, 29 test-only medium, 1 unreachable high |
| Decisions            | 0 pending, 0 changed, 27 closed. No review batch                               |
| Duplicates           | 28 groups of 79 functions, the same as before                                  |

The new behavior runs only in a checkout beside the `mcp` checkout. The Analysis refresh step
now says so.

## TypeScript index

December 21, 2026, `$code` run, after the index gaps. We added a `languages` setting and read
the TypeScript of `map/frontend/`, with each test failing first.

- **Parser.** `dev/analysis/typescript_facts.mjs` parses each file with the TypeScript parser
  that Prettier 3.9.6 bundles. Prettier is in the root `node_modules` for lint, and each CI
  check job runs `npm ci`, so the index needs no new package. TypeScript 7.0.2 has its JS API
  only under `typescript/unstable/*`, and tree-sitter is not installed. The script prints the
  declarations, imports, exports, and name uses of each file. `typescript_symbols.py` resolves
  them to symbol IDs and builds the records.
- **Seam.** Each language has its own reader, and the index joins the records. The Python
  `SymbolTable` stays Python only. TypeScript IDs are paths with dots, such as
  `map.frontend.src.MapApp:MapApp`, so they cannot collide with Python IDs.
- **Records.** A TypeScript record has the fields of a Python record. Its kind is `module`,
  `function`, `class`, `variable`, or `type`. The code hash leaves out the format, the
  comments, and the source text of literals. The first JSDoc of a file belongs to the module.
  The schema version stays 3.
- **Entry files.** `[typescript] entrypoints` names `src/main.tsx`, which `index.html` loads,
  and `vite.config.ts`. Their exports count as used. A configured entry file outside the
  projects is a failure of the index.
- **Review batches.** An entry shows TypeScript source in a `ts` or `tsx` block.

| Check                | Result                                                                                          |
| -------------------- | ----------------------------------------------------------------------------------------------- |
| Failing tests first  | 8 of the 10 tests in `test_typescript_symbols.py`                                               |
| `tests/dev/analysis` | 104 passed                                                                                      |
| Ruff and Mypy        | clean, Mypy on 1,338 files                                                                      |
| TypeScript symbols   | 596: 96 modules, 282 functions, 119 types, 96 variables, 3 classes                              |
| TypeScript refs      | 1,655: 740 read, 649 call, 266 import. 265 static imports and 1 `import()`                      |
| Python records       | the same as a run with `languages = ["python"]`                                                 |
| Orphans              | 33 before, 37 after: 4 unreachable high and 1 unreachable medium, 4 of them in TypeScript       |
| Duplicates           | 28 groups of 79 functions, the same as before                                                   |
| Spot check           | `main`, `vite.config`, `MapApp`, `FieldCaptureWorkspace`, `SensorHistoryDialog` are not orphans |

The 4 TypeScript orphans are parts of the shadcn UI kit that nothing uses: `ButtonGroupText`,
`ButtonGroupSeparator`, and `CardFooter`, and `Separator`, which only `ButtonGroupSeparator`
uses. On December 21 we decided to keep all four, because the kit files match upstream shadcn.
The decisions key on their TypeScript `code_hash`, and the summary shows 0 pending orphans.

Limits:

- The index does not record class methods, so a method that nothing calls is not an orphan.
- The duplicate report reads Python only.
- The index does not read shell scripts. The TODO keeps that as its own item.

## Dependents from the main checkout

December 21, 2026. The index read `dependents = ["../mcp"]` from the current checkout. Our
shared-tree rule tells us to commit from a scratch worktree, and such a worktree has no
`../mcp` beside it, so the index stopped with "the dependent repository is missing".

`_dependent_references` now resolves each path from the main checkout.
`git rev-parse --git-common-dir` names the Git folder that each linked worktree shares, and the
main checkout is its parent. The caller names stay `text:../mcp/<path>`, so references and
decisions do not change. A missing dependent is still a failure.

The new test makes a main checkout, a dependent beside it, and a linked worktree in another
folder. It failed first with the missing-repository error. After the fix, `tests/dev/analysis`
passed 105. In our scratch worktree, the plain `python3 -m dev.analysis.code_index` wrote
19,495 symbols and 106,232 references with no failure. An index with an absolute `dependents`
path gave the same symbols and references, apart from the spelling of the mcp path.

## TypeScript methods and duplicates

December 21, 2026. The TypeScript index recorded a class as one symbol, so the code of each
method counted as code of the class. The duplicate report read Python only.

`typescript_facts.mjs` now records each method of a top-level class below its class, such as
`map.frontend.src.sensorHistory:SensorHistoryClient.summaries`, with the fields of a Python
method. As in Python, a second declaration of one name, such as a setter, adds `@` and its
line. A class records the class that it extends and the types that it implements as its
`bases`. The code of a method is now the caller of the names that it uses. `this.name` resolves
to the method of the class. Another member, such as `client.summaries` or `this.cache.get`, is
a `?.name` callee when a method has that name. A member of an import from outside our files
names nothing.

Two orphan rules changed. A TypeScript class reaches its `constructor`, as a Python class
reaches its dunder methods. A `?.name` callee reaches only the symbols of the language of its
caller, so a Python call such as `box.get()` does not keep a TypeScript method `get` live, and
the other way.

The code hash of a class still covers its whole node, and a method has its own hash. So the
code hashes of all existing TypeScript symbols stay the same, also those of the 4 `keep`
decisions of December 21.

For the duplicate report, the facts script also gives the body of each function and method: the
hash of its tree without positions and comments, a token for each node, the tokens with the
variable names numbered, the text without comments, and the number of statements.
`compare_functions` of `dev.tools.python_maintainability` now holds the three scans, and a
caller can give the renamed tokens. The report compares the Python functions in one call and
the TypeScript functions of the index files in a second call, so a Python function never links
to a TypeScript function. Python goes through the same scans as before.

The new tests failed first: no method records, no method references, and the orphan rules.
After the change, `tests/dev/analysis` and `tests/dev/tools` passed 239.

Live run, before and after:

| Measure                         | Before  | After   |
| ------------------------------- | ------- | ------- |
| TypeScript symbols              | 596     | 609     |
| TypeScript methods              | 0       | 13      |
| References                      | 106,232 | 106,543 |
| Orphans                         | 37      | 37      |
| Pending orphans                 | 0       | 0       |
| Duplicate groups                | 27      | 28      |
| Duplicate members               | 77      | 79      |
| Pending duplicate members       | 0       | 2       |
| Changed TypeScript code hashes  | -       | 0       |
| Changed Python groups or hashes | -       | 0       |

All 13 methods are reachable, so the orphan list did not change. The 16 TypeScript references
that went away are the uses in the methods of `SensorHistoryClient`, which now come from each
method. The new group is `dup-c462954af126`: `restoreVegetationIndices` and
`restoreRgbRenderings` of `map/frontend/src/catalog/mapCatalogRecords.ts`, a cross-name pair
with the score 0.926. It waits for our decision.

## Split of the Python reader

December 21, 2026. `dev/analysis/python_symbols.py` had 569 lines with three owners in it: the
walk that writes the records and references, the scope rules that bind names and give IDs, and
the facts of single syntax nodes. The next change, types of annotated parameters, changes the
scope rules, so we split the module by owner first, with no change of behavior.

| Module              | Lines | Owns                                                          |
| ------------------- | ----- | ------------------------------------------------------------- |
| `python_symbols.py` | 315   | `read_module`, the walk, the symbol records, the references   |
| `python_scopes.py`  | 127   | `Scope`, `Scopes`: bindings, lookup, star imports, symbol IDs |
| `python_syntax.py`  | 192   | Signature, code text, docstrings, stored names, main guard    |

To check the split, we indexed one snapshot of the tree, commit `360405dc2`, with the old code
and with the new code. The symbols were the same byte for byte. The references were the same
set, but some `string` references came in another order. The old code also gives another order
for each value of `PYTHONHASHSEED`, so the order comes from the hash of a set, not from the
split. With `PYTHONHASHSEED=0` on both sides, both files were the same byte for byte: 19,523
symbols and 106,543 references. `tests/dev` passed 511.

## Types of annotated parameters

December 21, 2026. A call such as `box.size()` on a parameter became `?.size`, which keeps each
symbol with the name `size` live. Our December 20 count found 482 more orphan trees without
this name fallback, so types can show which of them are dead.

The reader now keeps the types of each parameter with an annotation. A name, a dotted name, a
string, `X | None`, `Optional[X]`, and `Union[X, Y]` give types. A container such as
`list[Box]`, `*args`, and `**kwargs` give none. An attribute chain of a typed parameter is the
new raw candidate form `<type>?.<attributes>`, such as `pkg.mod.Box?.size`. The symbol table
resolves it:

- Our class: the attributes resolve through the class and its bases, as for `self`. An
  attribute that is not a member, such as a dataclass field, stays `?.name`.
- Another type, such as `typing.Any` or `pathlib.Path`, or a name that is not a class: each
  attribute is `?.name`, as before.
- A class with the base `Protocol`: the member and `?.name`, because a class with the method
  does not need to inherit from the protocol.

The first live run found 7 new orphans. All 7 were methods of test fakes, such as
`_FakeRepository.latest_watchdog_heartbeat` in `tests/ingestion/sensors/test_api.py`. Our
production code annotates the real class, such as `repository: SensorRepository`, and the test
gives it a fake with the same methods and no base. So the types cut the only reach of the fake.
A typed call now also reaches each symbol of the test suite with the name, unless the name
already stays `?.name`. After that rule, the 7 were live again:

- `tests.ingestion.sensors.test_api:_FakeRepository.latest_watchdog_heartbeat`
- `tests.ingestion.sensors.test_influx:_WindowRepository.write_uplinks`
- `tests.sensors.chirpstack.local_archive.test_cutover:_CutoverDeliveryRepository.mark_verified_through`
- `tests.sensors.chirpstack.milesight.dr2_pilot.test_dr2_pilot:FakeDR2PilotManager.adr_algorithms`
- `tests.sensors.chirpstack.milesight.dr2_pilot.test_dr2_pilot:FakeDR2PilotManager.create_profile`
- `tests.sensors.chirpstack.milesight.dr2_pilot.test_dr2_pilot:FakeDR2PilotManager.update_device`
- `tests.sensors.chirpstack.milesight.dr2_pilot.test_dr2_pilot:FakeDR2PilotManager.delete_profile`

The new tests failed first: the reader gave `?.size` for a typed parameter, the table had no
typed form, and the orphan report kept `Crate.size` live through `box.size()`. After the
change, `tests/dev/analysis` passed 113.

Live run, before and after:

| Measure                             | Before  | After   |
| ----------------------------------- | ------- | ------- |
| References                          | 106,572 | 110,271 |
| `?.name` references                 | 52,899  | 52,597  |
| References from production to tests | 1       | 992     |
| Orphans                             | 37      | 37      |
| Pending orphans                     | 0       | 0       |

The reader found 6,126 typed attribute chains. In 323, the attribute resolved to a member of
our class, so the call is now exact. In 2,708, the type is our class but the attribute is not a
member. In 136, the type is a `Protocol`. In 2,959, the type is outside the repository or not a
class. Each of the 323 exact calls reached a symbol that another reference also keeps live, so
no orphan tree changed, and there are no changed subjects to review. The 482 trees of December
20 stay live through the `?.name` calls that remain: objects whose type the index does not
know, such as local variables and return values, and the typed calls that keep the fallback.

## Approval of closed subjects

December 21, 2026. `approve` checks the facts of a subject before it records an approval. A
closed subject left the report, so it has no facts to check, and `approve` refused it. The 2
`read_overlay` members of the overlay merge were closed in this way. We chose option D before
the merge, but the log got no approval row. The summary also counted them as closed, the same
as a change that we approved.

We chose option B:

- Plain `approve` refuses a closed subject and names `--closed` in its error.
- `approve --closed` takes only a closed code change whose decision is still `proposed`. It
  refuses a current subject, a `keep` decision, and a decision that has an approval.
- The summary adds the count "Closed without our approval". `_Report.waits_for_approval` holds
  the rule for this count and for `--closed`.

The new tests failed first: 2 error messages did not match, and 2 refusals did not raise. After
the change, `tests/dev/analysis` passed 119. The review found 2 error messages with a wrong
verb for more than one subject, a test with three behaviors, and a configuration copy that
could write to the real log if the default line changed. We fixed all of them.

Before `approve --closed`, the duplicates summary showed "Closed without our approval: 2". We
ran it for `splat.images.splat-trainer.runtime.depth_prior:read_overlay` and
`splat.images.splat-trainer.runtime.sky_losses:read_overlay`. Now both reports show 0.

At `00f91abb7`, 7 subjects are pending. Commit `27a0da2c7` moved 6 of them, and a move changes
the symbol ID. So the decision under the old ID is closed, and the new ID is new.

| Subject now                                                                                      | Decision under the old ID                         |
| ------------------------------------------------------------------------------------------------ | ------------------------------------------------- |
| `vision.label-studio.tools.tiles`: `tile_boxes`, `tile_name`, `tile_origins`                     | `wire`, approved, as `vision.label_studio.tiles`  |
| `vision.cvat.semantic_launcher.jobs`: `prepare_job`, `import_job`                                | `keep`, as `vision.semantic_launcher.jobs`        |
| `map.frontend.src.catalog.mapCatalogRecords`: `restoreRgbRenderings`, `restoreVegetationIndices` | None. This is the first TypeScript duplicate pair |

The 3 tile functions also changed category, from test-only to unreachable. The tests import
`vision.label_studio.tiles` through the tracked symlink
`vision/label_studio -> label-studio/tools`, and the index names the module by its real path.
So the index does not see these imports.

## Decisions that carry over after a move

December 21, 2026. Commit `27a0da2c7` moved `tiles.py` and `semantic_launcher/jobs.py`. A
decision keys on the symbol ID, so 5 subjects with a decision came back as new, and their old
decisions counted as closed. We decided that a change keeps each earlier decision by default
when it can.

- `current_decisions(log, output)` reads the log and adds a carried copy for each moved
  subject. `summary`, `approve`, and `review_batches` read the log through it. The log changes
  only when `approve` writes a carried decision under its new ID.
- A decision carries from a subject that the index no longer holds to a current subject without
  a decision. The code hash of the orphan, or the body hash of the member, must match, and the
  match must be one such decision and one such subject.
- The carried decision keeps its old facts and adds `carried_from`. So a fact that the move
  changed still makes the subject pending.
- The summary counts the current subjects with a carried decision. Their old subjects are not
  closed.

The review found 4 problems, and we fixed them:

- The count named old IDs, so a second move counted twice. Now it counts current subjects.
- A twin with its own decision blocked the carry. Now only subjects without a decision count.
- A closed decision could carry to unrelated code with the same hash. Now the old subject must
  be gone from the index.
- An approved `remove` could carry to the same code after someone added it back. Now a carried
  `remove` waits for our approval again, as each removal of code must.

Two limits stay. A rename changes the code hash of an orphan, so its decision does not carry.
The carry is not in the log until `approve` writes it, so a later exact copy makes the match
ambiguous and sends the subject back to review.

Live run at `8c09ec0b8`: 5 decisions carry over. `prepare_job` and `import_job` keep their
`keep` decision and are settled. The 3 tile functions keep their approved `wire` decision, but
they are changed, because the symlink gap moved their category from test-only to unreachable.
The 2 pending duplicate members are the TypeScript pair.

## Imports through a folder link

December 21, 2026. Commit `27a0da2c7` moved `vision/label_studio/` to
`vision/label-studio/tools/` and kept the old path as the tracked symlink
`vision/label_studio -> label-studio/tools`. Tests and `cut_tiles.py` import
`vision.label_studio.tiles` through it. The index names each module by its real path, so it did
not see these imports, and `tile_boxes`, `tile_name`, and `tile_origins` became unreachable
orphans.

`build_index` now reads each tracked symlink to a folder inside the repository from
`git ls-files -s`. The symbol table replaces the longest linked folder at the start of a dotted
name or a path with its target, before it resolves the name. So `dagster-sources.list` now
names `vision.label-studio.tools` for `vision/label_studio/__init__.py`. Before, the longest
suffix match named the test package `tests.vision.label_studio`.

A link to a file, to the repository root, or to a place outside the repository names nothing.
So does a link with an absolute target, because it names a folder on one machine only. The
repository has one link today. These cases stay open, because no link has them now: a link
inside a linked folder, a link with the name of a module file, and the links of a dependent
repository.

The new tests failed first: `SymbolTable` took no links, the index did not reach a module
through a linked folder, and a path through the link named the test package. The review found
the absolute and root targets, and we fixed both. After the change, `tests/dev/analysis`
passed 134.

Live run with the carry-over and the link: 37 orphans with 0 pending, and 79 duplicate members
with 2 pending. Commit `46d4a8c68` already applied our approved `wire` decision, because
`cut_tiles.py` calls `tile_boxes` and `tile_name`. So the 3 tile functions are live, and their
decisions count as closed. `prepare_job` and `import_job` keep their carried `keep` decision.
The 2 pending members are the TypeScript pair `restoreRgbRenderings` and
`restoreVegetationIndices`.

## Review of the first TypeScript pair

December 21, 2026. The duplicate report linked `restoreVegetationIndices` and
`restoreRgbRenderings` of `map/frontend/src/catalog/mapCatalogRecords.ts`, a cross-name pair
with the score 0.926. We reviewed the two members one by one.

Both functions check that the saved value is a record, look up each dataset by its feature
state ID, and copy the saved value when the dataset can take it. Each has its own eligibility
check (`kind === "multispectral"` or `supportsRgbVari`), its own type guard, and its own field.
`restoreRasterViews` in the same file has the same shape, and the report did not link it.

We chose `merge` for both members, and for `restoreRasterViews` too. A new helper
`restoreByDatasetId(datasets, savedByDatasetId, restore)` owns the record check and the lookup.
Each of the three functions becomes a callback in `buildMapDatasets`. The 2 decisions are
`proposed` and wait for our approval before the code changes.

We approved both decisions and applied the change the same day. `restoreByDatasetId` keeps the
record check, the lookup with `featureStateId(dataset.feature) || ""`, and the unchanged
dataset when a callback returns `undefined`. The three callbacks keep their checks and their
comments. `buildMapDatasets` now calls the helper three times in the old order.

The frontend has no unit tests. Its package scripts are `build`, `dev`, `preview`, and
`typecheck`. Our approval question said that existing frontend tests check the restore
behavior, and that was wrong. The checks in `tests/map/frontend/test_interactions.py` only read
the source text. We changed three of them to name `restoreByDatasetId` and the two saved
fields.

To check the behavior, we added `dev/regressions/frontend/verify_catalog_restore.cjs`. Like
`verify_ui_records.cjs`, it builds the module from a baseline commit and from the working tree
with rolldown. Then it compares the `buildMapDatasets` output of both:

```sh
node dev/regressions/frontend/verify_catalog_restore.cjs 0cdbc9040
```

The fixture has six features: multispectral, RGB orthomosaic with two clip views and one
invalid clip, vegetation index, a numeric ID, the ID `constructor`, and no ID. Sixteen saved
values for each of the three fields include non-records, null prototypes, inherited keys, valid
values, invalid values, and the empty key. With two selection states, that gives 8,192 states.

| Check                                | Result                                                                                 |
| ------------------------------------ | -------------------------------------------------------------------------------------- |
| Comparison with `0cdbc9040`          | 8,192 states equal: 2,048 restored indices, 2,048 VARI renderings, 1,536 clips         |
| Mutations of the new code            | 6 of 6 caught: eligibility checks, view match, clip asset, empty key, `String(id)` key |
| Equivalent mutations                 | `??` to `\|\|`, and no restore of the `all` view, give the same output                 |
| `npm run typecheck`, `npm run build` | Pass                                                                                   |
| `tests/map/frontend`                 | 96 passed                                                                              |
| Analysis refresh                     | 27 groups of 77 functions, down from 79. Orphans stay at 37.                           |
| Duplicate summary                    | 14 closed, 0 closed without our approval, 0 waiting                                    |

The first run of the fixture did not catch the empty-key mutation. The `constructor` and no-ID
features did not support VARI, so their saved values never applied. Orthomosaic file names
fixed that.

Later on December 21, unit tests in `map/frontend/test/catalog/mapCatalogRecords.test.ts`
replaced `verify_catalog_restore.cjs`, and we removed the script. See the
[frontend unit test record](../../map/frontend-unit-tests-1221/README.md).

## Shell index

December 22, 2026. The analysis session handed this subtask to us. With `shell` in the
`languages` setting, `dev/analysis/shell_symbols.py` reads 185 tracked scripts: each `.sh` file
and `.githooks/pre-commit`, which has a Bash shebang and no suffix. The other 22 tracked `.sh`
files are task records under `tmp/` and lint-excluded archives, which the Python index also
leaves out.

A script is a module whose ID is its path, because two scripts share a stem with a Python
module. Each of the 326 functions is `path:name`. Git keeps 105 scripts with the executable
mode, so they are entrypoints. Only the scripts join the symbol table, so a shell function name
never becomes a Python `?.name` target.

The reader scans each line with a stack of quotes and substitutions. A quote inside `$(...)`
starts a new level, as Bash reads `"$(dirname "$0")"`. The first run failed on 20 scripts. A
here-string `<<<"${x}"` looked like the here-document `<<"${x}"` at its second `<`, and the
reader then took the rest of the file as the body. After the fix, no script fails.

| Reference                                        | Count |
| ------------------------------------------------ | ----- |
| Function calls that resolve                      | 1,003 |
| Of those, calls to a function of another file    | 593   |
| Script paths that a script runs                  | 120   |
| `import` references from `source` and directives | 289   |
| Python strings that name a script                | 650   |
| Text files that name a script                    | 139   |

Most libraries load through a variable, such as `source "${build_context_sh}"`. Each such line
has a ShellCheck directive `# shellcheck source=./splat_image_build_context.sh` above it, so
the directive is an `import`. Before that, `configure_splat_image_build_context` and four other
used functions were orphans. The 14 script paths that resolve to nothing name installed copies
on the Mac Studio, container paths, and an optional site file.

A word that names a function in an unrelated script stays unresolved. The 148 such words are
commands, such as `rclone`, `mount`, and `log`, in scripts that do not load the script that
defines a function with that name.

`make test` runs `tests/**/test_*.sh`, so `test_*.sh` joined `test_files`. Two shell test
scripts were orphans before that change.

| Check                                    | Result                                                                                                    |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `tests/dev/analysis`                     | 146 passed, with 12 new shell tests                                                                       |
| Mutations of the reader                  | 7 of 7 caught: relative path, directive, loader tier, here-string, nested quote, definition name, comment |
| Orphans of a HEAD worktree without shell | 58                                                                                                        |
| Orphans with shell                       | 73: the same 58 records, and 15 shell candidates                                                          |

The 15 shell candidates go to the next Analysis refresh:

- 8 unreachable scripts that run by hand: 5 backup-lock probes in
  `storage/diagnostics/backup_lock/`, `ingestion/diagnostics/legacy_sorting/run-inventory.sh`,
  `k8s/diagnostics/cron_alerts/read-transfer-files.sh`, and `storage/macos/mirror.sh`.
- 2 test-only scripts: `splat/scripts/submit_nerfstudio_viewer_job.sh` and
  `dev/scripts/gitlab_push_https.sh`.
- 5 unreachable functions: `persist_current_k8s_failure_logs_if_enabled`,
  `run_colmap_pair_matching`, `load_yaml_env_if_present`,
  `build_node_avoidance_affinity_block`, and the `rclone` shim in
  `resume_regional_s3_report_copy.sh`. The sourced copy script calls that shim, and the index
  cannot read that script.

A Python test that runs a function through `bash -c` reaches the script, but not the function,
because a Python string names no shell function. The duplicate report does not compare shell
functions.
