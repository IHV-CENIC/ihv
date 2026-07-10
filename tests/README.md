# tests/

First-party pytest coverage for shared helpers and operational behavior.

Default pytest discovery is scoped to this directory so vendored or upstream-only test suites
elsewhere in the repo do not run during normal validation.

## Current Coverage

| File                                           | Coverage area                                 |
| ---------------------------------------------- | --------------------------------------------- |
| `test_gps_seam_detection.py`                   | GPS seam boundary and hard-transition behavior |
| `test_gen_nerfstudio_notebook.py`              | split Nerfstudio notebook generator assembly  |
| `test_gps_exiftool.py`                         | ExifTool embedded GPS extraction helpers      |
| `test_gps_sidecar.py`                          | GPS sidecar parsing and alignment helpers     |
| `test_dashboard_probe_influxdb.py`             | InfluxDB dashboard probe helper coverage      |
| `test_dashboard_probe_services.py`             | shared dashboard service helper contracts     |
| `test_dashboard_probe_thingsboard.py`          | ThingsBoard dashboard probe helper coverage   |
| `test_device_block_map_collection.py`          | device-block-map payload collection output    |
| `test_device_block_map_resolution.py`          | device-block-map record resolution helpers    |
| `test_device_block_map_wrappers.py`            | device-block-map shared wrapper alignment     |
| `test_extract_ugcs_route_boundaries.py`        | UgCS route-boundary KML extraction helpers    |
| `test_extract_ugcs_route_sources.py`           | UgCS JSON source loading helper contracts     |
| `test_extract_ugcs_route_summaries.py`         | UgCS route-summary CSV export helpers         |
| `test_indexing_progress.py`                    | incremental indexer state and result helpers  |
| `test_indexing_runtime.py`                     | shared indexer context and loop requests      |
| `test_indexer_cli_arguments.py`                | reusable indexer CLI argument registration   |
| `test_indexer_cli_parser.py`                   | shared indexer CLI parser specs              |
| `test_chunk_windowing.py`                      | token estimates and overlapping chunk windows |
| `test_retrieval_ranking.py`                    | retrieval score fusion and reranking         |
| `test_retrieval_support.py`                    | retrieval payload and candidate helpers      |
| `test_video_transcription.py`                  | video audio and transcript helper contracts  |
| `test_map_ingestion_catalog.py`                | map-ingestion contracts, catalog, and CLI     |
| `test_map_ingestion_spatial_assignment.py`     | GPS polygon assignment and review policy     |
| `test_map_ingestion_sorted_datasets.py`        | sorted-media metadata and registration flows  |
| `test_map_ingestion_sorted_metadata_report.py` | sorted-media metadata-report CLI output       |
| `test_map_ingestion_sorted_scan.py`            | sorted-media S3 scanning and path parsing     |
| `test_map_ingestion_unsorted_intake.py`        | unsorted-intake helpers, CLI, and previews    |
| `test_nextcloud_share.py`                      | Nextcloud share URL and WebDAV client boundaries |
| `test_map_ingestion_unsorted_intake_sidecar_gps.py` | GPS sidecar points and metadata summaries |
| `test_map_ingestion_unsorted_intake_sidecar_altitude.py` | sidecar altitude format parsing     |
| `test_map_ingestion_unsorted_intake_report.py` | unsorted-intake reports and review routing    |
| `test_map_ingestion_review_table.py`           | review-table rows, split policy, and Markdown |
| `test_map_ingestion_review_table_artifacts.py` | review-table artifact writes and decisions    |
| `test_map_ingestion_review_action_python_s3.py` | review-action Python S3 helper contracts     |
| `test_map_ingestion_dagster.py`                | optional Dagster definitions entrypoint       |
| `test_map_ingestion_dagster_run_config.py`     | zero-config Dagster run-config defaults       |
| `test_map_ingestion_dagster_production.py`     | production Dagster pipeline assets/payloads   |
| `test_sorter_reporting_failures.py`            | sorter failure records and retry continuation |
| `test_sorter_reporting_paths.py`               | report path/date resolution and cache helpers |
| `test_sorter_reporting_records.py`             | sorter waypoint and position record helpers   |
| `test_sorter_reporting_rendering.py`           | sorter report line rendering helpers          |
| `test_sort_unsorted_launch_scripts.py`         | sort-unsorted CronJob launcher regressions    |
| `test_sort_unsorted_trigger_launch.py`         | sort-unsorted manual Job trigger regressions  |
| `test_common_sh_helpers.py`                    | shared `common.sh` shell helper behavior      |
| `test_failure_log_upload.py`                   | Python-native S3 failure-log upload helper    |
| `test_job_failure_logging_common.py`           | shared job failure-logging shell helpers      |
| `test_check_job_failure_logging.py`            | S3 failure bundles from job inspection        |
| `test_wait_job_failure_logging.py`             | S3 failure bundles from shared job waiting    |
| `test_persist_k8s_failure_logs_statefulset.py` | statefulset failure-log bundle persistence    |
| `test_run_with_python_failure_logging.py`      | Python wrapper failure bundle and alerts      |
| `test_run_with_rclone_failure_logging.py`      | rclone wrapper failure bundle and alerts      |
| `test_wrap_k8s_job_with_logging.py`            | Kubernetes wrapper failure bundle and alerts  |
| `test_validate_mcp_restart_cronjob_logging.py` | restart CronJob failure-logging manifest      |
| `test_send_k8s_failure_alert.py`               | SMTP alert sender transition behavior         |
| `test_subprocess_helpers.py`                   | shared subprocess helper behavior             |

`conftest.py` adds `scripts`, `storage/scripts`, `mcp/src`, and the repo root to `sys.path` so
repository tests can import copied-script helpers and the moved `ihv` package without requiring
an editable install.

The split sorter reporting modules share local builders in `sorter_reporting_support.py` so the
focused files can reuse the same `MediaSet` and `FileAssignment` fixture shapes without
rebuilding them inline.

The split dashboard probe modules import their dashboard owner modules directly so focused
coverage does not hide helper ownership behind a test-only reexport layer.

Map-ingestion Dagster tests share optional-definition loading plus run-config op-name and
op-config access through `map_ingestion_dagster_test_support.py` so assertions focus on job
behavior instead of nested Dagster config dictionary plumbing.

The shell-script regression modules share generic executable command doubles and shell
subprocess helpers in `shell_script_test_support.py`. Failure-logging regressions keep their
wrapped-command alert and persistence-helper expectations, logged-command harnesses, fake
command `PATH` setup, and fake SMTP alert harness in `failure_logging_test_support.py`.
Persisted-bundle coverage keeps the fake S3 harness in `failure_log_s3_test_support.py` and
failure-log `kubectl` fakes in `failure_log_kubectl_test_support.py` so each test can assert
uploaded bundles or wrapper owner lookups without repeating file, process, and Kubernetes fake
setup inline. Controller fakes use a typed config object so scenario-specific resource names,
selectors, and captured command output stay grouped at the callsite. The fake S3 harness owns
persisted-bundle file-content and reported-S3-URI assertions so tests do not duplicate fake
object-store path construction.

The split sort-unsorted launcher modules share staged repo assets through
`sort_unsorted_launch_support.py` so CronJob installer and manual Job trigger coverage can stay
focused without duplicating fake manifests and helper scripts.

The review-table regression modules share compact report payloads through
`test_map_ingestion_review_table_support.py`; row/rendering tests and artifact/decision tests can
therefore stay focused on their respective contracts without duplicating nested GPS and split
candidate fixtures.

## Running Tests

```bash
# Full repo test suite
./.venv/bin/python -m pytest -W error

# With coverage for maintained first-party code
./.venv/bin/python -m pytest tests/ \
  --cov=mcp/src \
  --cov=scripts \
  --cov-report=term-missing
```

Pair test changes with the code or documentation changes they validate. Keep fixtures local to
the tests that use them unless a shared fixture removes meaningful duplication.
