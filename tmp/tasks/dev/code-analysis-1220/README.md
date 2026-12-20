# Code analysis pipeline, layer 1

December 20, 2026. Request: the `$code` workflow. Baseline: `c2a9cbab8`.

This run builds layer 1 of our code analysis for Python: a symbol index, a reference graph, and
an orphan report. Layer 2, which turns these facts into review batches and a decisions log, is
the next run.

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
