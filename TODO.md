<!-- working-on: Qualify reference PDF extraction coverage after the October 8 checkpoint recovery. -->
<!-- working-on: Add independent regional copies of CVAT cloud files and qualify coordinated recovery. -->
<!-- working-on: Qualify the staged Central full backup before resuming its daily schedule. -->
<!-- working-on: Complete ChirpStack regional recovery proof. -->
<!-- working-on: Prove Qdrant and MCP recovery routing through East and return to West. -->
<!-- working-on: Add independent regional copies of CVAT cloud files and qualify coordinated recovery. -->

# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](tmp/README.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

Optional refactors and historical reviews retired on October 10 remain in the
[backlog reset record](tmp/tasks/storage/recovery/backlog-reset-2026-10-10.md). Reopen them
only under their recorded triggers. Unfinished migration, integrity, fencing, and excluded-node
qualification gates remain active.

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

### Priority Tasks

Prioritize blocked services, data integrity, active migrations, and failover. Keep recovered
failures with current service impact in Maintenance Tasks. Archive recovered transient
investigations with evidence and reopening criteria. Keep retirement and inactive legacy
resources in Cleanup and Recovery. Return an investigation to Priority Tasks if it identifies a
current service blocker.

- [/] Add independent regional copies of CVAT cloud files and qualify coordinated recovery.
  East has verified private copies of all 217 exact versions totaling 755,365,180 bytes.
  Current dependencies match the saved database: nine tasks and 414 frames. A matching
  encrypted database/backend bundle and receipt pass full East readback and decryption.
  Destination-only restore passes all 69 table hashes, 26 backend files, task and annotation
  parity, all 414 frame reads, a disposable annotation write, and dataset export. All four
  fixture resources are absent. CVAT controllers, routing, source versions, and all 113
  original claims match. Remaining: complete Central copy/readback after intermittent HTTP 302
  self-redirects, and qualify recurring coordinated capture for later task changes. The bounded
  Central read-retry correction passes 39 focused tests, the aggregate, and both reviews. One
  bounded copy ends after 26 seconds with HTTP 302 on `PutObject`; no receipt qualifies. Keep
  partial objects. The corrected publisher verifies existing content before another conditional
  PUT and bounds uncertain-write recovery. All 55 focused tests and aggregate checks pass. Both
  reviews pass. The single corrected copy stops after 130 seconds with PUT code 302. No receipt
  qualifies. Independent readback does not run. Preserve partial versions and hold another
  Central attempt until a concrete transfer or service change. See the
  [write reconciliation](tmp/tasks/storage/recovery/cvat-central-write-reconciliation-2026-10-10.md)
  and [Central continuation](tmp/tasks/storage/recovery/cvat-central-copy-2026-10-10.md).
  Preserve source objects and production references. See the
  [cloud recovery record](tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md).

<!-- working-on: Prepare West primary storage and independent database, object, and filesystem replicas. -->

- [/] Prepare West primary storage and independent database, object, and filesystem replicas.
  October 7 isolated fixtures pass eight replay acknowledgment cycles within ten seconds on
  MGHPCC and Hawaii. Retained-history catch-up, expired-history reseeding, credential rotation,
  controlled East promotion, and return to West pass. All eight fixture claims remained
  unchanged through final nine-row parity. Earlier Korea and UAH paths failed the timing target
  and remain unqualified. All temporary fixture resources are absent. All 110 original PVC
  identities and specifications match. Final validation and both reviews passed. The final
  aggregate passed 4,639 main tests and 148 Dagster tests, with eight existing skips.
  Production promotion and application routing remain outside these fixture results. See the
  [isolated record](tmp/tasks/storage/thingsboard-isolated-recovery-2026-10-07.md). See the
  [remaining workload inventory](tmp/tasks/storage/regional-workload-inventory.md). Map and
  ThingsBoard regional copies passed initial TLS, read-only parity, and short mirror-outage
  checks. Verify copies before migrating PVC consumers. Preserve hardware constraints, node
  exclusions, and placement outside West for regional mirrors. Finish Map extended-outage and
  reseed tests with the writer-fencing task below. Retain the initial rehearsal
  connection-failure trace and capture diagnostics if it recurs naturally. For ThingsBoard,
  verify extended outages, expired-history reseeding, credential rotation, and controlled
  promotion. Keep image, settings, and credential-reference parity tests. Synchronize
  credentials before promotion. Use shared generation if more templates are added. Mitigate
  confirmed South East synchronization stalls before another expiration drill. September 17
  probes reproduced 109–156 second fsync stalls on fresh volumes on both Gatech nodes. The live
  receiver also stalled in `WALSync`. The temporary hostname selector is removed. Storage-path
  diagnosis is recorded. A disposable replica with `wal_init_zero=off` still had not flushed or
  replayed the target after 123 seconds. It still waited in `WALSync`. Reject sparse
  initialization as a sufficient mitigation. Qualify another storage path or replacement with
  isolated replay and recovery tests. South East CephFS failed bootstrap. South East RBD also
  exceeded the 60-second replay limit from MGHPCC compute. Neither alternative qualified. Keep
  South East expiration drills paused and preserve its claims. Continue independent recovery
  tests on healthy East and Pacific storage with an isolated writer. Do not generate production
  WAL to retest these failed paths. Evidence: `/tmp/ihv-wal-cephfs-20260917/`. A verified
  mitigation remains open. Evidence: `/tmp/ihv-wal-mitigation-20260917/`. Two guarded drills
  stopped after four WAL switches; an alternate Gatech node also failed shared-position checks.
  Cleanup and subsequent parity passed. No drill is running. Preserve both traces, both
  production mirrors, and `thingsboard-postgres-east-expiry-drill`. Do not repeat WAL
  generation on the same failing topology. Post-cleanup parity passed on all five remote
  copies. The original claims remain intact. See
  [Map replication](storage/map-postgis-regional-replication.md) and
  [ThingsBoard replication](storage/thingsboard-regional-postgres.md).

- [ ] Prove production TimescaleDB promotion, reseeding, and return. West, East, and Pacific
      copies passed TLS, read-only replica checks, replay, and sampled parity. The Pacific
      replica's Patroni metrics endpoint is healthy. The Pacific metrics Service is deployed.
      Prometheus has fresh target, role, streaming, and volume series. The three-region alert
      candidate passed 30 PromQL checks. All ten expressions evaluated empty before the rule
      was created. Prometheus loaded all ten alerts and evaluated them as healthy and inactive.
      Notification delivery and a real regional outage remain open. Short East link-outage
      recovery and an isolated expired-WAL reseed passed. Remaining: extended outages,
      production reseeding, coordinated promotion, and return to West. Verify compatible
      binaries, independent storage, authenticated TLS, parity, and catch-up. Preserve West
      writes, database identities, claims, and bounded source retention. Production uses 128
      MiB retained WAL and a 4 GiB slot bound. The completed disposable test used 16 MiB and 64
      MiB respectively. Do not apply those fixture settings to production. Evidence:
      `/tmp/ihv-timescale-recovery-20260916/` and `/tmp/ihv-timescale-pacific-20260916/`. An
      isolated September 30 fixture passed West-to-East promotion, continued East writes during
      a three-minute West mirror outage, catch-up on the same West claim, and return through a
      fresh West claim. It caught a promoted-standby password mismatch and verified its repair
      through TLS Services. See the
      [handoff drill](tmp/tasks/storage/timescaledb-handoff-drill-2026-09-30.md). Production
      promotion, application routing, and unreachable-writer fencing remain open.

- [/] Prove Qdrant and MCP recovery routing through East and return to West. Restore a verified
  East snapshot, fence the West writer before routing reads or index writes to East, and
  measure recovery. Reconcile writes or reseed West before returning traffic. Preserve both
  source claims and require an exclusive writer throughout the drill. See the
  [Qdrant restore drill](storage/qdrant-east-snapshot-recovery.md). Durable East staging
  verifies all 18,587 snapshot points. Full normal-restart parity remains open. The October 10
  loopback scanner reads 12,096 points before its hard eight-minute deadline. No complete hash
  or saved query qualifies. The temporary Pod and ConfigMap are absent. The cleanup watch fails
  and replay expires, so actual process stop and clean shutdown remain unqualified. Preserve
  the East claim and hold reuse until process-stop proof exists. Do not repeat the unchanged
  scan or start a node investigation. All 52 original claims and source controllers remain
  intact. Production routing, independent unreachable-writer fencing, later-write
  reconciliation, and West return remain open. See the
  [co-located result](tmp/tasks/storage/qdrant-east-loopback-parity-2026-10-10.md),
  [prior bounded attempt](tmp/tasks/storage/qdrant-east-restart-parity-2026-10-10.md),
  [staging record](tmp/tasks/storage/qdrant-east-durable-staging-2026-10-09.md), and
  [West recovery record](k8s/monitoring/incidents/2026-10-04-qdrant-mcp-recovery.md).

- [/] Prevent native Flux duplicate rows during bulk history writes. A restored copy reproduced
  an exact duplicate during cache-snapshot testing. Waiting for the affected cache to reach
  zero restored exact full-week parity. Production historical and recent parity passed.
  Preserve the operational mitigation and captured row, annotations, native snapshot log,
  metrics, and settled export. Qualify an engine fix on the isolated reproduction before
  changing production. See the
  [recovery record](k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md).

- [/] Complete ChirpStack regional recovery proof. October 9 natural core and service-state
  backups pass independent full West and East ciphertext checks. Local aged-file deletions pass
  fresh absence checks. Both full-duration retention fixes are deployed with preserved private
  permissions and successful dry runs. The October 10 scheduled run used both fixes and removed
  exactly five eligible local files. The October 10 independent recovery-key copy passes
  namespace Secret readback and full retained core-dump decryption using the existing `.env`
  convention. The same Secret decrypts all three retained regional alert-audit archives.
  Natural backup failure and recovery alerts pass SMTP acceptance. No 1Password step is
  required. Remaining: aged East/West pruning, original broker client continuity, and East
  recovery during a West outage. See the
  [shared qualification](tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md),
  [key qualification](tmp/tasks/storage/recovery/chirpstack-key-convention-2026-10-10.md),
  [October 9 qualification](tmp/tasks/storage/recovery/chirpstack-natural-backups-2026-10-09.md),
  [October 10 retention qualification](tmp/tasks/storage/recovery/chirpstack-pruner-natural-qualified-2026-10-10.md),
  [backup record](storage/recovery/chirpstack-archive-backup.md), and
  [application recovery check](tmp/tasks/storage/recovery/chirpstack-application-recovery-2026-09-29.md).

- [ ] Validate live Dragino history and resolve canonical replay for the seven configured
      nodes. Read back a naturally received SE01 FPort 3 frame after the codec rollout and a
      real SDI-12 FPort 3 frame when one is available. Use retained source records to test
      sample time and event identity for each proposed canonical observation. If independent
      proof exists, extend duplicate- and conflict-aware reconciliation to canonical values in
      both ThingsBoard and InfluxDB, then verify the writes in both stores. If the records
      cannot prove time and identity, retain candidate-only data and record that limit. Do not
      promote estimated times or issue `0x31` requests until replay is timestamp-safe. The
      [SE01 candidate plan](tmp/tasks/sensors/chirpstack/evidence/se01-replay-plan-2026-09-30.json)
      contains 40 candidates; their stored records have `sample_time_proven=false`. Another
      1,240 entries remain held.

- [/] Copy the remaining Dagster S3 report prefix to Central and East. The September 30 West
  inventory held 67,057 objects and 188,305,559,033 bytes. Verify tenant capacity and
  throughput, then use separate destination jobs. Check full initial copy parity,
  destination-only reads, version retention, and a sustainable update schedule. Keep the
  existing West and regional copies intact during the rollout. October 9 launched separate
  bounded copy Jobs for 70,221 objects and 194,249,053,121 bytes. The October 10 09:51 UTC
  checkpoint finds Central terminally failed after 252 errors. East remains active under its
  original UID. A retained-selection preflight passes. The bounded Central resume starts at
  10:31:44 UTC under Job UID `fda75739-d620-4048-9378-d2e8dafc3633`. Its Pod runs with the
  original-script and saved-input guards verified. Keep the failed Central resources, East's
  original Job, existing destination data, and all full comparison gates. Inspect each same Job
  after other work. Both Jobs are now terminally failed. East exceeds its twelve-hour deadline.
  Central resume reports nine terminal errors, including multipart HTTP 403 signatures. Hold
  Central retries. The read-only batch preflight passes. Guarded East batches launch once with
  exact downloaded comparison per slice. The original East indexed Job completes all 71 batches
  at 18:06:08 UTC. Independent receipts qualify the complete 70,221-name selection at its
  downloaded-comparison checkpoints. The initial East copy gate closes. A standalone East-only
  reader passes both reviews. Its bounded native preflight reaches the five-minute deadline.
  Its last observed container state is `ContainerCreating`; no worker execution qualifies. No
  full reader or retry starts. It uses complete version-pinned reads with West blocked before
  HTTP. A corrected preflight uses the existing backup image and `python3`. Native exit zero
  and independent proof readback qualify all selected-name metadata, ten older bodies, and one
  current body. The full reader launches once under UID `3fd2be66-63fa-491a-8070-417ce505ba7b`
  with a three-hour deadline and zero retries. Its actual container exits 1 at 21:57:24 UTC
  after a version-pinned read loses its connection. No full proof qualifies. Hold another scan
  until completed reads can resume; keep the verified initial copy and preflight. Full
  destination-only readback, report-version checks, Central completion, and a sustainable
  update schedule remain open. See the
  [batch record](tmp/tasks/storage/regional-s3-report-batches-2026-10-10.md),
  [resume record](tmp/tasks/storage/regional-s3-report-resume-2026-10-10.md) and
  [initial progress](tmp/tasks/storage/regional-s3-report-copy-2026-10-09.md). The single
  complete older-version scan reaches its fixed deadline and remains unqualified. See the
  [readback record](tmp/tasks/storage/regional-s3-report-readback-2026-10-10.md).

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

### Notebook Tasks

- [x] Add a sensor-data-analysis notebook with CSV inspection, decoding, comparisons, and chart
      creation. Keep source CSV files unchanged. Include coverage, fault flags, probe
      differences, raw excursions, temperature checks, thresholds, and saved charts. Complete
      CSV execution and all 44 soil and matric curve comparisons pass. The focused suite passes
      37 tests. See the
      [analysis record](tmp/tasks/notebooks/sensor-data-analysis-2026-10-10.md).

### Maintenance Tasks

- [x] Move task evidence and generated investigation artifacts into `tmp/` across the
      repository. Retain 206 records, preserve all 198 raw captures, and update readers, links,
      report defaults, and retention policy. The full test wrapper and both reviews pass.
      Aggregate lint stops on the separate sensor export progress record below. See the
      [cleanup record](tmp/tasks/documentation-evidence-cleanup-2026-10-10/README.md).

- [x] Complete prose validation for the sensor export progress record. The current owner
      revision scores 1.81 against the 2.5 limit. Preserve the notebook implementation and
      deployment work. See the
      [follow-up reconciliation](tmp/tasks/storage/recovery/backlog-followups-2026-10-10.md).

- [x] Retire the optional shared RF report-locator refactor. Reopen only for a real coordinated
      diagnostic path change. Keep executable tools with their owner and captured outputs under
      `tmp/`. No locator code changes. See the
      [follow-up reconciliation](tmp/tasks/storage/recovery/backlog-followups-2026-10-10.md).

- [x] Review shared exact-version identity and destination verification before extending the
      CVAT cloud copy module. Keep the existing full-read and privacy owners and schema 1
      identity fields. All 15 focused contract tests and repository lint pass. Revisit for a
      new consumer or a real policy change. Central migration and recurring capture remain
      open. See the
      [review decision](tmp/tasks/storage/recovery/cvat-cloud-copy-review-2026-10-10.md).

- [x] Archive the recovered CVAT PostgreSQL TLS handshake investigation with cause unknown. Two
      later natural health Jobs complete with original containers exiting zero. Preserve failed
      Job `cvat-postgres-tls-health-29859780`, its trace, and the health schedule. Reopen for a
      new natural TLS failure or current TLS availability alert. Capture endpoint, placement,
      and handshake timing on recurrence before changing credentials or certificates. Scoped
      checks and both reviews pass. Repository lint remains blocked by two active notebook
      source files under their existing task. See the
      [closeout record](tmp/tasks/k8s/monitoring/cvat-tls-investigation-closeout-2026-10-10.md)
      and original
      [cloud recovery record](tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md).

- [x] Archive the CVAT response-length investigation after accepted isolated recovery checks.
      Preserve both recurring traces with cause unknown. The complete export checks pass
      despite the logged error. Reopen for associated request failures or current production
      impact. Keep backend settings intact. See the
      [investigation closeout](tmp/tasks/k8s/monitoring/cvat-investigations-closeout-2026-10-10.md).

- [ ] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
      Preserve the original 45-candidate approval and 142-file snapshot. Resolve the
      [H4 validity and completion hold](tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md) through
      the existing [Map recovery task](map/TODO.md). Qualify a separate recovery manifest
      against explicit product identities, audit-backed aliases, distinct alternate products,
      and retired views. Require negative checks for missing, wrong-source, draft, ambiguous,
      and retired products. Keep the original restore verifier strict. Prove exclusive worker
      ownership before any activation. Do not reactivate the historical approval or infer H4
      completion from its public object. See the
      [reconciliation record](tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md).

- [ ] Qualify normal-size notebook Hub responses on `nautilus-it-gpu05.fullerton.edu` before
      October 12. YOLO and SAM3 now have a scoped registry exclusion. Default authenticated
      responses time out twice, while the same 1,698-byte response passes twice with TCP
      MSS 536. Small health and 404-byte responses pass. Compare the same authenticated request
      with a healthy control and inspect the network path. Require a fresh authenticated
      notebook restart before removing this profile exclusion. Preserve all existing registry
      memberships. See the
      [response failure record](k8s/monitoring/incidents/2026-10-07-notebook-hub-response.md).

- [x] Repair and publish the YOLO notebook's writable export instructions. The notebook now
      uses the writable-home ZIP procedure with absolute dataset and image-list paths and
      selection in the current kernel. Prepared shared exports remain valid read-only inputs.
      The guarded ConfigMap sync, immutable image publication, and fresh native payload checks
      pass. Hub revision 39 deploys only the YOLO image change and preserves all 52 claim
      identities and specifications. The original fixture Job and Pod are absent after normal
      guarded cleanup. Keep full authenticated startup and restart acceptance open until CVAT
      backend recovery. See the
      [publication record](tmp/tasks/notebooks/yolo-home-export-2026-10-10.md).

- [ ] Investigate sensor count differences across query intervals. On September 16, the public
      endpoint returned 4,080,626 for a February 1 to March 1, 2026 Pacific count. Counts for
      consecutive days over the same interval sum to 4,154,165. A count after mapping each
      value to 1 gives the same lower monthly total. All 243 daily counts match the January 1
      to September 1 export (28,932,289 rows), while monthly counts sum to 28,806,623. Sampled
      daily raw reads stay within their bounds and have no duplicate exported rows. Determine
      the cause before relying on monthly totals.

- [x] Prevent JupyterHub checkpoint permission failures across users and profile changes. The
      published startup repair covers unreadable contents and unwritable files inside writable
      directories. It retains original bytes, modes, and inodes in timestamped backups without
      new privileges. Native authenticated Jupyter load and checkpoint create/list pass.
      Repeated launches and rollback pass. Hub revision 38 loads the new image. All 52 claims
      and existing user-server identities and specifications match. The disposable fixture is
      absent. All 4,904 main tests and 148 Dagster tests pass, with eight documented skips. See
      the [closeout record](tmp/tasks/notebooks/checkpoint-access-2026-10-10.md).

- [ ] Prevent recurrence of the InfluxDB idle-shard queue gauge defect. The current standby
      restart is recovery, not an engine patch. Verify an upstream fix or a tested patch that
      clears queued metrics after compaction workers stop. Reproduce the compact-to-idle
      transition before deployment. Keep existing alert thresholds and do not hide single-file
      shards: tombstones can still require real compaction. The October 8 standby warning
      recurred for shards 35 and 53. Both had one TSM file, no tombstones, and no active TSM
      worker. A guarded restart passed the natural watchdog. See the
      [recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md).

- [x] Reconcile Map PostGIS extension definitions after verified recovery copies exist. Both
      `ihv-cenic` and `template_postgis` now have core, topology, and Tiger catalogs at 3.6.4.
      PostgreSQL 18.6 and the `en_US.utf8` locale remain unchanged. The complete affected-scope
      encrypted backup uses the existing recovery identity and passes exact private version
      readback. The old-definition restore preserves all 80 spatial and catalog tables through
      rollback and commit. Production preserves full table digests, existing function owners
      and grants, schema and table permissions, and database settings. East and Pacific replay
      both upgrades. Full STAC pagination, spatial queries, and bounded native Dagster and
      archive readers pass. Replication bootstrap contains no implicit extension upgrade. See
      the [upgrade record](tmp/tasks/storage/map-postgis-extension-rehearsal-2026-10-10.md).

- [ ] Qualify complete recovery of the shared Map PostgreSQL database. Restore all Map,
      Dagster, authentication, and archived ChirpStack data from a retained complete backup.
      Verify database files and WAL for a physical copy, or all schemas, owners, grants, and
      consumer data for a complete logical restore. Use tenant permissions and a bounded backup
      method with a concrete improvement over the four terminal full-copy attempts. No bulk
      retry is queued. The completed PostGIS patch has qualified affected-scope recovery only.
      Keep regional promotion and writer fencing in the existing regional failover task.
- [x] Share packet-permanent storage diagnostics through one standalone payload. The common
      query, exact device filter, output fields, and detailed renamed-device errors match
      twenty-eight frozen original traces. Both selectors and the default run from stdin.
      Existing integration refresh and snapshot-write requirements remain. The focused suite
      passes 80 tests. The full aggregate and both reviews pass. See the
      [consolidation record](tmp/tasks/sensors/packet-storage-payload-2026-10-10.md).

- [x] Make the collector-token maintenance helper resumable before reuse. Reconcile all four
      old/new server and Secret combinations while keeping incomplete producers suspended.
      Preserve original schedule intent, guarded resource identities, and one verification Job
      per plan. Local interruption and lost-reply tests pass. Repository lint and tests pass.
      No live credential rotation runs. See the
      [hardening record](tmp/tasks/security/collector-token-resume-2026-10-10.md).

- [ ] Qualify alert-audit backup pruning when aged complete pairs exist. Keep 720 complete
      archive and receipt pairs per region. Preserve private permissions and object versions.
      The three scheduled writer-aware archives pass exact native restore. Both history queries
      pass with unchanged deadlines. No aged pair is removed in this qualification. A fresh
      Secret readback decrypts all three retained regional archives. Keep production outage
      recovery with the existing regional failover task. See the
      [key qualification](tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md),
      [repair record](tmp/tasks/k8s/monitoring/alert-audit-history-repair-2026-10-10.md) and
      [fresh restore record](tmp/tasks/k8s/monitoring/alert-audit-fresh-restore-2026-10-10.md).

- [x] Review the three overdue SAM3 exclusion records with bounded original-workload checks.
      Both original CPU dirt Jobs complete with exact output parity. All three A10 pilot Jobs
      reach their fixed deadlines without GPU admission. Keep all exclusions. The recorded
      workload reviews support an October 17 follow-up date. No broad node investigation or
      unchanged retry runs. Weekly input, terminal cleanup, scoped checks, and both reviews
      pass. The aggregate stops on one type-check timeout. Its single retry and the remaining
      tests pass. See the
      [review record](tmp/tasks/k8s/monitoring/sam3-exclusion-review-2026-10-10.md).

- [x] Update STAC and PgSTAC to the latest stable compatible versions. Production now runs STAC
      backend 7.1.0, core API 7.0.0, and PgSTAC 0.10.0. The complete encrypted schema backup
      retains owners and grants with exact private version readback. The production transaction
      rollback check passes against the actual locale and old PostGIS definitions. API
      acceptance passes before and after the database commit. All seven collections and 212
      items retain their complete digests. East and Pacific replay the upgrade. TLS, read-role,
      search, boundary geometry, and bounded consumer samples pass. The shared migration recipe
      passes its native zero-exit acceptance with an empty queue. PostGIS reconciliation also
      passes the separate qualification above. See the
      [qualification record](tmp/tasks/storage/map-stac-latest-qualification-2026-10-10.md).

- [x] Close the historical CVAT worker liveness investigation. Current workers use a 60-second
      limit, and a bounded annotation-worker probe passes in 8.703 seconds. Preserve existing
      restart counts and unknown stop causes. Reopen for new probe timeouts or related restart
      increases. See the
      [investigation closeout](tmp/tasks/k8s/monitoring/cvat-investigations-closeout-2026-10-10.md).

- [x] Harden CVAT deployment checks for deleting legacy resources. Reject deletion before
      selecting bootstrap or regional values. Document the resource inputs and return modes in
      `yolo/cvat_postgres_deployment.py`. Review found these gaps after the West move. All 34
      focused tests and aggregate lint pass. Both review axes clear the guard. CVAT stays
      paused. See the [guard record](tmp/tasks/yolo/cvat-deployment-guards-2026-10-10.md).

### Cleanup and Recovery

- [ ] Verify retirement of `thingsboard-native-postgres-3` after its node returns. The
      September 16 recovery preserved its Pod and both bound PVCs without cluster ownership.
      Keep its fence request and do not reuse its claims while its process state is unknown.
      Verify process stop, retained-object state, and continued native health before cleanup.
      Evidence: `/tmp/ihv-native-replica-retirement-20260916/`.

- [/] Qualify the staged Central full backup before resuming its daily schedule. Preserve the
  existing full subtree. Job `influx-central-full-backup-20261010`, UID
  `6676ef1c-5416-42e2-8aed-3f346c010882`, writes only to `qualification-full-20261010/full` on
  the existing Central claim. The Job completes at 11:24:52 UTC and retains 15 removed-shard
  warnings. All warnings match empty manifest shard groups. Independent readback verifies all
  92 files, including every referenced shard. Require full-data restore and query parity. Keep
  the daily Central full-backup CronJob suspended. Metadata startup does not close this gate.
  The isolated restore Job is launched with a one-hour deadline and zero retries. Its UID is
  `92ae6ddb-2573-4560-99b4-554f71dc054d`. Its restore container exits 1 because the full CLI
  inherits organization scope. A configuration correction passes syntax and server admission.
  Preserve the original attempt and wait for its terminal evidence before corrected execution.
  The corrected same-UID attempt reaches its fixed comparison deadline. All 37 completed
  windows match, but complete parity remains open. All 78 raw evidence files pass recovered
  hash and size checks. No replacement restore starts. Preserve historical full backups and
  keep the daily schedule held. The October 4 West valid-data parity checks remain complete.
  See the
  [qualification record](tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

- [x] Qualify the media-report queue's next successful S3 lock-prefix read. Eighteen natural
      evaluations complete after the retained S3 timeouts. The latest reports zero admissions
      after listing the lock prefix. Deployed source hashes match, and the original daemon Pod
      identity is unchanged. No report, lock, cursor, source object, or service is changed by
      this closeout. The timeout cause remains unknown. Reopen for current delivery or repeated
      read failures. See the
      [qualification record](tmp/tasks/k8s/monitoring/media-report-queue-read-2026-10-10.md).

- [ ] Confirm that the old gateway process on `nautilus1.sox.net` has stopped, then remove Pod
      `thingsboard-native-gateway-55b4cbc68b-xdlvv`, stuck terminating since August 30. The
      namespace cleanup removed 29 obsolete objects and preserved storage. See the
      [cleanup audit](k8s/monitoring/incidents/2026-09-10-namespace-cleanup.md).

- [ ] Resolve the original unavailable Map writer as a separate recovery task. Confirm shutdown
      or storage isolation for `map-postgis-west-1` on `cph-blade12.humboldt.edu`. Preserve its
      claims, wildcard stop request, and client quarantine. Reconcile any history beyond the
      retained replica checkpoint before reusing its storage. Never route clients to its stale
      timeline after replacement writes.

- [/] Reconcile recovered legacy Pacific files and verify mirror repair. October 9 fresh
  read-only mounts and directory reads pass for the original media, CVAT backend, ODM scratch,
  and legacy Dagster claims. The reader runs as UID/GID 1000 on West compute. All 25 original
  backend files pass complete hash reads. A complete 23,185-byte media file matches
  authenticated West S3 bytes and SHA-256. The H4 memory log is recovered with verified length
  and SHA-256. Source inventories, mirror repair, and safe consumer resume decisions remain
  open. Keep the active West cutovers and original claims. See the
  [October 9 verification](tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

  Earlier failures remain historical evidence. Diagnose mount timeouts, existing-operation
  errors, and stalled directory reads without forced detach or claim replacement. The user
  paused Pacific file consumers on October 4. Preserve their claims and saved resume settings.
  A fresh read-only Pod on the WebDAV node mounted the claim but stalled in `iterate_dir` with
  kernel disk-wait state. The existing WebDAV directory read also stalled. A Pacific read-only
  Job failed its mount at a three-minute deadline. A fresh East read also failed its mount. A
  new Pacific claim failed provisioning. An independent East ODM archive passed file checks,
  while catalog reconciliation remains blocked. Qualify complete directory reads and a fresh
  health Job before resuming file consumers. Keep old claims intact until the verified West
  cutover. Healthy Pacific storage is not a prerequisite for restoring primary shared media
  from authoritative S3 onto West. See the
  [October 2 incident](k8s/monitoring/incidents/2026-10-02-pacific-cephfs-read.md). The October
  4 triage confirms the same mount failure across four CVAT workers and the new WebDAV replica.
  The utilities worker also cannot mount its keys claim. Preserve the file data while
  qualifying a usable path. All Pacific file Deployments are now at zero, with sync, sorting,
  health, backup, and import-autoscaler schedules suspended. Healthy block-only database
  replicas are exempt. The October 4 record listed seven terminating file Pod objects. None was
  present at the new probe checkpoint. This does not independently fence unreachable old
  processes. See the
  [winddown record](k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md).

  October 5 fresh read-only Jobs on Haosu and Fullerton both failed at 180 seconds. Their
  events report mount timeouts and an existing CSI operation for the original shared claim.
  Matching West-candidate controls passed directory and 64 KiB sample reads as UID 1000. Both
  sample hashes match an independent S3 range read. Preserve the failed source Jobs and
  investigate the earlier failure causes separately from the verified October 9 access
  recovery. See the
  [paired checks](tmp/tasks/storage/west-compute-preference-2026-10-01.md#october-5-paired-file-recovery-checks).

- [/] Reconcile retained Central Dagster history against the recovered West and East copies.
  The October 10 read-only reader mounts all three original claims. Its first attempt exits 1
  on a nonregular entry. The corrected original Job fails at its fixed 750-second deadline with
  zero retries. A verified partial prefix retains 8,239 Central metadata records. No complete
  inventory, safe destination containment, or content parity qualifies. Preserve all current
  files and claims. Defer further reads until a bounded complete method is ready. Do not
  restart either reader or begin a node investigation from this result. Obtain complete Central
  coverage, identify historical outputs or logs absent from current copies, recover them
  without overwriting current files, and verify counts and content before claiming full legacy
  completeness. See the
  [inventory record](tmp/tasks/storage/central-dagster-history-2026-10-10.md).

- [ ] Recover CVAT ClickHouse through tenant-owned controls. Its Pod has been stuck terminating
      since September 30 on an unavailable Humboldt node. Node-list access confirms its Ready
      condition is Unknown. Its cached Pod Ready field does not establish current health.
      Verify exclusive storage ownership before any replacement. Preserve existing data and use
      no administrator prerequisite. The live backend has analytics disabled and no ClickHouse
      database alias. Its server API and read-only task query passed. ClickHouse is not a
      current annotation-service blocker. Resolve the retained Helm dependency before
      reactivation. Preserve historical data. See
      [CVAT preflight](tmp/tasks/storage/regional-workload-inventory.md#cvat-dependency-preflight).

### Deferred Tasks

- [ ] Qualify newer Kubernetes API certificate parsers before adopting them. The October 10
      captured CA has serial zero, and cryptography 50.0.0 warns that a future parser will
      reject it. Preserve the captured leaf and CA fingerprints. Keep verification enabled and
      use the qualified native or CA-scoped read transport. Verify the selected parser against
      the actual chain before changing a client. This does not block tenant recovery or require
      CA replacement. See the
      [SDK qualification](tmp/tasks/k8s/sdk-tls-qualification-2026-10-10.md).

- [ ] Set regional recovery targets, lag alerts, and resync limits after failover proof. Define
      change-history retention, free-space limits, and full-resync procedures so a stale
      replica cannot fill primary storage. Verify parity after an extended outage and after
      retained history expires. Target independent copies in other accessible regions. Exclude
      replication mechanisms that require administrator setup.

- [/] Qualify reference PDF extraction coverage after the October 8 checkpoint recovery. All
  744 entries and all 734 indexed document IDs passed readback. Ten PDFs produced no text
  chunks, and one PDF logged a first-page font extraction error. Preserve the source PDFs. Test
  a parser fallback or OCR on copies before reindexing affected inputs. Compare the 15-point
  count difference with a retained earlier snapshot. Verify the resulting chunks and
  checkpoint. See the
  [recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md). The
  [copy qualification](tmp/tasks/mcp/reference-extraction-2026-10-10.md) recovers the font page
  locally and tests OCR on all ten zero-chunk inputs. Reject noisy drawing OCR. Native image
  acceptance, affected-input reindexing, and checkpoint readback remain open. The first build
  reaches its fixed deadline without verified publication. Preserve that result and resume only
  with a bounded native publication method. The retained earlier snapshot comparison reconciles
  37 removed IDs and 22 added IDs.
