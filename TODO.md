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

### Priority Tasks

Prioritize blocked services, data integrity, active migrations, and failover. Keep recovered
failures and individual node investigations in Maintenance Tasks. Keep retirement and inactive
legacy resources in Cleanup and Recovery. Return an investigation to Priority Tasks if it
identifies a current service blocker.

<!-- working-on: Migrate active IHV shared-file consumers to West primary storage. -->

- [/] Migrate active IHV shared-file consumers to West primary storage. Keep Pacific and other
  pools as independent mirrors or backups. West compute placement alone does not satisfy this
  task. The new 10 TiB West claim passes fresh UID 1000 writes and separate read-only startup.
  All 217 unique CVAT shared-file references pass downloaded-content checks. The initial
  staging attempt covered the inventoried 8.13 TB intake, sorted, and referenced CVAT scope.
  Verify full copy completion, source identities, capacity, and complete bytes before cutover.
  Use the
  [reconciliation gate](storage/west-primary-file-migration.md#source-reconciliation-gate) to
  record every added, removed, or changed source key. An earlier checkpoint found six added
  Dagster compute-log objects, totaling 4,424 bytes. The later 196-object repair includes these
  changes. Update WebDAV, sorting, sync, health checks, and required CVAT media mounts
  together. Keep mirror transfer failures independent of primary operation. Preserve old claims
  until verified migration. See the
  [file migration plan](storage/west-primary-file-migration.md).

  The final frozen intake inventory contains 633,572 objects. Its 68 later additions pass both
  repair and fresh UID 1000 content checks. Sorted and referenced CVAT identities match. All 14
  paused shared-claim consumers now reference West. Production WebDAV passes authenticated
  HTTPS reads and writes, including Studio access through UniFi Teleport. Source writers and
  the sync and health schedules are restored. The sorter now resumes after verified node reboot
  and a fresh read-only storage and PostGIS preflight. Its 01:00 Pacific schedule, resources,
  image, and West claim remain unchanged. Its natural West run passes all 91 sets and fresh
  readback of all three reports. The natural mirror completed intake sync and sorted-media
  copy. Both main containers exited zero, and the Lease was released. The natural capacity
  check passed with about 2.86 TB free. The live Hub now deploys West shared-media defaults for
  all 19 profiles. A fresh UID 1000 notebook reader matches both source files and verifies a
  read-only mount. Keep CVAT paused for backend recovery and application acceptance. A fresh
  read-only backend probe reached its 180-second deadline with CSI mount errors. A paired check
  reproduces the Pacific mount failure while the West control passes on the same node. Preserve
  the failed Jobs. Keep YOLO and SAM3 full-profile acceptance open. See the
  [notebook migration record](storage/west-primary-file-migration.md#october-6-notebook-shared-media-defaults-and-natural-mirror-acceptance).
  See the
  [sorter resume and paired backend check](storage/west-primary-file-migration.md#october-6-sorter-resume-and-paired-backend-check)
  for the earlier acceptance requirements. A fresh Pacific-local probe also fails while its
  West control passes on the same Hawaii node. The expanded S3 search does not qualify a
  complete backend backup. See the
  [latest source check](storage/west-primary-file-migration.md#october-7-backend-source-qualification).
  Current user guides now name the West claim and use notebook home for personal YOLO exports.
  The packaged notebook's instruction repair and publication have a separate Maintenance task.

<!-- working-on: Restore persistent notebook homes for the YOLO and SAM3 profiles. -->

- [/] Restore persistent notebook homes for the YOLO and SAM3 profiles. Dictionary overrides
  now preserve the inherited dynamic home and shared-media mounts. The real Hub generator
  verifies both home claims at `/home/jovyan`. Shared mounts, images, resources, and
  credentials match the baseline. Hub revision 34 is Ready, and all 19 deployed profile
  specifications match the candidate. Verify restart persistence through an authenticated user
  server after backend recovery. The complete `direnv exec . make lint build test` rerun now
  passes. The original type-contract timeout has a separate Maintenance task. See the
  [home storage repair](storage/west-primary-file-migration.md#october-6-notebook-home-storage-repair).

- [/] Finish West compute preference for normal sensor, backup, and monitoring workloads. The
  October 5 audit verified 23 normal service controllers with 38 Ready Pods on West. All 25
  normal CronJob templates retain West placement, and 11 retained successful Jobs have verified
  West Pods. The deployed node registry has zero reviews due. Regional mirrors keep independent
  placement. Preserve hardware constraints, quorum, and PVC identities. Sync, sorter, and
  filesystem health now reference the verified West shared-media claim. Sync and health are
  active. The natural intake-plus-sorted sync now passes. The sorter now resumes after verified
  node reboot and a fresh storage and PostGIS preflight. Its natural West run now passes all 91
  sets and report readback. Refresh the normal-controller placement audit before closeout.
  Follow the
  [resume requirements](k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md#resume-after-verified-recovery).
  See the
  [placement record](storage/west-compute-preference-2026-10-01.md#october-5-evening-placement-audit)
  for placement evidence and earlier qualifications. The independent West candidate now passes
  fresh write and separate read-only checks. Frozen shared-media source checks and controller
  cutover pass. See the
  [migration progress](storage/west-primary-file-migration.md#october-5-west-qualification-and-staging).
  The source reconciliation CLI now reports exact key and metadata changes. Use it after
  staging completes and source writers stop. Keep downloaded-content checks as a separate
  requirement before consumer cutover. The live checkpoint found six added intake compute-log
  objects, with no changed or removed objects. Reconcile those additions and later changes.
  Fresh original-claim read probes failed on both West nodes. Matching West-candidate controls
  passed directory and sample reads. See the
  [paired checks](storage/west-compute-preference-2026-10-01.md#october-5-paired-file-recovery-checks).
  The West candidate also passes authenticated WebDAV reads from a fresh read-only mount.
  Missing and invalid credentials are rejected. Complete CVAT and ranged intake samples match
  S3. Canonical routing and the field-machine mount remain open. See the
  [WebDAV qualification](storage/west-primary-file-migration.md#october-5-authenticated-webdav-qualification).
  The isolated WebDAV write cycle and fresh cross-node readback now pass. See the
  [isolated write qualification](storage/west-primary-file-migration.md#october-5-isolated-webdav-write-qualification).
  Both deployed and maintained candidate-health paths now complete as UID 1000 above the 500 GB
  quota-space threshold. The probe preserves the paused production health status. Keep final
  health acceptance and guarded resume requirements open until staging and reconciliation pass.
  See the
  [candidate health and resume preflight](storage/west-primary-file-migration.md#october-6-candidate-health-and-resume-preflight).
  Maintained and paused live file CronJobs now have bounded start deadlines. Daily sync and
  sorter allow one hour, and hourly health allows five minutes. The guarded patches preserve
  all other specs and the file pause. Recent missed runs can still start within those limits
  after resumption. See the
  [bounded start deadlines](storage/west-primary-file-migration.md#october-6-bounded-start-deadlines).
  Intake and sorted copying now pass into downloaded-content checks. A fresh source-writer
  audit identifies Studio uploads and Dagster artifacts within the inventory scope. Current
  idle runs and absent tickets do not establish quiescence. Guarded Dagster stop dry-runs pass
  without changing live replicas. Stop relevant writers only after staging checks pass, then
  verify final source inventories and reconcile all changes. See the
  [source-writer preflight](storage/west-primary-file-migration.md#october-6-source-writer-preflight).
  An isolated S3 policy qualifies a temporary write fence through both West endpoints. The
  full-scope test now covers all 217 exact CVAT keys and both media prefixes. West accepts its
  31,232-byte policy with the existing statements retained. All protected writes are denied,
  while reads and an unreferenced neighboring key remain usable. Cleanup removed the test
  bucket. The 25,219-byte production candidate remains unapplied. Production policy and source
  writers remain unchanged. Apply no source freeze or cutover until staging checks and writer
  controls pass. See the
  [S3 fence qualification](storage/west-primary-file-migration.md#exact-production-scope-qualification).

- [ ] Enable hostname-verified PostgreSQL TLS for the canonical field-capture API and its
      migration init container. The live API has no `PGSSLMODE` or `PGSSLROOTCERT`. A direct
      connection used encryption without hostname verification.

  Add the existing database CA projection and `verify-full` settings to both clients. Verify
  the correct hostname and rejection of a wrong hostname. Qualify startup and rollout after
  writable Map recovery. Keep migrations outside ordinary Pod startup as required by the
  controlled-cutover follow-up. See the
  [shutdown record](k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md).

- [ ] Separate ChirpStack replay batch results from cumulative ledger counts. `run_once`
      expands `delivery_repository.summary()` after its batch counters. This replaces
      `delivered` and `blocked` with cumulative counts. Temporary recovery logs therefore
      cannot supply batch delivery totals. Add a regression with the real summary key shape.
      Preserve existing consumers and deployed metrics while introducing explicit batch and
      ledger names. Rebuild and verify the Studio replay worker before closing this task.

- [ ] Reconcile direct-ODM approval state with the retained catalog before recovery activation.
      The October 2 snapshot has 142 files and passes archive and file hashes. Catalog checking
      rejects 14 candidates: eight completed approvals lack a derived record, five have
      multiple derived records, and one failed approval has a published record. Reconcile
      record identities and histories after safe writer recovery. Preserve the snapshot and
      source state. Do not reactivate approvals or change the restore check to hide these
      differences.

- [/] Complete independent alert-audit regional failover qualification. Test a primary-region
  outage and network partition under tenant permissions. Require positive writer shutdown
  before promotion. Measure recovery against the 15-minute target after exclusive ownership is
  proven; report actual replica lag and any missing interval. Four deployed alarms now cover
  replica lag, stopped receivers, WAL space, and missing targets. All four loaded with healthy,
  inactive evaluations. Actual Prometheus replays cover 27 failure, threshold, and recovery
  cases. The primary-outage and partition drills remain open. During later manifest
  maintenance, give API and migration connection settings one owner without changing the
  existing receiver protocol.

- [ ] Close application and field-freshness monitoring gaps found in the October 2 audit.
      Dagster Pods and its run-Pod health Job appeared healthy while GraphQL returned HTTP 500.
      Generic newest-point checks passed while device telemetry was stale. Monitor actual
      Dagster database access and approved active-field timestamps without changing thresholds
      to hide the outage. Qualify the first scheduled Dagster East copy success, then add its
      last-success freshness rule and update the coverage guide. During later rule cleanup,
      give repeated CronJob selector lists one source. Preserve expression semantics and the
      lifecycle replays.

- [/] Diagnose the field-capture media worker's clean-exit loop. The module omitted its startup
  call. The corrected immutable image is deployed and reaches the database connection. Real
  PostGIS canaries passed repeated idle polls and one synthetic photo job. The original rollout
  strategy and replica count remain unchanged. Production now reports the unavailable Map
  writer and remains unready. Verify current production queue demand, sustained idle behavior,
  and queued-job completion after writer recovery. Preserve queued jobs and source media. See
  the [media worker incident](k8s/monitoring/incidents/2026-10-02-media-worker-recovery.md).

- [ ] Migrate CVAT's active backend files to West storage with independent regional backups.
      Preserve writable data, keys, logs, and task references. A bounded read through the
      existing server timed out on October 4. Fresh October 6 and October 7 mount checks fail
      while matched West controls pass, including one on a Pacific node. The expanded S3 search
      does not qualify a complete backend backup. Obtain a complete readable source or verified
      backup before copying. Quiesce writers for final reconciliation, verify exact bytes and
      ownership, then switch all backend consumers through the maintained Helm deployment.
      Remove unnecessary remote media mounts from worker startup. Verify annotation, import,
      export, quality, consensus, webhooks, and a mirror-outage restart before completion. The
      candidate West claims passed server dry-run only. See the
      [source qualification record](storage/west-primary-file-migration.md#october-7-backend-source-qualification).

- [ ] Prepare West primary storage and independent database, object, and filesystem replicas.
      See the [remaining workload inventory](storage/regional-workload-inventory.md). Map and
      ThingsBoard regional copies passed initial TLS, read-only parity, and short mirror-outage
      checks. Verify copies before migrating PVC consumers. Preserve hardware constraints, node
      exclusions, and placement outside West for regional mirrors. Finish Map extended-outage
      and reseed tests with the writer-fencing task below. Retain the initial rehearsal
      connection-failure trace and capture diagnostics if it recurs naturally. For ThingsBoard,
      verify extended outages, expired-history reseeding, credential rotation, and controlled
      promotion. Keep image, settings, and credential-reference parity tests. Synchronize
      credentials before promotion. Use shared generation if more templates are added. Mitigate
      confirmed South East synchronization stalls before another expiration drill. September 17
      probes reproduced 109–156 second fsync stalls on fresh volumes on both Gatech nodes. The
      live receiver also stalled in `WALSync`. The temporary hostname selector is removed.
      Storage-path diagnosis is recorded. A disposable replica with `wal_init_zero=off` still
      had not flushed or replayed the target after 123 seconds. It still waited in `WALSync`.
      Reject sparse initialization as a sufficient mitigation. Qualify another storage path or
      replacement with isolated replay and recovery tests. South East CephFS failed bootstrap.
      South East RBD also exceeded the 60-second replay limit from MGHPCC compute. Neither
      alternative qualified. Keep South East expiration drills paused and preserve its claims.
      Continue independent recovery tests on healthy East and Pacific storage with an isolated
      writer. Do not generate production WAL to retest these failed paths. Evidence:
      `/tmp/ihv-wal-cephfs-20260917/`. A verified mitigation remains open. Evidence:
      `/tmp/ihv-wal-mitigation-20260917/`. Two guarded drills stopped after four WAL switches;
      an alternate Gatech node also failed shared-position checks. Cleanup and subsequent
      parity passed. No drill is running. Preserve both traces, both production mirrors, and
      `thingsboard-postgres-east-expiry-drill`. Do not repeat WAL generation on the same
      failing topology. Post-cleanup parity passed on all five remote copies. The original
      claims remain intact. See [Map replication](storage/map-postgis-regional-replication.md)
      and [ThingsBoard replication](storage/thingsboard-regional-postgres.md).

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
      [handoff drill](storage/timescaledb-handoff-drill-2026-09-30.md). Production promotion,
      application routing, and unreachable-writer fencing remain open.

- [ ] Prove Qdrant and MCP recovery routing through East and return to West. Restore a verified
      East snapshot, fence the West writer before routing reads or index writes to East, and
      measure recovery. Reconcile writes or reseed West before returning traffic. Preserve both
      source claims and require an exclusive writer throughout the drill. See the
      [Qdrant restore drill](storage/qdrant-east-snapshot-recovery.md). October 4 recovery
      restored Qdrant and MCP on their original West claims under the user's assumption that
      the old terminating processes were dead. The collection is green with 18,602 points;
      authenticated public HTTP and native MCP search/fetch passed. A fresh East snapshot
      verified and its recovered failure was archived and removed. A fresh exact-template
      ingestion Job passed with 744 unchanged PDFs and zero failures. Its original failure and
      two terminal Pods were archived and removed. See the
      [nightly Job recovery](k8s/monitoring/incidents/2026-10-04-nightly-job-recovery.md).
      Production East routing and independent unreachable-writer fencing proof remain open. See
      the [West recovery record](k8s/monitoring/incidents/2026-10-04-qdrant-mcp-recovery.md).

- [ ] Implement storage selection and application-level writer fencing within tenant
      privileges. Keep recovery read-only if exclusive write ownership cannot be established.
      Controlled Map production handoff through East and back to CNPG West passed, including
      identity, parity, replicated writes, credentials, TLS, and regional monitoring. Native
      remains scaled to zero with its original fenced PVC retained. Verifier cleanup passed.
      Remaining: unreachable-writer fencing, extended primary/mirror outages, network
      partitions, and reseeding. A successful controlled stop does not prove an unreachable
      writer stopped. Verify application progress and measured recovery, then reconcile
      replicas before return to West. Test certificate renewal. The canonical TLS health Job
      now prefers West but can run from East or Pacific; both regional checks passed. The
      suspended native reload check stays West-pinned. Preserve the original fenced claim. See
      the [controlled cutover](storage/map-postgis-controlled-cutover.md) and
      [Map replication](storage/map-postgis-regional-replication.md).

- [/] Prevent native Flux duplicate rows during bulk history writes. A restored copy reproduced
  an exact duplicate during cache-snapshot testing. Waiting for the affected cache to reach
  zero restored exact full-week parity. Production historical and recent parity passed.
  Preserve the operational mitigation and captured row, annotations, native snapshot log,
  metrics, and settled export. Qualify an engine fix on the isolated reproduction before
  changing production. See the
  [recovery record](k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md).

- [ ] Complete ChirpStack regional recovery proof. Verify independent recovery-key escrow,
      natural core and state backup runs, aged-file pruning, backup-alert delivery, broker
      client continuity, and East recovery during a West outage. See the
      [backup record](storage/recovery/chirpstack-archive-backup.md) and
      [application recovery check](storage/recovery/chirpstack-application-recovery-2026-09-29.md).

- [ ] Validate live Dragino history and resolve canonical replay for the seven configured
      nodes. Read back a naturally received SE01 FPort 3 frame after the codec rollout and a
      real SDI-12 FPort 3 frame when one is available. Use retained source records to test
      sample time and event identity for each proposed canonical observation. If independent
      proof exists, extend duplicate- and conflict-aware reconciliation to canonical values in
      both ThingsBoard and InfluxDB, then verify the writes in both stores. If the records
      cannot prove time and identity, retain candidate-only data and record that limit. Do not
      promote estimated times or issue `0x31` requests until replay is timestamp-safe. The
      [SE01 candidate plan](sensors/chirpstack/reconciliation/se01-replay-plan-2026-09-30.json)
      contains 40 candidates; their stored records have `sample_time_proven=false`. Another
      1,240 entries remain held.

- [ ] Copy the remaining Dagster S3 report prefix to Central and East. The September 30 West
      inventory held 67,057 objects and 188,305,559,033 bytes. Verify tenant capacity and
      throughput, then use separate destination jobs. Check full initial copy parity,
      destination-only reads, version retention, and a sustainable update schedule. Keep the
      existing West and regional copies intact during the rollout.

- [ ] Test regional S3 reads while West S3 is unavailable to the test client. Read compute logs
      and approval archives through Central and East only, check content and version access,
      and confirm production West writes stay available. Record the recovery limits and
      results.

- [ ] Verify the first natural daily artifact-copy runs. Check CronJob-owned success, new file
      coverage, the Dagster East receipt and readback, both regional S3 copies, and alerts. Add
      a Dagster East last-success freshness alert after its first CronJob-owned success.

- [ ] Prove coordinated West-primary regional failover and return. Prioritize the core outcome:
      healthy West services, independent authoritative data copies, continued writes during
      mirror outages, verified catch-up or reseeding, and coordinated failover and return to
      West. Defer additional instrumentation and unrelated cleanup until those recovery paths
      work. The September 16 scope correction does not require more features. Follow
      [regional storage policy](storage/regional-storage-policy.md). Inventory both namespaces:
      PVCs, object endpoints, authoritative state, database dependencies, and node constraints.
      Verify existing tenant permissions, quotas, and regional storage access. Use NRP/Nautilus
      documentation and live labels for region mappings, not AWS names. Verify compute
      placement, Ceph locations, and S3 endpoints separately. Design every replication and
      recovery step to work without administrator action or new privileges. Use tenant-owned
      transfer jobs, application controls, and database replication.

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

### Maintenance Tasks

- [ ] Repair and publish the YOLO notebook's writable export instructions. Its **Locate a YOLO
      Dataset** text still tells users to unpack into the read-only CVAT mount. Match the
      [home export procedure](notebooks/README.md#prepare-a-yolo-export), including absolute
      dataset and image-list paths and selection in the current kernel. Preserve prepared
      shared exports as valid read-only inputs. Update
      `notebooks/yolo_training_inference_workflow.ipynb`, synchronize the notebook ConfigMap,
      build and publish the immutable YOLO image, update its Hub profile reference, and verify
      the fresh image payload. Keep full authenticated startup and restart acceptance open
      until CVAT backend recovery.

- [ ] Diagnose the negative type-contract Mypy timeout. `direnv exec . make lint build test`
      passed lint and build, then stopped when `odm_protocol_writes` exceeded its 120-second
      Mypy deadline. The focused rerun passed unchanged. The full gate rerun also passes.
      Compare host contention, cache state, and fixture behavior before claiming a cause.
      Preserve the deadline and typing assertions. See the
      [validation record](storage/west-primary-file-migration.md#october-7-validation-timeout-and-recheck).

- [ ] Diagnose the CVAT TLS-health Job's deadline failure after a successful Pod exit. Job
      `cvat-postgres-tls-health-29855760` reports `DeadlineExceeded`. Its Pod on
      `exp-19-11.sdsc.optiputer.net` completed the certificate check and exited zero within
      five seconds. The failure condition appeared over three minutes later. Compare Job
      controller status timing with Pod events and retained logs. Preserve the failed Job and
      current deadline. Later successes establish recovery only. See the
      [retained evidence](storage/west-primary-file-migration.md#october-6-notebook-home-storage-repair).

- [ ] Recheck East audit-backup access from `nrp-fiona-001.sdmz.amnh.org` by October 12.
      Verified-TLS SQL timed out through both Service and direct Pod addresses while TCP
      connects passed. A control-node SQL read, full backup retry, and the next natural East
      backup passed. Keep the scoped exclusion until the original SQL path passes. The network
      cause and restore verification remain unproven. See the
      [tenant cleanup](k8s/monitoring/incidents/2026-10-05-tenant-cleanup.md).

- [ ] Investigate periodic recreation of PostgreSQL StatefulSet objects. The October 4 audit
      found new UIDs for six ThingsBoard database controllers and `coder-postgres`, with
      unchanged specifications and retained Pod and PVC identities. Six creation timestamps
      advanced by about 30 minutes. Each records the PostgreSQL operator as its creator.
      Identify the deletion and recreation path before changing controller ownership or desired
      state. Preserve existing writers and do not treat controller recreation as a database
      restart. See the
      [cleanup follow-up](k8s/monitoring/incidents/2026-10-04-completed-failed-followup.md).

- [/] Diagnose intermittent West Influx snapshot-check failures. The October 2 Fresno driver
  failure has a scoped exclusion. A fresh metadata Job and read-only snapshot check passed on
  the original claim at Fresno's other node. The next natural metadata and readback schedules
  also passed. Classify the earlier failures before closing this task. See the
  [recovery record](k8s/monitoring/incidents/2026-10-02-west-service-recovery.md). Three of the
  four retained checks before 22:08 Pacific on October 1 failed, while metadata snapshots
  completed. Classify each retained failed Job using its Pod, events, and logs. Keep metadata
  success separate from full snapshot readback. Compare the
  [September 29 mount failure](k8s/monitoring/incidents/2026-09-29-influx-snapshot-mount.md).
  Initial Job states are in `/tmp/ihv-west-task-20261001-recheck/nrp-thingsboard-jobs.json`.

- [ ] Diagnose the intermittent Dagster restart contract-test timeout under the full suite. The
      first October 1 `make test` stopped after 1,629 passes and 19 skips when the
      `strategy_changed_before_restart` shell case exceeded its 10-second limit. Ten focused
      runs passed in 2.5–5.5 seconds, and the next full run passed. Build a repeatable
      load-sensitive check before changing the test timeout or the restart script.

- [ ] Consider one active Valkey identity source if another cache generation is needed. The
      manifest, staging script, and stack validator currently name generation 3 explicitly.
      Keep independent expected-value tests. Avoid a new abstraction until another generation
      requires these operational consumers to change.

- [ ] Check whether one declared CronJob inventory can keep monitoring lists in step. The
      backup deadman required edits to two alert owner regexes, the coverage table, and test
      inventories. Preserve each alert's different scope and the exact image-reference guard if
      these lists are generated.

- [ ] Qualify the retained SAM3 hostname exclusions. The node registry now owns eight static
      Job lists, and the strict exclusion test passes. Two A10 nodes and one A100 node report
      Ready, but no current SAM3 or dirt Job qualifies them and the original exclusion cause is
      not recorded. Review by October 7. Test the maintained workload before release, then
      update the registry and semantic controller together. See the
      [review record](k8s/monitoring/incidents/2026-09-30-sam3-node-exclusions.md).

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

- [ ] Diagnose the Studio-to-Map HTTP timeout window at 20:32–20:33 UTC on October 4. The retry
      ledger retained 25 read-timeout attempts. All affected packets later delivered
      successfully. Compare Studio network, ingress, ingestion, and PostgreSQL latency at those
      timestamps. Verify the cause with captured requests or a repeatable load check.
      Successful retries and current readiness establish recovery, not the cause.

- [/] Finish independent alert-audit backup and history maintenance. Hourly encrypted backups
  are active in West, Central, and East. Three natural scheduler Jobs completed with private
  object readback. Each regional qualification archive passed isolated native restore with 47
  events, zero uplinks, and exact source fingerprints. The Studio-held recovery key worked
  independently. Retention keeps 720 complete pairs per region. The scheduled-success alert and
  four existing audit alerts loaded with healthy, inactive evaluations. Make the audit query
  support both retained Map history and the new archive after safe writer recovery. Keep
  original history and synthetic qualification records distinct from actual SMTP acceptance.
  See the [recovery record](k8s/monitoring/incidents/2026-10-03-alert-audit-recovery.md).

- [ ] Diagnose the intermittent East audit-backup native export failure. Its 01:31 UTC Job on
      October 4 failed before publication. The next natural run, ten complete same-node
      backups, and 100 held-snapshot native exports passed. Preserve the failed Job evidence.
      Use bounded, redacted process diagnostics on recurrence. Successful retries do not
      establish its cause. See the
      [audit record](k8s/monitoring/incidents/2026-10-03-alert-audit-recovery.md).

- [ ] Reconcile node-review ConfigMap drift with approved local registry changes. The Fresno
      backup profiles and full-backup target are synchronized. The live ConfigMap still lacks
      the staged Map recovery and SAM profiles, plus five local node records. Separate deployed
      controls from pending placement work before updating the rest. Preserve unrelated
      changes. See `/tmp/ihv-storage-recovery-20261003/node-review-unowned-drift.json`.

- [ ] Diagnose the West file-qualification startup delay on
      `k8s-chase-ci-07.calit2.optiputer.net`. The volume attached, but the pinned Python init
      container remained at image pulling until its 180-second deadline. The corrected
      permission check passed on Haosu, and a fresh read passed on Fullerton. Retain the failed
      Job, Pod status, and events. Both image-only diagnostics passed with cached images.
      Capture pull, runtime, and mount timing on recurrence before assigning a cause or
      changing exclusions. See the
      [qualification record](storage/west-primary-file-migration.md#october-5-west-qualification-and-staging).

- [ ] Update the pinned stac-fastapi image to remove its FastAPI `ORJSONResponse` deprecation
      warning. Qualify the replacement with verified TLS, standby search, complete pagination,
      and database-backed readiness before deployment. Preserve the STAC read role and writer
      routing. The October 2 read recovery still uses upstream image version 6.3.1.

- [ ] Diagnose repeated CVAT worker liveness timeouts. A direct annotation-worker probe passed
      in 9.413 seconds against a ten-second limit. Check probe startup cost and current restart
      rates before changing health limits.

- [ ] Harden CVAT deployment checks for deleting legacy resources. Reject deletion before
      selecting bootstrap or regional values. Document the resource inputs and return modes in
      `yolo/cvat_postgres_deployment.py`. Review found these gaps after the West move.

- [/] Diagnose the PurpleAir collector's October 5 21:20 Pacific failed attempt on
  `k8s-chase-ci-02.calit2.optiputer.net`. Its log reports `urlopen error [Errno -3] Try again`.
  The same natural Job completed on Fullerton after retry. Preserve the failed Pod log and
  compare bounded DNS and source-request checks on both nodes with the deployed collector
  image. Capture recurrence before assigning a cause or changing node exclusions. See the
  [checkpoint](storage/west-compute-preference-2026-10-01.md#october-5-late-execution-checkpoint).

  The same DNS error now recurs on Fiona. Fullerton passes bounded DNS and source checks, but
  Chase02 remains blocked by remediation taints. Its paired probe never started. Later green
  controls do not identify a cause. Repeat the paired checks after normal Chase02 admission
  returns. Preserve current exclusions and collector settings. See the
  [DNS diagnosis](k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md).

- [/] Diagnose retained PurpleAir Job `ihv-purpleair-sync-29853870`, failed with
  `DeadlineExceeded` from October 5 20:30 UTC. Its Pod is no longer retained. Preserve the
  failed Job, locate earlier logs or capture a recurrence, and identify its cause before
  cleanup. Later successful runs prove recovery only. See the
  [retained failure](k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md#retained-earlier-failure).

  Historical monitoring identifies the deleted Pod on Humboldt. Its retained samples show
  `ContainerCreating` throughout the failure window. No sample shows a running collector. A
  current source-only probe starts and completes with zero sink writes. The hardware condition
  is a correlation, not a proved cause. Original events and failure archives are absent. A
  bounded read-only capture completed on October 6 at 20:17 UTC. Preserve the failed Job and
  locate a startup error before cleanup. See the
  [startup evidence](k8s/monitoring/incidents/2026-10-06-purpleair-startup-failure.md).

### Cleanup and Recovery

- [ ] Wind down the isolated `thingsboard-ts-handoff-930-west-return` fixture after checking
      its current owner. Its old Pod is terminating on the unavailable Sacramento node, while
      the fixture controller still requests one instance. Preserve its test claim and prevent
      an unintended replacement writer. Verify process termination before clearing the old Pod.
      The latest Pod has no owner reference. Check the operator's desired state before
      disabling its matching StatefulSet. This fixture is separate from production TimescaleDB.
      See the [remaining Pod review](k8s/monitoring/incidents/2026-10-04-remaining-pods.md).

- [ ] Verify retirement of `thingsboard-native-postgres-3` after its node returns. The
      September 16 recovery preserved its Pod and both bound PVCs without cluster ownership.
      Keep its fence request and do not reuse its claims while its process state is unknown.
      Verify process stop, retained-object state, and continued native health before cleanup.
      Evidence: `/tmp/ihv-native-replica-retirement-20260916/`.

- [ ] Verify Central snapshot checks and metadata restores after maintenance. Do not count
      configured jobs as successful regional recovery. Preserve the separate full-data restore
      requirement. The October 4 West field repair and full valid-data parity checks are
      complete.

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

- [ ] Resolve the original unavailable Map writer as a separate recovery task. Confirm shutdown
      or storage isolation for `map-postgis-west-1` on `cph-blade12.humboldt.edu`. Preserve its
      claims, wildcard stop request, and client quarantine. Reconcile any history beyond the
      retained replica checkpoint before reusing its storage. Never route clients to its stale
      timeline after replacement writes.

- [ ] Retire the temporary public Scout read Deployment, Service, and Ingress after canonical
      public Scout verification. Keep read availability during the transition. Finish the
      broader Dagster GraphQL and notification-audit checks recorded in the outage task.

- [ ] Recover legacy Pacific file access for source reconciliation and mirror repair. Diagnose
      mount timeouts, existing-operation errors, and stalled directory reads without forced
      detach or claim replacement. The user paused Pacific file consumers on October 4.
      Preserve their claims and saved resume settings. A fresh read-only Pod on the WebDAV node
      mounted the claim but stalled in `iterate_dir` with kernel disk-wait state. The existing
      WebDAV directory read also stalled. A Pacific read-only Job failed its mount at a
      three-minute deadline. A fresh East read also failed its mount. A new Pacific claim
      failed provisioning. An independent East ODM archive passed file checks, while catalog
      reconciliation remains blocked. Qualify complete directory reads and a fresh health Job
      before resuming file consumers. Keep old claims intact until the verified West cutover.
      Healthy Pacific storage is not a prerequisite for restoring primary shared media from
      authoritative S3 onto West. See the
      [October 2 incident](k8s/monitoring/incidents/2026-10-02-pacific-cephfs-read.md). The
      October 4 triage confirms the same mount failure across four CVAT workers and the new
      WebDAV replica. The utilities worker also cannot mount its keys claim. Preserve the file
      data while qualifying a usable path. All Pacific file Deployments are now at zero, with
      sync, sorting, health, backup, and import-autoscaler schedules suspended. Healthy
      block-only database replicas are exempt. The October 4 record listed seven terminating
      file Pod objects. None was present at the new probe checkpoint. This does not
      independently fence unreachable old processes. See the
      [winddown record](k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md).

  October 5 fresh read-only Jobs on Haosu and Fullerton both failed at 180 seconds. Their
  events report mount timeouts and an existing CSI operation for the original shared claim.
  Matching West-candidate controls passed directory and 64 KiB sample reads as UID 1000. Both
  sample hashes match an independent S3 range read. Preserve the failed source Jobs and
  investigate the original storage path without claiming the underlying cause. Keep all Pacific
  holds until verified recovery or West cutover. See the
  [paired checks](storage/west-compute-preference-2026-10-01.md#october-5-paired-file-recovery-checks).

- [ ] Reconcile retained Central Dagster history against the recovered West and East copies.
      Obtain an authoritative Central inventory when that storage is accessible. Identify any
      historical outputs or logs absent from West, recover them without overwriting current
      files, and verify counts and content before claiming full legacy completeness.

- [ ] Recover CVAT ClickHouse through tenant-owned controls. Its Pod has been stuck terminating
      since September 30 on an unavailable Humboldt node. Node-list access confirms its Ready
      condition is Unknown. Its cached Pod Ready field does not establish current health.
      Verify exclusive storage ownership before any replacement. Preserve existing data and use
      no administrator prerequisite. The live backend has analytics disabled and no ClickHouse
      database alias. Its server API and read-only task query passed. ClickHouse is not a
      current annotation-service blocker. Resolve the retained Helm dependency before
      reactivation. Preserve historical data. See
      [CVAT preflight](storage/regional-workload-inventory.md#cvat-dependency-preflight).

### Deferred Tasks

- [/] Monitor TimescaleDB source and replica health through existing Patroni endpoints.
  Discovery is deployed. Both targets and eight metric families are fresh, both volume
  statistics are fresh, and the database Pods are unchanged. Ten candidate expressions are
  clear. The alert resource is not deployed. Stop expanding this work until core regional
  recovery is verified, per the September 16 scope correction. The candidate has 20 passing
  focused checks and a full gate with 3,977 main and 145 Dagster tests. Both reviews passed.

- [ ] Set regional recovery targets, lag alerts, and resync limits after failover proof. Define
      change-history retention, free-space limits, and full-resync procedures so a stale
      replica cannot fill primary storage. Verify parity after an extended outage and after
      retained history expires. Target independent copies in other accessible regions. Exclude
      replication mechanisms that require administrator setup.

- [ ] **SKIP FOR NOW** Recover the two missing March 25 M3M D videos before moving their source
      folders.
  - [ ] Obtain an owner-side Nextcloud deleted-files check or another original backup for
        `DJI_202603251241_001` and `DJI_202603251254_002`. The current account cannot read the
        shared-folder owner's trash.
  - [ ] Verify complete video bytes and reconcile the second set's four-part upload before
        clearing either integrity hold. Preserve the existing chunks and folders meanwhile. See
        `MARCH25_VIDEO_RECOVERY_AUDIT.md`.
