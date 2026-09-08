<!-- working-on: Extend the S3-backed Kubernetes failure logging described in `scripts/FAILURE_LOGGING_IMPLEMENTATION.md`. Add a non-email alert channel, such as Slack or a dashboard webhook, beside the existing SMTP alerts. Add a log retention policy that cleans up old bundles. Collect failure-rate metrics and give them a viewing surface. -->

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

- [x] Bring `map/README.md` to 1.8 violations per 100 words or better.

- [x] Audit the subsystem documentation for accuracy.

- [x] Audit the repository-level documentation for accuracy.

- [/] Extend the S3-backed Kubernetes failure logging described in
  `scripts/FAILURE_LOGGING_IMPLEMENTATION.md`. Add a non-email alert channel, such as Slack or
  a dashboard webhook, beside the existing SMTP alerts. Add a log retention policy that cleans
  up old bundles. Collect failure-rate metrics and give them a viewing surface.

  Implemented the optional HTTPS webhook with separate transition state. Added the S3 lifecycle
  preview and apply command, plus HTML and JSON failure-bundle rate reports. The live read-only
  preview found 322 bundles, including nine in the trailing seven days. No lifecycle policy was
  present. The local HTTPS failure and recovery test passed.

  `direnv exec . make all` passed with 2,922 general Python tests and 95 Dagster tests. The
  report passed browser inspection. Both review axes found no implementation blockers.

  Remaining: select the webhook destination and production retention period. Configure the
  receiver and verify external delivery. Production workloads now use the updated shared
  failure runtime image. Review the live lifecycle preview before applying retention. Then
  verify the stored policy and later expiration. The report is an on-demand snapshot of
  captured failures, not a failed-run percentage. Local evidence is in
  `tmp/task-failure-logging/`.

- [x] we're using ConfigMaps to store runtime code, when the files should be in the container
      image; this is fine for dev/testing, but once the code is stable, we should bake it into
      the image and remove the ConfigMaps

  Migrated the PurpleAir and Weather.gov collectors to a shared, digest-pinned image. Their
  read-only production Jobs passed. The migration removed their old source ConfigMaps. The CVAT
  autoscaler and Dagster health CronJobs now use the operations image. Their read-only checks
  passed. The migration removed their two source ConfigMaps. Build and runtime evidence is in
  `tmp/task-runtime-images/`.

  `direnv exec . make all` passed with 2,922 general tests and 95 Dagster tests. Both review
  axes found no slice blockers. Build-tooling follow-ups: rename the shared field-capture
  builder to match its wider role, and add one command to update paired image digests.

  Completed the shared failure-logging and monitoring migration after the feature commit.
  Fifteen live CronJobs now copy scripts from the pinned failure runtime image before their
  application starts. Six read-only image checks passed across the deployed image families.
  Scheduled alert and deadman runs passed. Removed both shared source ConfigMaps after checking
  that no active workload used them. Development ConfigMaps and chart-owned bootstrap scripts
  remain supported. Evidence is in `tmp/task-logging-runtime/`.

  The final `direnv exec . make all` gate passed 2,930 general tests and 95 Dagster tests. It
  also passed formatting, lint, type, and build checks.

- [x] Recover source and deployment owners for the live `nrp-thingsboard` ConfigMaps
      `influx-bridge-script`, `influx-metadata-snapshot`, `influx-restore-drill`,
      `influx-standby-reconcile`, and `influx-watchdog`. Recovered the source and five
      deployment manifests under `dashboard/influxdb/runtime/`, with original source hashes and
      rollback exports. Built and deployed pinned Python and restore images. Read-only checks
      passed for all five programs. Both backup pools restored successfully. Bridge watermarks
      advanced for both targets after rollout. Removed all five source ConfigMaps after their
      active users stopped. Evidence is in `tmp/task-influx-runtime/`.

- [x] centralize the manifest of 'bad' cluster nodes; implement a periodic review of the list
  - Registry and review procedure: `config/README.md`. Weekly deadline check:
    `ihv-cluster-node-review`.
  - [ ] Complete the first evidence review by 2026-09-14 and remove nodes that have been fixed.

- [x] Improve runtime image release maintenance. Add one command to update the shared logging
      image digest across its 20 workload definitions. Preserve volume names and init order.
      Reuse the builder source-copy loop and rename the builder for its wider role. Pin the
      existing tag-only restart application images to digests. Completed with
      `python3 -m scripts.update_failure_runtime_image` and
      `scripts/build_runtime_image_in_k8s.sh`. The eight restart application references retain
      the existing tag and now include its verified registry digest.

- [x] Review the recovered InfluxDB code after the image migration. Clarify bridge connection
      and timestamp helper names. Assess a typed organization/bucket target. Compare snapshot
      and watchdog Bolt checks before sharing validation because their payload boundaries
      differ.

  Completed the helper names, explicit connection cleanup, and immutable `BucketTarget`.
  Finished the recovery subtasks below with additive storage and database-backed tests. Details
  are in `dashboard/influxdb/runtime/README.md`. Deployed on 2026-09-07. Both targets are
  advancing through historical replay, and all ten live watchdog checks passed.

  - [x] Scope telemetry identity and reverse-repair state by organization and bucket. Reviewed
        the live legacy key and a one-hour source sample. Preserved legacy tables and added
        target-scoped tables. Each target bootstraps from its earliest retained Influx point.
  - [x] Parse watchdog metadata before validating `kv`. Shared raw Bolt checks now reject
        malformed envelopes, small or zeroed payloads, and oversized input.
  - [x] Resolve reverse-repair routing. All bridge operations now target primary directly.
  - [x] Add the bridge-watermark check. The watchdog detects missing, stale, and stalled target
        state while allowing historical catch-up with recent persisted progress.
  - [x] Enforce the reverse point cap within each hour. Synchronous batches checkpoint
        progress, resume capped work, and charge attempts only when an hour starts writing.
