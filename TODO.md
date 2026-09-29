# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep only logs and historical data in `tmp/`.

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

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
  S2103. Obtain an explicit supported firmware/storage contract.

- The RAK seismic prototype is inactive, pending future deployment. Exclude it from
  active-fleet delivery, RF-loss and recovery completion criteria. Configure its current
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

Work from the urgency groups below. Restore core services before further regional hardening.
Completed work is recorded in [CHANGELOG.md](CHANGELOG.md). This list retains open work only.
Watch-only entries are recovered incidents, not confirmed current failures. Conditional work
must not make West operation depend on Central recovery or administrator action.

### 1. Immediate: core service health and operational alerts

<!-- working-on: Finish the September 14 node-review failure investigation. -->

- [/] Qualify retained node exclusions before their next reviews. The September 17 review
  retained the four earliest-due exclusions after bounded checks. Their next reviews are
  September 24, with the other 40 records. Both Haosu nodes passed Redis and read-only API
  checks. Map passed PostGIS writes and a fresh-Pod reopen on a disposable PVC. Nebraska could
  not schedule. Nysernet later passed cached Dagster startup and read-only West claim checks.
  Hartford still stalls on the maintained monitoring image without PVC or ConfigMap mounts. The
  same image passed on a control node. Keep exclusions and tenant permissions intact. Repeat
  workload checks on separate days before removal. Include storage, GPU, build, and dependency
  paths where applicable. See the
  [qualification record](k8s/monitoring/incidents/2026-09-17-node-qualification.md). The local
  registry update passed the full gate. Standards and Intent reviews cleared the six record
  changes. The deployed ConfigMap now matches the maintained registry and checker. Keep
  separate-day qualification open. Deployment evidence:
  `/tmp/ihv-node-qualification-deploy-20260917/`. All 44 retained exclusions became due
  September 24. The September 28 scheduled review failed as designed. Review each record with
  current conditions, recent workload failures, and a bounded workload probe before making a
  retain or remove decision. Do not advance dates merely to clear the alert. See the
  [September 28 follow-up](k8s/monitoring/incidents/2026-09-28-node-review-follow-up.md). On
  September 28, separate-day CVAT dependency probes passed on both Haosu nodes. Their Pods and
  Jobs completed, and normal cleanup removed the probes. The image was cached; Haosu-15's
  `CPUFailed=True` node condition persists and needs node-side review by October 1. Haosu-07
  needs a sustained CVAT-path recheck by October 5. A disposable Map PostGIS claim on
  `gp-engine.usd.edu` also passed a separate-day write, checkpoint, and fresh-Pod readback.
  Production database recovery remains untested; retain Map and review it by October 5. A fresh
  September 28 condition readback supported retaining seven other nodes that were `Ready=False`
  or `Ready=Unknown`. One briefly recovered, but a scheduled probe never started and the node
  reverted to PLEG-related `Ready=False`; review it by October 1. The other six are due
  October 5. Four more Ready nodes retained blocking issue or reservation taints through a
  normal-scheduling probe and pre-deployment readback; review them by October 5. A fifth node's
  disk-pressure taint cleared before deployment. A later 50m CVAT read passed there, but normal
  monitoring and Dagster probes could not schedule at their CPU requests. A Nebraska node that
  also cleared its blocking taints passed bounded CVAT, monitoring, and Dagster health startup
  checks. Both remain excluded and need separate-day reviews by October 1. A full read-only
  Dagster health script passed on Tusk but saw no active run Pod. Great Plains Cisco2 passed
  bounded CVAT, Dagster health, and authenticated deadman reads. Keep both excluded until the
  missing path-specific separate-day checks pass; review them by October 1. Northwestern's
  monitoring DNS checks passed again on September 28, including 80 normal and 80 TCP lookups,
  and an authenticated heartbeat read. Its node has been Ready since September 17. Keep its
  exclusion until the earlier failing CoreDNS endpoint path is checked and a scoped release
  avoids an unplanned database rollout; review by October 1. The deployed PurpleAir image
  pulled and a source-only dry run passed on the Nebraska node, but its container ran for 131
  seconds, and the maintained CronJob image and command differ from the live schedule. Keep
  that exclusion until the drift and normal-path latency are checked; review by October 1.
  Great Plains Cisco1 had three scheduled workload probes, but all reached their 180-second
  deadlines during delayed image startup. A CVAT container and an authenticated monitoring read
  started only after their Jobs failed. The disposable Pods later terminated without force
  deletion. Keep its exclusions and recheck with a longer image-pull budget by October 1.
  Nebraska Shore passed its first monitoring heartbeat read after September 17 could not
  schedule; repeat it on a separate day before release and review by October 1. Clemson passed
  a second-day monitoring read, but its container logged an NVIDIA module fallback and removal
  would change database Pod templates; review the warning and plan a scoped release by
  October 5. Mizzou passed monitoring, CVAT, and Dagster health Jobs, but CVAT and Dagster
  health have only one successful day and its Ready condition changed today. Repeat those paths
  and check stability by October 1. USD also passed monitoring, CVAT, and Dagster health Jobs;
  its monitoring path now has two days of evidence, while CVAT and Dagster health need a second
  day. The Dagster check saw no active run Pod. Review USD by October 1. NYU passed a
  separate-day monitoring read and its first direct Dagster health check. Repeat Dagster health
  with an active run path before removing its exclusions; review by October 1. Pitt's
  monitoring and Dagster health Jobs both failed their 600-second deadlines during image pulls;
  neither workload container started. Keep both paths excluded, investigate node-side image
  startup, and recheck the original paths by October 1. Hartford's monitoring Job again failed
  during image startup before the workload ran. Keep its monitoring, Dagster health, PurpleAir,
  and Hartford paths excluded. Diagnose the node startup path and review by October 1. The
  `ry-gpu-16` passed a 50m CVAT Redis and scale read, but normal monitoring and Dagster health
  probes could not schedule at 1 CPU and 500m. Repeat CVAT on a separate day and qualify the
  other two paths when CPU capacity permits; review by October 1. Both Nebraska Shore backup
  nodes passed bounded checks on September 28: the current PostgreSQL image started from cache
  on c5930, and a disposable Job attached and read the backup claim on c5226. Retain both
  exclusions until a fresh image pull, separate-day mount, and full writable backup path are
  qualified as applicable; review by October 1. The remaining 12 records received individual
  September 28 reviews. Nine Dagster dependency Jobs passed with the current image at the run
  Pod's 4 CPU/16 GiB request. The West A100 run Job could not schedule for lack of CPU and
  failed its 600-second deadline. Chase02 and Haosu18 passed local Kaniko scratch builds at the
  maintained build request. Keep all exclusions until active run and step, full build, and
  stability checks pass as applicable; review by October 1. The deployed registry matches the
  maintained file and has zero due records on September 29. A one-off Job from the deployed
  review CronJob completed and reported no due nodes. See the
  [September 28 follow-up](k8s/monitoring/incidents/2026-09-28-node-review-follow-up.md).

- [ ] Confirm a full Mac Studio checksum audit after the July 3 path alignment. The September
      27 scheduled audit still reports `failing`. Targeted local and S3 hashes and inventories
      match, but they do not replace a full content audit. The earlier run read 3.092 TiB from
      the raw tree and took about 20 hours. The Tailscale file move completed at 04:48 UTC on
      September 29 with 9,816 of 9,816 files moved and zero errors. The installed Mac Studio
      LaunchAgent started a full read-only audit at 04:50 UTC. Its state is `running`; wait for
      the terminal result. Keep the independent `checksum-audit` alert until the full run
      passes. The separate September 28 ThingsBoard backlog settled after lossless companion
      values passed live readback. See the
      [September 28 review](k8s/monitoring/incidents/2026-09-28-archive-health-recurrence.md).

### 2. Next: data protection and regional recovery

- [/] Implement West-primary operation with independent regional replicas and tested failover.
  Prioritize the core outcome: healthy West services, independent authoritative data copies,
  continued writes during mirror outages, verified catch-up or reseeding, and coordinated
  failover and return to West. Defer additional instrumentation and unrelated cleanup until
  those recovery paths work. The September 16 scope correction does not require more features.
  Follow [regional storage policy](storage/regional-storage-policy.md). Inventory both
  namespaces: PVCs, object endpoints, authoritative state, database dependencies, and node
  constraints. Verify existing tenant permissions, quotas, and regional storage access. Use
  NRP/Nautilus documentation and live labels for region mappings, not AWS names. Verify compute
  placement, Ceph locations, and S3 endpoints separately. Design every replication and recovery
  step to work without administrator action or new privileges. Use tenant-owned transfer jobs,
  application controls, and database replication.

  - [/] Finish West compute preference for normal sensor, backup, and monitoring workloads.
    Audit remaining normal services and jobs, then verify admitted regions after each rollout.
    Sensor API, ThingsBoard application services, Kafka, ZooKeeper, Valkey, TimescaleDB, proxy,
    bridge, and the tested scheduled jobs have passed West placement checks. Node-review
    execution and its overdue exclusions remain open above. Preserve regional mirrors, hardware
    constraints, quorum, and PVC identities. Roll quorum members one at a time and verify
    replication before continuing. See the
    [operational checkpoint](storage/operational-status-2026-09-15.md).

  - [/] Remove avoidable shared Ceph mounts from Dagster service startup. Startup isolation,
    separate-Pod S3 log reads, West worker recovery, and normal direct-ODM execution passed.
    Finish historical-output and log recovery, then prove independent regional artifact copies.
    Preserve database and run-state semantics. Accessible archive verification does not prove
    completeness against unavailable Central storage. See
    [startup isolation](storage/dagster-startup-isolation.md).

  - [/] Establish tenant-owned regional S3 access and deploy verified artifact copies. Existing
    runtime credentials target West. The authenticated NRP portal now shows the West account,
    but reports East temporarily unavailable. Sign-in is no longer the blocker. The September
    17 authenticated recheck found both East and Central unavailable in the portal. All three
    existing S3 credential Secrets target West. Public HTTPS responses do not prove
    authenticated regional access. Evidence: `/tmp/ihv-regional-artifacts-20260917/`. Recheck
    public-pool access after recovery. The September 29 IHV browser recheck reached the portal,
    but its S3 credential request returned `unauthorized` even after Retry; current East and
    Central availability is unverified. Use tenant-owned credentials, not administrator-only HA
    access. Deploy separate destination jobs with retained versions and prove destination reads
    during source unavailability. The ChirpStack archive now has a verified East CephFS copy,
    made with a tenant-owned Job and read without West S3 credentials. Other artifacts and
    regional S3 access remain open. Keep historical logs and durable approval files in scope.

  - [/] Prepare West primary storage and independent database, object, and filesystem replicas.
    See the [remaining workload inventory](storage/regional-workload-inventory.md). Map and
    ThingsBoard regional copies passed initial TLS, read-only parity, and short mirror-outage
    checks. Verify copies before migrating PVC consumers. Preserve hardware constraints, node
    exclusions, and placement outside West for regional mirrors. Finish Map extended-outage and
    reseed tests with the writer-fencing task below. Retain the initial rehearsal
    connection-failure trace and capture diagnostics if it recurs naturally. For ThingsBoard,
    verify extended outages, expired-history reseeding, credential rotation, and controlled
    promotion. Keep image, settings, and credential-reference parity tests. Synchronize
    credentials before promotion. Use shared generation if more templates are added. Mitigate
    confirmed South East synchronization stalls before another expiration drill. September 17
    probes reproduced 109–156 second fsync stalls on fresh volumes on both Gatech nodes. The
    live receiver also stalled in `WALSync`. The temporary hostname selector is removed.
    Storage-path diagnosis is recorded. A disposable replica with `wal_init_zero=off` still had
    not flushed or replayed the target after 123 seconds. It still waited in `WALSync`. Reject
    sparse initialization as a sufficient mitigation. Qualify another storage path or
    replacement with isolated replay and recovery tests. South East CephFS failed bootstrap.
    South East RBD also exceeded the 60-second replay limit from MGHPCC compute. Neither
    alternative qualified. Keep South East expiration drills paused and preserve its claims.
    Continue independent recovery tests on healthy East and Pacific storage with an isolated
    writer. Do not generate production WAL to retest these failed paths. Evidence:
    `/tmp/ihv-wal-cephfs-20260917/`. A verified mitigation remains open. Evidence:
    `/tmp/ihv-wal-mitigation-20260917/`. Two guarded drills stopped after four WAL switches; an
    alternate Gatech node also failed shared-position checks. Cleanup and subsequent parity
    passed. No drill is running. Preserve both traces, both production mirrors, and
    `thingsboard-postgres-east-expiry-drill`. Do not repeat WAL generation on the same failing
    topology. Post-cleanup parity passed on all five remote copies. The original claims remain
    intact. See [Map replication](storage/map-postgis-regional-replication.md) and
    [ThingsBoard replication](storage/thingsboard-regional-postgres.md).

  - [/] Add independent TimescaleDB replicas and verify recovery. West, East, and Pacific
    copies passed TLS, read-only replica checks, replay, and sampled parity. Short East
    link-outage recovery and an isolated expired-WAL reseed passed. Remaining: extended
    outages, production reseeding, coordinated promotion, and return to West. Verify compatible
    binaries, independent storage, authenticated TLS, parity, and catch-up. Preserve West
    writes, database identities, claims, and bounded source retention. Production uses 128 MiB
    retained WAL and a 4 GiB slot bound. The completed disposable test used 16 MiB and 64 MiB
    respectively. Do not apply those fixture settings to production. Evidence:
    `/tmp/ihv-timescale-recovery-20260916/` and `/tmp/ihv-timescale-pacific-20260916/`. Resume
    the paused handoff fixture only after core service recovery; no production promotion is
    verified.

  - [/] Implement storage selection and application-level writer fencing within tenant
    privileges. Keep recovery read-only if exclusive write ownership cannot be established.
    Controlled Map production handoff through East and back to CNPG West passed, including
    identity, parity, replicated writes, credentials, TLS, and regional monitoring. Native
    remains scaled to zero with its original fenced PVC retained. Verifier cleanup passed.
    Remaining: unreachable-writer fencing, extended primary/mirror outages, network partitions,
    and reseeding. A successful controlled stop does not prove an unreachable writer stopped.
    Verify application progress and measured recovery, then reconcile replicas before return to
    West. Test certificate renewal and include West-pinned health-job scheduling in regional
    failover. Preserve the original fenced claim. See the
    [controlled cutover](storage/map-postgis-controlled-cutover.md) and
    [Map replication](storage/map-postgis-regional-replication.md).

  - [ ] Set recovery-time targets, replica placement, and lag alerts per workload. Define
        change-history retention, free-space limits, and full-resync procedures so a stale
        replica cannot fill primary storage. Verify parity after an extended outage and after
        retained history expires. Target independent copies in other accessible regions.
        Exclude replication mechanisms that require administrator setup.

- [/] Qualify full Influx backup restore fidelity. The September 28 West backup warned for 17
  shard IDs; each is an undeleted metadata group with an empty `shards` list. All 85 referenced
  shards had archives, and an isolated full restore read all 85 and recovered four buckets.
  Four of five historical count windows matched the live primary. In the July 27–August 3 `ihv`
  window, the restore exposed five measurements absent from live: 89,013 extra Flux records.
  Counts for the 52 shared measurements matched exactly, and the archived shard TSM bytes
  matched live. A live shard inspection finds 9,730 `temp_DS18B20` values in its TSM index,
  while a direct live query returns none. The August 11 numeric rebuild recorded accepted
  deletes for the three Dragino measurements. A simple isolated delete and full-restore fixture
  matched its source and did not reproduce this case. Determine why all five measurements
  reappear and how to preserve exact recovery semantics. A read-only archive listing found only
  the shard TSM file, while the live TSM index still contains keys for all five measurements
  and the live server hides them. This strengthens the lost delete/index-state explanation
  without proving each delete path. An isolated delete-then-recreate test rewrote its July TSM
  and removed the old value, so it did not reproduce the live state. Investigate the live
  shard's delete and compaction history. Do not delete metadata or recreate shards without
  evidence. A fresh read-only comparison found the running standby has the same five extra
  measurements and 89,013 July field records as the isolated restore, while the primary has
  none. The August 11 rebuild reported accepted deletes on both servers, so the current drift
  still needs a cause. Do not promote the standby as an exact copy. Verify and repair its
  historical parity before a failover drill. Two July subwindows preserve the 89,013-record
  discrepancy. Four disjoint August windows show a 46,506-record standby count excess in the
  three Dragino measurements. A single full-month primary query returned zero DS18B20 records
  despite 25,684 in shorter August windows. A primary query including shard 53 returned zero;
  one starting at the August 3 shard boundary returned 25,684. Diagnose this range-dependent
  result and use partitioned parity checks. An August 17 full-row comparison found four primary
  DS18B20 points missing from standby, so a delete-only repair is insufficient. All four are
  `327.6` disconnected-probe sentinels, one per SE0X device. A 52,974-row August 17–September 1
  primary comparison found only those four missing standby points. A September 29 isolated
  restore contained all four. Deleting the five disputed measurements through August 16 on that
  disposable copy made the checked ranges match the primary query, but the August 11 canonical
  rebuild report recorded 14,212,738 lines loaded and equal replica counts then. The primary
  may now hide valid history, so do not apply that deletion to the live standby. Determine
  which copy matches canonical source readings and repair the primary query/index path before
  promoting either copy. A fresh September 29 restore with byte-identical shard 58 TSM and the
  same InfluxDB image returned 2,812 DS18B20 rows with either query start; the live primary
  returned zero or six. Its live TSI has deleted and unmarked entries for the same soil series,
  while the restored index has active entries. Test that index-state hypothesis on an isolated
  live-data copy before any production rebuild. September counts match. A September 29
  read-only canonical-source comparison found all 89,010 disputed July Dragino rows on the
  standby match ThingsBoard by device, key, millisecond timestamp, and value; the primary still
  returns none for those measurements. Do not delete those standby rows. An August 3–17
  frame-counter join now matches all 23,710 standby sensor rows to ThingsBoard and identifies
  18 absent frame-counter pairs and their 36 checked sensor values. A review-only source
  artifact lists the 18 FPort 2 counter pairs and 36 values. Its 18 DS18B20 values are the
  documented `327.6` disconnected-probe sentinel. Set the historical parity versus current
  quality policy before writing. The bounded repair has 18 absent frame counters and 18 valid
  SE01 soil values; exact historical parity would add 22 sentinel values, including the four
  August 17 gaps. A bounded primary query found all 18 missing standby frame counters once,
  with original nanosecond times and `dr`/`frequency` tags; a review-only sidecar retains them.
  The primary sensor query still returned no rows in that window. Confirm live source parity,
  use the primary frame times and original tag shapes, then apply a guarded repair and verify
  parity. A fresh standby read found no target frame, timestamp, or nearby one-second
  collision. A review-only plan now records the 18 frame counters and 18 valid SE01 soil points
  with those times and tag shapes. It excludes the 22 sentinel temperatures pending the
  historical policy choice. Repeat live guards before writing. Determine why the standby missed
  the counters. A read-only primary TSM/WAL export matched all 36 source sensor values at their
  primary frame times, while a narrow Flux query returned the frame counter but no soil values.
  The primary query/index path remains open. See
  [the restore drill](storage/influx-full-backup-restore-2026-09-28.md).

- [ ] Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
      counter, FPort, raw payload, and receive metadata. This prevents another situation where
      only sink-arrival timestamps survive and canonical backfill becomes impossible. Much of
      this work has been done, confirm the implementation and complete any remaining steps. The
      maintained MQTT subscriber stores the exact application envelope and nanosecond event
      time before acknowledgement. The envelope contains DevEUI, frame counter, FPort, raw
      data, and receive metadata. The September 4 rollout reported 111,612 application events.
      A fresh September 28 Mac Studio readback over UniFi Teleport counted 294,917 application
      events, 294,923 application receipts, and 333,396 gateway frames. The exact archive
      appears active. A September 28 isolated PostgreSQL restore recovered 295,331 application
      events and 333,864 gateway frames. Full raw-table fingerprints matched the live source at
      the dump snapshot. The probe container and volume were removed. See the
      [restore record](storage/recovery/chirpstack-archive-restore-2026-09-28.md). A consistent
      encrypted dump now has an independent external-volume copy and a private, versioned West
      S3 copy. Full S3 byte readback and an off-host restore matched the source raw-table
      fingerprints. A daily Mac Studio LaunchAgent is installed with internal encrypted staging
      because macOS denies its access to the removable volume. A manual LaunchAgent kickstart
      completed a fresh encrypted dump, private S3 upload, and full readback. Confirm a fresh
      natural scheduled day. Escrow the recovery identity outside its current workstation, add
      retention. The September 28 inventory found only a West rclone remote on the Studio. A
      tenant-owned hourly Job now copies encrypted dumps to a 50 GiB `rook-cephfs-east` claim.
      Both files passed full readback from a separate read-only Pod without West credentials. A
      natural 20:30 UTC controller run passed on an `us-east` node. An East-only Pod then
      served the first ciphertext to an isolated PostgreSQL restore. Counts and full raw-table
      fingerprints matched the earlier off-host restore. Test a West outage and set a retention
      policy before relying on the East claim long term. The hourly copy now fails below 10 GiB
      free, so existing CronJob alerts report a low-capacity claim. At the current dump size,
      the floor permits 152 copies in total if size stays flat; two are already stored. No
      deletion policy is active. The deployed Mac watchdog reports the backup check as healthy,
      and the cluster heartbeat retains only `checksum-audit` as a failed check. The separate
      `chirpstack-archive-backup` heartbeat, cluster deadman, and Prometheus rule give backup
      failure its own alert identity. A September 28 scheduled backup deadman Job passed, and
      Prometheus evaluated the new rule as inactive while the aggregate checksum alert fired.
      Verify end-to-end notification delivery before closing that alert work. An email-bridge
      Job failed during init on `patternlab.calit2.optiputer.net` at 20:29 UTC with
      `context canceled`; a later scheduled Job succeeded. That recovery does not prove
      backup-alert delivery. The live database still uses one local Docker volume. See the
      [backup runbook](storage/recovery/chirpstack-archive-backup.md). The September 28
      ThingsBoard delivery mismatch is resolved in section 1's incident record.

- [ ] Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the
      SDI-12 and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical
      measurement keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with
      duplicate and conflict rejection. Do not issue 0x31 history requests until this is
      complete; the current risk is recording recovered observations as new data. A pure SDI-12
      FPort 3 parser now passes the first two vendor example entries and rejects malformed
      frames. It retains each embedded timestamp and sensor payload without writing to a sink.
      The pure SE01 decoder now emits the canonical `data_*` sink keys at embedded timestamps.
      The shared ThingsBoard replay planner now rejects stored numeric values that conflict at
      the same key and timestamp. The Milesight history caller now splits ThingsBoard reads at
      the per-key limit. A pure decoder for SDI units 4–6 now reproduces each deployed
      profile's flattened keys from retained FPort 2 bytes and a constructed history wrapper. A
      read-only Mac Studio archive audit decoded all 1,077 retained SE01 FPort 3 frames into
      1,235 observations. Two repeat identical device-time values; 1,086 observations carry
      embedded times after archive arrival. Compare these times with canonical source readings
      and set a clock-skew policy before replay. No live SDI FPort 3 response has been decoded.
      A paired SE01 FPort 2 and FPort 3 archive sample exposed a tenfold conductivity scale
      difference in the deployed history codec. The pure replay decoder now matches FPort 2.
      Live codec changes and complete Dragino reconciliation in both sinks remain open. See the
      [SE01 audit](sensors/chirpstack/reconciliation/se01-fport3-archive-audit-2026-09-29.md)
      and the Dragino and SenseCAP guardrails in
      [sensors/CHIRPSTACK.md](sensors/CHIRPSTACK.md).

### 3. Maintenance and other active project work

- [ ] Restore the repository Prettier gate for the three active map documents. `make lint`
      stops at `npm run format:check` because `map/MAY29_CB_VIDEO_FOLLOWUP.md`,
      `map/ODM_QUALITY.md`, and `map/TODO.md` need formatting. Preserve their in-progress map
      edits and run Prettier with their owner before rerunning the full gate.

- [ ] Restore the repository Mypy gate for the committed SAM3 and YOLO code. The September 28
      `make mypy` run found 23 errors in 10 files under `yolo/`, including missing or untyped
      imports, invalid OpenCV arguments, and type errors in export and controller code. The
      changed archive watchdog and deadman modules passed their focused Mypy checks. Fix the
      YOLO typing contracts without weakening the repository gate.

- [ ] Check whether one declared CronJob inventory can keep monitoring lists in step. The
      backup deadman required edits to two alert owner regexes, the coverage table, and test
      inventories. Preserve each alert's different scope and the exact image-reference guard if
      these lists are generated.

- [ ] Reconcile the SAM3 I360 hostname exclusions with the node registry. The September 28
      `make test` run stopped at
      `test_checked_in_outputs_and_all_static_exclusions_are_managed`:
      `yolo/k8s/sam3-i360-p-20260724-dense.yaml` has an unmanaged `NotIn` list. The same two
      hostnames occur in other SAM3 manifests and the semantic controller. Check their incident
      evidence and scheduling need. Register supported exclusions with review dates, or remove
      them after safe workload proof. Keep the existing test strict.

- [ ] Investigate sensor count differences across query intervals. On September 16, the public
      endpoint returned 4,080,626 for a February 1 to March 1, 2026 Pacific count. Counts for
      consecutive days over the same interval sum to 4,154,165. A count after mapping each
      value to 1 gives the same lower monthly total. All 243 daily counts match the January 1
      to September 1 export (28,932,289 rows), while monthly counts sum to 28,806,623. Sampled
      daily raw reads stay within their bounds and have no duplicate exported rows. Determine
      the cause before relying on monthly totals.

- [ ] Prevent JupyterHub checkpoint permission failures across users and profile changes.
      Sensor Data runs as UID 1000, but an existing home can contain a root-owned
      `.ipynb_checkpoints` folder with mode 0755. Opening `sensor-data-export.ipynb` then fails
      with `Unhandled error` when Jupyter creates its checkpoint. Add a shared startup repair
      that preserves existing checkpoints without new privileges. Verify fresh homes, affected
      existing homes, repeated launches, and profile changes. Deploy the fix and verify
      notebook loading and checkpoint creation through Jupyter. The September 16 release adds
      startup repair for an unwritable checkpoint directory, with preserved backups and
      repeated-launch tests. The published image passed fresh-home, affected-home, and
      repeated-launch checks. The restarted user session loads the current notebook and creates
      checkpoints successfully. Follow up on unreadable checkpoint contents and writable
      directories containing unwritable checkpoint files. These cases are outside the current
      repair tests.

- [ ] Prevent recurrence of the InfluxDB idle-shard queue gauge defect. The current standby
      restart is recovery, not an engine patch. Verify an upstream fix or a tested patch that
      clears queued metrics after compaction workers stop. Reproduce the compact-to-idle
      transition before deployment. Keep existing alert thresholds and do not hide single-file
      shards: tombstones can still require real compaction.

- [ ] Reconcile Map PostGIS extension definitions after verified recovery copies exist. The
      running image has PostGIS 3.6.4 libraries, while the installed catalog definitions remain
      3.6.3. `postgis_full_version()` reports that core and topology definitions need an
      upgrade. Rehearse the extension update on a restored copy and verify map, Dagster, and
      archive consumers before changing production. Keep the replication bootstrap free of
      implicit extension upgrades.

- [ ] Recheck utilization after resource changes over a fresh 72-hour window. Preserve database
      cache performance. Measure a representative GPU embedding run and S3 sync. Restore
      kubelet metrics for the five pods on `v100-cc-star-01.noc.ucsb.edu`. See the
      [resource sizing review](k8s/monitoring/incidents/2026-09-09-resource-sizing.md). Review
      the temporary Influx standby node selector after the Ceph mount timeout on
      `bw6600-02.ts.fresnostate.edu` is resolved.

- [ ] Reassess TimescaleDB memory after historical replay finishes. Its memory request and
      limit are now 16 GiB to preserve cache performance. Reduce resources only if sustained
      idle capacity warrants it. Per the user, allocations at or below 1 CPU and 2 GB RAM are
      exempt from utilization penalties.

- [ ] Diagnose IHV MCP search latency. The authenticated proxy lists search/fetch, but an `IHV`
      search did not finish before cancellation after 130 seconds on September 15. Compare
      direct server and proxy requests, inspect retrieval logs, and verify a bounded search
      response before closing this item.

- [/] Share packet-permanent storage diagnostics through one standalone payload. Preserve the
  common query, device filtering, output fields, and detailed renamed-device errors.

- [ ] Complete the namespace inventory for `ihv-jupyterlab` and `ihv-llm` with authorized read
      access. Current Kubernetes requests return HTTP 403.

- [ ] Make the collector-token maintenance helper resumable before reuse. Reconcile old/new
      server and Secret states while keeping incomplete producers suspended. The September 10
      cutover completed for both collectors; this is failure-recovery hardening for the helper
      in `tmp/task-credential-containment/rotate-collector-tokens.py`.

- [ ] Diagnose the combined credential inventory helper's remote timeouts before reuse. Three
      runs stopped before any remote output. Separate SSH, input, database and exact
      remote-stage probes passed. The cause is unproven. Scripts and evidence are in
      `tmp/task-credential-containment/`.

- [ ] Reconcile the local sensor summary with the prose gate before including it in a change.
      The reference-ingestion review found an em dash in the unrelated untracked
      `sensors/sensor-data-summary.txt`. The default prose check includes that file and fails.
      Preserve its data and ownership. The reference-ingestion records pass scoped checks.

- [ ] Make the nightly payload installation test independent of live PyPI availability.
      Preserve real dependency installation and isolated CLI import checks, using a verified
      local wheel source for the test. The September 15 full gate failed on PyPI DNS
      resolution. DNS recovered and all 17 focused installer tests passed. Do not skip the
      installation check or claim the transient network failure was a production defect.

- [ ] Resolve operational instance ConfigMap references from the active Deployment, with an
      expected-name guard. Avoid literal-name drift during future versioned rollouts.

- [ ] Keep regional job pairs aligned as the fleet grows. Use shared generation or scoped
      checks for images, schedules, and retention. Consolidate watchdog mode policy before
      adding more modes. These are review follow-ups, not deployment blockers.

### 4. Conditional cleanup and Central recovery

- [ ] Verify retirement of `thingsboard-native-postgres-3` after its node returns. The
      September 16 recovery preserved its Pod and both bound PVCs without cluster ownership.
      Keep its fence request and do not reuse its claims while its process state is unknown.
      Verify process stop, retained-object state, and continued native health before cleanup.
      Evidence: `/tmp/ihv-native-replica-retirement-20260916/`.

- [ ] Verify Central snapshot checks and metadata restores after maintenance. Do not count
      configured jobs as successful regional recovery. Preserve the separate full-data restore
      requirement and the open West restore-fidelity finding above.

- [ ] Complete the remaining tenant checks from the September 14 Ceph incident. Central
      maintenance is known. Active Dagster and Influx work has recovered on West. Investigate
      the daemon OOM and repeated dead-man Job creation gaps. After Central returns, verify
      real filesystem access and the separate snapshot, watchdog, and restore checks. Use
      available tenant-visible CSI and backend evidence. Administrator action is not a
      prerequisite for West operation. Preserve old claims and avoid forced detach. See
      [incident evidence](k8s/monitoring/incidents/2026-09-14-alert-investigation.md).

- [ ] Confirm that the old gateway process on `nautilus1.sox.net` has stopped, then remove Pod
      `thingsboard-native-gateway-55b4cbc68b-xdlvv`, stuck terminating since August 30. The
      namespace cleanup removed 29 obsolete objects and preserved storage. See the
      [cleanup audit](k8s/monitoring/incidents/2026-09-10-namespace-cleanup.md).

### 5. Watch-only: investigate on recurrence or new evidence

Capture new evidence during normal work. Do not treat a successful retry as proof of cause.

- [ ] Capture certificate admission failures if they recur naturally. The September 17
      TimescaleDB certificate dry run returned `webhook.cert-manager.io` EOF. The identical
      retry and certificate issuance passed. No admission policy changed. Preserve the exact
      request and response before attributing a cause. Evidence:
      `/tmp/ihv-timescale-readiness-20260917/`.

- [ ] Capture the kubectl watch-cancellation message if it recurs. During the September 17
      manual node review, `kubectl wait` reported `Failed to watch: context canceled`, then
      reported completion with exit 0. Direct Job status, container exit status, and logs
      confirmed success. Do not attribute this message to a cluster failure without new
      evidence. See the
      [node review](k8s/monitoring/incidents/2026-09-17-node-exclusion-review.md). The warning
      recurred during the TimescaleDB certificate wait. Direct readback confirmed the new
      certificate generation was Ready. Evidence: `/tmp/ihv-timescale-readiness-20260917/`.

- [ ] Capture a future unexplained reference-ingestion failure with container logs, termination
      state, events, and any failure bundle before cleanup. The September 16 Job has no
      retained Pod-level cause evidence; the separate September 28 container start failure does
      not explain it. Recovery and a fresh-state PDF test had passed before this recurrence.
      ONNX provider-placement warnings also appeared during successful indexing. Investigate
      those warnings only if indexing fails or measured performance regresses.

- [ ] Recheck the Dagster worker image-pull failure if it recurs naturally. The September 16
      15:30 UTC pod-health run found `dagster-run-9adbcbcb-f8f5-4a1f-b0fd-a74b3b23f2e0-8tjdc`
      in `ImagePullBackOff`. Subsequent health checks and the latest 12 runs succeeded. Capture
      image identity, pull events, registry response, and node before attributing a cause.

- [ ] Diagnose the unchanged East TimescaleDB StatefulSet recreation observed at 18:23 UTC on
      September 16. The operator replaced its UID with an identical specification and retained
      the healthy Pod, revision, and PVC. SQL/TLS verification passed afterward. Preserve the
      evidence in `/tmp/ihv-timescale-replication-tls-20260916/`. Check natural recurrence and
      the tenant-visible reconciliation path without requesting shared operator changes.
      Pacific showed the same pattern at 19:53:51 UTC. Its specification, original Pod,
      revision, and claim were retained. Final SQL/TLS and sampled parity passed. Pacific
      evidence is in `/tmp/ihv-timescale-pacific-20260916/`. Do not equate successful
      readoption with a proven root cause.

- [ ] Recheck the September 16 ZooKeeper management-path timeout if it recurs naturally. Exec
      to `v100-cc-star-01.noc.ucsb.edu` at `128.111.68.135:10250` timed out during preflight.
      The member remained leader with two synchronized followers through its service endpoint.
      Preserve the trace and distinguish management reachability from application health. The
      underlying cause is unproven. No rollout mutation occurred before that failed preflight.

- [ ] Investigate the intermittent writer-guard test startup timeout if it recurs naturally.
      The September 15 full gate timed out waiting three seconds for the directory-fence
      marker. All ten focused cases then passed. Capture child startup diagnostics on the next
      failure. Recovery does not establish a cause or justify changing production fencing.

- [ ] Investigate the West Map sample-query timeout if it recurs during normal verification.
      The first query on the fresh replica hit its 15-second statement timeout. PostgreSQL
      logged SQLSTATE `57014`. The unchanged query and full verifier then passed. This proves
      recovery, not cause. Preserve `/tmp/ihv-map-west-replica/startup-timeout.log` and
      `verify-copy-first-timeout.log`. Keep this watch-only until a natural recurrence.

- [ ] Capture a traceback if the Mypy 2.3.1 internal error recurs during normal validation. The
      West recovery-copy gate failed in the main and Dagster groups without a traceback. An
      unchanged run with `--show-traceback` then passed all three groups. This proves recovery,
      not cause. Preserve `/tmp/ihv-map-west-replica/make-all-rerun.log` and
      `mypy-traceback.log`. Keep this watch-only until a natural recurrence provides evidence.

- [ ] Investigate local Mypy negative-contract timeouts if they recur. The full gate stopped
      after 2,326 passing tests when the Influx fixture exceeded its 120-second timeout. The
      host reported load above 570 and about 47 GB of used swap. An unchanged focused rerun
      passed. The full rerun then passed 3,727 main tests and 144 Dagster tests. Preserve the
      failing trace in `/tmp/ihv-map-postgis-tls/make-all.log`. Measure the cause before
      changing deadlines or test coverage. A passing retry alone does not establish the cause.

- [ ] Close the remaining September 10 platform alert causes. Obtain image-pull, Ceph, DNS, and
      CronJob controller logs for the recorded windows. Review the new node exclusions by
      September 17. Reassess PostgreSQL memory under representative demand. Backup recovery,
      idle NodeODM suspension, PostgreSQL CPU sizing, and the deployed Dagster health fix are
      complete. Mac alerts matched credential maintenance, and fresh local checks passed. See
      the [alert investigation](k8s/monitoring/incidents/2026-09-10-alert-causes.md).

- [ ] Resolve the cause of the 2026-09-09 archive dead-man scheduling gap. The last Job
      completed at 15:26:32 UTC. The next Job was created at 15:43:33 UTC. Scheduling
      recovered, but the controller cause is unproven. Obtain platform controller logs for that
      window. See [incident evidence](k8s/monitoring/incidents/2026-09-09-memory-deadman.md).

### 6. Deferred instrumentation

- [/] Monitor TimescaleDB source and replica health through existing Patroni endpoints.
  Discovery is deployed. Both targets and eight metric families are fresh, both volume
  statistics are fresh, and the database Pods are unchanged. Ten candidate expressions are
  clear. The alert resource is not deployed. Stop expanding this work until core regional
  recovery is verified, per the September 16 scope correction. The candidate has 20 passing
  focused checks and a full gate with 3,977 main and 145 Dagster tests. Both reviews passed.

### 7. Lowest priority: CVAT

- [/] Add independent regional copies for the active CVAT database. West source TLS and
  independent East/Pacific copies passed parity, authenticated access, read-only rejection, and
  bounded-retention checks. Keep West as the sole writer and preserve source claims. Remaining:
  deploy the restricted `cnpg_metrics_exporter` role on West, verify replicated metrics, then
  enable and verify prepared alerts and recovery tests. Role tests and seven alert replay
  scenarios passed. Deployment remains paused behind core sensor and Dagster recovery. The TLS
  overlay targets the initialized source; fresh bootstrap with those rules fails before
  password assignment. See [CVAT replication](storage/cvat-postgres-regional-replication.md).

- [ ] Update CVAT PostgreSQL patch releases and assess a PostgreSQL 18 migration after sensor
      and Dagster stabilization. The existing source and physical replicas use 15.2. Test
      application and extension compatibility, upgrade recovery, and replica reseeding. Keeping
      the same major version for physical replication does not justify an old patch.

- [ ] Recover CVAT ClickHouse through tenant-owned controls. Its Pod has been stuck terminating
      since September 12 after a node taint. The Service has no ready endpoint. Verify
      exclusive storage ownership before any replacement. Node inspection is outside current
      tenant permissions. Preserve existing data and use no administrator prerequisite. The
      live backend has analytics disabled and no ClickHouse database alias. Its server API and
      read-only task query passed. ClickHouse is not a current annotation-service blocker.
      Resolve the retained Helm dependency before reactivation. Preserve historical data. See
      [CVAT preflight](storage/regional-workload-inventory.md#cvat-dependency-preflight).

- [ ] Diagnose repeated CVAT worker liveness timeouts. A direct annotation-worker probe passed
      in 9.413 seconds against a ten-second limit. Check probe startup cost and current restart
      rates before changing health limits.

- [ ] Harden CVAT deployment checks for deleting legacy resources. Reject deletion before
      selecting bootstrap or regional values. Document the resource inputs and return modes in
      `yolo/cvat_postgres_deployment.py`. Review found these gaps after the West move.

- [ ] **SKIP FOR NOW** Recover the two missing March 25 M3M D videos before moving their source
      folders.
  - [ ] Obtain an owner-side Nextcloud deleted-files check or another original backup for
        `DJI_202603251241_001` and `DJI_202603251254_002`. The current account cannot read the
        shared-folder owner's trash.
  - [ ] Verify complete video bytes and reconcile the second set's four-part upload before
        clearing either integrity hold. Preserve the existing chunks and folders meanwhile. See
        `MARCH25_VIDEO_RECOVERY_AUDIT.md`.
