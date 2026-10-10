<!-- working-on: Copy the remaining Dagster S3 report prefix to Central and East. -->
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

- [x] Finish the isolated CVAT application restore frame and export checks when CVAT work
      resumes. All 69 SQL table hashes, 26 backend files, and numeric ownership match. Restored
      access and annotation parity pass for nine organization tasks. All 17 complete boundary
      frames match their saved hashes and decode. A disposable annotation write and dataset
      export pass. All four fixture resources are absent. Original controllers, routing, and
      113 claims stay intact. See the
      [completed restore record](tmp/tasks/storage/recovery/cvat-application-restore-2026-10-09.md).

- [/] Add independent regional copies of CVAT cloud files and qualify coordinated recovery.
  East has verified private copies of all 217 exact versions totaling 755,365,180 bytes.
  Current dependencies match the saved database: nine tasks and 414 frames. A matching
  encrypted database/backend bundle and receipt pass full East readback and decryption.
  Destination-only restore passes all 69 table hashes, 26 backend files, task and annotation
  parity, all 414 frame reads, a disposable annotation write, and dataset export. All four
  fixture resources are absent. CVAT controllers, routing, source versions, and all 113
  original claims match. Remaining: complete Central copy/readback after intermittent HTTP 302
  self-redirects, and qualify recurring coordinated capture for later task changes. Preserve
  source objects and production references. See the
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
  [Qdrant restore drill](storage/qdrant-east-snapshot-recovery.md). October 4 recovery restored
  Qdrant and MCP on their original West claims under the user's assumption that the old
  terminating processes were dead. The collection is green with 18,602 points; authenticated
  public HTTP and native MCP search/fetch passed. A fresh East snapshot verified and its
  recovered failure was archived and removed. A fresh exact-template ingestion Job passed with
  744 unchanged PDFs and zero failures. Its original failure and two terminal Pods were
  archived and removed. See the
  [nightly Job recovery](k8s/monitoring/incidents/2026-10-04-nightly-job-recovery.md).
  Production East routing and independent unreachable-writer fencing proof remain open. See the
  [West recovery record](k8s/monitoring/incidents/2026-10-04-qdrant-mcp-recovery.md). October 9
  durable East staging matches all 18,587 current West vectors and payloads. Normal replacement
  without snapshot access matches metadata, 100 complete points, and a saved query. Its
  complete scan exceeds the 90-second client limit. Retain the new 10 GiB East claim and
  qualify bounded complete restart parity before production handoff. Both temporary East Pods
  and the snapshot Job receive guarded cleanup. An October 10 normal restart reaches Ready. Its
  first complete 256-point page exceeds a 20-second HTTP limit. No page or complete hash
  qualifies. Normal guarded cleanup records container exit 137, so clean shutdown remains open.
  Both new temporary Pods and the scanner Job are absent. All 52 claim identities and
  specifications match. Preserve the claim and avoid another snapshot restore or node dive. See
  the [bounded attempt](tmp/tasks/storage/qdrant-east-restart-parity-2026-10-10.md). See the
  [staging record](tmp/tasks/storage/qdrant-east-durable-staging-2026-10-09.md).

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
      the [controlled cutover](tmp/tasks/storage/map-postgis-controlled-cutover.md) and
      [Map replication](storage/map-postgis-regional-replication.md).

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
  exactly five eligible local files. Remaining: independent recovery-key escrow, aged East/West
  pruning, backup-alert delivery, original broker client continuity, and East recovery during a
  West outage. The 1Password app is locked, and the prepared escrow item awaits specific
  approval. See the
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
      [SE01 candidate plan](sensors/chirpstack/reconciliation/se01-replay-plan-2026-09-30.json)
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
  exact downloaded comparison per slice. All initial full-set, destination-only, version, and
  schedule gates remain open. See the
  [batch record](tmp/tasks/storage/regional-s3-report-batches-2026-10-10.md),
  [resume record](tmp/tasks/storage/regional-s3-report-resume-2026-10-10.md) and
  [initial progress](tmp/tasks/storage/regional-s3-report-copy-2026-10-09.md).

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
      transfer jobs, application controls, and database replication. Keep the broader Dagster
      GraphQL and notification-audit checks from the Map outage open. The Scout fallback is
      absent and canonical public reads pass. Reopen a bounded current Scout check if the
      retained closed-connection error recurs. See the
      [retirement verification](tmp/tasks/map/scout-fallback-retirement-2026-10-09.md).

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

- [x] Reconcile six Timescale StatefulSet identity replacements observed during the CVAT drill.
      The bounded October 10 inventory records another generation with unchanged
      specifications. Current production Pod references match. All 61 saved claims remain
      intact, and retained fixtures stay at zero without Pods. Actor attribution stays unknown
      and is closed by disposition with reopen criteria. Production recovery and fencing gates
      remain open. Repository lint and both review axes pass. See the
      [identity record](tmp/tasks/storage/recovery/timescale-controller-identities-2026-10-10.md).

- [ ] Review shared exact-version identity and destination verification before extending the
      CVAT cloud copy module. The review notes repeated version/readback/privacy checks and
      separate identity fields. Keep serialized inventory compatibility and distinct error
      context if a shared owner improves maintenance. See the
      [cloud recovery record](tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md).

- [ ] Diagnose recurring CVAT PostgreSQL TLS health handshake timeouts. Preserve failed Job
      `cvat-postgres-tls-health-29859780` and later successful natural runs. Capture endpoint,
      runner placement, and TLS handshake timing on recurrence before changing credentials or
      certificates. See the
      [cloud recovery record](tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md).

- [x] Organize task documents under tmp/tasks and promote durable project guidance.

Recovered transient investigations are closed by disposition in the
[October 9 closeout record](tmp/tasks/storage/recovery/backlog-closeout-2026-10-09.md). Their
causes remain unknown. Reopen only for a current blocker, data-integrity failure, or useful
failure capture. The latest Dagster fixture deadline task retains the shared repeatable-test
work.

- [ ] Diagnose the CVAT authentication-rule conditional response length error. Isolated
      restores log `Response content shorter than Content-Length` in Django ASGI and Uvicorn.
      The new East-only trace follows dataset-download HTTP 200 and precedes
      authentication-rule HTTP 304 entries. Neither trace identifies the failing response.
      Preserve both traces. Reproduce conditional GETs with the pinned backend image and
      compare the response headers, middleware, and nginx path. Keep production settings intact
      until regression evidence supports a repair. Task and export acceptance pass separately.
      See the
      [restore trace](tmp/tasks/storage/recovery/cvat-application-restore-2026-10-09.md#failures-and-remaining-gates).

- [x] Restore the repository prose gate for the concurrent Cropmind documents. October 10
      repository lint and direct checks pass. The meeting and methodology scores remain 3.67
      and 3.82, equal to their committed baselines. Both pass the existing nonregression rule
      and contain no em dashes. Preserve their unchanged sources and the CVAT pause. See the
      [status record](tmp/tasks/dev/cropmind-prose-gate-closeout-2026-10-10.md).

- [x] Review repeated same-day source-member fixtures in the direct-ODM transfer tests. A local
      factory returns fresh nested records for three callers. Exact inputs, generated scripts,
      shell doubles, assertions, and test discovery stay unchanged. All 30 focused tests, the
      full lint, build and test gate, and both reviews pass. See the
      [fixture record](tmp/tasks/dev/odm-source-fixtures-2026-10-10.md).

- [x] Audit S3 writers that depend on conditional creation. The maintained inventory separates
      conditional headers, content checks, stored versions, client flags, and writer ownership.
      All 123 focused tests and repository lint pass. Source files and production objects
      remain unchanged. See the
      [audit record](tmp/tasks/storage/recovery/s3-conditional-write-audit-2026-10-10.md).

- [x] Qualify Python 3.14 Kubernetes SDK certificate validation. Two bounded default reads
      reject missing key identifiers: first AKI, then SKI. The captured leaf and CA lack both.
      The existing CA-scoped adapter passes the same authenticated read with certificate and
      hostname checks enabled. Wrong hostname and trust-store controls reject. Native `kubectl`
      remains the guarded mutation transport. No SDK mutation or cluster certificate change
      occurs. See the
      [qualification record](tmp/tasks/k8s/sdk-tls-qualification-2026-10-10.md).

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

- [ ] Repair and publish the YOLO notebook's writable export instructions. Its **Locate a YOLO
      Dataset** text still tells users to unpack into the read-only CVAT mount. Match the
      [home export procedure](notebooks/README.md#prepare-a-yolo-export), including absolute
      dataset and image-list paths and selection in the current kernel. Preserve prepared
      shared exports as valid read-only inputs. Update
      `notebooks/yolo_training_inference_workflow.ipynb`, synchronize the notebook ConfigMap,
      build and publish the immutable YOLO image, update its Hub profile reference, and verify
      the fresh image payload. Keep full authenticated startup and restart acceptance open
      until CVAT backend recovery.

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
      shards: tombstones can still require real compaction. The October 8 standby warning
      recurred for shards 35 and 53. Both had one TSM file, no tombstones, and no active TSM
      worker. A guarded restart passed the natural watchdog. See the
      [recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md).

- [ ] Reconcile Map PostGIS extension definitions after verified recovery copies exist. The
      running image has PostGIS 3.6.4 libraries, while the installed catalog definitions remain
      3.6.3. `postgis_full_version()` reports that core and topology definitions need an
      upgrade. Rehearse the extension update on a restored copy and verify map, Dagster, and
      archive consumers before changing production. Keep the replication bootstrap free of
      implicit extension upgrades.

- [/] Share packet-permanent storage diagnostics through one standalone payload. Preserve the
  common query, device filtering, output fields, and detailed renamed-device errors.

- [ ] Make the collector-token maintenance helper resumable before reuse. Reconcile old/new
      server and Secret states while keeping incomplete producers suspended. The September 10
      cutover completed for both collectors; this is failure-recovery hardening for the helper
      in `security/operations/credential_containment/rotate-collector-tokens.py`.

- [x] Diagnose the combined credential inventory helper's remote timeouts before reuse. Close
      the historical investigation by disposition with cause unknown. The combined helper
      remains unqualified for reuse. Preserve partial inventory as incomplete and keep
      collector recovery hardening open. See the
      [closeout record](tmp/tasks/security/credential-inventory-closeout-2026-10-10.md) and
      [script guidance](security/operations/credential_containment/README.md).

- [x] Make the nightly payload installation test independent of live PyPI availability. Real
      dependencies install into a fresh virtual environment from seven verified local wheels.
      Both copied CLIs run through the installed interpreter. Changed wheel bytes fail before
      installation. All 22 focused tests and the full lint, build, and test gate pass. The
      production installer stays unchanged. See the
      [validation record](tmp/tasks/storage/nightly-offline-install-2026-10-10.md).

- [x] Resolve operational instance ConfigMap references from the active Deployment, with an
      expected-name guard. Both consumers must agree before release work. Native read-only
      checks accept West v2 and reject the old expected name. The focused tests, full lint,
      build and test gate, and both review axes pass. See the
      [selection record](tmp/tasks/storage/dagster-instance-selection-2026-10-10.md).

- [ ] Qualify alert-audit backup pruning when aged complete pairs exist. Keep 720 complete
      archive and receipt pairs per region. Preserve private permissions and object versions.
      The three scheduled writer-aware archives pass exact native restore. Both history queries
      pass with unchanged deadlines. No aged pair is removed in this qualification. Keep key
      escrow with the shared archive-key task, and production outage recovery with the
      coordinated regional failover task. See the
      [repair record](tmp/tasks/k8s/monitoring/alert-audit-history-repair-2026-10-10.md) and
      [fresh restore record](tmp/tasks/k8s/monitoring/alert-audit-fresh-restore-2026-10-10.md).

- [ ] Review the three overdue SAM3 exclusion records with bounded original-workload checks.
      Keep `hcc-nrp-shor-c5809.unl.edu`, `hcc-nrp-shor-c6017.unl.edu`, and
      `node-1-1.sdsc.optiputer.net` excluded. Their October 7 deadlines remain due. The October
      10 review input and runtime report match the maintained registry. No workload
      qualification passed in this synchronization. Do not remove exclusions or reset dates
      from Ready status alone. See the
      [synchronization record](tmp/tasks/k8s/monitoring/node-review-config-closeout-2026-10-10.md).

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

- [x] Diagnose the PurpleAir collector's October 5 21:20 Pacific failed attempt on
      `k8s-chase-ci-02.calit2.optiputer.net`. Close the historical DNS investigation by
      disposition, with cause unknown. Preserve the original failure and October 6 recurrence
      evidence. October 10 natural collection reports a fresh 25-field sample accepted by both
      sinks after ThingsBoard errors. Those sink failures are retained and do not prove DNS
      recurrence. Collector settings, node exclusions, and normal admission rules stay
      unchanged. Current node admission is unverified because direct node reads are denied.
      Reopen for a current delivery blocker, data-integrity failure, or useful new DNS capture.
      See the [closeout record](tmp/tasks/sensors/purpleair-dns-closeout-2026-10-10.md) and
      [historical diagnosis](k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md).

### Cleanup and Recovery

- [x] Reconcile 63 links to retired files in CHANGELOG.md.bak. Keep the dated record intact.
      Convert references to historical text or verified revision links, rather than restoring
      retired code. The documentation move introduced no missing targets. See the
      [documentation cleanup evidence](tmp/tasks/documentation-cleanup-2026-10-09.md).

- [x] Let explicit prose rename mappings skip automatic rename inference. A 62-document move
      caused several minutes of pairwise text comparisons before those mappings were used.
      Preserve baseline scoring and verify ordinary unstaged rename discovery. The current
      cleanup uses an isolated Git index with recorded renames.

- [ ] Verify retirement of `thingsboard-native-postgres-3` after its node returns. The
      September 16 recovery preserved its Pod and both bound PVCs without cluster ownership.
      Keep its fence request and do not reuse its claims while its process state is unknown.
      Verify process stop, retained-object state, and continued native health before cleanup.
      Evidence: `/tmp/ihv-native-replica-retirement-20260916/`.

- [x] Verify Central snapshot checks and metadata restores after maintenance. Actual reads, a
      fresh snapshot, and isolated metadata startup pass on the existing Central claim.
      Preserve all 192 historical snapshots outside normal retention. The three metadata
      schedules resume after validation and review, with bounded delayed-start windows on the
      frequent Jobs. Keep full-data parity and unavailable-writer fencing separate. See the
      [qualification record](tmp/tasks/storage/influx-central-metadata-recovery-2026-10-10.md).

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
  Complete parity and verified evidence export remain open. The October 4 West valid-data
  parity checks remain complete. See the
  [qualification record](tmp/tasks/storage/influx-central-full-qualification-2026-10-10.md).

- [x] Complete the remaining tenant checks from the September 14 Ceph incident. Close the
      historical investigation by disposition. The OOM and Job creation gaps remain confirmed,
      with cause unknown. Current daemon heartbeats, successful run reads, dead-man recovery,
      and Central metadata checks provide separate application evidence. Keep full-backup
      parity, retained Central Dagster history, and unavailable-writer isolation open. Preserve
      claims and failed restart evidence. See the
      [closeout record](tmp/tasks/k8s/monitoring/ceph-incident-closeout-2026-10-10.md).

- [ ] Qualify the media-report queue's next successful S3 lock-prefix read. Fresh daemon
      heartbeats retain `media_report_queue_sensor` read timeouts for
      `IHV_UPLOAD/_coordination/media-inventory.lock.d/`. Preserve pending reports, source
      objects, locks, and sensor cursors. Capture one successful sensor evaluation and its
      queue result. If delivery remains blocked, select a concrete endpoint or transport
      correction before retrying. Do not restart historical node or controller forensics. See
      the
      [current failure evidence](tmp/tasks/k8s/monitoring/ceph-incident-closeout-2026-10-10.md).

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

- [ ] **SKIP FOR NOW** Recover the two missing March 25 M3M D videos before moving their source
      folders.
  - [ ] Obtain an owner-side Nextcloud deleted-files check or another original backup for
        `DJI_202603251241_001` and `DJI_202603251254_002`. The current account cannot read the
        shared-folder owner's trash.
  - [ ] Verify complete video bytes and reconcile the second set's four-part upload before
        clearing either integrity hold. Preserve the existing chunks and folders meanwhile. See
        `MARCH25_VIDEO_RECOVERY_AUDIT.md`.

- [x] Qualify the next natural East Dagster backup after the October 8 recovery. The October 9
      UTC scheduler Job completed with 93,338 matching files and zero differences. Fresh
      readback confirms the 16,275,523-byte receipt, its SHA-256, the matching success marker,
      and no incoming receipt. The three CronJob alert evaluations are healthy and inactive.
      The 18-hour deadline and full comparison remain unchanged. See the
      [recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md).

- [ ] Review the East Dagster backup's scoped `k8s-chase-ci-07.calit2.optiputer.net` exclusion
      by October 15. The node became NotReady and evicted the first recovery reader. A later
      natural success on another node does not qualify this excluded node. Preserve the
      exclusion until the original path passes.

- [ ] Qualify reference PDF extraction coverage after the October 8 checkpoint recovery. All
      744 entries and all 734 indexed document IDs passed readback. Ten PDFs produced no text
      chunks, and one PDF logged a first-page font extraction error. Preserve the source PDFs.
      Test a parser fallback or OCR on copies before reindexing affected inputs. Compare the
      15-point count difference with a retained earlier snapshot. Verify the resulting chunks
      and checkpoint. See the
      [recovery record](k8s/monitoring/incidents/2026-10-08-health-alert-recovery.md).
