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

- [x] Investigate the September 16 reference-ingestion failure. The existing recovery Job
      completed at 22:04:59 UTC with 542 PDFs skipped and no failures. A separate West GPU
      probe indexed one PDF from fresh state, verified 20 stored parent/child vectors, and
      passed the second-run skip check. Its isolated collection was removed. Recovery is
      verified, but the original cause remains unknown. Retain the watch-only follow-up below.
      Evidence: `/tmp/ihv-reference-task-20260916/`.

- [x] Stabilize sensor ingestion, Dagster, and their storage and monitoring dependencies.
      Current application checks and all 13 scrape targets pass. Native ThingsBoard readiness
      is three of three. Reference recovery and fresh-state PDF indexing passed. Repair
      measured archive-check CPU throttling with the default 1 CPU and 2 GiB RAM allocation.
      Normal checks now finish in seconds, old runs drained, and the near-deadline alert
      cleared at 23:35 UTC. Keep node-review, deferred CVAT work, and Central recovery in their
      separate items. See the
      [September 16 health review](k8s/monitoring/incidents/2026-09-16-health-and-alert-review.md).

- [/] Finish the September 14 node-review failure investigation. Historical Prometheus data
  confirms Job `ihv-cluster-node-review-29823360` was created at 16:00:09 UTC and started at
  16:00:11 UTC. Samples from 16:02 UTC show `BackoffLimitExceeded` and no success. The deployed
  checker returned 1 for 30 overdue exclusions before the review. This does not prove the old
  failure cause. The exclusion review is complete. A manual run passed September 17 at 04:10:15
  UTC and updated the last-success time. Verify the September 21 run at 16:00 UTC. The last
  scheduled run remains September 14. Evidence: `/tmp/ihv-health-continuation-20260916/`. See
  the
  [September 15 health note](k8s/monitoring/incidents/2026-09-15-health-and-alert-reconciliation.md).
  The pre-review September 17 UTC replay reported 40 due records. No historical Pod or event
  remains. See the
  [evidence audit](k8s/monitoring/incidents/2026-09-16-node-review-evidence.md). Live readback
  at 04:18 UTC on September 17 confirms the schedule is enabled and unchanged. Manual Job logs
  report zero due reviews. Completion remains blocked until the September 21 scheduled run.
  Capture its Job, Pod termination state, and logs before cleanup. Fresh evidence:
  `/tmp/ihv-node-review-check-20260917/`. Readback at 05:34 UTC confirmed the same schedule,
  last scheduled time, and successful manual Job with zero due reviews. Evidence:
  `/tmp/ihv-node-review-check-20260917-0533/`.

- [x] Review the 30 overdue node exclusions in the deployed registry. Include ten records newly
      due September 17 UTC. Retain all 40 with per-node evidence and September 24 review dates.
      Nineteen workload probes passed. Two image pulls did not finish within their deadlines.
      Nineteen initial probes could not schedule. All probe resources were removed. The
      deployed ConfigMap matches the maintained registry and script, including the Map entry.
      The manual checker passed at 04:10:15 UTC with zero due reviews. Workload memberships are
      unchanged. See the
      [node review](k8s/monitoring/incidents/2026-09-17-node-exclusion-review.md).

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
  `/tmp/ihv-node-qualification-deploy-20260917/`.

- [x] Investigate the locale warning in the maintained PostGIS Alpine image. The pinned image
      lacks `locale`, so PostgreSQL cannot enumerate system collations. C and ICU checks passed
      in the disposable database. Record a narrow qualification-only warning exemption.
      Preserve production images and database settings. See the
      [qualification record](k8s/monitoring/incidents/2026-09-17-node-qualification.md).

- [x] Add a tenant-controlled TimescaleDB readiness check. Native-sidecar SQL readiness and the
      ready-writer Service are deployed. Bridge and watchdog routing uses the ready Service.
      Isolated denied-login and recovery checks passed. Production SQL passed full TLS
      verification, and the PVC identity is unchanged. The writer restart exposed unmanaged
      replication-slot deletion. Operator-managed permanent declarations restored both regional
      streams with zero measured lag. Bridge progress and watchdog SQL connectivity passed. The
      full gate and both semantic reviews passed. See the
      [runtime record](sensors/influxdb/runtime/README.md#tenant-controlled-sql-readiness).

- [x] Review the September 16 West node interruption on `nautilus-ext-gpu01.fullerton.edu`.
      Saved events confirm interruption and replacement, not the node cause. Raise the
      JavaScript HPA minimum to two and add hostname spreading. Both replacement executors are
      ready on separate hosts, joined Kafka, and passed local health checks. The full gate
      passed 4,001 main tests and 145 Dagster tests. Both semantic reviews found no blockers.
      See the [incident record](k8s/monitoring/incidents/2026-09-17-west-node-interruption.md).

- [ ] Watch for natural recurrence of the West node interruption on
      `nautilus-ext-gpu01.fullerton.edu`. Capture namespace events, Pod identities, termination
      states, and application logs before cleanup. Correlate available monitoring timestamps.
      The node cause remains unknown. Keep exclusions unchanged until evidence supports a
      change. See the
      [incident record](k8s/monitoring/incidents/2026-09-17-west-node-interruption.md).

- [x] Review the September 17 06:19–06:21 UTC archive deadman delivery-backlog reports.
      Retained samples prove the age threshold failed and cleared at 06:21:45 UTC. All 357
      delivery records in the 06:00–06:22 window are delivered. The current checker reproduced
      all 19 retained verdicts. Transport cause remains unknown. See the
      [review](k8s/monitoring/incidents/2026-09-17-archive-delivery-backlog.md).

- [ ] Watch for archive delivery-backlog recurrence. Capture destination, attempt count, HTTP
      status, and sanitized transport errors before replay clears them. Correlate watchdog and
      destination health. Preserve queued records and retry policy. See the
      [review](k8s/monitoring/incidents/2026-09-17-archive-delivery-backlog.md).

- [x] Review the September 17 InfluxDB standby reconcile timeout. Retained Pod states confirm
      the failed attempt and successful retry. The 12:37 and 13:37 UTC runs report two buckets,
      two streams, and zero drift. The failing endpoint and cause remain unknown. See the
      [review](k8s/monitoring/incidents/2026-09-17-influx-standby-reconcile.md).

- [ ] Watch for InfluxDB standby reconcile timeout recurrence. Capture the full traceback,
      request method and endpoint, Pod identity and placement, and retry result before cleanup.
      Correlate endpoint health and events. Keep tokens and payloads out of evidence. See the
      [review](k8s/monitoring/incidents/2026-09-17-influx-standby-reconcile.md).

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

  - [x] Add durable backup coverage for direct-ODM approval and history files. Daily S3 and
        Pacific copies verify 140 files and retain 30 archive versions. Independent restores
        matched 44 completed approvals against the live PostGIS catalog and preserved one
        failed approval. The full gate passed 4,016 main tests and 145 Dagster tests. Both
        reviews have no blockers. See the
        [backup runbook](storage/recovery/odm-state-backup.md).

  - [x] Register `direct-odm-state-backup-s3` and `direct-odm-state-backup-pacific` in the
        CronJob failure, daily last-success, and near-deadline alert rules. Prometheus loaded
        the rules with healthy evaluation. Both destinations passed seven lifecycle replay
        cases against the live expressions. The full gate passed 4,018 main tests and 145
        Dagster tests. Both reviews passed. Notification delivery was not tested. See the
        [backup runbook](storage/recovery/odm-state-backup.md#september-17-alert-verification).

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
    public-pool access after recovery. Use tenant-owned credentials, not administrator-only HA
    access. Deploy separate destination jobs with retained versions and prove destination reads
    during source unavailability. Keep historical logs and durable approval files in scope.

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

- [ ] Investigate the 13 pre-existing Influx shard omissions in full backups. Both the old
      03:17 backup and the isolated West backup warn for IDs 59, 91, 100, 109, 118, 125, 127,
      128, 129, 132, 133, 134, and 136. These IDs have no current shard data directory.
      Determine whether metadata references empty or deleted shards and prove restore coverage
      before declaring the backup complete for recovery. Do not delete metadata or recreate
      shards without evidence. See `/tmp/ihv-full-backup-split/` and the runtime README.

- [ ] Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
      counter, FPort, raw payload, and receive metadata. This prevents another situation where
      only sink-arrival timestamps survive and canonical backfill becomes impossible. Much of
      this work has been done, confirm the implementation and complete any remaining steps.

- [ ] Audit ThingsBoard time-range boundaries in `thingsboard_telemetry_window_reads.py` and
      callers. Equal start/end timestamps returned no data for a known stored point; a window
      from one millisecond before to one millisecond after returned it. Correct the
      inclusive-bound contract and add a meaningful regression before using exact-point reads
      as overwrite guards. The ATMOS recovery preflight limitation is in the incident.

- [ ] Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the
      SDI-12 and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical
      measurement keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with
      duplicate and conflict rejection. Do not issue 0x31 history requests until this is
      complete; the current risk is recording recovered observations as new data. See the
      Dragino and SenseCAP guardrails in [sensors/CHIRPSTACK.md](sensors/CHIRPSTACK.md).

- [ ] Verify the September 11 Dagster event-tailer mitigation under representative demand. A
      real PostgreSQL replay reproduced a missed late commit. The configured reread recovers it
      without duplicates. Confirm the next operator report completes. Identify the Mac archive
      container restart and obtain southeast Ceph logs for the replication timeout. See the
      [September 11 investigation](k8s/monitoring/incidents/2026-09-11-alert-recovery.md).

### 3. Maintenance and other active project work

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

- [x] generate a list of sensors (including their 'nice' labels and block/slope) that are
      dropping packets due to rf signal issues; give a brief summary of things we have done to
      mitigate these issues, and how effective they have been; give a brief list of additional
      steps we could take to improve without adding new hardware.

  The September 6–9 report covers 25 active devices. See the
  [sensor RF report](sensors/chirpstack/sensor-rf-summary-2026-09-09.md) for 12 likely RF-loss
  candidates, labels, trial results, and recommendations. Each quad counts as one device.

  Attribution remains open. Obtain Kona receiver/forwarder logs to exclude loss before primary
  broker acceptance. Of 1,141 candidate gaps, 1,140 are absent from the gateway archive.
  ChirpStack rejected the remaining packet after reception.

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
      requirement and investigate the existing shard omissions.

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

- [ ] Capture the reference-ingestion failure if it recurs naturally. The September 16 morning
      Job has no retained Pod logs or expected failure bundle. Recovery and a separate
      fresh-state PDF test passed. Capture container logs, termination reasons, and failure
      bundles before cleanup on recurrence. The retained failed Job still alerts. ONNX
      provider-placement warnings appeared during successful indexing. Investigate them if
      indexing fails or measured performance regresses. Do not infer the original cause.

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
