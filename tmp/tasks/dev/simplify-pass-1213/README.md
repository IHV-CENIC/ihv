# Sixth simplify/docs pass (December 13)

Goal: up to 25 slices. Prefer refactors at module scale over small edits: one owner for one
concept across modules, and a deep module in place of parallel copies. The fifth pass already
split the large folders, so this pass looks for concepts that several modules implement on
their own. Docs slices make the guides agree with the code. Each slice keeps behavior on
reachable paths, runs its focused tests, and gets its own commit. The full suite runs at the
end. Delete code only with our approval.

Baseline: `e04fb40f`. Commits use a private Git index, because other sessions share the working
tree. Slices that change code in an image or a Mac bundle go into the image list at the end of
this file. We push with `REVIEW_IMAGE_FILTER=no-build`, so no slice rebuilds an image by
itself.

## Evidence

- `dev/analysis/cross_name_similarity.py`, `single_statement_duplicates.py`, and
  `forwarding_families.py` found little function-level duplication: 20 similar pairs, 7 exact
  one-statement groups, and mostly intended forwarders.
- `package_graph.py` from the fifth pass finds two two-way package edges at depth 2. Both come
  mostly from ThingsBoard diagnostics.
- Three read-only surveys (k8s, storage, security, dev, and common; ingestion, map, gis, splat,
  and vision; sensors and sage) give the candidates below.
- The four Central S3 retry hooks in `storage/recovery/` stay apart. They already share
  `central_s3_redirects.py`, and each one keeps a different policy for its backup path.

## Candidates

Status: `[ ]` open, `[/]` active, `[x]` done (commit), `[SKIP]` with the reason, `[WAIT]` with
the decision it needs.

1. [x] One direct-ODM transition type (slice 1). Three Protocols restated the fields of the
       private `_Transition` in `batch_transitions.py`, and `recovery_publication.py` had a
       second copy. `batch_context.py` now owns `DirectOdmTransition` and one
       `ExecutionContext` Protocol. Dagster image.
2. [x] One request path for the ThingsBoard and InfluxDB operator clients (slice 3).
       `http_transport.open_http_response` takes any method and an optional TLS context, and
       the new `request_json` sends and accepts JSON. The ThingsBoard JSON call, the InfluxDB
       JSON, empty, Flux, and sign-in calls use them. Collector and reconciliation images.
3. [x] One Prometheus query client in `common/io/prometheus.py` (slice 4). The alert query,
       the external monitor, and the WAL receipt check use `get_answer`, and they keep their
       User-Agents, warning policies, and the WAL retries. The diagnostics query stays apart,
       because it does not ask for a complete answer. Failure-runtime, s3-mirror, and
       alert-audit-backup images and the Mac bundle.
4. [SKIP] One owner for the media suffix sets: named base sets and one `media_kind()`. Each
       caller keeps its exact set. Sorter list and Dagster image. Blocker: the sets differ by
       role on purpose. The intake classifier keeps i360 suffixes apart from video, and the GPS
       evidence set adds containers with embedded tracks. Base sets would share few members.
5. [ ] One owner for the sorter inventory, and `set_reuse.py` keeps only the reuse decision.
       Keep the strict and the ETag-tolerant comparison. Sorter list.
6. [x] The sorter entry module owns the steps of one run (slice 2). Five single-caller
       `orchestration_*` modules folded into `sort_unsorted_media_by_block.py`, and
       `orchestration_set_processing.py` became `set_processing.py`. Sorter list.
7. [SKIP] Sensor tests use the shared DB-API fake in `tests/support/postgres_test_support.py`
       in place of about nine local cursor and connection fakes. Blocker: the local fakes
       answer by query text (`DISTINCT ON`, `LIKE 'data_%%'`), and `RecordingConnection`
       returns staged results in order, so each test would stage its query routing again.
8. [SKIP] One owner for GPU Pod startup checks (`k8s_executor.py` and
   `splat_colmap_recovery.py`). Blocker: the wait policy already has one owner,
   `splat_execution_budget.gpu_startup_wait`. The two `_requests_gpu` copies read different
   Pod forms, Kubernetes client objects in Dagster and JSON in the recovery runner, so one
   owner needs a conversion layer that costs more than the copy.
9. [SKIP] `storage/recovery` uses `common/s3` for the AWS CLI JSON call and the error codes.
   Blocker: the two JSON runners keep different error contracts on purpose. The recovery
   runner keeps raw launch and parse errors and the verifier's own messages, which the tests
   pin, and `common/s3/cli.py` wraps each error in `RuntimeError`. The error-code copy is four
   lines, and sharing it adds `common/s3/client.py` to the backup image. The s3-mirror
   Dockerfile and the macOS list copy the two other inline checks by path.
10. [SKIP] One client for the anonymous public sensor API (`public_client.py` and
    `api_capture.py`). Blocker: the export scripts need no third-party packages, and
    `public_client.py` imports pandas. Only the 15-line bounded GET could move, and the two
    callers keep different retry and pagination rules.
11. [x] The ChirpStack watchdog config: one dataclass in place of a Protocol that repeats 20
        of its fields (slice 6). `WatchdogConfig` moved into `watchdog_contracts.py`, below
        every module that reads it. Mac bundle.
12. [x] One failure-bundle publish step for the failed-Job archive and the Prometheus failure
        archive (slice 5). `failure_log_upload.py` owns the marker name, the receipt, and the
        upload order. Each path keeps its own marker read: the sweeper checks that a marker
        exists, and the alert lookup needs the exact receipt.
13. [SKIP] Fold four single-caller review-action modules into their callers. Blocker:
    `test_review_actions.py` pins the split of the update owners on purpose, and the three
    update modules form a tree under `apply_review_actions`, not a cycle. A fold undoes an
    earlier pass.
14. [SKIP] One Field Capture Scout-event repository in place of three. Blocker:
    `test_media_workflows` pins the source text of each repository module, and the visibility
    change is one owner-scoped update.
15. [SKIP] Fold the GitLab registry access check and v4 client into `gitlab_registry_diagnose`.
    Blocker: the dev tools already use `k8s/images/gitlab_registry.py`. Only the 98-line access
    check could use the v4 URL builders, a small change in dev-only code.
16. [SKIP] The last private kubectl wrappers use `common/io/kubectl.py` (ThingsBoard upgrade
        backup and Kafka, weather.gov diagnostics, cluster audit, admin access audit,
        sensor migrations). Blocker: each swap is a small local change that also changes the
        error type that its caller sees when kubectl fails.
17. [SKIP] Shared HTTP test fakes: a recording `urlopen` and a path-routing session fake.
    Blocker: the 33 test files that patch `urlopen` each serve different answers, faults, and
    header checks. A shared fake would hide those differences behind options.
18. [x] Give the semantic launcher run records one reader (slice 8). `controller.py` owns
        the `semantic-run-` ConfigMap name, the label selector, and the `spec` and `controls`
        decoding. The `jobs.py` split stays open: the module has 478 lines and one role.
19. [SKIP] Fold three single-use sensor inventory helpers into their commands. Blocker: the
    helpers keep testable policy apart from thin commands, and the tests import the policy.
20. [SKIP] Split `sensors/thingsboard/gdd/block_plan.py` into plan and report. Blocker: the
    module has 460 lines and one public entry, `prepare_block_gdd`. A split adds an interface
    between two halves that have one caller.
21. [x] Shared fixtures for the three shared-media mirror test files (slice 11). The tests
    also split by production owner after slice 10.
22. [x] `rotate_operator_read_token._write_probe_status` posts its write probe without the
        context's TLS settings, while every other call of the rotation uses them (slice 7).
        `post_bytes`, `post_payload`, and `post_line_protocol` take an optional TLS context, and
        the probe passes the run's context.
23. [SKIP] One owner for the sorter inventory. Blocker: `scan_inventory` and
    `scan_inventory_reports` were split by role on purpose, and their two normalizations
    differ in key stripping. A merge removes about 60 lines and undoes that split.
24. [x] The shared-media writer run (slice 9, the `copy_media` half of 1209b candidate 24).
    `copy_media` held 238 lines, three closures, and two relay branches in one batch loop.
    `_WriterRun` now holds the run state, the relay and local batch checks, the shared repair
    and recheck, and the receipt publication.
25. [x] Split `shared_media_mirror.py` (1,015 lines) into writer, readback, and CLI modules
    (slice 10). `shared_media_destination.py` owns the lock, `run_rclone`, the checksum lists,
    and `compare_checksums`. `shared_media_writer.py` owns the copy, and
    `shared_media_mirror.py` keeps the readback and the command line.
26. [SKIP] `S3Uploader.from_settings` for the three failure-log entry points that copy five
    settings fields. Blocker: `test_persistence_coordinator_builds_sigv4_transport_from_settings`
    keeps the transport free of the settings module on purpose.
27. [SKIP] The 40 hand-parsed `int(os.environ...)` and `float(os.environ...)` reads use
    `common/config/environment.py`. Blocker: most are in image runtimes or kept trial scripts.
    The shared helpers change the error text for a bad value, and each image must stage one more
    file.
28. [SKIP] One file-identity type (size, mtime, ctime, inode) for seven modules. Blocker: each
    module checks a different field set, some keep the device number, and the stored key names
    differ (`bytes` and `size`).

### Deletion candidates (need our approval)

- `install_urllib3_service_account_ssl_context` and its marker in
  `k8s/runtime/k8s_service_account.py`. Its only caller, the Dagster `sitecustomize.py`, went
  away in `5ad622ad` on November 29. The mcp repository uses only
  `build_service_account_ssl_context`. Done: we approved the deletion on December 13, and
  the [follow-up plan](../pass6-followups-1213/README.md) owns it and the other approved work.

### Folder candidates for us to decide

- `storage/scripts` (42 files): pre-upload reconcile (10), nightly upload and baseline (7),
  local S3 mount (6), bucket and public-access admin (6), regional report copy (3), locks (3),
  and single tools. The lock, mount, and upload modules run on the backup Mac from an installed
  copy of the repository layout, and the Dagster and operations images stage some of them. A
  split needs a Mac reinstall and two image builds.
- `sensors/influxdb` (42 files at the root): about 26 sensor-notebook modules for analysis,
  export, and notebook generation. Generated notebooks in JupyterHub homes import them by
  module path, so a move must keep those imports working or regenerate the notebooks.

## Progress

- Close: after slice 11, the open candidates were small local changes, choices that a test
  pins on purpose, error-behavior changes, or moves that need a deploy or a Mac reinstall. We
  stopped there. The slice 10 plan edit had dropped the deletion-candidates section, and the
  close restores it.
- Full gate at `ce01398b`: 8,598 main tests passed and 9 were skipped, 309 Dagster tests
  passed, and `make lint` and the Mypy gate (1,312 files) passed.

- Repair `d1e65b2f`: the image publish budget test counts logical minutes. Its 1.33 s
  wall-clock margin failed under 8 workers.
- Repair `2aa9f85e`: the ten mirror refresh tests from `8b398df6` got docstrings, so
  `test_every_collected_test_has_a_docstring` passes again.
- Baseline at `e04fb40f`: 8,548 main tests passed and 9 were skipped. The 15 Map frontend
  failures came from a missing `node_modules` link in the worktree, not from the code. 306
  Dagster tests passed. The Mypy gate fails on `main` at
  `sensors/thingsboard/mirror_refresh.py:194` from `8b398df6`. We told the session that owns
  it.
- Slice 1: `DirectOdmTransition` replaces five copies of one type. The recovery journals
  report the journal's dataset ID on failure, and `_plan` already requires the product to have
  that ID. The negative type fixture now checks that Mypy rejects writes to
  `ExecutionContext` and `DirectOdmTransition` fields. 2,620 dev and ingestion tests, 306
  Dagster tests, and Mypy on the six files passed. Review skipped:
  the change moves one type and narrows no behavior, and the one changed result line uses a
  value that `_plan` checks equal.

- Slice 2: `main()` of `sort_unsorted_media_by_block.py` called each of five step modules once.
  The steps now live in that module, which the sorter manifests already name, and the module
  has 328 lines. The six step tests lost their `orchestration_` prefix. One of them then failed
  after `test_package.py`, which imported a fresh `ingestion.sorter` and kept it. That test now
  restores the package and its parent attribute. 213 sorter tests in order, 2,620 dev and
  ingestion tests, 306 Dagster tests, and the Mypy gate passed.

- Slice 3: five InfluxDB and ThingsBoard calls built their own `Request` and called `urlopen`
  with the client TLS context. They now use `http_transport`, which passes a timeout or a TLS
  context to `urlopen` only when the caller sets one. An empty InfluxDB JSON body now raises
  the object-shape `ValueError` in place of `JSONDecodeError`, its subclass. Three tests patch
  the shared `urlopen` now, and a new test covers `request_json`. 2,188 sensors and dev tests
  and the Mypy gate passed.

- Slice 4: three modules built the same Prometheus request with `partial_response=false` and
  checked the answer in their own words. `common/io/prometheus.py` now sends the request and
  holds the complete-answer and instant-vector checks. The monitor and alert texts for a
  failed query now use the shared messages, and the monitor queries ask for JSON only. The
  failure-alert asset list stages the module. A staged copy of the asset and backup lists
  imports the three callers. 1,089 monitoring, storage protection, failure logging,
  diagnostics, and image list tests passed.

- Slice 5: the failed-Job sweeper and the Prometheus alert capture wrote the same completion
  marker and receipt with their own code, and only a comment kept the two in step.
  `failure_log_upload.py` now owns `COMPLETION_MARKER`, `bundle_receipt`, and `publish_bundle`.
  The alert capture still reports its `completion_upload` stage before the marker upload. Two
  new tests cover the upload order and the receipt. 595 failure logging and monitoring tests
  passed.

- Slice 6: the three watchdog check modules typed their config with a Protocol that repeated
  20 properties of `WatchdogConfig`, because the dataclass lived in the entry module that
  imports them. `WatchdogConfig` and its environment reader moved into `watchdog_contracts.py`,
  which the Mac bundle already ships, and the Protocol is gone. 402 ChirpStack and launch
  agent tests and the Mypy gate passed.

- Slice 7: a defect fix. The token rotation sent its empty write probe without the TLS context
  that its other calls use, so an endpoint with a private CA would fail the probe alone. The
  POST path of `http_transport` and `write_transport` takes an optional TLS context, and the
  probe passes the run's context. Two tests failed before the fix and pass after it. 2,189
  sensors and dev tests and the Mypy gate passed.

- Slice 8: three loops listed the `semantic-run-` ConfigMaps, and four places decoded their
  `spec.json` or `controls.json`, in `controller.py` and `app.py`. `controller.py` now owns
  the run list, the map read, and the record decoding, and the run list route and the
  reconciler use `run_identifiers`. A new test checks that the list keeps only run maps. 253
  vision tests and the Mypy gate passed.

- Repair `d6444f2d`: the mid-pass full suite at `57b0e6e5` failed one test. The shared-parser
  contract still read `watchdog.py`, but slice 6 had moved the QoS cutoff parse into
  `watchdog_contracts.py`. 8,590 other main tests and 309 Dagster tests passed. Each slice now
  searches `tests/` for the paths that it moves code out of.

- Slice 9: `copy_media` ran each proof batch through one of two checks in one loop body: the
  relay readers or a local `rclone hashsum`. `_WriterRun` now holds the lock, the workspace,
  and the limits, and `check` picks the relay or the local adapter. Both give a
  `_BatchCheck`, and `prove` repairs and rechecks the same way for each. Each adapter builds
  its own batch rows, so it frees them before the comparison, as the old `del` lines did.
  `copy_media` has 100 lines. 680 storage recovery tests passed before and after. Two
  mutation probes failed 1 and 3 tests: repairs without `--ignore-times`, and a relay check
  that drops its repairs.

- Slice 10: `shared_media_mirror.py` had 1,015 lines and three owners: the writer, the
  readback, and the command line. Both roles used the lock, `run_rclone`, and the checksum
  comparison, so those moved down into `shared_media_destination.py` to avoid an import
  cycle. The writer moved to `shared_media_writer.py` (613 lines, one owner). The command and
  the readback keep the path that the manifests run. The s3-mirror Dockerfile and source list
  copy the two new files. The tests patch `dest.run_rclone` and call `writer.copy_media`. 680
  storage recovery tests passed before and after. A copy and readback from only the staged
  files passed in flat-script mode. 2,794 storage, dev, and k8s tests and the Mypy gate passed.

- Slice 11: three shared-media test files each wrote the same source tree, checked for rclone,
  and called `copy_media` with the same defaults. `tests/support/shared_media_test_support.py`
  now owns them. `test_shared_media_mirror.py` (887 lines) split by the owners of slice 10:
  writer, destination, readback, and manifest tests. The same 215 test IDs passed before and
  after. By AST, only the shard fixture and three relay tests changed, and each one now calls
  the shared `copy`.

## Images and Mac bundles with changed code

- Dagster: slice 1 (`ingestion/odm/direct/`), slice 2 (`ingestion/sorter/`). The Splat
  session also asks for `22aacc6b` (`ingestion/dagster/splat/assets.py`, the drone
  `route_intervals`) in the next build, and it needs the live digest for its `[WAIT]` in
  `splat/TODO.md`. A build and pin needs our approval.
- Sorter: slice 2 (`ingestion/sorter/`).
- Collectors, reconciliation, sensor ingestion, and the ChirpStack local archive: slice 3
  (`sensors/transport/http_transport.py`, `sensors/thingsboard/thingsboard_transport.py`) and
  slice 7 (`sensors/transport/http_transport.py`, `sensors/influxdb/write_transport.py`). The
  new parameter defaults to the old behavior, so these images need no rebuild for it.
- Failure-runtime, s3-mirror, and alert-audit-backup, and the Mac monitor bundle: slice 5
  (`k8s/failure_logging/failure_log_upload.py`, `k8s/failure_logging/archive_failed_jobs.py`,
  `k8s/monitoring/prometheus_failure_archive.py`) and slice 4
  (`common/io/prometheus.py`, `k8s/monitoring/prometheus_alert_query.py`,
  `k8s/monitoring/external_cluster_monitor.py`,
  `storage/recovery/protection/wal_archive_receipt_check.py`). The s3-mirror image also
  has slice 9 (`storage/recovery/mirror/shared_media_mirror.py`) and slice 10 (the new
  `shared_media_destination.py` and `shared_media_writer.py`).
- ChirpStack watchdog Mac bundle: slice 6 (`sensors/chirpstack/local_archive/watchdog*.py`).
- CVAT semantic launcher: slice 8 (`vision/semantic_launcher/controller.py`, `app.py`).
