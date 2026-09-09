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
  it from the production inventory. wx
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

- [x] Recover the nightly sorter and S3-to-CephFS mirror after the September 8 alerts.

  The sorter could not execute its logging wrapper. The shared runtime image retained
  non-executable shell file modes. Set execute permission in the image and add a regression
  that failed before the fix. The rebuilt wrapper passed a live rclone-container check. The
  mirror also hit Kubernetes DNS and container-runtime startup failures. Fresh probes passed on
  both affected nodes and read the Pacific CephFS data directory. Recovery runs use the rebuilt
  image and a node that passed the same storage probe.

  Updated all 20 source image references and 15 live CronJob templates. The sorter recovery job
  completed in 3 minutes 17 seconds at `2026-09-09T03:18:52Z`. It published
  `s3://ihv-cenic/_test/SORTED_2026-09-09.txt` and the JSON report. Both sorter alerts cleared,
  and the Slack transition state confirms recovery delivery. The mirror recovery job
  `ihv-s3-to-cephfs-nightly-manual-permissions-0908` completed at `2026-09-09T04:57:53Z`, after
  1 hour 42 minutes 14 seconds. It copied and verified 236.807 GiB of media and other files.
  The mirror released its lease and updated its CronJob success time. All Prometheus alerts for
  both CronJobs cleared. Evidence is in `tmp/task-cron-alerts/`.

  `direnv exec . make all` passed: 3,114 general Python tests, 17 skips, and 116 Dagster tests.

- [/] Separate report queue waiting from Kubernetes processing deadlines and prevent expiry
  under active nightly uploads.

  Deployed the report admission coordinator and sensor. Replacement report
  `e54d5fe5-74e8-4a80-aff3-0c94cb637f59` remains in `QUEUED` with its S3 ticket and no pods
  while the current upload owns the inventory. Both Dagster deployments use the verified
  admission image. Live isolated S3 checks passed for admission, ticket validation, and
  terminal-worker cleanup. `direnv exec . make all` passed with 3,113 general Python tests, 17
  skips, and 116 Dagster tests.

  The uploader change passed the installed-wrapper tests. It retains a durable ticket after
  failure and requires verified writer termination before recovery. Mac installation remains
  blocked by the disconnected UniFi Teleport route. The current upload still uses its earlier
  finite lease. The atomic installer and release package are in `tmp/task-lock-clocks/`.

- [ ] Bound the ordinary Dagster queue wait after inventory admission. An admitted run can
      still wait for a normal run slot. Its step refuses an expired or insufficient lease, but
      this second queue has no separate timeout. Add delayed-launch coverage near lease expiry.

- [x] Repair the Mac Studio nightly-upload coordination timeout.

  The 2026-09-08 upload waited six hours behind a Dagster report lease that lasted 13 hours.
  Increased the wrapper's default S3 queue wait to 14 hours. Explicit overrides and local lock
  settings remain unchanged. The clock-driven regression failed before the fix and passed
  afterward. `direnv exec . make all` passed with 3,110 general Python tests and 95 Dagster
  tests. Installed the wrapper through the repository helper and verified its SHA-256 on the
  Studio. The restarted upload passed reconciliation and entered file transfer at 18:42:34 UTC.
  Three later watchdog observations were healthy, and the Slack deadman state returned to `ok`.
  The full backup was still running at verification. Evidence is in `tmp/task-nightly-upload/`.

- [x] Add bounded recovery for Dagster workers blocked before startup by shared-volume mount
      failures.

  Report run `ee12eb72-4e78-4319-8437-722c8323f853` hit its 12-hour deadline on 2026-09-08.
  Saved S3 health logs show twelve extraction workers blocked by Ceph `FailedMount` errors. The
  run recorded 810 successful steps but never reached the final report merge. Read-only probes
  later mounted the same PVC on both retained failed-pod nodes and a control node. Current
  mount recovery does not complete the failed report. Keep startup recovery separate from the
  uploader's queue-wait limit, and retain ownership checks before releasing any report lease.

  Deployed a five-minute pre-start mount check in the Dagster step-health adapter. It replaces
  only unchanged Job-owned Pending pods that have mount errors and no started containers.
  Kubernetes counts each replacement against the existing two-retry budget. Active processing
  keeps its four-hour limit. Live fixtures verified recovery after one replacement and terminal
  failure after three attempts. The cluster image and running webserver verified the same
  source hash and 300-second default. Both Dagster deployments and the run launcher use the new
  image. `direnv exec . make all` passed with 3,110 general Python tests and 106 Dagster tests.
  Evidence is in `tmp/task-dagster-startup/`. This change applies to new runs and does not
  regenerate the earlier failed report or release another operation's S3 lease.

- [x] Reduce the legacy prose debt that `make prose` measures.
  - [x] Remove unnecessary em dashes from all tracked repository text, including escaped JSON
        strings. Preserve the necessary exceptions below.

  - [x] Bring all 53 tracked first-party Markdown files outside vendor and archive paths to the
        `make prose` threshold of 2.5 or below. The initial audit found nineteen above that
        threshold. Preserve commands, identifiers, links, numbers, and task states.

  Removed all 135 em dashes from the ten affected Markdown files. The final scan also covers
  source labels, shell text, manifests, QGIS labels, notebooks, and escaped JSON strings.
  Regenerated the Nerfstudio notebook from its source modules. Dependency and image-source
  lists are machine inputs, not prose. Their versions, paths, and runtime settings stay intact.

  Necessary text exceptions:

  - `dashboard/purpleair/dashboard_chart_specs.py`: keep `DASHBOARD_TITLE` as the exact live
    lookup key. Changing it would make provisioning create a duplicate dashboard.
  - `dashboard/thingsboard/purpleair.json`: keep the matching dashboard title and names. Widget
    display titles now use hyphens.
  - `dashboard/purpleair/reconciliation/public_dashboard.json` and
    `dashboard/thingsboard/reconciliation/growing_degree_days_live.json`: preserve observed
    values in historical live-verification records.
  - `dashboard/thingsboard/VARIABLES`, `dashboard/thingsboard/thingsboard_inventory.json`, and
    `dashboard/thingsboard/thingsboard_variables.json`: preserve titles recorded by the live
    inventory audit.
  - `CHANGELOG.md.bak`: preserve historical release text and the unrelated archive rotation.

  Binary exceptions retain their original bytes. A matching byte sequence is not editable
  prose:

  - `GIS/ihv-map.pdf`: binary map artifact.
  - `reference/METERModbusUtility-v1.0.2.exe`: third-party executable.
  - `reference/RAK12027 WisBlock Earthquake Sensor/How to Make Your Own WisBlock Sensor Board - RAKwireless Learn.pdf`:
    third-party reference PDF.
  - `reference/SDI-12-LS Lorawan converter/Firmware/SDI12-LB_v1.3.zip`: firmware archive.
  - `reference/SDI-12-LS Lorawan converter/SDI-12-LB_LS -- SDI-12 to LoRaWAN Converter User Manual - DRAGINO.pdf`:
    third-party reference PDF.

  All other tracked text is free of literal and JSON-escaped em dashes. Validation and the
  complete score audit are in `tmp/task-prose-complete/`. This is a repository-text cleanup,
  not a live deployment or a new audit of external services.

- [ ] create jupyter notebook for exporting sensor data
  - [ ] support filtering in various ways, such as by date range, sensor type, block, etc.
  - [ ] support different export formats: CSV, JSON, and Excel.
  - [ ] pull from public-readable source so this can be run without needing authentication.

- [ ] Consider a bound InfluxDB server object for the runtime client. `host` and `token` travel
      together at every callsite, so binding them once would remove the threaded `TOKEN`. The
      names `api` and `runtime_support` also do not say InfluxDB, and both kept their earlier
      callers' vocabulary.

  Keep `watchdog.flux()` separate. It posts `application/vnd.flux`, accepts CSV, waits 120
  seconds, and returns decoded text. `api()` sends and decodes JSON with a 60-second wait.
  Merging them needs four more parameters and makes the shared client shallower.

- [x] Audit the subsystem documentation for accuracy.

- [x] Audit the repository-level documentation for accuracy.

- [x] Extend the S3-backed Kubernetes failure logging described in
      `scripts/FAILURE_LOGGING_IMPLEMENTATION.md`. Add a non-email alert channel, such as Slack
      or a dashboard webhook, beside the existing SMTP alerts. Configure log retention
      according to the owner decision below. Collect failure-rate metrics and give them a
      viewing surface.

  Implemented the optional HTTPS webhook with separate transition state. Added the S3 lifecycle
  preview and apply command, plus HTML and JSON failure-bundle rate reports. The live read-only
  preview found 322 bundles, including nine in the trailing seven days. No lifecycle policy was
  present. The local HTTPS failure and recovery test passed.

  `direnv exec . make all` passed with 2,922 general Python tests and 95 Dagster tests. The
  report passed browser inspection. Both review axes found no implementation blockers.

  Configured Slack on 15 production CronJobs in the `ihv-cenic` and `nrp-thingsboard`
  namespaces. The cluster delivery test received HTTP 200 for failure and recovery. Duplicate
  sends were suppressed. Existing recovery settings remain in effect.

  The owner selected indefinite retention on 2026-09-08. Live S3 inspection confirmed no
  lifecycle rules, with 390 bundles totaling 9,794,381 bytes. Do not apply expiration. The
  report is an on-demand snapshot of captured failures, not a failed-run percentage. The Slack
  release passed `direnv exec . make all` with 3,108 general Python tests and 95 Dagster tests.
  Local evidence is in `tmp/task-failure-logging/` and `tmp/task-slack/`.
