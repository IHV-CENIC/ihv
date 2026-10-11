<!-- working-on: Update CVAT PostgreSQL patch releases and assess a PostgreSQL 18 migration after sensor and Dagster stabilization. -->
<!-- working-on: Qualify complete recovery of the shared Map PostgreSQL database. -->
<!-- working-on: Add independent regional copies of CVAT cloud files and qualify coordinated recovery. -->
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

The October 10 [closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-10.md)
retires three inactive follow-ups and consolidates three duplicate rows. It adds no open row.
Retired work reopens only for its stated event. For every regional recovery task, record
recovery targets, lag alerts, change-history retention, free-space limits, and full-resync
limits. Prove parity after extended outages and expired history. Use independent accessible
regions and tenant permissions. Keep writer fencing and required copies open until their proof
passes.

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
  and [Central continuation](tmp/tasks/storage/recovery/cvat-central-copy-2026-10-10.md). A
  recurring East capture now runs daily at 06:47 UTC. Its original native Job completes.
  Independent readback verifies all 217 cloud versions and the encrypted matching bundle.
  Disposable restore matches all 69 tables, roles, sequences, and 25 backend files. Guarded
  readback proves schedule enablement. Shared monitoring is loaded and healthy. All 52 current
  namespace claims and original CVAT controllers, Services, and schedules match. The fixture is
  absent. The latest point now passes all 414 original frame reads, metadata, and annotations
  on PostgreSQL 18.6. A second fixture completes its annotation write and dataset export. The
  first scheduled run remains open. Central remains on hold. See the
  [recurring capture](tmp/tasks/storage/recovery/cvat-recurring-capture-2026-10-11.md).
  Preserve source objects and production references. See the
  [cloud recovery record](tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md).

<!-- working-on: Finish Map and ThingsBoard native PostgreSQL production recovery. -->

- [/] Finish Map and ThingsBoard native PostgreSQL production recovery. The October 7 isolated
  fixtures pass replay, extended-outage catch-up, expired-history reseeding, credential
  rotation, East promotion, and West return. Production promotion and application routing
  remain unqualified. Five retained SE01 metadata deliveries to ThingsBoard remain pending with
  zero attempts. Verify delivery progress before qualifying ThingsBoard production recovery.
  The [history check](tmp/tasks/sensors/chirpstack/dragino-history-disposition-2026-10-11.md)
  proves candidate retention and renderer guards, not complete ingestion health. Prove
  exclusive writer fencing, current-data parity, bounded retention, recovery through a healthy
  East or Pacific copy, and return before switching clients. Keep TimescaleDB extension
  recovery in the separate TimescaleDB task. Keep CVAT, object-copy, legacy-history, and
  complete Map database restore gates in their own tasks. Preserve SouthEast claims and
  `thingsboard-postgres-east-expiry-drill`. Its stalled storage paths remain unqualified. Do
  not generate production WAL to repeat those failures. Reopen that path only for a concrete
  storage change or required use. Preserve hardware constraints, node exclusions, and
  independent regional placement. See the
  [isolated proof](tmp/tasks/storage/thingsboard-isolated-recovery-2026-10-07.md),
  [Map replication](storage/map-postgis-regional-replication.md), and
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

- [x] Validate live Dragino history and resolve canonical replay for the seven configured
      nodes. Four natural SE01 frames and one multi-entry frame pass current-codec readback.
      All 40 candidate records match both stores, with their 18 source envelopes retained.
      Embedded times remain unproven. Keep candidate-only data and canonical history replay
      disabled. No SDI-12 FPort 3 frame exists in the captured archive. Reopen for its first
      real frame or independent sample-time and identity proof. No `0x31` request or canonical
      write runs. See the
      [disposition](tmp/tasks/sensors/chirpstack/dragino-history-disposition-2026-10-11.md).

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
  independent East/Pacific copies pass initial parity, authenticated access, read-only
  rejection, and bounded-retention checks. Replica monitoring is deployed. The restricted
  passwordless role reaches both replicas. Prometheus scrapes both targets with zero exporter
  errors, active receivers, and zero lag. All six regional alerts are loaded, healthy, and
  inactive. Keep West as the sole writer and preserve source claims. Remaining: sustained
  outage, reseed, and coordinated recovery tests. The TLS overlay targets the initialized
  source; fresh bootstrap with those rules fails before password assignment. See
  [CVAT replication](storage/cvat-postgres-regional-replication.md) and the
  [monitoring closeout](tmp/tasks/storage/recovery/cvat-monitoring-closeout-2026-10-10.md).

- [/] Update CVAT PostgreSQL patch releases and assess a PostgreSQL 18 migration after sensor
  and Dagster stabilization. The existing source and physical replicas use 15.2. Test
  application and extension compatibility, upgrade recovery, and replica reseeding. Keeping the
  same major version for physical replication does not justify an old patch. The 18.6 candidate
  passes full logical recovery, application reads, write/export, TLS, and a fresh physical
  seed. The disposable standby matches all 69 tables, sequences, and roles, and rejects writes.
  Production cutover and fresh regional replicas remain required. See the
  [upgrade record](tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

### Notebook Tasks

### Maintenance Tasks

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

- [x] Archive the historical sensor count investigation after bounded revalidation. On October
      11, the February monthly count, 28 daily counts, mapped count, and equivalent Pacific
      bounds each total 6,193,912. The earlier discrepancy does not reproduce. Its historical
      cause remains unproven. Keep daily export batches authoritative. Do not infer historical
      correctness or a general monthly-count guarantee. Reopen only on a fresh mismatch with
      identical bounds and filters. See the
      [disposition](tmp/tasks/sensors/influxdb/count-interval-disposition-2026-10-11.md).

- [x] Prevent recurrence of the InfluxDB idle-shard queue gauge defect. Both production servers
      now run the qualified `2.9.1-ihv.1` image. The tested engine patch clears queued metrics
      after compaction workers stop. Reproduce the compact-to-idle transition before
      deployment. Keep existing alert thresholds and do not hide single-file shards: tombstones
      can still require real compaction. The October 8 standby warning recurred for shards 35
      and 53. Both had one TSM file, no tombstones, and no active TSM worker. A guarded restart
      passed the natural watchdog. See the
      [recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md). A native
      2.9.1 engine test also reproduces the stale gauge after a completed compaction and real
      shard-free stop. The five-line patch clears queued metrics after worker exit under the
      existing lock. All 400 fixture values and TSM bytes remain unchanged. Single-file
      tombstone work stays visible after re-enable. All 23 race tests pass on Darwin and Linux.
      The complete candidate image passes native publication and fresh entrypoint, CLI, UI, and
      Swagger checks. Both complete restored-copy comparisons pass all 87 windows and
      hashed-token recovery. A separate native Job passes mixed-version replication and
      pristine physical rollback after correcting the fixture queue size. The backup tools now
      pass plaintext and hashed-token metadata restore, invalid-token rejection, and complete
      scratch cleanup. All four tool CronJobs now use the qualified images. Guarded readback
      preserves every other setting. Both current physical copies pass decryption, every file
      hash, metadata, stored-token responses, and query comparison against the stopped source.
      Both encrypted host archives match their receipts. Standby acceptance passes before the
      primary stops. Both upgraded servers pass exact binary checks, metadata, queries, UI,
      public reads, and replication. The natural 12:37 UTC watchdog completes with eight checks
      and all 105 active fields current. Both queue gauges are zero and both unchanged
      compaction alerts are healthy and inactive. The separate native Flux duplicate-row task
      remains open. See the
      [production record](tmp/tasks/sensors/influxdb/production-upgrade-2026-10-11.md) and the
      [candidate record](tmp/tasks/sensors/influxdb/engine-candidate-2026-10-11.md).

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

- [/] Qualify complete recovery of the shared Map PostgreSQL database. Restore all Map,
  Dagster, authentication, and archived ChirpStack data from a retained complete backup. Verify
  database files and WAL for a physical copy, or all schemas, owners, grants, and consumer data
  for a complete logical restore. Use tenant permissions and a bounded backup method with a
  concrete improvement over the four terminal full-copy attempts. The native directory dump
  completes, but full row verification reaches its query deadline. The Job exits one before
  encryption or publication. Hold another capture until its verification method changes.
  Include all 107 stored tables, including 24 PgSTAC tables. Complete private retention and
  full restore remain unqualified. See the
  [logical recovery record](tmp/tasks/storage/map-complete-logical-recovery-2026-10-10.md). The
  completed PostGIS patch has qualified affected-scope recovery only. A bounded streaming
  verifier preserves the existing fingerprint format and includes PgSTAC. Its original native
  probe logs 106 completed-table summaries, then fails at the unchanged ten-minute verifier
  deadline. No full proof qualifies. The prepared capture stays unlaunched. Hold another
  unchanged probe or capture until complete verification passes through a concrete method
  change. The 17 focused tests and aggregate pass. See the
  [streaming record](tmp/tasks/storage/map-complete-streaming-verification-2026-10-11.md). Keep
  regional promotion and writer fencing in the existing regional failover task.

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

### Cleanup and Recovery

- [/] Retire quarantined legacy database and gateway resources after their hosts return. For
  `thingsboard-native-postgres-3`, verify process stop and retained-object state before
  cleanup. Preserve its fence, Pod, and two bound PVCs. For gateway Pod
  `thingsboard-native-gateway-55b4cbc68b-xdlvv` on `nautilus1.sox.net`, verify process stop
  before normal deletion. Preserve storage. For `map-postgis-west-1` on
  `cph-blade12.humboldt.edu`, prove shutdown or storage isolation before reuse. Preserve its
  claims, wildcard stop request, and client quarantine. Reconcile history beyond the retained
  replica checkpoint. Never route clients to its stale timeline. React to host recovery or
  required claim reuse; do not poll unavailable hosts or use forced deletion. Original
  requirements and evidence remain in the
  [closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-10.md). October 11
  retires the verified-stopped replacement Map Pod on Las Vegas through normal guarded
  deletion. Pause legacy reconciliation while retaining the controller, wildcard fence,
  quarantine, and both claims. All 52 claim identities and specifications remain unchanged.
  This replacement is not the original Humboldt Pod. Original-host process stop, storage
  isolation, and history reconciliation remain open. ThingsBoard Pod absence provides no
  process-stop proof. Do not retry the failed health-gated hibernation unchanged. See the
  [retirement record](tmp/tasks/storage/recovery/quarantined-controller-retirement-2026-10-11.md).

- [x] Qualify the staged Central full backup and resume its daily schedule. Native full restore
      completes, and all 87 captured-prefix windows match across four buckets. Preserve all 102
      new evidence files on the existing claim and verify all 174 CSV receipts on the host.
      Preserve 1,214 historical files outside retention with complete inventory and inode
      parity. Guarded readback confirms only the original Central CronJob's suspend flag
      changes to false. The claim identity and specification remain unchanged. No future
      scheduled outcome is claimed. See the
      [qualification record](tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

- [/] Reconcile recovered legacy Pacific files and verify mirror repair. October 9 fresh
  read-only mounts and directory reads pass for the original media, CVAT backend, ODM scratch,
  and legacy Dagster claims. The reader runs as UID/GID 1000 on West compute. All 25 original
  backend files pass complete hash reads. A complete 23,185-byte media file matches
  authenticated West S3 bytes and SHA-256. The H4 memory log is recovered with verified length
  and SHA-256. Source inventories, mirror repair, and safe consumer resume decisions remain
  open. Keep the active West cutovers and original claims. See the
  [October 9 verification](tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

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

### Deferred Tasks

- [x] Qualify reference PDF extraction coverage after the October 8 checkpoint recovery. The
      native fallback image passes fresh acceptance and actual CUDA execution. Scoped
      production indexing verifies all 55 points across six sources. All source PDFs, outside
      point hashes, and 738 other checkpoint entries remain unchanged. The checkpoint retains
      744 entries with zero errors. The original nightly writer resumes with the qualified
      immutable image. Five OCR inputs use verified copy text once. Automatic OCR stays
      disabled. Noisy drawings remain excluded, and chart numbers remain unqualified. See the
      [qualification record](tmp/tasks/mcp/reference-extraction-2026-10-10.md).
