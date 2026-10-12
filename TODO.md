<!-- working-on: Copy the remaining Dagster S3 report prefix to Central and East. -->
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
  Central now qualifies the same complete selection through independent destination-only
  exact-version readback, private ACLs, and anonymous denial. Its cloud-copy gate closes.
  Current dependencies match the saved database: nine tasks and 414 frames. A matching
  encrypted database/backend bundle and receipt pass full East readback and decryption.
  Destination-only restore passes all 69 table hashes, 26 backend files, task and annotation
  parity, all 414 frame reads, a disposable annotation write, and dataset export. All four
  fixture resources are absent. CVAT controllers, routing, source versions, and all 113
  original claims match. Remaining: Central coordinated application recovery and the first
  natural recurring capture for later task changes. Earlier Central copies faced intermittent
  HTTP 302 self-redirects. The bounded Central read-retry correction passes 39 focused tests,
  the aggregate, and both reviews. One bounded copy ends after 26 seconds with HTTP 302 on
  `PutObject`; no receipt qualifies. Keep partial objects. The corrected publisher verifies
  existing content before another conditional PUT and bounds uncertain-write recovery. All 55
  focused tests and aggregate checks pass. Both reviews pass. The single corrected copy stops
  after 130 seconds with PUT code 302. No receipt qualifies. Independent readback does not run.
  Preserve partial versions and hold another Central attempt until a concrete transfer or
  service change. See the
  [write reconciliation](tmp/tasks/storage/recovery/cvat-central-write-reconciliation-2026-10-10.md)
  and [Central continuation](tmp/tasks/storage/recovery/cvat-central-copy-2026-10-10.md). A
  recurring East capture now runs daily at 06:47 UTC. Its original native Job completes.
  Independent readback verifies all 217 cloud versions and the encrypted matching bundle.
  Disposable restore matches all 69 tables, roles, sequences, and 25 backend files. Guarded
  readback proves schedule enablement. Shared monitoring is loaded and healthy. All 52 current
  namespace claims and original CVAT controllers, Services, and schedules match. The fixture is
  absent. The latest point now passes all 414 original frame reads, metadata, and annotations
  on PostgreSQL 18.6. A second fixture completes its annotation write and dataset export. The
  first scheduled run remains open. A fresh Central conditional write and complete private
  readback permit one ten-minute copy continuation. It completes all 217 versions. A separate
  five-minute reader verifies every body and blocks West before HTTP. The Central cloud gate
  closes. A 45-byte private availability-probe version has an uncertain DELETE response and
  remains preserved if present. Central coordinated application restore remains open. See the
  [Central qualification](tmp/tasks/storage/recovery/cvat-central-qualified-copy-2026-10-11.md)
  and [recurring capture](tmp/tasks/storage/recovery/cvat-recurring-capture-2026-10-11.md).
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
  required. Fresh East state now recovers five fixed MQTT sessions, including both gateways,
  both archive clients, and the primary bridge. A corrected MQTT 5 probe finds no saved
  `ihv-chirpstack` session. Native expiry controls pass. Qualify an explicit MQTT 5
  session-expiry correction while preserving the current protocol and DevStatus repair. Do not
  repeat the unchanged session scan or begin a node investigation. Both brokers stop cleanly
  and all temporary fixtures are absent. Remaining: aged East/West pruning, complete original
  client traffic, and East recovery during a West outage. See the
  [session record](tmp/tasks/storage/recovery/chirpstack-session-recovery-2026-10-11.md),
  [shared qualification](tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md),
  [key qualification](tmp/tasks/storage/recovery/chirpstack-key-convention-2026-10-10.md),
  [October 9 qualification](tmp/tasks/storage/recovery/chirpstack-natural-backups-2026-10-09.md),
  [October 10 retention qualification](tmp/tasks/storage/recovery/chirpstack-pruner-natural-qualified-2026-10-10.md),
  [backup record](storage/recovery/chirpstack-archive-backup.md), and
  [application recovery check](tmp/tasks/storage/recovery/chirpstack-application-recovery-2026-09-29.md).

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
  complete older-version scan reaches its fixed deadline and remains unqualified. A changed
  reader retains its complete captured inventory before body reads. Private exact-version
  checkpoints retain completed reads and permit strict resume against that same inventory. The
  interruption regression resumes only missing reads and preserves complete coverage checks.
  Native checkpoint retention and cross-worker resume now pass two bounded East Jobs. Both
  completed fixtures are absent. The full worker stops on a response-stream connection break
  after reading 7,097,335,844 of 36,536,401,956 bytes from a large object. Its final checkpoint
  retains 386 complete rows and 12,046,227,095 bytes. Independent exact-version proof readback
  passes. Complete coverage remains open. Hold an unchanged full retry. Qualify bounded
  exact-version range reads for large objects before the next worker. The changed method uses 8
  MiB segments with at most three transport attempts per segment. Identity, permission, range,
  and deadline failures stop the reader. Native first, middle, and tail samples pass repeated
  and independent host reads. The completed fixture is absent. One changed full reader runs
  under UID `88c6de02-2582-40e8-a719-29bc84fe8ea2` from the exact 386-row checkpoint.
  Independent startup proof confirms the same frozen inventory and reviewed code. Keep complete
  coverage open. Let this worker run under its original three-hour limit and inspect its
  terminal result after other work. See the
  [range record](tmp/tasks/storage/regional-s3-report-range-readback-2026-10-11.md),
  [resumable method](tmp/tasks/storage/regional-s3-report-resumable-readback-2026-10-11.md) and
  [readback record](tmp/tasks/storage/regional-s3-report-readback-2026-10-10.md).

- [/] Add independent regional copies for the active CVAT database. West source TLS and
  independent East/Pacific PostgreSQL 18.6 copies pass complete parity, authenticated access,
  read-only rejection, and bounded-retention checks. Replica monitoring is deployed. The
  restricted passwordless role reaches both replicas. Prometheus scrapes both targets with zero
  exporter errors, active receivers, and zero lag. All six regional alerts are loaded, healthy,
  and inactive. Keep West as the sole writer and preserve source claims. Remaining: sustained
  outage, reseed, and coordinated recovery tests. The TLS overlay targets the initialized
  source; fresh bootstrap with those rules fails before password assignment. See
  [CVAT replication](storage/cvat-postgres-regional-replication.md) and the
  [monitoring closeout](tmp/tasks/storage/recovery/cvat-monitoring-closeout-2026-10-10.md).

- [x] Update CVAT PostgreSQL patch releases and assess a PostgreSQL 18 migration after sensor
      and Dagster stabilization. Production now runs PostgreSQL 18.6 with pgAudit 18.0. Fresh
      East and Pacific physical copies match all 69 tables, 64 sequences, roles, owners, and
      grants. Production application reads, password access, verified TLS, and standby write
      rejection pass. All 52 original claims remain unchanged. Daily capture uses the new
      source identity and includes identity sequences. The retained PostgreSQL 15 directory and
      hibernated copies remain preserved. Sustained outage and coordinated promotion belong to
      the separate recovery tasks. See the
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

- [x] Qualify complete recovery of the shared Map PostgreSQL database.
  - [x] Verify all 107 stored tables, including 24 PgSTAC tables, through bounded snapshot
        readers. Preserve the maintained fingerprint format and all duplicate rows.
  - [x] Retain the encrypted 107-table logical backup in East. Verify its exact private
        version, full ciphertext, decryption, and all 125 manifest artifacts.
  - [x] Capture all 42 sequence values, including the 16 Tiger values omitted by the native
        dump. Qualify explicit destination state replay and retain the new complete backup.
  - [x] Verify isolated destination parity and consumer checks. All 107 table digests, all 42
        sequence states, catalogs, roles, settings, large objects, and native Map, STAC,
        Dagster, authentication, and archived-data reads pass. All 126 backup artifacts and
        private terminal evidence pass independent exact-version readback and decryption.
  - [x] Finish native terminal qualification. The corrected fifth restore completes with all
        four containers at exit zero. Independent evidence readback and decryption, guarded
        STAC shutdown, clean database stop, and source-preservation checks pass. All temporary
        fixtures are absent. Production, all 56 claims, and both source Services remain
        unchanged. See the
        [sequence recovery record](tmp/tasks/storage/map-sequence-complete-recovery-2026-10-11.md)
        and
        [earlier recovery record](tmp/tasks/storage/map-complete-parallel-recovery-2026-10-11.md).
        Keep regional promotion and writer fencing in the existing regional failover task.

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
