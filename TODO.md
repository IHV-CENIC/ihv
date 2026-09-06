# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See
  [CHIRPSTACK.md (line 482)](/Users/josephording/Downloads/ihv/CHIRPSTACK.md:482).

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

- [ ] Simplification and documentation sweep: candidates checked and rejected. Re-check after
      the code changes. No production module is over 500 lines. The maintainability audit
      reports zero exact duplicate groups. Its three same-name similarity candidates are
      rejected: two `_parse_args` pairs are argparse boilerplate that is structurally alike but
      semantically unrelated, and the two `main` functions already share
      `run_json_report_command`, so only their domain arguments remain, which the repository
      deliberately keeps at each callsite. No shell script over 40 lines has three or fewer
      comment lines. Every test function and every shared test fixture carries a docstring. The
      575 definitions that do not are trivial `__enter__`/`__exit__` methods, function-local
      stubs used once directly below their definition, and seven short single-use module
      helpers; a docstring on those would restate the name, which the docs workflow says to
      avoid. No reference document names a module that is not in the tree.

- [ ] 5 test suites remain over 500 lines. Every one has been checked for an ownership seam and
      rejected, so treat this as closed unless the code changes.
      `test_map_ingestion_spatial_assignment.py` (640) and
      `test_map_ingestion_split_candidates.py` (542) each drive one builder in one module, so a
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

- [ ] Establish a clean repository Mypy baseline: add or route optional pandas, InfluxDB
      client, and Matplotlib typing support for the dashboard analytics modules without blanket
      ignores. Next slice: resolve the five import errors in `sensor_notebook.py` and
      `sensor_notebook_sources.py`. Check them with `mypy --explicit-package-bases` so
      namespace modules have consistent names.

- [ ] we're using ConfigMaps to store runtime code, when the files should be in the container
      image; this is fine for dev/testing, but once the code is stable, we should bake it into
      the image and remove the ConfigMaps

- [ ] centralize the manifest of 'bad' cluster nodes; implement a periodic review of the list
      and remove nodes that have been fixed
