# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- [ ] Diagnose repeated CVAT worker liveness timeouts. A direct annotation-worker probe passed
      in 9.413 seconds against a ten-second limit. Check probe startup cost and current restart
      rates before changing health limits.

- [ ] Complete the platform repairs identified by the September 10 probes: node image
      content/transfer failure, Northwestern DNS/network loss, runtime instability, southeast
      Ceph slow operations, and the per-CronJob scheduling gap. Scoped exclusions are in place;
      obtain platform logs and rerun the probes before closing these causes. See the
      [platform follow-up](dashboard/monitoring/incidents/2026-09-10-platform-followup.md).

- [ ] Complete the namespace inventory for `ihv-jupyterlab` and `ihv-llm` with authorized read
      access. Current Kubernetes requests return HTTP 403.

- [ ] Confirm that the old gateway process on `nautilus1.sox.net` has stopped, then remove Pod
      `thingsboard-native-gateway-55b4cbc68b-xdlvv`, stuck terminating since August 30. The
      namespace cleanup removed 29 obsolete objects and preserved storage. See the
      [cleanup audit](dashboard/monitoring/incidents/2026-09-10-namespace-cleanup.md).

- [ ] Close the remaining September 10 platform alert causes. Obtain image-pull, Ceph, DNS, and
      CronJob controller logs for the recorded windows. Review the new node exclusions by
      September 17. Reassess PostgreSQL memory under representative demand. Backup recovery,
      idle NodeODM suspension, PostgreSQL CPU sizing, and the deployed Dagster health fix are
      complete. Mac alerts matched credential maintenance, and fresh local checks passed. See
      the [alert investigation](dashboard/monitoring/incidents/2026-09-10-alert-causes.md).

- [x] Complete ThingsBoard credential containment. Gateway log redaction is deployed. The
      archive, administrative client, Weather.gov and PurpleAir use the shared HTTPS endpoint
      accepted by the user. Shared ingress logging remains outside the verified scope. Replace
      the exposed tenant-admin key, invalidate affected sessions, and coordinate device-token
      rotation with all producers. Community Edition 4.3.1.3 customer permissions are not
      strictly read-only. See
      [the security review](dashboard/chirpstack/credential-transport-review-2026-09-09.md).

  September 10: replaced the archive verifier key and disabled the exposed key. Live storage
  reads passed, and the old key returned HTTP 401. The replacement expires at
  `2026-10-10T15:25:32.157000+00:00`. Replace it before expiry. Password replacement and
  access/refresh rejection passed. Rotated 26 archive tokens and both collector tokens. Updated
  ChirpStack and archive variables, plus both collector Secrets. All 28 old tokens returned
  HTTP 401, and all replacements returned HTTP 200. Replay resumed. Both collector verification
  Jobs completed. The user confirmed RAK12027 is not deployed. It is inactive and pending
  deployment, and does not block tasks. Replaced its unused token without producer changes. Its
  old token returned HTTP 401 and its replacement returned HTTP 200. All 29 tenant device
  tokens are now replaced. Stored-value checks passed for 25 fixed frames covering all active
  archive DevEUIs. EM300-DI has authentication proof only. The 14 focused tests and repository
  lint passed. Evidence is in `tmp/task-credential-containment/`.

- [ ] Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the
      SDI-12 and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical
      measurement keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with
      duplicate and conflict rejection. Do not issue 0x31 history requests until this is
      complete; the current risk is recording recovered observations as new data. See the
      Dragino and SenseCAP guardrails in [dashboard/CHIRPSTACK.md](dashboard/CHIRPSTACK.md).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.
  - Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting,
    and PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a
    recent locally stored record.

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

- The RAK seismic prototype is inactive and not deployed, pending future deployment. The user
  confirmed this status on September 10. Exclude it from active-fleet delivery, RF-loss and
  recovery completion criteria. It must not block unrelated tasks. Configure its current
  credentials, verify joining and telemetry, and validate persistent buffering before
  deployment.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

- [ ] Replace or renew the archive verifier key before `2026-10-10T15:25:32.157000+00:00`. Its
      current permissions remain tenant-admin. Implement strict read-only verification through
      an operation and device allowlist before claiming reduced permissions. Preserve
      credential identity checks and verified replay. See the credential transport review.

- [ ] Make the collector-token maintenance helper resumable before reuse. Reconcile old/new
      server and Secret states while keeping incomplete producers suspended. The September 10
      cutover completed for both collectors; this is failure-recovery hardening for the helper
      in `tmp/task-credential-containment/rotate-collector-tokens.py`.

- [ ] Diagnose the combined credential inventory helper's remote timeouts before reuse. Three
      runs stopped before any remote output. Separate SSH, input, database and exact
      remote-stage probes passed. The cause is unproven. Scripts and evidence are in
      `tmp/task-credential-containment/`.

- [/] generate a list of sensors (including their 'nice' labels and block/slope) that are
  dropping packets due to rf signal issues; give a brief summary of things we have done to
  mitigate these issues, and how effective they have been; give a brief list of additional
  steps we could take to improve without adding new hardware.

  The September 6–9 report covers 25 active devices. See the
  [sensor RF report](dashboard/chirpstack/sensor-rf-summary-2026-09-09.md) for 12 likely
  RF-loss candidates, labels, trial results, and recommendations. Each quad counts as one
  device.

  Attribution remains open. Obtain Kona receiver/forwarder logs to exclude loss before primary
  broker acceptance. Of 1,141 candidate gaps, 1,140 are absent from the gateway archive.
  ChirpStack rejected the remaining packet after reception.

- [x] Diagnose the SE0X-LS-4 frame 44323 rejection at 2026-09-07T01:59:13Z. A valid-CRC FPort 2
      measurement reached the gateway, but ChirpStack logged `min margin value is -32`. Inspect
      MAC-response parsing and preserve the archived frame for a regression case. See
      [RF attribution evidence](dashboard/chirpstack/reconciliation/2026-09-09-sensor-rf-attribution.json).

- [x] Diagnose ATMOS frame 133150 missing from ThingsBoard at 2026-09-09T02:30:10.797214Z.
      Native ChirpStack, the MQTT archive, and external PostgreSQL retain the packet. The
      delivery ledger reports success. Verify ThingsBoard persistence and repair the original
      timestamp without overwriting existing values. See the RF attribution evidence above.

- [x] Repair the malformed SE0X DevStatusAns path in firmware or a tested ChirpStack parser.
      The parser repair is deployed and daily status polling is restored. Preserve the captured
      `06 fe fd` regression and integrity checks. See the
      [packet incident](dashboard/chirpstack/packet-processing-defects-2026-09-09.md).

- [x] Add durable ThingsBoard retries with isolation for permanently failed messages and
      storage reconciliation. The deployed archive verifies source values before it settles
      delivery and retries each missing write independently. Current device credentials are
      checked on each attempt. The shared ThingsBoard queue is unchanged. All 25 active devices
      passed the live preflight. See the packet incident above.

- [ ] Audit ThingsBoard time-range boundaries in `thingsboard_telemetry_window_reads.py` and
      callers. Equal start/end timestamps returned no data for a known stored point; a window
      from one millisecond before to one millisecond after returned it. Correct the
      inclusive-bound contract and add a meaningful regression before using exact-point reads
      as overwrite guards. The ATMOS recovery preflight limitation is in the incident.

- [ ] Recheck utilization after resource changes over a fresh 72-hour window. Preserve database
      cache performance. Measure a representative GPU embedding run and S3 sync. Restore
      kubelet metrics for the five pods on `v100-cc-star-01.noc.ucsb.edu`. See the
      [resource sizing review](dashboard/monitoring/incidents/2026-09-09-resource-sizing.md).
      Review the temporary Influx standby node selector after the Ceph mount timeout on
      `bw6600-02.ts.fresnostate.edu` is resolved.

- [ ] Reassess TimescaleDB memory after historical replay finishes. Its memory request and
      limit are now 16 GiB to preserve cache performance. Reduce resources only if sustained
      idle capacity warrants it. Per the user, allocations at or below 1 CPU and 2 GB RAM are
      exempt from utilization penalties.

- [ ] Resolve the cause of the 2026-09-09 archive dead-man scheduling gap. The last Job
      completed at 15:26:32 UTC. The next Job was created at 15:43:33 UTC. Scheduling
      recovered, but the controller cause is unproven. Obtain platform controller logs for that
      window. See
      [incident evidence](dashboard/monitoring/incidents/2026-09-09-memory-deadman.md).

- [ ] Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
      counter, FPort, raw payload, and receive metadata. This prevents another situation where
      only sink-arrival timestamps survive and canonical backfill becomes impossible. Much of
      this work has been done, confirm the implementation and complete any remaining steps.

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

- [x] Separate report queue waiting from Kubernetes processing deadlines and prevent expiry
      under active nightly uploads.

  Deployed the report admission coordinator and sensor. At the initial check, replacement
  report `e54d5fe5-74e8-4a80-aff3-0c94cb637f59` stayed in `QUEUED` with its S3 ticket and no
  pods while the upload owned the inventory. Both Dagster deployments use the verified
  admission image. Live isolated S3 checks passed for admission, ticket validation, and
  terminal-worker cleanup. `direnv exec . make all` passed with 3,113 general Python tests, 17
  skips, and 116 Dagster tests.

  Connected UniFi Teleport and installed the prepared uploader release on the Studio. The
  installed wrapper and lock module match the release SHA-256 values. Rollback copies are in
  `~/ihv-maintenance/lock-clocks-20260908/previous/` on the Studio. The installed lock passed a
  clock-driven check: upload ownership survives three days and blocks reports until release.
  The installed CLI runs with Homebrew Python 3.14.7. The wrapper uses this Python selection.
  Live inspection found an admitted report with an inventory ticket. Evidence for this
  installation is in `tmp/task-lock-clocks-resume/`.

- [x] Bound the ordinary Dagster queue wait after inventory admission. An admitted run can
      still wait for a normal run slot. Its step refuses an expired or insufficient lease, but
      this second queue has no separate timeout. Add delayed-launch coverage near lease expiry.

  Added a one-hour start deadline after inventory admission. The deadline leaves twelve hours
  of ticket life for processing. The sensor fails overdue queued runs, and delayed workers
  reject the same deadline before reading media. Started runs keep their processing limit. Both
  deployed Dagster services match the verified image and source hashes. Live isolated S3 checks
  passed for queue timeout, delayed-worker rejection, and verified ticket cleanup. No legacy
  admitted runs remained queued during deployment. The existing report stayed started. Both
  review axes found no implementation blockers.

  `direnv exec . make all` passed with 3,114 general Python tests, 17 skips, and 120 Dagster
  tests. Manifest checks passed after the image update. Evidence is in
  `tmp/task-admitted-queue/`.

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

- [x] create jupyter notebook for exporting sensor data
  - [x] support filtering in various ways, such as by date range, sensor type, block, etc.
  - [x] support different export formats: CSV, JSON, and Excel.
  - [x] pull from public-readable source so this can be run without needing authentication.

  The Sensor Data profile is deployed in JupyterHub release 27. Its pinned image includes the
  notebook and all dependencies. A full run in the user server exported 64,179 observations to
  CSV, JSON, and Excel, with matching row counts and no warnings. The notebook and exporter
  hashes match the checkout. Outputs and the executed notebook remain in the user's persistent
  home. Evidence is in `tmp/task-sensor-export/hub-execution-summary.json`.
  `direnv exec . make all` passed: 3,128 general tests, 17 skips, and 120 Dagster tests.
  Standards and Intent reviews found no blockers.

- [x] Consider a bound InfluxDB server object for the runtime client. `host` and `token` travel
      together at every callsite, so binding them once would remove the threaded `TOKEN`. The
      names `api` and `runtime_support` also do not say InfluxDB, and both kept their earlier
      callers' vocabulary.

  Keep `watchdog.flux()` separate. It posts `application/vnd.flux`, accepts CSV, waits 120
  seconds, and returns decoded text. `api()` sends and decodes JSON with a 60-second wait.
  Merging them needs four more parameters and makes the shared client shallower.

  Reviewed both JSON callers and retained the stateless helper. Both programs use one token for
  the primary and standby servers; health checks omit the token. A bound object would move
  arguments into fields without owning a connection or hiding more request behavior. The
  InfluxDB runtime directory supplies the naming context. The shared module also owns log
  output and UTC formatting, so a client-only name would misstate its scope. Keep the separate
  Flux contract. This decision changes no runtime code.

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
