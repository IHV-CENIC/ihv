# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See the Dragino and SenseCAP guardrails
  in [dashboard/CHIRPSTACK.md](dashboard/CHIRPSTACK.md).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.

- Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting, and
  PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a recent
  locally stored record.

- `EM300-DI` is a device outside the IHV project scope. Retain its existing audit evidence and
  tooling until it is retired, but do not schedule further source reconciliation or recovery
  work. Remove the device and its remaining integration and inventory entries in a future
  legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented Dragino
  commands should not be tried on the live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract from Seeed or replace both
  devices with models offering persistent offline buffering.

- Decide the RAK seismic prototype’s status. If it remains part of the fleet, make it join
  successfully and implement a persistent firmware ring buffer containing original timestamps,
  sequence IDs, payloads, bounded replay, and acknowledgement-based deletion. Otherwise remove
  it from the production inventory.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

- [x] some errors from mac studio backup to investigate and fix:

  Fixed the AWS CLI null-message failure with a HEAD 404 confirmation fallback. Increased the
  bisync local wait to 12 hours to cover observed nightly uploads. Installed both agents and
  verified the installed lock against live S3. A fresh bisync run exited successfully.
  `make all` passed, including 2,902 general Python tests and 92 Dagster tests. Both review
  axes found no blockers. The earlier Dagster lease timeout already has a deployed 13-hour
  lease bound. The legacy sorting-report audit remains a separate task below.

- [x] Audit the legacy sorting report used by the Mac Studio pre-upload reconcile. All 1,950
      operations have canonical S3 objects and local sorted files at the corresponding paths.
      Matching sizes total 97,152,489,746 bytes. Both legacy `_sorted_data` trees are absent.
      The scanned local quarantine trees contain no matching filenames.

  Only 77 current ETags match the historical report. The other 1,873 objects use multipart
  ETags, so this audit does not prove historical byte identity. The `missing` counter reflects
  rejected legacy report destinations. All current canonical files exist. The audit retained
  the report and changed no data or report inputs.

- [x] Split `tests/test_dashboard_probe_influxdb.py` into per-owner test files. All 23
      definitions moved unchanged into `test_dashboard_probe_influxdb_transport.py` (184
      lines), `_operator_token.py` (196), `_flux.py` (116), `_buckets.py` (125), and
      `_variables.py` (130), with the shared request context and urllib response shape owned by
      `tests/dashboard_probe_influxdb_support.py`. Verified by comparing unparsed ASTs against
      the pre-split revision: 21 collected tests before and after, no edits.

- [x] Split `tests/test_dashboard_probe_thingsboard.py` into per-owner test files. All 14 tests
      moved into `test_dashboard_probe_thingsboard_transport.py` (235 lines), `_commands.py`
      (206), `_inventory.py` (179), and `_dashboards.py` (90). One deliberate edit: the five
      identical `ThingsBoardSession` literals now call the new `probe_session()` factory in
      `tests/thingsboard_test_support.py`. Verified by comparing unparsed ASTs against the
      pre-split revision: 14 collected tests before and after, no other change.

- [x] Split `tests/test_json_helpers.py` into per-owner test files. The 23 helper-behavior
      tests moved unchanged into `test_json_helpers_decoding.py` (102 lines), `_files.py`
      (151), and `_reporting.py` (118). The 11 adoption manifests and their 13 consumer tests
      moved to `test_json_helper_adoption.py` (334), where one `repository_sources()` reader
      replaced the repeated repository-root lookup and read loop. `MAP_OBJECT_REPORT_READERS`
      now carries full repository-relative paths like its ten siblings. Verified by comparing
      unparsed ASTs against the pre-split revision: behavior tests byte-identical, adoption
      assertions identical except the map manifest loop variable rename that improves its
      failure message. 36 collected tests before and after.

- [x] Split and document `tests/test_prometheus_alert_email_bridge.py`. The 16 tests moved to
      the owner each exercises: the bridge keeps its own file (375 lines),
      `test_prometheus_alert_query.py` (112) owns the scoped query, and
      `test_prometheus_alert_bridge_deployment.py` (168) owns the manifest, staged harness, and
      audit query. The shared alert fixture became `firing_alert()` in
      `tests/prometheus_alert_test_support.py`. This suite had 23 undocumented definitions,
      including 13 of its 16 tests. Every definition now has a docstring, scored 1.17 per 100
      words against the 2.5 prose threshold. Verified by stripping docstrings from both sides
      and comparing unparsed ASTs: all 19 top-level definitions keep identical logic, and 16
      tests are collected before and after.

- [x] Split and document `tests/test_chirpstack_archive_watchdog.py`. The 17 tests moved to the
      owner each exercises: `_compose.py` (122 lines) for the Compose-stack checks,
      `_checks.py` (236) for the host, disk, and upload checks, and `_runtime.py` (169) for the
      command, heartbeat, and LaunchAgent contract. The watchdog configuration and the static
      command runner moved to `tests/chirpstack_watchdog_test_support.py`. Nine tests had no
      docstring; every definition now has one, scored 0.93 per 100 words. Two deliberate edits:
      the shared helpers were renamed for the support module, and the heartbeat test now uses
      the module-scope `json` import instead of `__import__("json")`. Verified by stripping
      docstrings and comparing unparsed ASTs, with 24 collected tests before and after.

- [x] Split `tests/test_em500_co2_live_audit.py` by the audit each test protects. All 15
      definitions moved unchanged into `test_em500_co2_status_probe.py` (194 lines),
      `_rf_audit.py` (174), and `_local_history.py` (158). The status probe's fake ChirpStack
      client stayed with the only suite that uses it, so this split added no support module.
      Verified by comparing unparsed ASTs against the pre-split revision: 14 collected tests
      before and after, no edits.

- [x] Give every thinly documented shell script a usable header. No first-party shell script
      over 40 lines now has three or fewer comment lines, down from seven. The 13 `dashboard/`
      scripts and seven more across `map/`, `yolo/`, `storage/`, and `tests/` gained a
      `# Purpose:` block naming their usage, environment variables, side effects, and exit
      codes. Header prose scores 1.20 against the 1.5 strict threshold. Coverage of the
      `# Purpose:` label is 87 of 139. The other 52 scripts already carry substantive headers
      under different labels, such as `# Required env vars:` or `# Args:`, so converting them
      would relabel working documentation rather than add information. Treat that as closed.

- [x] Document the shared test fixtures. Every module-level helper in `tests/` that more than
      one test uses, or that runs to eight lines or more, now carries a docstring: 82 across 46
      files, in two passes split by subsystem. The remaining undocumented definitions in
      `tests/` are function-local stubs whose names and single call site already say what they
      do, plus trivial `__enter__` and `__exit__` methods. Documenting those would restate
      obvious names, which the docs workflow says to avoid, so treat this as closed.

- [x] Document the undocumented first-party test functions. Every one of the 2,652 top-level
      test functions across the repository's 529 test files now carries a docstring stating the
      contract it protects, matching production code, which was already fully documented. The
      work ran as six subsystem passes: the ChirpStack local-archive family (44), ThingsBoard
      and Kafka operations (28), the cluster monitors (21), the sensor pipeline (20), alerting
      with upload and sensor contracts (30), and the remaining tail (51). Each pass was proved
      by unparsing every touched file with docstrings stripped and comparing against the
      pre-pass revision. `tests/README.md` now records the convention for new tests.

- [x] Bring every README document to 1.8 prose violations per 100 words or better. Twenty-four
      of the 25 files now pass. Mechanical rewriting was tried and rejected: splitting
      semicolons into sentences was safe and removed 528 violations, but a
      possessive-to-attributive transform produced about 25 broken noun phrases and 18 dangling
      conjunctions, all since repaired. Hand editing used three moves: split a long sentence at
      the clause boundary already in it, name the actor instead of using a passive, and put a
      blank line between list items so a rule list stops counting as one long paragraph.
      Prettier and markdownlint round-trips confirm the loose-list blank lines survive both
      formatters. The pass also removed 45 em dashes, restored five tables and two config
      blocks that had been flattened into prose in `yolo/README.md`, and repaired three
      documents whose content was stale or wrong.

- [x] Bring `map/README.md` to 1.8 violations per 100 words or better. Shortened sentences and
      separated paragraphs at topic and module boundaries. The score fell from 2.64 to 1.69,
      with 248 violations across 14,644 words. Fenced commands, inline code, link targets, and
      numeric tokens match `HEAD`. Prettier and markdownlint round-trip checks and repository
      lint pass. Both review axes passed after correcting unclear pronouns and two existing
      wording defects.

- [x] Reformat the pasted workflow plan in `yolo/README.md`. Moved all 21 planning sections to
      [yolo/WORKFLOW_PLAN.md](yolo/WORKFLOW_PLAN.md), separate from the unchanged deployed
      runbook. Added links to the current YOLO contract and canonical map rules. Formatted
      example trees, the inference command, subsection headings, and project phases. All
      original numeric values and fenced examples remain. Markdown and relative-link checks
      pass.

- [x] Remove unused fixed-run splat Job manifests. Deleted
      `splat/scripts/splat_stage_set.yaml`, `splat_train.yaml`, and `splat_upload_wait.yaml`,
      plus their reference section. No tracked caller used these early H4 manifests. The scene
      submitter reads templates from `splat/k8s/jobs/`. All 62 focused submission and
      dependency-pin tests passed, as did `direnv exec . make all`. The deletion removes 228
      lines of obsolete configuration.

- [x] Audit the local environment file documentation. No document named the tracked
      `.env.example` template, and the root README described `.env` as if it held only the
      GitLab and Coder keys, when the live file holds 39 keys across nine subsystems. The
      README now names the template, says what it covers, and says that `GITLAB_TOKEN` is not
      in it. Of the 39 keys, 30 are documented by the subsystem README that owns them, which
      matches the repository's documentation boundary. `EMBEDDING_MODEL` was the one gap that
      tracked code reads, so `mcp/README.md` now lists it beside its four `EMBEDDING_*`
      siblings. No tracked source reads the other eight; an operator holds them to create
      Secrets by hand. `NEXTCLOUD_SHARE` was read by no tracked source and left the template.
      The live Nextcloud keys are `IHV_NEXTCLOUD_*`.

- [x] Audit the subsystem documentation for accuracy and changelog content. Four reference
      documents carried a dated event instead of a current-state description. Three of those
      events were not in `CHANGELOG.md`, so they moved there, and the fourth was already
      recorded, so the document dropped it. Four documents named a file the tree does not hold:
      `dragino-interval-rollout.json`, two `splat/` Secret templates, and the retired
      `scripts.k8s_failure_capture_client` module. The failure-logging guide also still called
      the wrapper image `restart-tools`, which the repository removed. Every `make` target,
      container image, and dotted module named in the documentation was checked against the
      tree and the Makefile, and those were the only misses.
      `scripts/FAILURE_LOGGING_IMPLEMENTATION.md` gave up its `Future Enhancements` section to
      this file.

- [x] Audit the repository-level documentation for accuracy. `README.md` claimed a PowerShell
      test phase that `make test` does not run, described `tests/` as sorter coverage, named
      ThingsBoard two ways, omitted six tracked top-level directories including the live
      `sage/` forwarder, and pointed at a root `CHIRPSTACK.md` that now lives under
      `dashboard/`. Every other README claim was checked against the Makefile, `package.json`,
      `pyproject.toml`, `.gitignore`, `.vscode/settings.json`, and the two virtual
      environments, and held. `SECURITY.md` needed no change. Seventeen Markdown links across
      nine files did not resolve, from the moved ChirpStack runbook, the
      `Field Capture Schedule.md` move into `GIS/_archive/`, an absolute workstation path in
      this file, and two repository-root links inside `splat/TODO.md`. All 50 tracked Markdown
      files now resolve every relative link.

- [x] Simplification and documentation sweep: rechecked on 2026-09-06. Re-check after future
      code changes. No production module is over 500 lines. The maintainability audit reports
      zero exact duplicate groups. Its three same-name similarity candidates are rejected: two
      `_parse_args` pairs are argparse boilerplate that is structurally alike but semantically
      unrelated, and the two `main` functions already share `run_json_report_command`, so only
      their domain arguments remain, which the repository deliberately keeps at each callsite.
      No shell script over 40 lines has three or fewer comment lines. Every test function and
      every shared test fixture carries a docstring. The 548 definitions that do not are
      trivial `__enter__`/`__exit__` methods, function-local stubs used once directly below
      their definition, and two short single-use module helpers; a docstring on those would
      restate the name, which the docs workflow says to avoid. No reference document names a
      module that is not in the tree.

- [x] 5 test suites remain over 500 lines. Rechecked on 2026-09-06. Every one has been checked
      for an ownership seam and rejected, so treat this as closed unless the code changes.
      `test_map_ingestion_spatial_assignment.py` (640) and
      `test_map_ingestion_split_candidates.py` (548) each drive one builder in one module, so a
      scenario split would scatter one policy contract across files.
      `test_map_dagster_run_pod_health.py` (537) runs one shell script through one subprocess
      in 13 of its 14 tests. `test_container_dependency_pins.py` (533) scans container
      manifests for one concern, like the JSON adoption suite.
      `test_map_ingestion_sorted_mismatch_corrections.py` (517) has only 8 tests, and both
      halves lean on the same S3 transport, so a split would leave two or three tests per file
      without separating an owner. All five are fully documented.

- [x] Adopt `probe_session()` across every remaining inline `ThingsBoardSession` construction.
      All 18 literals in 13 test files now call the factory, so the class is constructed in one
      place. `probe_session(token=None)` covers the three tests that wanted a headerless
      session. One local `_session()` alias in the dashboard reconciliation suite forwarded to
      the factory with no arguments, so it was inlined. Verified by evaluating each literal
      from the pre-adoption revision beside its replacement: every call builds an equal frozen
      session.

- [x] Resolve the five notebook import errors in the repository Mypy baseline. Added the sensor
      notebook runtime libraries and pandas stubs to `requirements-dev.txt`. Scoped Mypy source
      analysis to the untyped InfluxDB client package without suppressing import errors. Both
      notebook modules pass `mypy --explicit-package-bases`, all 15 notebook tests pass, and
      real pandas, InfluxDB client construction, and Matplotlib rendering pass a local smoke
      check. `direnv exec . make all` passed, including 2,902 general Python tests and 92
      Dagster tests. Both review axes found no blockers. The repository-wide Mypy baseline is
      not yet clean; continue with the next item.

- [x] Establish a clean repository Mypy baseline. The InfluxDB slice now passes Mypy for all 37
      modules. Preserved numeric conversion behavior, narrowed canonical timestamps, and
      corrected the shared inventory command type to accept omitted arguments. Added gRPC stubs
      and scoped source analysis for the untyped ChirpStack API package. All 45 focused tests
      and both inventory command help paths pass. All 588 baseline conversion results and
      exceptions match. `direnv exec . make all` passed, including 2,902 general Python tests
      and 92 Dagster tests. Both review axes found no blockers. The wider baseline remains open
      below.

  Added the standalone notebook directory to the Mypy import roots. All eight Nerfstudio
  generator modules now pass, all six generator tests pass, and regeneration preserves the
  tracked notebook bytes. The wider baseline now has 174 errors in 77 files. Adding
  `map/scripts` to the same search path creates duplicate module names. The next slice resolved
  its standalone import contract without extending the search path.

  Cleared the 15 Dagster health Mypy errors. Static analysis now uses the package import, while
  the CLI keeps its standalone runtime import. Local values let Mypy narrow JSON mappings
  without changing health decisions. The CLI test now runs copied files outside the repository.
  Both modules and all 23 focused tests pass. All 3,920 JSON payload outcomes match the
  baseline. `direnv exec . make all` passed, including 2,902 general Python tests and 92
  Dagster tests. The wider baseline remains open below.

  Cleared 14 report-option and GPS batch-loader type errors. Four consumer protocols now accept
  frozen options, and the batch-loader contract exposes a read-only mapping. All 49 focused
  tests pass. Static contract checks accept the frozen dataclasses and reject writes through
  each protocol. Executable ASTs match the baseline for all five changed modules.
  `direnv exec . make all` passed, including 2,902 general Python tests and 92 Dagster tests.
  Both review axes found no blockers. Keep the four consumer protocols separate because their
  option requirements differ. The wider baseline remains open below.

  Cleared 13 report-location Mypy errors. Five Dagster payload and output modules now use the
  existing local-path-or-S3 location type. All 39 focused tests pass. Executable function
  bodies match the baseline. Local report persistence and mocked S3 dispatch preserve their
  locations and payloads. `direnv exec . make all` passed, including 2,902 general Python tests
  and 92 Dagster tests. Both review axes found no blockers. The wider baseline remains open
  below.

  Cleared 12 spatial Mypy errors. Four geometry owners now accept read-only mappings and
  sequences for polygon inputs and bounds. All 102 focused tests pass, including immutable
  polygon lookup, hit counts, and nearest-block selection. The four owners and the updated test
  module pass Mypy. The new test exposes 14 static errors with the original signatures.
  Executable function bodies match the baseline. `direnv exec . make all` passed, including
  2,903 general Python tests and 92 Dagster tests. Both review axes found no blockers. The
  wider baseline remains open below.

  Cleared seven direct-ODM transition and publication Mypy errors. The four consumer owners now
  use read-only protocol properties to accept frozen contexts and transition views. Execution
  dictionaries remain mutable. All 34 focused tests pass, and executable ASTs match across all
  14 direct-ODM batch modules. All 39 protocol attribute reassignments fail static checks.
  `direnv exec . make all` passed, including 2,903 general Python tests and 92 Dagster tests.
  Both review axes found no blockers. The wider baseline remains open below.

  Completed the remaining baseline on 2026-09-06. `make mypy` now checks all 1,010 tracked
  first-party source files. Both `make lint` and `make all` include this gate. Corrected
  consumer protocols, command signatures, JSON value narrowing, and S3 client contracts.

  Development dependencies now include the required libraries and stubs. README documents the
  deployment-only import allowances and the API coverage limit. The gate retains every
  first-party source module from the original inventory. Regenerated the failure-logging
  ConfigMap to preserve source parity.

  All 798 numeric conversion results and exceptions match the baseline. All 13 byte-preview
  edge cases also match. Real boto3 construction and local URL signing pass.
  `direnv exec . make all` passed with 2,904 general Python tests and 95 Dagster tests.
  Documentation checks passed. Standards and intent review found no blockers.

- [x] Resolve the wider first-party Mypy baseline. Cleared the 113 errors in 59 files under the
      documented development and deployment import policy. `make mypy` uses the tracked
      maintainability inventory. The clean result covers 1,010 source files, including the new
      gate command. The original diagnostics remain in `tmp/task-mypy-baseline/before.txt`. The
      full gate log is `tmp/task-mypy-baseline/make-all-final.log`.

- [x] Resolve the local output assumption in `dagster_sorted_metadata_parallel.py`. The merge
      rejects an S3 `output_path` before partial reads or report writes. Local output keeps all
      six companion reports. `final_report_root` publishes all seven artifacts to S3. Three
      regression cases cover local output, S3 publication, early rejection, and lock release.
      Both Mypy errors now pass.

- [ ] Extend the S3-backed Kubernetes failure logging described in
      `scripts/FAILURE_LOGGING_IMPLEMENTATION.md`. Add a non-email alert channel, such as Slack
      or a dashboard webhook, beside the existing SMTP alerts. Add a log retention policy that
      cleans up old bundles. Collect failure-rate metrics and give them a viewing surface.

- [/] we're using ConfigMaps to store runtime code, when the files should be in the container
      image; this is fine for dev/testing, but once the code is stable, we should bake it into
      the image and remove the ConfigMaps

  Migrated the PurpleAir and Weather.gov collectors to a shared, digest-pinned image. Their
  read-only production Jobs passed, and their old source ConfigMaps were removed. The CVAT
  autoscaler and Dagster health CronJobs now use the operations image. Their read-only checks
  passed. The migration removed their two source ConfigMaps. Build and runtime evidence is in
  `tmp/task-runtime-images/`.

  `direnv exec . make all` passed with 2,922 general tests and 95 Dagster tests. Both review
  axes found no slice blockers. Build-tooling follow-ups: rename the shared field-capture
  builder to match its wider role, and add one command to update paired image digests.

  Remaining: migrate the shared failure-logging and monitoring bundles after the preceding
  feature is stable. Preserve chart-owned bootstrap scripts and per-run development assets.
  Recover and assign repository owners for the five InfluxDB source bundles listed below before
  replacing their workloads. Keep this item open until those migrations pass live checks.

- [ ] Recover source and deployment owners for the live `nrp-thingsboard` ConfigMaps
      `influx-bridge-script`, `influx-metadata-snapshot`, `influx-restore-drill`,
      `influx-standby-reconcile`, and `influx-watchdog`. No matching source owner was found in
      this repository. Preserve the live source, configuration, and rollback manifests. Package
      each stable workload in an image, verify its data contract, then remove its code mount.

- [ ] centralize the manifest of 'bad' cluster nodes; implement a periodic review of the list
      and remove nodes that have been fixed
