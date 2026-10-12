<!-- working-on: Copy the remaining Dagster S3 report prefix to Central and East. -->
<!-- working-on: Add independent regional copies of CVAT cloud files and qualify coordinated recovery. -->
<!-- working-on: Complete ChirpStack regional recovery proof. -->
<!-- working-on: Prove Qdrant and MCP recovery routing through East and return to West. -->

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
  East and Central now qualify private copies of all 217 exact cloud versions, totaling
  755,365,180 bytes. Complete independent destination readback verifies every version, body,
  private ACL, and anonymous denial. The matching encrypted database/backend bundle and both
  receipts pass Central-only readback, decryption, and every member hash. Its retained point
  covers nine tasks and 414 frames. Central's native PostgreSQL 18.6 restore matches all 69
  tables, roles, sequences, and 25 backend files with ownership, modes, timestamps, and hashes.
  Central now passes all nine tasks, 414 original frame reads and decodes, annotations,
  metadata, authentication controls, a disposable annotation write, and dataset export. East
  already passes its corresponding application checks on PostgreSQL 18.6. Remaining: the first
  natural daily East capture for later task changes, scheduled at 06:47 UTC. Both fixture
  resources are absent after normal guarded cleanup. All 117 original claims and every CVAT
  namespace resource match. Six ThingsBoard StatefulSet UIDs change with identical specs during
  the observation window. Their claims remain unchanged. Keep that observation with the
  existing TimescaleDB recovery work. Preserve all source and destination versions, original
  controllers, routes, and schedules. Earlier Central HTTP 302 failures and partial copies
  remain recorded. The auxiliary 45-byte probe has an uncertain DELETE and remains preserved if
  present. The separate report multipart transfer remains held. See
  [Central coordinated recovery](tmp/tasks/storage/recovery/cvat-central-coordinated-recovery-2026-10-11.md),
  [Central cloud qualification](tmp/tasks/storage/recovery/cvat-central-qualified-copy-2026-10-11.md),
  [recurring capture](tmp/tasks/storage/recovery/cvat-recurring-capture-2026-10-11.md), and
  [write reconciliation](tmp/tasks/storage/recovery/cvat-central-write-reconciliation-2026-10-10.md).
  Production promotion and exclusive writer fencing remain in their separate task.

<!-- working-on: Finish Map and ThingsBoard native PostgreSQL production recovery. -->

- [/] Finish Map and ThingsBoard native PostgreSQL production recovery. The October 7 isolated
  fixtures pass replay, extended-outage catch-up, expired-history reseeding, credential
  rotation, East promotion, and West return. Production promotion and application routing
  remain unqualified. The five retained SE01 metadata deliveries now pass exact source-value
  readback and audited settlement. The expired verifier key is replaced through the owner-only
  archive environment. Replay resumes successful deliveries. Nine other Compose containers
  remain intact. The wider backlog and complete ingestion health remain separate gates. See
  [delivery closeout](tmp/tasks/sensors/chirpstack/thingsboard-verifier-deliveries-2026-10-11.md).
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

- [/] Complete ChirpStack regional recovery proof. Natural encrypted core and service-state
  backups pass independent West/East checks. Retention fixes, namespace Secret recovery-key
  readback, and backup alerts are qualified. East broker state restores five fixed sessions.
  The qualified 4.19.2 candidate repairs the missing MQTT 5 integration session while retaining
  the DevStatus fix. Its actual session survives broker restart. A PostgreSQL 18.6 fixture
  retains all 25 core table hashes. All owned fixtures are absent. Production now uses
  ChirpStack 4.19.2 with both repairs. Native startup, UI access, and seven fresh stored
  uplinks pass. Nine other Compose containers remain intact. PostgreSQL still uses 14.
  Remaining: qualify complete original-client traffic and East recovery during a West outage,
  observe natural aged East/West pruning, and plan the production database cutover. Do not
  repeat unchanged session scans or investigate transient nodes. See the
  [deployment](tmp/tasks/storage/recovery/chirpstack-4192-deployment-2026-10-11.md),
  [candidate qualification](tmp/tasks/storage/recovery/chirpstack-mqtt-persistence-2026-10-11.md),
  [session recovery](tmp/tasks/storage/recovery/chirpstack-session-recovery-2026-10-11.md),
  [key qualification](tmp/tasks/storage/recovery/chirpstack-key-convention-2026-10-10.md), and
  [retention qualification](tmp/tasks/storage/recovery/chirpstack-pruner-natural-qualified-2026-10-10.md).

- [ ] Confirm the local Mantras worker exit after the isolated ChirpStack build. Container
      `955648b0f21e` exits 1 at October 12 02:40:41 UTC with no Docker OOM kill. Its start time
      and identity remain unchanged. Three other Mantras services still run. Keep this check
      bounded and coordinate with active Mantras work before restarting it. See the
      [build record](tmp/tasks/storage/recovery/chirpstack-mqtt-persistence-2026-10-11.md).

- [/] Copy the remaining Dagster S3 report prefix to Central and East. Initial East copy parity
  is qualified for the frozen 70,221 objects and 194,249,053,121 bytes. Central remains held
  after terminal multipart HTTP 403 failures. The changed East range reader retains
  exact-version checkpoints and stops after bounded transport attempts. Its original container
  exits 1 at 02:01:47 UTC on October 12 after the fixed deadline. Independent checkpoint
  readback verifies 22,113 reports and 158,202,072,527 bytes. One continuation skips those
  bodies and targets 48,108 reports and 36,046,980,594 bytes. Job UID
  `76d602ce-7f3b-483d-b80a-eace502002b3` has a verified native start and independently loaded
  seed. Its fixed three-hour limit and zero retries remain intact. Inspect this same Job after
  other work. Do not retry because observation times out. Remaining: complete destination-only
  body coverage, all retained report-version reads, Central completion, and a sustainable
  update schedule. See the
  [continuation record](tmp/tasks/storage/regional-s3-report-remaining-readback-2026-10-11.md),
  [range reader](tmp/tasks/storage/regional-s3-report-range-readback-2026-10-11.md), and
  [initial East copy](tmp/tasks/storage/regional-s3-report-batches-2026-10-10.md).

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
