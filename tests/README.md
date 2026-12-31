# tests/

First-party pytest coverage for shared helpers and operational behavior.

Test cases mirror the production path. For example, the tests for
`ingestion/media/capture/gallery.py` are in `ingestion/media/capture/test_gallery.py`. A test
that covers a whole package, such as an import direction test, stays in that package's folder.
Each test folder holds an `__init__.py`, so pytest names a test module by its full path, and
two folders can hold test files with the same name. Shared test helpers live in `support/`. The
root keeps only this guide, package metadata and `conftest.py`. Dagster cases run from
`ingestion/dagster/` in the separate Map dependency environment. The Makefile retains that
split for both collection and execution.

The map frontend keeps its Vitest tests outside this folder, in the repository's
`map/frontend/test`, where their paths mirror `map/frontend/src`. In this folder,
`map/frontend/test_vitest_suite.py` runs them through `npm test`, so `make test` includes them.
`make map-test` runs them alone.

`support/http_server_support.py` owns the local test-server lifecycle. Each test builds its own
handler and server, and `serving(server)` runs it on a daemon thread. When the block ends, even
when the block raises, `serving` stops the server, closes its socket, and joins the thread.

`support/k8s_manifest_support.py` owns how tests read Kubernetes manifests.
`manifest_documents(path)` returns the non-empty documents in file order and reads a relative
path from the repository root. `manifest_resource(source, kind, name=None)` returns the one
matching document from a path or from loaded documents. If no document matches, or more than
one matches, it fails and lists every kind and name. `pod_spec_of(resource)` returns the Pod
spec of a CronJob, Job, Deployment, StatefulSet, DaemonSet, or job template. Both lookups
return the document's own objects, so a test can change a manifest before it renders or applies
it.

`support/image_pin_support.py` checks an image reference by rule.
`assert_pinned(text, name, tag)` requires the image name, a tag that matches the `tag` pattern,
and a full digest, such as `python` with `3\.14\.\d+-slim-trixie`. `from_images(dockerfile)`
returns the image and stage name of each `FROM` line. A test does not repeat a digest, so
`python3 -m dev.tools.image_pins update` moves a pin with no test edit.

`support/python_pin_support.py` reads package versions. `pip_requirements(path)` returns each
requirement of the `pip install` commands in a file. It takes versions from `ARG` defaults and
from copied requirements and constraints files. `pip_packages(path)` returns them by package
name, so a test checks what an image needs and leaves the version to its owner file.
`image_packages(dockerfile)` checks the link between a requirements file and its constraints
file.

`run_shell` in `support/shell_script_test_support.py` runs a Bash snippet with
`--noprofile --norc`, so no profile or rc file changes the result. With `sources=[...]`, the
snippet first runs `set -euo pipefail` and then sources each library in order. A library that
fails to load stops the run. A test that needs other options writes its own prologue. For
example, a test that reads a failed command's status uses `set -uo pipefail`. `cwd=`,
`timeout=`, and `bash=` go to the subprocess.

`FakeHTTPResponse` in `support/http_response_support.py` answers one replaced
`urllib.request.urlopen` call. It holds a body, a status (200 by default), and headers. Header
lookups ignore case, as in a real response. `FakeHTTPResponse.from_json(payload)` encodes the
body as UTF-8 JSON. `read` and `readinto` consume the body, and the response closes when its
`with` block ends. Build a new response for each call. A double that records, blocks, or fails
its reads keeps its own class.

`RecordingConnection` in `support/postgres_test_support.py` answers psycopg2
`with connection, connection.cursor()` blocks. Every cursor appends `(query, parameters)` to
one `executed` log. `fetchone` and `fetchall` take results from the staged `fetchone_results`
and `fetchall_results` queues and return `None` and `[]` once a queue is empty. A test that
stages results ends with `assert_drained()`, which fails when the code did not fetch every
staged result and shows what is left in each queue. `transaction_exits` counts ended
`with connection` blocks. A fake that computes rows from the query, returns rows by iteration,
injects errors, or depends on how its `with` blocks end keeps its own class.

`ingestion/sorter/test_s3_media_localization.py` checks temporary-file cleanup after normal
exits, consumer errors, partial sidecar staging, and GPS parser errors. Downloads use local
test files.

`ingestion/sorter/gps/test_sidecar.py` uses named format cases for SRT casing, short SRT
labels, short CSV headers, and GPX. Each case checks the complete ordered point list from a
local sidecar.

`k8s/monitoring/test_monitor_delivery_validation.py` checks both monitor commands at the shared
delivery boundary. Its explicit cases preserve each monitor identity, diagnostic payload, and
sender return code. The sender is mocked, so these tests do not send email.

`vision/cvat/test_cvat_backend_storage.py` checks claim fallback, atomic chart-drift rejection,
and caller-specific initializer mounts. Its local render requires the Helm CLI. The render
makes no network request or Kubernetes connection.

Default pytest discovery is scoped to this directory so vendored or upstream-only test suites
elsewhere in the repo do not run during normal validation.

Authored YOLO launcher tests live here and run with default discovery. Contract, real-media,
controller/access, Kubernetes transport, CVAT postprocessing, mask conversion and model-control
tests follow their direct owners. The shared `launcher` fixture scopes its synthetic image and
disables configuration discovery. Pure contract, media and mask tests do not request it. The
media check uses real FFmpeg; transport tests intercept clients and create no cluster
resources.

The isolated PostgreSQL tests use PostgreSQL 18 server tools. Discovery first checks versioned
Homebrew and Linux installation paths, then PATH and `pg_config`. It requires working `initdb`,
`postgres`, and `psql` binaries from one directory, all reporting major version 18. The server
and SQL command tests use the same selection.

Set `INFLUX_TEST_POSTGRES_BIN` to select a different PostgreSQL 18 installation. An invalid
explicit selection fails the tests. Without an override, unavailable PostgreSQL 18 tools cause
a skip. On this Mac, `/opt/homebrew/opt/postgresql@18/bin` is selected automatically. The
fixture starts temporary databases on private Unix sockets with no TCP listener. Each test
process checks a tool folder once, runs `initdb` once for each superuser, and gives each new
server a copy of that data folder through `initialized_data`.

Local ODM tests follow Job/resource, processor-evidence, upload and retry owners. Their fresh
approved RGB entry shares the existing Job test-support module with the separate multispectral
entry. Real subprocess and rclone checks retain their original limits and failure assertions.

Exact source-selection tests follow approval, native preflight, download/retry and transport
owners. Each uses the same fresh reviewed family fixture. Real rclone and native subprocess
checks keep their original cases, assertions and deadlines.

Every test function here carries a docstring that states the contract it protects, so a failure
names the rule that broke instead of leaving the reader to read its assertions.
`tests/dev/tools/test_suite_contracts.py` fails when a top-level test function or a test method
of a `Test` class has no docstring.

`vision/test_semantic_jobs.py` checks stage submission, pinned images, original serialized run
specifications, GPU shard order, pause and failure holds, independent manifests, and executable
indexed coordinate selection. All client operations are mocked.

`vision/semantic_launcher/test_semantic_candidates.py` checks marker fields, downloaded hashes,
packed arrays, dirt bits, publication order, reuse, and complete verification order. S3
operations use local fakes. These checks make no CVAT writes.

`vision/semantic_launcher/test_semantic_hashes.py` checks streamed digests, missing-file
errors, and actual launcher and YOLO26 build contexts. It stops each build at archive creation
before upload or cluster operations, then imports launcher stages from the extracted payload.

`sensors/influxdb/notebook_generation/test_sensor_notebook_generation.py` checks exact
serialized documents, unexpected-file rejection, retained earlier writes after a later failure,
and both command entrypoints. Commands generate the suite from a disposable payload without
reading sensors.

Sensor export tests follow query, file-format, and publication owners in
`sensors/influxdb/test_sensor_export_queries.py`,
`sensors/influxdb/test_sensor_export_files.py`, and
`sensors/influxdb/test_sensor_export_publication.py`. The isolated notebook image test imports
the complete runtime payload. `dev/analysis/test_split_test_module.py` executes generated
modules to protect import aliases and dotted import bindings.

Readback tests separate guarded selection and delivery, exact-version reads, retained
checkpoints, and worker publication in the `storage/recovery/test_report_readback_*` family.
Shared version rows and the immutable store fake live in `report_readback_test_support.py`.
Range responses and checkpoint setup stay with their only test owner. Runtime delivery and
recovery rules remain with the standalone readback source.

Sorted-ODM pipeline coverage follows planning, product registration, and physical-source
identity in the `ingestion/odm/sorted/` family. The shared metadata builder returns a fresh
report. Grouped-source builders stay with the source suite.

CVAT cloud-copy tests separate redirect handling, private publication, and uncertain-write
reconciliation in the `storage/recovery/test_cvat_cloud_copy_*` family. Every suite explicitly
imports the shared `anonymous_denied` fixture so its autouse behavior applies. Bundle setup and
uncertain store behavior stay with their only consuming suite. Shared store fixtures live in
`cvat_cloud_copy_test_support.py`.

Direct-ODM Job tests follow their source owners. The processor suite,
`ingestion/odm/direct/test_batch_jobs.py`, checks resources, recovery dispatch, GDAL setup, and
quality options. The transfer suite, `ingestion/odm/direct/test_transfer_jobs.py`, checks
source selection, same-day grouping, collisions, retry cleanup, and source retention. Download
scripts run with local rclone sources or executable doubles. The shared suite,
`ingestion/kubernetes/test_kubernetes_job_owners.py`, checks identity, manifest, and rclone
helpers across ODM, I360, and COG callers. Both ODM suites use a fresh approved entry from
`direct_odm_job_test_support.py`. The transfer suite keeps its repeated two-folder same-day
records in a local factory. Each call returns a fresh list and member dictionaries. Dates,
shell doubles, local files, and collision, retry, and source-retention assertions stay in their
test cases.

JupyterHub profile tests follow configuration, image, and notebook workflow contracts in the
`notebooks/test_jupyterhub_profile_*` family. Shared YAML loading and the custom profile image
check live in `jupyterhub_profile_test_support.py`. Storage merging and Dockerfile
normalization stay with their only suite.

Direct ODM metadata tests follow processor admission, source inventories, and multispectral
families in `ingestion/odm/direct/test_metadata_*`. Fresh source entries stay with admission.
Synthetic photo setup stays with the family suite. Source hashes, orientation holds, and RTK
assertions remain explicit.

Dagster Kubernetes coverage separates immutable images and Pod contracts in
`ingestion/dagster/test_image_contract.py` and `ingestion/dagster/test_pod_contract.py`. Both
names retain the Makefile discovery pattern and run only in the required isolated Dagster test
route. The RTK catalog guard in `ingestion/dagster/sorted/test_rtk_gate.py` uses that route
too. It checks that missing source evidence stops registration before the catalog opens.

`map/scripts/test_static_geojson_exporters.py` owns compact collection and writer contracts for
boundary and sensor exports. `map/frontend/test_catalog.py` retains public catalog composition,
assets, pagination, boundary labels, and sensor groups. The existing stylesheet reader remains
shared.

`storage/scripts/preupload/test_preupload_reconcile_cli.py` checks required report handling,
local defaults, and package entrypoints.
`storage/scripts/nightly_upload/test_nightly_upload_payload.py` owns offline installation,
wheel integrity, private state, and durable claim release. The wheel verifier stays local to
the payload suite.

CronJob monitoring tests separate static inventory and routing in
`k8s/monitoring/test_ihv_cronjob_monitoring_inventory.py` from executable promtool cases in
`k8s/monitoring/test_ihv_cronjob_monitoring_replay.py`. Both use the same complete rule loaders
in `cronjob_monitoring_test_support.py`. Replay inputs stay beside their assertions.

## Current Coverage

This table indexes the principal suites. It is not a complete file listing, because a split
family is easier to follow from the notes below than from one row for each part.

| File                                                                             | Coverage area                                                                     |
| -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `common/values/test_geographic_distance.py`                                      | shared unit-selected Haversine distance contract                                  |
| `ingestion/sorter/reports/test_gps_seam.py`                                      | shared seam evidence selection and hard-transition owners                         |
| `ingestion/sorter/gps/test_exiftool.py`                                          | shared ExifTool pass, subprocess, and track policy                                |
| `ingestion/gps/test_gps_exiftool_parsing.py`                                     | compact and expanded GPS text parser contracts                                    |
| `ingestion/sorter/gps/test_sidecar.py`                                           | coordinate, sidecar format, and alignment owners                                  |
| `gis/field_capture/test_analyze_drone_schedule_inputs.py`                        | direct block, cadence, and i360 planning owners                                   |
| `sensors/inventory/test_compare_sensor_locations.py`                             | direct sensor-location comparison and CLI boundary                                |
| `test_container_dependency_pins.py`                                              | reviewed container package and image versions                                     |
| `test_container_build_contracts.py`                                              | build, installer, and publication contracts                                       |
| `test_image_source_lists.py`                                                     | image source lists: staged paths, COPY reach, and import closures                 |
| `gis/sensor_sheet/test_enrich.py`                                                | typed sensor-sheet source and row enrichment policy                               |
| `gis/sensor_sheet/test_inventory.py`                                             | complete inventory enrichment and private matching policy                         |
| `gis/sensor_sheet/test_postgis.py`                                               | canonical PostGIS sensor and block reference loading                              |
| `gis/sensor_sheet/test_command.py`                                               | shared GIS sensor-sheet CLI and failure lifecycle                                 |
| `gis/kmz/test_command.py`                                                        | shared ElementTree KMZ CLI and failure lifecycle                                  |
| `gis/kmz/test_io.py`                                                             | shared archive and ElementTree rewrite lifecycle                                  |
| `gis/kmz/test_create_sensor_block_kmz.py`                                        | direct shared KML query ownership and export pruning                              |
| `common/gis/test_kml_polygon_geometry.py`                                        | coordinate-bounds, polygon, tree, and label owners                                |
| `ingestion/spatial/gis_reference/test_feature_records.py`                        | shared XML names, KML queries, and archive feature projections                    |
| `ingestion/spatial/gis_reference/test_geometry.py`                               | direct GIS reference geometry conversion owner                                    |
| `ingestion/catalog/live/test_owners.py`                                          | aggregate, dataset, and shared pgSTAC read surfaces                               |
| `ingestion/catalog/live/test_catalog.py`                                         | live persistence and SQL integration behavior                                     |
| `ingestion/spatial/test_postgis_boundaries.py`                                   | shared PostGIS GeoJSON and KMZ export boundaries                                  |
| `sensors/influxdb/management/test_api_transport.py`                              | Influx auth, request context, and REST transport owners                           |
| `sensors/influxdb/management/test_operator_read_token.py`                        | operator read-token scope, rotation, and rollout proof                            |
| `sensors/influxdb/management/test_flux.py`                                       | Flux query paths, org validation, and measurement names                           |
| `sensors/influxdb/management/test_bucket_inventory.py`                           | bucket inventory, summary rendering, and report command                           |
| `sensors/influxdb/management/test_variables.py`                                  | variable inventory, Markdown, and command boundaries                              |
| `sensors/influxdb/test_influx_query_transport.py`                                | shared Flux request execution and CSV stream ownership                            |
| `sensors/influxdb/test_influx_write_transport.py`                                | shared Influx mutation POST ownership                                             |
| `sensors/influxdb/management/test_bucket_authorization.py`                       | shared dedicated bucket-authorization request, match, and scope rules             |
| `sensors/influxdb/runtime/test_recovery.py`                                      | PostgreSQL bridge state, repair pages, and progress checks                        |
| `sensors/influxdb/runtime/test_metadata.py`                                      | metadata parsing and stored snapshot validation                                   |
| `sensors/influxdb/runtime/test_images.py`                                        | runtime packaging, clients, and field mapping                                     |
| `sensors/influxdb/runtime/test_support.py`                                       | shared runtime log line, UTC stamp, and InfluxDB client                           |
| `sensors/transport/test_service_config.py`                                       | sensor service config sections, TLS, placeholders, and base URLs                  |
| `sensors/thingsboard/test_dashboard_probe_thingsboard_transport.py`              | REST transport, login headers, typed session dispatch                             |
| `sensors/thingsboard/test_dashboard_probe_thingsboard_dashboards.py`             | dashboard-read client paging and typed transport                                  |
| `sensors/thingsboard/test_dashboard_probe_thingsboard_inventory.py`              | entity-ID normalization and inventory collection                                  |
| `sensors/thingsboard/test_dashboard_probe_thingsboard_commands.py`               | ownership boundaries, command lifecycle, credential paths                         |
| `sensors/inventory/test_dashboard_variable_inventory_command.py`                 | shared JSON, summary, and Markdown inventory output                               |
| `sensors/thingsboard/test_dashboard_thingsboard_inventory_reporting.py`          | redacted variable summaries and Markdown rendering                                |
| `sensors/dashboard/thingsboard/test_thingsboard_grouped_dashboard_helpers.py`    | grouped layout positions, template payloads, and soil widget groups               |
| `sensors/thingsboard/test_dashboard_import_direction.py`                         | no ThingsBoard module imports a dashboard module                                  |
| `sensors/reconciliation/test_import_direction.py`                                | no sensor-store reconciliation module imports the ChirpStack package              |
| `sensors/thingsboard/test_chirpstack_import_direction.py`                        | no ThingsBoard module outside `diagnostics/` imports the ChirpStack package       |
| `sensors/chirpstack/test_milesight_import_direction.py`                          | no shared ChirpStack module imports `milesight/`                                  |
| `sensors/thingsboard/test_dashboard_http_transport.py`                           | shared GET/POST opening, decoding, and response evidence                          |
| `common/values/test_numeric_values.py`                                           | finite/count/percentage values, limits, and direct owners                         |
| `sensors/chirpstack/milesight/history/test_probe_history.py`                     | confirmed and range-limited history probing                                       |
| `sensors/chirpstack/test_history_recovery.py`                                    | shared UTC, authenticated RPC, device, history contracts                          |
| `storage/scripts/mac_watchdog/test_watchdog_compose.py`                          | receipt, QoS, backlog, broker, and snapshot checks                                |
| `storage/scripts/mac_watchdog/test_watchdog_checks.py`                           | restart, disk, and Nextcloud audits                                               |
| `storage/scripts/mac_watchdog/test_watchdog_state.py`                            | upload deadlines, backup receipts, and checksum audits                            |
| `storage/scripts/mac_watchdog/test_watchdog_runtime.py`                          | watchdog command, heartbeat, and LaunchAgent contracts                            |
| `sensors/chirpstack/integrations/test_influx_token_sync.py`                      | integration command, policy, mutation, and rollback                               |
| `sensors/chirpstack/milesight/dr2_pilot/test_dr2_pilot.py`                       | DR2 profile, rollback, and ADR plugin contracts                                   |
| `sensors/chirpstack/test_concurrent_targets.py`                                  | shared concurrent fleet result collection                                         |
| `sensors/chirpstack/test_retained_uplinks.py`                                    | shared retained-uplink selection and ordering                                     |
| `sensors/chirpstack/milesight/test_reliability.py`                               | fleet, feature payload, and confirmed rollout contracts                           |
| `sensors/chirpstack/milesight/test_reconciliation_proofs.py`                     | persisted ChirpStack reconciliation artifacts                                     |
| `sensors/chirpstack/milesight/status/test_em500_co2_status_probe.py`             | EM500 status readback, resume, and event correlation                              |
| `sensors/chirpstack/milesight/dr2_pilot/test_em500_co2_rf_audit.py`              | EM500 RF-loss window and DR2 extension audits                                     |
| `sensors/chirpstack/milesight/history/test_em500_co2_local_history.py`           | EM500 local history integrity, matching, and resume                               |
| `sensors/chirpstack/milesight/test_em500_co2_reconciliation_proofs.py`           | persisted EM500 and fleet reconciliation artifacts                                |
| `sensors/chirpstack/test_apogee_uv_codec.py`                                     | UV sink sources, shared uplinks, correlation boundaries                           |
| `sensors/thingsboard/apogee_uv/test_backfill.py`                                 | direct UV records, sources, and replay runtime                                    |
| `sensors/thingsboard/weather_gov/test_observation_sync.py`                       | collector composition and RFC3339 owner boundaries                                |
| `sensors/thingsboard/weather_gov/test_provisioning.py`                           | KSTS profile, device, backfill, and CLI ownership                                 |
| `sensors/thingsboard/weather_gov/test_sync_deployment.py`                        | collector manifest, staging, and importability                                    |
| `sensors/purpleair/test_collection.py`                                           | shared value/time validation and sink normalization                               |
| `sensors/purpleair/provisioning/test_provisioning.py`                            | PurpleAir env, Influx lifecycle, and sink boundaries                              |
| `sensors/purpleair/test_deployment.py`                                           | Secret collector and shared JSON/time import closure                              |
| `sensors/purpleair/historical/test_backfill.py`                                  | direct atomic evidence, cache, and replay owners                                  |
| `sensors/dashboard/purpleair/test_dashboard.py`                                  | public dashboard generation and visibility lifecycle                              |
| `sensors/purpleair/atmos41/test_comparison.py`                                   | direct series, metrics, and siting-report owners                                  |
| `sensors/thingsboard/test_reference_device.py`                                   | shared reference-device lifecycle behavior                                        |
| `sensors/thingsboard/test_device_telemetry.py`                                   | device-token adapter and shared transport contract                                |
| `sensors/thingsboard/test_telemetry_batches.py`                                  | shared batching and authenticated write transport                                 |
| `sensors/dashboard/thingsboard/test_thingsboard_dashboard_readers.py`            | reader/template/payload/shell owner boundaries                                    |
| `sensors/dashboard/thingsboard/test_thingsboard_dashboard_command.py`            | shared mutation CLI, errors, and output dispatch                                  |
| `sensors/dashboard/thingsboard/test_thingsboard_dashboard_reconciliation.py`     | shared checked-in dashboard save lifecycle                                        |
| `sensors/thingsboard/test_variable_inventory.py`                                 | complete redacted dashboard-variable inventories                                  |
| `sensors/thingsboard/rule_chains/test_scripts.py`                                | typed script loading, test transport, and result contract                         |
| `sensors/thingsboard/rule_chains/test_command.py`                                | complete command auth, CLI, test, and status dispatch                             |
| `sensors/thingsboard/rule_chains/test_reconciliation.py`                         | command-owned snapshot-protected mutation lifecycle                               |
| `sensors/thingsboard/rule_chains/test_sensor_sanitizer.py`                       | sanitizer transform and direct graph-plan owner                                   |
| `k8s/monitoring/test_thingsboard_influxdb_monitoring.py`                         | reliability scrape and alert thresholds                                           |
| `sensors/thingsboard/upgrade_backup/test_backup.py`                              | upgrade-backup policy, transport, and helper guards                               |
| `sensors/thingsboard/test_wal_archive.py`                                        | WAL archive settings, credential copy, and archive failure alert                  |
| `sensors/thingsboard/test_public_transport_contract.py`                          | fail-closed native public-port cutover audit                                      |
| `sensors/thingsboard/kafka/test_topic_durability.py`                             | Kafka plan, Kubernetes, and rollback-owner guards                                 |
| `sensors/thingsboard/test_telemetry_reads.py`                                    | direct snapshot and windowed read ownership                                       |
| `sensors/dashboard/thingsboard/weather_station/test_chart_specs.py`              | immutable chart specification and owner boundaries                                |
| `sensors/dashboard/thingsboard/weather_station/test_chart_policy.py`             | exported widget mutation policy and composition                                   |
| `sensors/thingsboard/gdd/test_hybrid.py`                                         | direct GDD policy, record, and read owner boundaries                              |
| `sensors/dashboard/thingsboard/gdd/test_dashboard_series.py`                     | shared GDD data-key and chart-series policy                                       |
| `sensors/dashboard/thingsboard/gdd/test_multi_year_widget.py`                    | direct GDD series, template, controller, widget                                   |
| `sensors/dashboard/thingsboard/gdd/test_growing_degree_days_dashboard.py`        | direct GDD widget, layout, and artifact parity                                    |
| `sensors/thingsboard/gdd/test_block.py`                                          | block GDD math, plan, reporting, and materialization                              |
| `sensors/dashboard/thingsboard/gdd/test_block_dashboard.py`                      | direct block GDD overview/detail and artifact parity                              |
| `sensors/dashboard/thingsboard/soil/test_generate_sensors_by_block_dashboard.py` | soil widget/layout owners and artifact parity                                     |
| `gis/sensor_sheet/test_device_block_map_collection.py`                           | device-block-map payload collection output                                        |
| `gis/sensor_sheet/test_device_block_map_resolution.py`                           | device-block-map record resolution helpers                                        |
| `gis/sensor_sheet/test_device_block_map_wrappers.py`                             | device-block-map direct text-owner alignment                                      |
| `dev/checks/test_validation_gates.py`                                            | tracked-file parser and lint-gate ownership                                       |
| `sensors/thingsboard/test_sync_thingsboard_device_blocks.py`                     | complete block-sync admission, preview, and authenticated execution               |
| `sensors/thingsboard/test_device_owners.py`                                      | direct query, indexed snapshot, and inventory owners                              |
| `sensors/replay/fleet/test_backfill.py`                                          | shared fleet discovery, execution, and owner boundaries                           |
| `sensors/replay/fleet/test_planning.py`                                          | packet, source, time, point, and line policy                                      |
| `sensors/replay/dragino_numeric/test_rebuild_history.py`                         | artifact assembly, cleanup, and mutation guards                                   |
| `gis/ugcs/test_extract_route_boundaries.py`                                      | UgCS route-boundary KML extraction and shared mutation                            |
| `gis/ugcs/test_route_sources.py`                                                 | UgCS source loading and shared S3 transport boundary                              |
| `gis/ugcs/test_extract_route_summaries.py`                                       | segment values, aggregation, and CSV export flow                                  |
| `gis/ugcs/test_module_boundaries.py`                                             | route, CLI, and shared KML mutation ownership                                     |
| `gis/common/test_gis_common_import_direction.py`                                 | `gis/common/` imports no GIS command, KMZ, ingestion, or sensor package           |
| `map/frontend/test_deployment.py`                                                | frontend build, proxy, and release deployment                                     |
| `map/frontend/test_field_capture.py`                                             | workspace, Scout lifecycle, API owner, auth bounds                                |
| `map/field_capture/test_configuration.py`                                        | direct HTTP owners, auth, and settings boundaries                                 |
| `map/field_capture/test_media_upload_pipeline.py`                                | photo jobs, S3 keys, and upload authorization                                     |
| `map/field_capture/test_media_workflows.py`                                      | Scout browsing, visibility, routes, and playback                                  |
| `map/field_capture/stt/test_audio.py`                                            | direct STT admission and media preparation owner                                  |
| `map/field_capture/persistence/test_record_owners.py`                            | capture, Scout/media-job projection, record owners                                |
| `common/postgres/test_json_adapter.py`                                           | shared psycopg JSON adapter ownership                                             |
| `common/postgres/test_runtime.py`                                                | shared connection, reconnection, and migration lifecycle                          |
| `ingestion/sensors/test_contracts.py`                                            | settings, uplink normalization, event projections                                 |
| `ingestion/sensors/test_api.py`                                                  | fail-closed writes, liveness, watchdog heartbeats                                 |
| `ingestion/sensors/test_repository.py`                                           | schema, connection policy, retries, and writers                                   |
| `ingestion/sensors/test_influx.py`                                               | Influx history reads, backfill windows and merging                                |
| `ingestion/sensors/test_deployment.py`                                           | Kubernetes deployment and integration sync                                        |
| `sensors/chirpstack/local_archive/test_contracts.py`                             | archive, delivery, and schema storage contracts                                   |
| `sensors/chirpstack/local_archive/test_mqtt.py`                                  | MQTT dispatch and durable subscriber identity                                     |
| `sensors/chirpstack/local_archive/test_replay.py`                                | replay rendering, delivery, and disabled state                                    |
| `sensors/chirpstack/local_archive/test_replay_cli.py`                            | one-shot replay with native PostgreSQL and nested batch/ledger output             |
| `sensors/chirpstack/local_archive/test_installation.py`                          | config edits and installation runtime                                             |
| `sensors/chirpstack/local_archive/test_cutover.py`                               | database cutover, deploy, and rollout proofs                                      |
| `test_chirpstack_reconciliation_test_support.py`                                 | credential-free nested reconciliation-key assertions                              |
| `map/frontend/test_interactions.py`                                              | app-state, UI-state policy/storage, catalog owners                                |
| `map/frontend/test_catalog.py`                                                   | public raster catalog, reference layers, labels, and pagination                   |
| `map/scripts/test_static_geojson_exporters.py`                                   | compact GeoJSON collection and persistence contracts                              |
| `ingestion/catalog/test_boundaries.py`                                           | catalog composition and persistence boundaries                                    |
| `ingestion/catalog/test_contracts.py`                                            | dataset, note, and storage-prefix contracts                                       |
| `ingestion/catalog/local/test_store.py`                                          | composed local persistence, STAC, and search                                      |
| `ingestion/workflows/test_pipeline_states.py`                                    | dataset transitions, timestamps, STAC, and audit order                            |
| `ingestion/commands/test_catalog_cli.py`                                         | catalog commands and live-loader options                                          |
| `ingestion/commands/test_cli_owners.py`                                          | shared report parser, dispatch, and registry ownership                            |
| `ingestion/media/test_media_inspection_options.py`                               | shared report inspection CLI and config ownership                                 |
| `ingestion/media/gps_evidence/test_embedded_exiftool.py`                         | local acquisition CSV GPS and altitude normalization                              |
| `ingestion/media/test_i360_metadata_attachment.py`                               | I360 attachment, shared digest, integrity, and round trips                        |
| `vision/yolo26_shim/test_yolo26_cvat_shim.py`                                    | YOLO26 contract, shared digest, and runtime validation                            |
| `ingestion/media/test_i360_stitch_jobs.py`                                       | I360 shared transfer-stage and processor-script contracts                         |
| `ingestion/odm/direct/test_batch_jobs.py`                                        | direct ODM processor resources and recovery dispatch                              |
| `ingestion/odm/direct/test_transfer_jobs.py`                                     | direct ODM source selection and download execution                                |
| `ingestion/kubernetes/test_kubernetes_job_owners.py`                             | shared Kubernetes identity, manifest, and rclone owners                           |
| `ingestion/odm/direct/test_fullres_cog_jobs.py`                                  | COG Job, shared upload-profile, and S3 URI contracts                              |
| `map/scripts/test_i360_media_sdk_image_build.py`                                 | I360 SDK image and shared dependency packaging                                    |
| `ingestion/media/extractor/test_outputs.py`                                      | extractor object, attachment, and summary owners                                  |
| `ingestion/storage/test_s3_media_objects.py`                                     | generic S3 object and lister contracts                                            |
| `ingestion/catalog/live/test_schema.py`                                          | immutable DDL plan and its cursor execution                                       |
| `ingestion/catalog/live/test_catalog.py`                                         | live kind-selected spatial and PostGIS/pgSTAC contracts                           |
| `ingestion/catalog/test_live_catalog_sources.py`                                 | live boundary and sensor source-record adapters                                   |
| `ingestion/workflows/test_stac_dataset_metadata.py`                              | complete registration metadata and job grouping                                   |
| `ingestion/workflows/test_stac_registrar.py`                                     | report-set catalog registration and skip behavior                                 |
| `ingestion/catalog/stac/test_items.py`                                           | collection ownership and browser-loadable items                                   |
| `ingestion/spatial/footprints/test_boundary_fit.py`                              | capture, record, and fit geometry owner boundaries                                |
| `ingestion/spatial/capture/test_route_boundaries.py`                             | boundary-label and capture-policy owners                                          |
| `ingestion/spatial/assignment/test_block_assignment.py`                          | point majority, multi-block review, nearest blocks                                |
| `ingestion/spatial/assignment/test_routes.py`                                    | route eligibility and competing field identity                                    |
| `ingestion/spatial/assignment/test_footprints.py`                                | footprint containment, coverage, and point identity                               |
| `ingestion/spatial/assignment/test_outliers.py`                                  | launch/landing tails and assignment effects                                       |
| `ingestion/spatial/assignment/test_owners.py`                                    | direct assignment API and record-owner boundaries                                 |
| `ingestion/catalog/live/test_spatial_boundary_source.py`                         | direct typed PostGIS runtime and KMZ exclusion                                    |
| `ingestion/spatial/test_spatial_kml.py`                                          | shared KML/KMZ parsing and boundary-loading contracts                             |
| `ingestion/intake/split_candidates/test_analysis.py`                             | private split-point matching, policy analysis, and complete candidate owner       |
| `ingestion/contracts/test_split_candidate_policy.py`                             | split threshold and context filtering policy                                      |
| `ingestion/intake/split_candidates/test_report.py`                               | split sections, overlap, and containment policy                                   |
| `ingestion/intake/split_candidates/test_routes.py`                               | split route eligibility and field precedence                                      |
| `ingestion/sorting/test_sorted_split_candidate_plan.py`                          | complete split plans with private media assignment and ordered route-safety gates |
| `ingestion/catalog/test_sorted_datasets.py`                                      | sorted-media metadata and registration flows                                      |
| `ingestion/odm/sorted/`                                                          | direct planning, products, physical sources, and RTK evidence                     |
| `test_odm_import_direction.py`                                                   | no sorting or workflow module imports the ODM pipeline                            |
| `test_dagster_import_direction.py`                                               | no ingestion package outside `ingestion/dagster/` imports a Dagster module        |
| `test_leaf_package_import_direction.py`                                          | `ingestion/contracts/` and `ingestion/gps/` import no other ingestion package     |
| `ingestion/test_package_direction.py`                                            | each listed provider package, such as `media/`, never imports its user package    |
| `ingestion/catalog/test_package_direction.py`                                    | `live/` and `local/` stay apart, and only `catalog_backends.py` picks one         |
| `ingestion/odm/test_package_direction.py`                                        | `survey/`, `direct/`, and `sorted/` import only lower ODM layers                  |
| `ingestion/sorting/metadata_report/test_report.py`                               | report assembly, extraction, CLI, and preview flows                               |
| `ingestion/sorting/metadata_report/test_owners.py`                               | direct report owners and S3 text transport                                        |
| `ingestion/sorting/metadata_report/test_inventory.py`                            | sorted S3 inventory filters and fan-out ownership                                 |
| `ingestion/sorting/set_validation/test_duplicate_lineage.py`                     | shared filenames and duplicate-lineage classification                             |
| `ingestion/storage/test_sorted_scan.py`                                          | scan contracts, S3 execution, and path parsing                                    |
| `ingestion/sorting/mismatch/test_corrections.py`                                 | shared listing, ownership, and execution safety                                   |
| `ingestion/sorting/mismatch/test_preflight.py`                                   | backup order, dry runs, and failure evidence                                      |
| `ingestion/sorting/mismatch/test_planning.py`                                    | destination, split, and lineage-marker planning                                   |
| `ingestion/sorting/approval/test_approval.py`                                    | approval selection, planning, workflow, and owners                                |
| `ingestion/intake/unsorted/test_intake.py`                                       | direct options, orchestration, and CLI boundaries                                 |
| `ingestion/intake/unsorted/test_cache.py`                                        | optional local and S3 per-set report caching                                      |
| `ingestion/intake/unsorted/test_metadata.py`                                     | file contracts, roles, and source classification                                  |
| `ingestion/intake/unsorted/test_grouping.py`                                     | source grouping and relative-parent ownership                                     |
| `ingestion/intake/test_source_grouping_policy.py`                                | typed sorted/unsorted group-identity ownership                                    |
| `ingestion/intake/unsorted/test_paths.py`                                        | source identity and set-listing path contracts                                    |
| `ingestion/intake/unsorted/test_set_record_owners.py`                            | direct set-record owner surfaces                                                  |
| `ingestion/dagster/upload_watcher/test_upload_watcher.py`                        | watcher settings, shared text, state, and scaling                                 |
| `storage/scripts/preupload/test_preupload_reconcile_sorted_plan.py`              | sorted-prefix report input, inventory, planning, and plan audit                   |
| `storage/scripts/preupload/test_preupload_reconcile_reports.py`                  | report retrieval, URI normalization, and owners                                   |
| `storage/scripts/preupload/test_preupload_reconcile_unsorted.py`                 | processed-unsorted typed planning and execution                                   |
| `storage/scripts/preupload/test_preupload_reconcile_sorted.py`                   | sorted-prefix local reconciliation                                                |
| `storage/scripts/preupload/test_preupload_reconcile_cli.py`                      | required report handling, defaults, and package entrypoints                       |
| `storage/scripts/nightly_upload/test_nightly_upload_payload.py`                  | offline payload, wheel integrity, private state, and durable claims               |
| `storage/scripts/locks/test_s3_operation_lock.py`                                | queued lease policy and direct S3 store ownership                                 |
| `storage/scripts/s3_mount/test_s3_mount_rclone.py`                               | direct rclone runtime and mount-mode boundaries                                   |
| `common/io/test_json_helpers_decoding.py`                                        | strict/tolerant JSON value decoding and validation                                |
| `common/io/test_json_helpers_files.py`                                           | JSON loading, canonical writing, and atomic replacement                           |
| `common/io/test_json_helpers_reporting.py`                                       | report emission and the JSON report-command lifecycle                             |
| `common/io/test_json_helper_adoption.py`                                         | repository consumers staying on the shared JSON owners                            |
| `common/values/test_summary_values.py`                                           | shared count summaries, labels, and retired local owners                          |
| `common/values/test_text_values.py`                                              | optional/report text, IDs, Markdown, and direct owners                            |
| `common/values/test_time_helpers.py`                                             | shared Z/offset UTC, Unix rendering, and timestamp parsing                        |
| `ingestion/storage/test_s3_cli.py`                                               | shared S3 CLI execution, pagination, and command recording                        |
| `ingestion/storage/test_report_artifacts.py`                                     | local and S3 report artifact persistence, transport, and retry policy             |
| `ingestion/workflows/test_publish_service.py`                                    | report-driven dataset publish selection and transitions                           |
| `common/s3/test_object_metadata.py`                                              | shared S3 ETag and placeholder metadata ownership                                 |
| `common/s3/test_uri.py`                                                          | canonical S3 URI handling and ownership guards                                    |
| `common/s3/test_client.py`                                                       | shared typed boto3 client construction                                            |
| `storage/recovery/protection/test_archive_pair_retention.py`                     | shared archive and receipt pair retention and Central exact-version deletes       |
| `storage/recovery/test_s3_exact_version.py`                                      | shared exact-version readbacks and the owner-only ACL rule                        |
| `storage/recovery/test_central_s3_redirects.py`                                  | shared Central S3 redirect checks for the recovery commands                       |
| `storage/scripts/preupload/test_local_files.py`                                  | shared storage-local filesystem mechanics                                         |
| `storage/windows/test_storage_mounts.py`                                         | executable PowerShell mount behavior and failures                                 |
| `ingestion/gps/test_altitude_metadata.py`                                        | shared file/set GPS and altitude summary ownership                                |
| `ingestion/media/gps_evidence/test_sidecar.py`                                   | GPS sidecar points and metadata summaries                                         |
| `ingestion/media/gps_evidence/test_sidecar_altitude.py`                          | sidecar altitude format parsing                                                   |
| `ingestion/intake/unsorted/test_embedded_gps.py`                                 | extraction coordination and record projection                                     |
| `ingestion/intake/unsorted/test_embedded_gps_cache.py`                           | cache identity and direct S3 transport                                            |
| `ingestion/intake/unsorted/test_report.py`                                       | unsorted-intake reports and review routing                                        |
| `ingestion/review/table/test_boundaries.py`                                      | review-table row summaries and owner boundaries                                   |
| `ingestion/review/table/test_rendering.py`                                       | complete artifact Markdown, route summaries, and compact previews                 |
| `ingestion/review/table/test_split_policy.py`                                    | split-row expansion and suppression policy                                        |
| `ingestion/review/table/test_artifacts.py`                                       | review-table artifact writes and decisions                                        |
| `ingestion/review/test_decisions.py`                                             | direct form and editable-sheet decision policy                                    |
| `ingestion/review/actions/test_workflow.py`                                      | candidate mutation, artifacts, and workflow guards                                |
| `ingestion/review/actions/test_copy_report.py`                                   | approved-copy payload and request/report boundaries                               |
| `ingestion/review/actions/test_s3_execution.py`                                  | direct copy/delete and rollback request behavior                                  |
| `ingestion/review/actions/test_s3_transport.py`                                  | bounded config and source transport contracts                                     |
| `ingestion/odm/direct/test_batch_lifecycle.py`                                   | approval, download, and processing advancement                                    |
| `ingestion/odm/direct/test_batch_retries.py`                                     | publication and operator-selected retry behavior                                  |
| `ingestion/odm/direct/test_retry_policy.py`                                      | shared opening checks and audit names for direct ODM operator actions             |
| `ingestion/odm/direct/test_batch_boundaries.py`                                  | runner, Kubernetes observation, and publication ownership                         |
| `map/field_capture/test_environment_contract.py`                                 | shared environment readers and retired map facade                                 |
| `ingestion/dagster/test_module_surfaces.py`                                      | direct job, schedule, and preview owner boundaries                                |
| `ingestion/dagster/test_definitions.py`                                          | assembled jobs, schedules, sensors, and assets                                    |
| `ingestion/dagster/reports/test_artifacts.py`                                    | file-backed artifacts and direct preview behavior                                 |
| `ingestion/dagster/test_image_contract.py`                                       | dependency pins, isolated discovery, and immutable image payloads                 |
| `ingestion/dagster/test_pod_contract.py`                                         | service storage, worker settings, placement, and RBAC                             |
| `ingestion/dagster/config/test_config_defaults.py`                               | direct workflow defaults and environment boundaries                               |
| `ingestion/dagster/config/test_schema.py`                                        | schema and shared runtime-config precedence                                       |
| `ingestion/dagster/config/test_step_run_config.py`                               | sorted/unsorted fan-out and step-pod settings                                     |
| `ingestion/dagster/reports/test_parallel_report_sets.py`                         | shared per-set mapping and partial-report persistence                             |
| `ingestion/dagster/config/test_job_run_config.py`                                | validation and smoke job run-config defaults                                      |
| `ingestion/dagster/production/test_surfaces.py`                                  | direct workflow and result-owner boundaries                                       |
| `ingestion/dagster/production/test_pipeline.py`                                  | production wiring, run-config, and guidance                                       |
| `ingestion/dagster/production/test_payloads.py`                                  | effectful production and smoke payload execution                                  |
| `ingestion/sorter/reports/test_failures.py`                                      | sorter failure records and retry continuation                                     |
| `ingestion/sorter/reports/test_helpers.py`                                       | direct report helper ownership and policy                                         |
| `ingestion/sorter/reports/test_paths.py`                                         | report path/date resolution and cache helpers                                     |
| `ingestion/sorter/reports/test_records.py`                                       | composed sorter set-report record behavior                                        |
| `ingestion/sorter/reports/test_plaintext.py`                                     | sorter report line rendering helpers                                              |
| `ingestion/sorter/test_runtime.py`                                               | sorter CLI and S3 runtime integration                                             |
| `ingestion/sorter/test_dji_capture_keys.py`                                      | DJI capture-key owner and map boundary                                            |
| `ingestion/sorter/scan/test_discovery_sources.py`                                | direct local/S3 traversal and set-routing ownership                               |
| `ingestion/sorter/scan/test_discovery_i360.py`                                   | direct I360 capture and LRV discovery ownership                                   |
| `ingestion/sorter/scan/test_inventory_reports.py`                                | inventory mtime, snapshot, and diff ownership                                     |
| `ingestion/sorter/test_sort_unsorted_launch_scripts.py`                          | sort-unsorted CronJob launcher regressions                                        |
| `ingestion/scripts/test_sort_unsorted_trigger_launch.py`                         | sort-unsorted manual Job trigger regressions                                      |
| `splat/scripts/test_common_sh_helpers.py`                                        | direct kubectl, Secret, storage, and RBAC owners                                  |
| `test_kubernetes_shell_library_ownership.py`                                     | render and Job-lifecycle owners, and shared libraries without `splat/` paths      |
| `splat/test_run_verification.py`                                                 | direct run transport/stage policy and log snapshots                               |
| `splat/images/test_colmap_helper_ownership.py`                                   | COLMAP acquisition/preflight/reconstruction/output                                |
| `splat/images/test_colmap_reconstruction_helpers.py`                             | preset decoding and reconstruction phase order                                    |
| `splat/scripts/test_nerfstudio_helper_ownership.py`                              | five direct Nerfstudio runtime-owner boundaries                                   |
| `splat/images/test_nerfstudio_helpers_entrypoints.py`                            | direct Nerfstudio command-entrypoint behavior                                     |
| `splat/images/test_nerfstudio_dataset_helpers.py`                                | training-input and processed-dataset behavior                                     |
| `splat/images/test_nerfstudio_checkpoint_args.py`                                | direct Nerfstudio checkpoint-flag selection                                       |
| `splat/scripts/test_run_nerfstudio_standalone_assets.py`                         | standalone direct-helper asset loading                                            |
| `splat/test_checkpoint_scheduler.py`                                             | shared scheduler and direct output-owner boundary                                 |
| `splat/test_s3_upload.py`                                                        | shared transport and direct stage-output policy                                   |
| `splat/scripts/test_submit_scene_execution.py`                                   | direct scene submission lifecycle owners and order                                |
| `splat/scripts/test_scene_gpu_preflight.py`                                      | preflight manifest/execution owners and valid YAML                                |
| `k8s/images/test_k8s_image_build_common.py`                                      | image context, manifest, and sequencing owners                                    |
| `k8s/images/test_image_registry_digest.py`                                       | builder digest lookup arguments and result passthrough                            |
| `k8s/images/test_gitlab_registry.py`                                             | registry credentials, token exchange, manifest digest, and digest command         |
| `vision/scripts/test_cvat_seed_task_client.py`                                   | typed CVAT seed lifecycle and lazy source owner                                   |
| `vision/scripts/test_cvat_import_worker_autoscaler.py`                           | queue-aware CVAT import worker scaling                                            |
| `vision/scripts/test_cvat_seed_sources.py`                                       | I360 seed frame Job and the two seed-task creators                                |
| `vision/scripts/test_cvat_operator_scripts.py`                                   | CVAT deploy, check, image-build, and CLI operator scripts                         |
| `k8s/failure_logging/test_failure_log_upload.py`                                 | upload transport, settings, and failure-log owner boundaries                      |
| `k8s/failure_logging/test_failure_capture.py`                                    | workload and Job capture of resources, dependents, and Pods                       |
| `k8s/failure_logging/test_failure_bundle_artifacts.py`                           | log text, Pod logs, and init-container logs in the bundle                         |
| `k8s/failure_logging/test_job_failure_logging_common.py`                         | bounded target lookup and shared shell helpers                                    |
| `k8s/jobs/test_check_job_failure_logging.py`                                     | S3 failure bundles from job inspection                                            |
| `k8s/dev/test_gitlab_registry_diagnose.py`                                       | challenge classification summary and API v4 lookup sequence                       |
| `k8s/jobs/test_wait_job_failure_logging.py`                                      | S3 failure bundles from shared job waiting                                        |
| `k8s/failure_logging/test_persist_k8s_failure_logs_statefulset.py`               | statefulset failure-log bundle persistence                                        |
| `k8s/failure_logging/test_run_with_python_failure_logging.py`                    | Python wrapper failure bundle and alerts                                          |
| `k8s/failure_logging/test_run_with_python_failure_logging_bounded_logs.py`       | bounded, redacted failure-log capture and its byte limit                          |
| `k8s/failure_logging/test_run_with_rclone_failure_logging.py`                    | rclone wrapper failure bundle and alerts                                          |
| `k8s/failure_logging/test_wrap_k8s_job_with_logging.py`                          | wrapper fallback, temp cleanup, bundle, and alerts                                |
| `test_failure_log_s3_test_support.py`                                            | signed-PUT fake S3 endpoint for the failure-log upload tests                      |
| `ingestion/dagster/health/test_run_pod_health_analysis.py`                       | shared freshness CLI, health, and JWT fixtures                                    |
| `ingestion/dagster/health/test_run_pod_health.py`                                | pod-health policy and shell runtime                                               |
| `ingestion/dagster/health/test_run_pod_health_auth.py`                           | authentication and stale-invocation policy                                        |
| `ingestion/dagster/health/test_run_pod_health_manifest.py`                       | Dagster health schedule, alert identity, and RBAC                                 |
| `k8s/alerting/test_send_failure_alert_transitions.py`                            | typed/file/JSON dispatch and validation pair owner                                |
| `k8s/alerting/test_send_failure_alert_contracts.py`                              | notification, state-runtime, and skip-reason ownership                            |
| `k8s/alerting/test_send_failure_alert_packaging.py`                              | package-import contract and embedded ConfigMap assets                             |
| `k8s/failure_logging/test_failure_runtime_inventory.py`                          | each failure runtime file list holds every module that its files load             |
| `k8s/alerting/test_send_failure_alert_command.py`                                | CLI suppression, recovery, and annotation state backends                          |
| `k8s/alerting/test_state_kubernetes.py`                                          | CronJob annotation alert-state API contract                                       |
| `k8s/alerting/test_smtp.py`                                                      | direct SMTP configuration and delivery owner                                      |
| `k8s/monitoring/test_prometheus_alert_email_bridge.py`                           | alert selection, transitions, recovery, and outage state                          |
| `k8s/monitoring/test_prometheus_alert_query.py`                                  | alert scope settings, scoped firing-series query, and its transport retries       |
| `k8s/monitoring/test_prometheus_alert_routing.py`                                | critical-only immediate delivery                                                  |
| `k8s/monitoring/test_prometheus_failure_targets.py`                              | owned batch-failure targets and Job-controller rejection pages                    |
| `k8s/monitoring/test_prometheus_failure_capture.py`                              | capture queue, state budget, receipts, and child-process errors                   |
| `k8s/monitoring/test_prometheus_failure_archive.py`                              | one-alert archive, completion marker, and safe error details                      |
| `k8s/monitoring/test_prometheus_alert_digest.py`                                 | digest window, history summary, Pacific text, and delivery                        |
| `k8s/monitoring/test_prometheus_alert_digest_deployment.py`                      | digest manifest, state owner, schedule, rules, and runtime assets                 |
| `k8s/alerting/test_send_digest.py`                                               | audited digest email, Slack blocks, and webhook posts                             |
| `k8s/monitoring/test_prometheus_alert_bridge_deployment.py`                      | bridge manifest, staged harness assets, and audit query                           |
| `k8s/monitoring/test_alert_delivery_audit_query.py`                              | audit sources, read-only SQL, deadlines, and JSON Lines                           |
| `sensors/chirpstack/test_archive_deadman.py`                                     | external heartbeat, SMTP state, and least privilege                               |
| `k8s/monitoring/test_ihv_cronjob_monitoring_inventory.py`                        | CronJob coverage, routing, runbooks, and checked-in rules                         |
| `k8s/monitoring/test_ihv_cronjob_monitoring_replay.py`                           | executable suspension, failure, freshness, and recovery replays                   |
| `ingestion/dagster/test_artifacts_east_copy.py`                                  | East report race, version retention, and publication guards                       |
| `k8s/monitoring/test_external_cluster_monitor.py`                                | Mac-side Prometheus and Alertmanager failure-domain checks                        |
| `common/config/test_script_environment.py`                                       | raw, normalized, and exact environment parsing ownership                          |
| `k8s/dev/test_check_k8s_resource_ratio.py`                                       | manifest policy owner and package command boundary                                |
| `dev/tools/test_python_maintainability.py`                                       | duplicate, wrapper, and module fan-in audit                                       |
| `k8s/dev/test_audit_cluster.py`                                                  | complete cluster-audit tables, timestamps, and command failures                   |
| `dev/checks/test_emoji_scan.py`                                                  | emoji scan policy and filesystem matching owner                                   |
| `dev/checks/test_check_emojis.py`                                                | emoji package-command reporting boundary                                          |
| `common/io/test_subprocess_helpers.py`                                           | shared subprocess helper behavior                                                 |
| `common/io/test_kubectl.py`                                                      | shared kubectl command line, JSON body and reply, and failure text                |
| `k8s/jobs/test_retry_k8s_job.py`                                                 | retry-Job kubectl calls, exit status, and explicit arguments                      |
| `k8s/dev/test_check_registry_access.py`                                          | registry push-Secret read and GitLab API access probe                             |

`conftest.py` adds the repo root to `sys.path` so repository tests can import package-owned
helpers without requiring an editable install.

Grouped metric dashboard regressions import the exact-position and default-grid layout owners
directly, preserve the generated layouts, and keep the removed mixed placement module absent.
Block GDD, weather-station GDD, and weather-station export suites select widgets through the
strict ID/title helpers in `thingsboard_test_support.py`, while their dashboard-specific
datasource, layout, and calculation assertions remain local. ThingsBoard transport tests use
that same support owner for queued typed-session responses and exact session/request capture,
while object/list validation and endpoint-specific expectations remain at each callsite. The
dashboard reconciliation suite also shares its recording payload preparer there while retaining
create/update inputs, save ordering, returned IDs, and orchestration assertions in each test.

The sensor-ingestion suites are likewise split by owner: contracts, the HTTP app, the
repository, InfluxDB history, and deployment. They share one canonical ChirpStack uplink and
one bound settings object through `sensor_ingestion_support.py`, so identity and connection
expectations stay in step while each file keeps its own owner-specific assertions.

The ChirpStack local-archive suites are split by the owner under test: storage contracts, MQTT
dispatch, replay, installation, and cutover each have their own file. They share one canonical
uplink event, replay item, and delivery-ledger row through
`chirpstack_local_archive_support.py`, so exact-payload and nanosecond-identity expectations
stay in step while each file keeps its own owner-specific assertions.

The split sorter reporting modules share local builders in `sorter_reporting_support.py` so the
focused files can reuse the same `MediaSet` and `FileAssignment` fixture shapes without
rebuilding them inline.

i360 embedded-table coverage imports the category/format policy and summary-row owner directly,
preserves checked-in catalog classifications, and prevents summary-level forwarding APIs.

The split dashboard probe modules import their dashboard owner modules directly so focused
coverage does not hide helper ownership behind a test-only reexport layer.

The InfluxDB probe suites are split further by the owner under test: transport and auth,
operator read-token rotation, Flux queries, bucket inventory, and variables. They share one
canonical authenticated request context and the urllib response shape through
`support/influxdb_management_support.py`, so base URL and auth-mode expectations stay in step
while each file keeps its own owner-specific assertions.

The ThingsBoard probe suites are split the same way: REST transport and login, the
dashboard-read client, inventory collection, and the command surface. Every ThingsBoard test
builds its authenticated session through `probe_session()` in `thingsboard_test_support.py`, so
the connection details a test does not care about stay out of the test body while recorded
request calls still compare the session by value. Pass `token=None` for a session with no
headers, which suits a test that replaces the transport itself.

The JSON helper suites separate what `common.io.json_helpers` does from who uses it. Decoding,
file persistence, and report emission each have their own behavior suite.
`common/io/test_json_helper_adoption.py` owns the manifests naming every first-party consumer
of a JSON responsibility and reads those files through one `repository_sources()` helper, so a
renamed or deleted module fails there instead of dropping out of coverage.

The Prometheus alert suites separate the three owners the bridge depends on: the scoped
firing-series query, the bridge that turns selected alerts into failure and recovery
transitions, and the deployed manifest with its staged harness assets. They share one
`firing_alert()` fixture from `prometheus_alert_test_support.py`, so a test that changes one
label shows exactly which label decides the outcome. Alert rule suites use
`replay_alert_rule()` from the same module. It replays one maintained rule with promtool and
explicit samples, and it fails when promtool is missing. `promtool_series()` writes one input
series name with its labels from a mapping.

The archive watchdog suites separate the owners the watchdog runs through: the checks that read
the Compose stack, the host checks, the persisted-state checks, and the command that sends
every result to the alert path. They share one watchdog configuration and one static command
runner through `support/mac_watchdog_test_support.py`, so every threshold a check reads stays
in one place.

The EM500-CO2 suites are split by the audit each one protects: the status readback probe with
its resume path, the RF-loss window with the DR2 extension audit, and local history integrity
with its matching and resume rules. Each suite imports its own audit modules directly, so a
failure names the audit that broke.

GitLab registry coverage tests the `k8s.images.gitlab_registry` client through its requests and
digest command. The probe and diagnosis suites test their operator reports, with fake registry
answers in place of the client calls.

Weather.gov regressions separate observation-page decoding, bounded history orchestration,
rolling collector composition, reference-device ownership, and Kubernetes provisioning. The
deployment suite proves every direct Python owner is staged in the mounted namespace package,
including shared JSON, numeric, and time dependencies. Repository JSON-helper coverage also
keeps the ThingsBoard report commands on one emitter while proving they retain insertion-order
stdout, artifact bytes, and existing-parent policy instead of rebuilding that lifecycle.

Milesight profile coverage imports typed contracts, ChirpStack gRPC access, reviewed single and
labeled sample-set decoder execution, and guarded transaction/CLI orchestration from their
direct owners. Boundary tests keep the synchronizer and device commands free of moved
compatibility exports.
`sensors/chirpstack/milesight/device_profiles/test_profile_rollout_evidence.py` checks retained
rollout and rollback evidence through an explicit EM500-PP case. Decoder and runtime payload
checks remain in the device suites.

Map frontend regressions are separated by deployment, private Field Capture, public-map
interaction, and catalog-rendering ownership. Each module reads its checked-in contract
directly. Catalog coverage also keeps basemap, catalog raster, GeoJSON source, reference-layer,
public Scout, dataset-metadata, and raster-rendering specifications in their direct owners
while preventing the retired mixed `mapConfig.ts` and `mapCatalogDatasets.ts` modules from
returning. There is no aggregate frontend test-support facade or mixed stack suite.

The UI-state decoder validates disclosure and raster-choice records through one local helper.
Each caller supplies its value predicate; invalid records are discarded as a whole.

Dataset selection uses one local update function for individual and group visibility and raster
rendering changes. Updates must use current state and preserve untouched dataset objects.

The account hook owns Field Capture account modes and authentication actions. The account card
keeps each mode's heading, description, and submit label in one table checked against that mode
type. Presentation changes must preserve the form controls and authentication lifecycle.

Field Capture configuration coverage composes the capture, Scout, public-media, and
authenticated-media route registrars directly, verifies the complete stable URL/authentication
contract, and keeps the retired mixed `api_routes` and `api_media_routes` modules absent. Each
registrar imports the shared HTTP response contract without re-exporting another route owner.
The playback boundary tests its shared success response plus non-enumerating 404 and incomplete
upload 409 mappings directly. The media-workflow boundary also requires both private and public
Scout browsers to use the direct shared filter/list/media presentation owner while keeping
authenticated and unauthenticated request orchestration outside it. Owner-scoped private/public
behavior uses deterministic module-level repository and presigner doubles, while
backend/frontend source ownership is asserted separately from photo-job completion, S3 key
signing, and upload-parent authorization.

Direct-ODM batch-runner regressions are separated by lifecycle, publication/operator retry, and
owner-boundary coverage. Their focused `direct_odm_batch_runner_test_support.py` owner provides
only the shared Kubernetes API double and ready-report builder. A boundary regression keeps the
retired mixed suite absent, verifies that processing and publication states stay with their
direct owners through the shared typed transition contract, and keeps every focused module
below 500 lines.

Metric-dashboard generation runs soil, matric, and CO2 as independent pytest cases, with fresh
input payloads for each case. The suite retains layout, datasource, key, and label assertions.

ThingsBoard dashboard readers tolerate missing existing-layout data, while generated-dashboard
template extractors require complete widget, layout, datasource, and data-key payloads. Their
focused regression imports the direct reader, template, datasource-payload, widget-shell, and
export owners. It verifies the shared successful command adapter and prevents cross-ownership
exports or retired aggregate helpers from returning.

Dashboard import regressions exercise pure create/update payload policy, authenticated
dashboard endpoint operations, and checked-in export reconciliation through their direct
owners. Boundary coverage keeps create-by-title and rename-by-current-title policy in their
commands without re-exporting the shared owners as an aggregate facade.

Device-block sync regressions exercise target selection and typed update planning separately
from ordered authenticated mutation. Boundary coverage keeps HTTP transport and the retired
command-level write helpers out of the CLI composition root.

ATMOS replay and hybrid-GDD regressions exercise the authenticated historical-window owner
directly. Boundary checks keep chunk planning, query construction, and row normalization out of
the replay and GDD domain modules while preserving their checkpoint and source-selection
contracts. Inventory and GIS regressions exercise the separate key/latest-value snapshot owner.
Temperature-correction regressions exercise pure snapshot planning and authenticated write
execution independently, and source-absence coverage prevents retired mixed owners from
returning.

Kubernetes resource-ratio regressions import manifest discovery and policy from their direct
owner. They also keep the package command limited to argument/output composition and require
the Make target and staged-manifest hook to invoke that import-safe command.

Splat runtime upload regressions exercise the shared S3 destination, endpoint, retry, failure,
and timing policy directly. Stage-level assertions keep COLMAP and Nerfstudio responsible for
their distinct artifact trees without duplicating transport mechanics.

Splat run-verification regressions keep read-only Kubernetes transport and stage marker policy
in disjoint owners, exercise public CLI composition, and prove each selected Job uses one
combined status query and one immutable log snapshot while preserving per-marker failure
counts.

GPU-preflight regressions keep node/manifest rendering separate from Kubernetes execution,
prevent the retired mixed helper from returning, parse the combined multi-selector,
pull-secret, and failed-node-affinity manifest, and require one combined status query per poll.

Splat manifest-helper regressions keep placeholder and Kaniko text rendering separate from
ConfigMap, apply, delete, and Job-wait lifecycle. They prevent the retired mixed helper from
returning and require render-only builders to avoid loading the cluster-mutation owner.

Coder shell regressions keep exact-key ignored-file access and command checks separate from
wildcard admission and bounded PostgreSQL, rollout, and public-health readiness policy. They
also require deployment and verification entrypoints to consume only their direct owners.

COLMAP helper regressions keep image acquisition/preflight and output persistence in disjoint
direct owners, prevent the removed aggregate helper from returning, and require the runner,
container, local archive, and in-cluster build context to stage both owners. The reconstruction
helper tests run bash from `PATH` and need bash 4.4 or later, as in the COLMAP image. macOS
`/bin/bash` is 3.2, so install a newer bash, for example with `brew install bash`. Each test
shell stops after 60 seconds.

The metric-dashboard generator test also checks its three direct grouped-layout owners: source
reading tolerates optional existing exports, ordering preserves matched layout sequence before
canonical fallback, and placement reuses valid coordinates before stacking unmatched groups. It
guards the absence of the former mixed layout-position module.

Map catalog regressions are separated by module ownership boundaries, dataset/note contracts,
local persistence/STAC/search, and CLI workflows. The boundary suite keeps the retired mixed
catalog regression absent and every focused replacement below 500 lines without introducing an
aggregate test-support facade. It also requires the catalog, intake, and derivative parser
registries to cover the same 19 commands exactly once as the phased dispatch registries, and
keeps the retired mixed report-command module absent.

Local and live catalog boundary coverage also keeps dataset and related-record queries separate
from their audited write owners, with the former mixed backend modules and compatibility
properties absent. Live related-record tests keep asset/product SQL and parameters behind one
kind-selected transaction policy and guard the retired private write paths from returning.

Live-catalog regressions keep PostGIS/pgSTAC store and SQL behavior, kind-selected
boundary/sensor upserts, source-record adaptation, live-loader CLI options, and
browser-loadable STAC serialization in their direct owner suites. The boundary regression keeps
the retired mixed live-catalog suite absent and every focused replacement below 500 lines
without an aggregate test-support facade. The map-wide Postgres JSON suite owns the shared
psycopg driver contract once. Field Capture and live-catalog suites no longer repeat identical
adapter tests. Field Capture and the map Postgres runtime also share fake psycopg module
installation, ordered connection sequencing, exact keyword capture, and UUID-registration
recording through `postgres_test_support.py`. Their service-specific lifecycle assertions stay
in the owning suites.

Unsorted-intake regressions keep public listing, report orchestration, and CLI behavior in the
top-level workflow suite. Path grouping, source classification, and optional per-set caching
now have focused modules, while set-record boundaries, I360 grouping policy, and Dagster
previews live with their established direct-owner suites. All focused files remain below 500
lines without a new aggregate test-support facade. Existing grouping, watcher, scalar, and
review-action tests also enforce the shared path, strict string, and operation-limit owners. No
duplicate helper scenarios were added.

Map-ingestion dataset and operator-note contracts remain separate direct owners. Catalog and
STAC validation use `dataset_contracts.py`, source labels use `source_normalization.py`, review
decisions use `dataset_review_policy.py`, observation validation uses `note_contracts.py`, and
`contract_validation.py` owns their shared required-field, enum, and timestamp checks while
`validation.py` contains the common error and clock primitives. Focused contract coverage
guards those exports and the absence of the former mixed contract module.

I360 capture discovery owns canonical video keys, capture-level LRV proxy naming, and preferred
one-video set construction. The Mini/drone/generic source owner retains shared media suffixes
and non-I360 set construction. Focused coverage checks both direct behavior and the absence of
I360 exports from that generic owner.

Pre-upload reconciliation regressions are separated by report retrieval, processed-unsorted
report planning, processed-unsorted local execution, sorted-prefix reconciliation, and
CLI/runtime integration. The CLI suite only asserts orchestration and installed-agent wiring.
Direct owners retain their own planning, move, and fetch contracts without test-only
compatibility imports.

Map-ingestion Dagster regressions are separated by module surface, optional-definition
assembly, generic artifact dispatch, direct S3 artifact transport, direct materialization
preview behavior, Kubernetes runtime, production pipeline wiring, and payload execution
ownership. Media-report, registration, and validation preview exports are guarded on their
focused owners with the retired mixed aggregate absent. Definition and run-config suites share
optional-definition loading plus run-config op-name and op-config access through
`map_ingestion_dagster_test_support.py`, so assertions focus on behavior instead of nested
Dagster config dictionary plumbing. Tests that read the Dagster Kubernetes manifest use the
same module to get its resources by kind and name, and to parse the `dagster.yaml` settings of
the instance ConfigMap. Production surface tests also keep effectful standalone stage execution
separate from pure typed final-result shaping and require the retired mixed pipeline-results
module to remain absent. The health analyzer and shell-runtime suites share compact unsigned
projected-service-account tokens through `jwt_test_support.py` without sharing their policy or
subprocess scenarios.

The shell-script regression modules share generic executable command doubles and shell
subprocess helpers in `shell_script_test_support.py`. Failure-logging regressions keep their
wrapped-command alert expectations, logged-command harnesses, fake command `PATH` setup, and
fake SMTP alert harness in `failure_logging_test_support.py`. Python failure-alert transitions
share an isolated in-memory state store, a recording environment factory, and the audited SMTP
environment in `alerting_test_support.py`, while each test retains its expected workload
identity and notification behavior. Python subprocess regressions share static and sequenced
text-result invocation capture plus `CompletedProcess` construction through
`subprocess_test_support.py`. This covers ExifTool, failure-wrapper, embedded-GPS, extractor,
and S3-correction suites while each test retains its exact result fields and argument
assertions. The same owner supplies the rclone-style fixture move runner used by sorted-prefix
and processed-unsorted pre-upload reconciliation, including complete command capture and opt-in
destination-parent creation. Command-dependent branching and exception scenarios remain local
to their owning suites. Persisted-bundle coverage keeps the fake S3 harness in
`failure_log_s3_test_support.py` and failure-log `kubectl` fakes in
`failure_log_kubectl_test_support.py` so each test can assert uploaded bundles or wrapper owner
lookups without repeating file, process, and Kubernetes fake setup inline. Tests that run the
real SigV4 upload end to end use `recording_s3_puts` from the same module, which keeps each
signed PUT body. Controller fakes use a typed config object so scenario-specific resource
names, selectors, and captured command output stay grouped at the callsite. The fake S3 harness
owns persisted-bundle file-content and reported-S3-URI assertions so tests do not duplicate
fake object-store path construction.

The Bash failure-log entrypoint sources direct capture, Kubernetes-Secret credential, and AWS
upload owners. Its focused regression checks that those source dependencies are also packaged
in the generated ConfigMap, while job/wait and controller-bundle tests retain end-to-end
behavior.

The Python-native failure-log path keeps environment, credential, and object-prefix policy in
`failure_log_upload_settings.py`. `failure_log_upload.py` owns only direct path-style SigV4
transport. `k8s.runtime.k8s_service_account` owns the JSON/text API client reused by failure
capture, annotation-backed alert state, and the CVAT import autoscaler,
`k8s_failure_bundle_artifacts.py` owns log text and per-Pod logs, `common.io.json_helpers` owns
stable JSON artifacts, and `k8s_failure_capture.py` owns typed Job/controller selection plus
one shared selected-Pod traversal. Ownership regressions preserve the selector-free controller
boundary and verify that the generated ConfigMap stages the shared transport and JSON owners
without the retired capture-only client.

ChirpStack event-driven direct-owner tests share JSON event objects, cancellable deterministic
streams, bounded-timeout client playback, and queue counts through
`chirpstack_event_test_support.py`. EM500 status and retained-history tests keep their exact
payloads, enqueue and queue-identity assertions, decoded state, and verification outcomes
local.

The macOS installer keeps its command-line coordination in `install.sh`, while direct support
and summary owners retain launchd/filesystem effects and mode-specific operator guidance.
Ownership regression coverage prevents those former installer concerns from collapsing back
into the CLI coordinator and keeps installed nightly payload dependencies covered at their
owner. Its nightly payload test installs real dependencies into a fresh virtual environment
from [verified local wheels](fixtures/nightly-upload-wheels/README.md). It checks pip's install
report and dependency consistency, then imports both CLIs through the installed interpreter.
The test excludes live indexes and host packages. Changed wheel bytes fail before installation.

The split sort-unsorted launchers source direct common, ConfigMap-asset, and manifest owners.
`sort_unsorted_launch_support.py` stages all three with the fake repo assets, so CronJob
installer and manual Job trigger coverage can stay focused without duplicating manifests or
helper scripts.

The review-table regression modules share compact report payloads through
`tests/support/map_ingestion_review_table_support.py`. Boundary/row-summary, split-policy,
rendering, and artifact/decision tests can therefore stay focused on their respective contracts
without duplicating nested GPS and split candidate fixtures. A source-boundary regression keeps
the retired mixed module absent and every focused module below the repository 500-line hotspot
threshold.

Review-action alignment coverage imports the deterministic shell renderer and executable-file
writer directly, verifies escaping and move-count output at the render owner, and prevents the
writer or approval-plan owner from forwarding that API.

CVAT shim coverage imports shared contracts and focused route registrars directly, verifies
dashboard-version defaults and overrides through one typed model environment family, verifies
normalized backend selection through the shared environment factory while retaining each model
defaults and invalid-value errors, keeps the application factory free of compatibility exports,
and verifies that both direct model image contexts stage every runtime owner.

Sorted and unsorted map media report tests reuse the recording embedded-GPS loader, SRT GPS
footprint renderer, and successful external-extractor runner in
`map_ingestion_unsorted_report_support.py`. The helpers emit the same in-block H4 fixture
point, ordered 33-millisecond SRT samples, and ExifTool/ffprobe/GDAL JSON while retaining
requested object keys and extractor source paths. Tests with dynamic failures or specialized
output assertions keep local doubles.

Credential-free ChirpStack reconciliation tests use `chirpstack_reconciliation_test_support.py`
to scan nested JSON keys and report any forbidden credential fields consistently. Each evidence
test still owns the exact forbidden-key set for its artifact, and the support regression covers
nested mapping/list detection plus clean scalar values.

Runtime provenance keeps explicit environment key lists in the COLMAP and Nerfstudio output
helpers. Changes must retain missing values as JSON null and preserve the recorded field set.

Sensor API tests cover the composed integration and watchdog routes, including route order,
authorization before body parsing, declared and actual body limits, and the watchdog source.

Point-assignment review branches bind their common evidence once to the payload builder.
Spatial regressions preserve method labels, reasons, suggestions, and complete report evidence.

Sensor-store frame reads live in `sensors/reconciliation/sensor_store/frame_reads.py`. Parity
and payload-repair consumers import the readers directly; parity auditing does not export those
functions.

PostgreSQL payload-repair writes live in `sensors/reconciliation/thingsboard_repair/writes.py`.
The reconciler owns approval and post-write verification. Writer tests cover one transaction
across batches, exact packet guards, and failure propagation when a later batch does not update
every row.

Paper indexing tests keep child and parent metadata aligned while checking independent token
windows and chunk ID namespaces. Mocked upserts verify parent-before-child ordering and shared
batch state, including runs with parent chunking disabled.

The packaged I360 validator tests forbid whole-file byte reads and check the complete manifest
for an output larger than one hashing chunk. Metadata decoding is stubbed; file hashing and
runtime validation execute directly. Rejection cases cover video geometry and attachment source
counts. Job and image checks verify the module invocation and packaging. I360 build staging
uses an explicit relative-path list and retains the same source and context paths for every
Python file.

Review-table candidate ID cells use the shared sorted nonempty-string rule. Empty strings are
omitted, whitespace-only IDs are retained, and coverage uses the common percentage formatter.

Direct ODM approval rejects repeated and normalized-colliding dataset IDs before dispatch.
Regressions check that the error lists each duplicate once in sorted order.

Duplicate-retirement planning tests live in
`ingestion/sorting/mismatch/test_duplicate_planning.py`. They check complete saved inventory
evidence and rejection when a retained inventory changes before deletion.

## Running Tests

For a new machine, install both Python environments, all three npm projects, and the native
tools listed in the root [setup commands](../README.md#common-commands). Run
`make install-git-hooks` once per clone. Check both environments with
`./.venv/bin/python -m pip check` and `./map/.venv/bin/python -m pip check`.

Python 3.14 and Node 26.7.0 or later are required. The npm version is pinned to 12.0.2.
Homebrew GDAL supplies a separate Python interpreter for the native GIS type check. Set
`GIS_PYTHON` to that interpreter if the base Python lacks `osgeo.ogr`. See the
[GIS configuration](../dev/README.md#developer-diagnostics).

Helm, FFmpeg, rclone, Prometheus `promtool`, and PostgreSQL 18 enable local integration checks.
These checks use local files, rendered manifests, or temporary database sockets. Each alert
replay test fails when `promtool` is missing. It does not skip.

`support/postgres_runtime_test_support.py` starts each temporary PostgreSQL 18 server. The
`postgres_socket` fixture listens on a private Unix socket only. The `postgres_tcp` fixture
listens on a free `127.0.0.1` port. Both trust `testuser`, and both stop with a fast shutdown,
so an open session cannot hold the server. The two Field Capture database tests use
`postgres_socket` and need PostGIS for PostgreSQL 18. `map/better_auth/test_node_suite.py` runs
the Better Auth Node suite with a database on `postgres_tcp`, so its two database cases run
too. Local tests do not need production credentials.

The full Make targets use `TEST_WORKERS` pytest workers in each Python environment, 8 by
default. Both suites retain their full collection and warning failures. Each suite reports its
25 slowest cases. The aggregate deadline and import deadline remain unchanged.

The shared `dev.checks.pytest_timeout_policy` plugin records unhandled process and transport
timeouts as inconclusive. It keeps the existing deadlines and lets the suite continue. Runtime
timeouts have a separate `inconclusive` count and a `TIMEOUT` status. Collection timeouts are
skipped and listed in the timeout summary. JUnit records these checks as skipped with
`ihv_timeout` metadata. When any check timed out, the run exits with `TESTS_FAILED`, so a
timeout cannot pass a gate. Report these outcomes separately from passes.

The shared `dev.checks.pytest_network_guard` plugin keeps each test on this machine. It refuses
a name lookup or an IP connection to another host with `ExternalNetworkError`, and it fails a
test that caught that error. Subprocesses are outside the guard.

The summary hides the text of each timeout. A test can attach evidence that is safe to show as
an `ihv_timeout_evidence` user property, and the summary prints its first 4,000 characters
under that check. The termination test of the Python failure wrapper attaches the state of each
process and the stack of each Python thread.

Assertion failures, nonzero command results and other errors still fail. A test that expects
and checks a timeout keeps its normal result. The plugin does not change production retries,
service timeouts or test cleanup.

Use `make test TEST_WORKERS=0` for serial debugging. Direct focused pytest commands retain
their normal serial default. Both Python environments need the declared `pytest-xdist`
development dependency.

```bash
# Full repo validation, including the isolated Dagster suite
make all

# Dagster/Kubernetes tests in the isolated dependency environment
make test-dagster

# TiTiler reader cases in the pinned TiTiler image, with Docker
make test-titiler

# Map frontend Vitest suite
make map-test
```

For optional coverage, use the configured repository `.venv` and install `pytest-cov` in that
same environment. The plugin is not included in `requirements-dev.txt`. Select a current
package owner and its relevant tests. This example measures only the S3 metadata helper:

```bash
./.venv/bin/python -m pip install pytest-cov
./.venv/bin/python -m pytest -W error tests/common/s3/test_object_metadata.py \
  --cov=common.s3.object_metadata \
  --cov-report=term-missing
```

A focused coverage result applies only to the selected owner. Keep Dagster tests in
`map/.venv`, as `make test-dagster` does. If we measure coverage there, install the optional
plugin with `./map/.venv/bin/python -m pip install pytest-cov`.

Pair test changes with the code or documentation changes they validate. Keep fixtures local to
the tests that use them unless a shared fixture removes meaningful duplication.

The operational Dagster release checks exercise the mounted ConfigMap selector and both release
helpers. Future-version fixtures retain an unused legacy volume to detect literal-name
selection. Missing, ambiguous, remapped, or disagreeing inputs must stop before a ConfigMap
read or mutation. Caller checks preserve release order, other instance settings, image
artifacts, and guarded ConfigMap identity and data.

Indexing, retrieval, MCP server, and MCP restart CronJob tests belong to the standalone
`../mcp/tests` suite. Run `make -C ../mcp all` to validate that repository with its declared
IHV source dependency. The Coder shell helper tests belong to `../coder/tests`. Run
`make -C ../coder all` to validate them.
