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

- [x] Recover the Mac's stalled CephFS WebDAV mount and verify its endpoint. The managed
      macFUSE mount, authenticated endpoint, complete file hashes, and disposable writes pass.
      PowerShell startup completes, and its three Windows mount tests pass in the final
      aggregate. `make all` exits zero with 4,665 main tests, eight existing skips, and 148
      Dagster tests. The installed wrapper matches maintained source. The LaunchAgent
      configuration, cache, mount settings, other connections, and original claims remain
      intact. Failed probes and variable startup timing remain in the separate maintenance
      investigation. See the
      [mount recovery record](storage/recovery/cephfs-webdav-recovery-2026-10-08.md).

- [/] Migrate CVAT's active backend files to West storage with independent regional backups.
  Preserve writable data, keys, logs, and task references. The later October 7 source read,
  quiesced copy, complete bytes and metadata, fresh West reader, and maintained Helm cutover
  now pass. Independent encrypted snapshots in West, East, and Central pass full ciphertext
  readback. The source claim remains intact. The disposable application canary passes
  annotation, import, export, quality, consensus, and webhook delivery. A bounded fresh server
  restart passes with regional object mirrors unreachable. All three snapshots decrypt and
  restore the complete file tree on the workstation. Archive ownership matches; the local
  restore uses workstation ownership. Add maintained periodic backend backups and qualify
  application restore with CVAT ownership. October 8 exact-template backups pass in West, East,
  and Central. All three decrypt and restore. An isolated restore preserves numeric ownership,
  and the pinned CVAT image reads all 26 files as UID/GID 1000. Retention and both reviews
  pass. The three daily schedules are enabled with immutable code and healthy monitoring rules.
  The post-recovery aggregate passes 4,665 main tests and 148 Dagster tests with eight existing
  skips. The first natural October 9 UTC runs completed in all three regions. Fresh
  exact-version ciphertext and receipt reads pass byte counts, SHA-256, and private-access
  checks. Each archive contains 26 files. A coordinated application restore with matching
  database and task state remains open. See
  [backend backups](storage/recovery/cvat-backend-backup.md). October 9 isolated restore
  matches all 69 PostgreSQL table hashes and all 26 backend files with numeric ownership. The
  restored API authenticates. Frame and export checks remain open. The user stopped the drill,
  and all four disposable resources are absent. Worker mount cleanup passes. The guarded
  initializer helper uses each caller's mounts and keeps its existing resources. Seven guarded
  Deployment patches remove only source volumes and mounts. All seven new worker Pods are
  Ready. Fresh import, annotation, export, consensus, quality, and webhook checks pass. The
  server and import worker retain read-only source access. Original controllers and claims are
  preserved. The full aggregate passes 4,672 main tests and 148 Dagster tests with eight
  existing skips. See the
  [worker mount record](storage/recovery/cvat-worker-mounts-2026-10-08.md). Retain the earlier
  CSI failures for investigation. See the
  [backend cutover record](storage/west-primary-file-migration.md#october-7-backend-recovery-and-west-cutover).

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
  [isolated record](storage/thingsboard-isolated-recovery-2026-10-07.md). See the
  [remaining workload inventory](storage/regional-workload-inventory.md). Map and ThingsBoard
  regional copies passed initial TLS, read-only parity, and short mirror-outage checks. Verify
  copies before migrating PVC consumers. Preserve hardware constraints, node exclusions, and
  placement outside West for regional mirrors. Finish Map extended-outage and reseed tests with
  the writer-fencing task below. Retain the initial rehearsal connection-failure trace and
  capture diagnostics if it recurs naturally. For ThingsBoard, verify extended outages,
  expired-history reseeding, credential rotation, and controlled promotion. Keep image,
  settings, and credential-reference parity tests. Synchronize credentials before promotion.
  Use shared generation if more templates are added. Mitigate confirmed South East
  synchronization stalls before another expiration drill. September 17 probes reproduced
  109–156 second fsync stalls on fresh volumes on both Gatech nodes. The live receiver also
  stalled in `WALSync`. The temporary hostname selector is removed. Storage-path diagnosis is
  recorded. A disposable replica with `wal_init_zero=off` still had not flushed or replayed the
  target after 123 seconds. It still waited in `WALSync`. Reject sparse initialization as a
  sufficient mitigation. Qualify another storage path or replacement with isolated replay and
  recovery tests. South East CephFS failed bootstrap. South East RBD also exceeded the
  60-second replay limit from MGHPCC compute. Neither alternative qualified. Keep South East
  expiration drills paused and preserve its claims. Continue independent recovery tests on
  healthy East and Pacific storage with an isolated writer. Do not generate production WAL to
  retest these failed paths. Evidence: `/tmp/ihv-wal-cephfs-20260917/`. A verified mitigation
  remains open. Evidence: `/tmp/ihv-wal-mitigation-20260917/`. Two guarded drills stopped after
  four WAL switches; an alternate Gatech node also failed shared-position checks. Cleanup and
  subsequent parity passed. No drill is running. Preserve both traces, both production mirrors,
  and `thingsboard-postgres-east-expiry-drill`. Do not repeat WAL generation on the same
  failing topology. Post-cleanup parity passed on all five remote copies. The original claims
  remain intact. See [Map replication](storage/map-postgis-regional-replication.md) and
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

- [x] Test regional S3 reads while West S3 is unavailable to the test client. Read compute logs
      and approval archives through Central and East only, check content and version access,
      and confirm production West writes stay available. Record the recovery limits and
      results. October 9 client fault checks pass ten logs and both full approval archives per
      region. Exact version reads, older test versions, and independent West writes pass. All
      six temporary versions are absent. Keep Central HTTP 302 diagnosis, the large report
      prefix, and production failover open. See the
      [client outage record](storage/recovery/regional-s3-read-drill-2026-10-09.md).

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

- [ ] Restore the repository prose gate for the concurrent Cropmind documents. The October 9
      `make lint` run reaches its final prose check, then exits 2.
      `yolo/CROPMIND_MEETING_2026-10-09.md` scores 3.67, and
      `yolo/CROPMIND_METHODOLOGY_2026-10-09.md` scores 3.82. Both contain em dashes. Preserve
      their facts and active source work. Their owner must finish the prose checks. These CVAT
      documents remain outside the S3 task after the user stops CVAT work.

- [ ] Diagnose Central S3 self-redirects during paginated listings and object reads. October 9
      inventory attempts fail with HTTP 302 to the same Central hostname. Exact-token replay
      and bounded same-endpoint retries pass. The completed regional client drill records five
      listing retries and five object-read retries. Their cause remains unknown. Preserve
      failed response metadata and request tokens. Test gateway routing, caching, and
      connection reuse without following a redirect to West or changing shared infrastructure.
      See the [client outage record](storage/recovery/regional-s3-read-drill-2026-10-09.md).

- [x] Split direct-ODM Job tests by owner. Separate processor, transfer, and shared Kubernetes
      checks with one fresh approved-entry helper. All 35 collected parameter cases and 29
      normalized function bodies match the frozen baseline. All 35 focused tests pass.
      `make all` passes formatting, lint, build, 4,735 main tests, eight configured skips, and
      148 Dagster tests. Both reviews have no blockers.

- [ ] Review repeated same-day source-member fixtures in the direct-ODM transfer tests. Use a
      fresh local helper if it removes meaningful duplication. Keep collision, retry cleanup,
      shell doubles, and source-retention assertions explicit.

- [x] Separate sensor notebook documents from suite generation. Give document rendering, stable
      cell identities, and export workflow text one direct owner. Keep audited definitions,
      notebook writes, and unexpected-file rejection in the generator. All 14 generated
      notebooks match the frozen baseline and tracked artifacts byte for byte. Five function
      bodies retain their AST after owner qualification and docstrings. Both command
      entrypoints and write-failure behavior pass 54 focused tests. The generator is 146 lines.
      The document owner is 437 lines. `make all` passes 4,735 main tests, eight configured
      skips, and 148 Dagster tests. Standards and Intent reviews report no findings.

- [x] Use the shared file digest owner in semantic launcher stages. Remove the duplicate
      storage hash function and call the existing shared owner from media and candidate stages.
      Preserve digests and file errors. Package the owner in the maintained image build
      context. All 62 focused tests, 11 frozen digest and error comparisons, and 19 retained
      function comparisons pass. Both reviews find no issues. The full aggregate passes
      formatting, lint, build, 4,730 main tests, eight configured integration skips, and 148
      isolated Dagster tests. Select the installed PostgreSQL server directory for database
      tests.

- [ ] Consolidate file digests in the standalone SAM3 derivation, canopy refinement, and YOLO
      semantic trial scripts after packaging their dependencies. Each runs as one
      ConfigMap-mounted file. Add the shared owner to those bundles before replacing their
      local functions. Preserve direct script invocation and the existing Job settings.

- [x] Separate semantic candidate masks from CVAT review operations. Give marker validation,
      packed arrays, dirt derivation, and complete pre-import verification one direct owner.
      Preserve byte checks, candidate schema, stage commands, and CVAT write ordering. All 47
      focused tests and 19 frozen candidate tests pass. All 12 function bodies match after
      docstring and direct-owner normalization. Both reviews find no issues. Full formatting,
      lint, build, and test checks pass with 4,694 main tests, 38 skips, and 148 isolated
      Dagster tests. Explicit installed PostgreSQL server selection restores all 30 database
      skips. The affected suites pass 49 tests with eight configured integration skips.
      Document the server-directory setting for later aggregate runs.

- [x] Separate semantic launcher Job construction from reconciliation. Give the five stage
      manifests and runtime input settings one direct owner. Preserve generated Jobs, pinned
      inputs, resources, stage ordering, and original worker specifications. All 35 focused
      tests and 2,932 frozen comparisons pass. Both review axes find no issues. Full lint and
      build checks plus all 148 isolated Dagster tests pass. The aggregate test deadline
      failure is tracked below.

- [ ] Diagnose the intermittent local Dagster restart test deadline failure. The final
      `make all` run stops after 1,851 passing tests and two skips because
      `strategy_changed_during_patch` exceeds its ten-second subprocess deadline. The native
      trace reaches the daemon read after the webserver restart. Four isolated runs pass, with
      overall runtimes from 4.21 to 10.23 seconds. Preserve the ten-second limit and collect
      per-command timings during the original full-suite failure before assigning startup,
      process cleanup, host load, or restart logic as the cause. Reproduce the failure, fix its
      confirmed cause, then rerun the focused test and `make all`. Use
      `tests/test_map_dagster_restart_manifest.py -k strategy_changed_during_patch` for the
      focused pytest case. Local logs and the native API trace remain under
      `/tmp/ihv-semantic-jobs-baseline-20261008/`.

- [x] Separate watchdog state checks from host checks. Upload deadlines, encrypted backup
      receipts, checksum-audit state, and shared state reads have one direct owner. Preserve
      check order, results, thresholds, process checks, and observation permissions. Move the
      focused tests and include the new owner and initializer schema dependency in the
      deployment bundle. All 49 focused tests and 400 frozen comparisons pass. Full lint,
      build, and test checks pass with 4,696 main tests, eight existing skips, and 148 Dagster
      tests.

- [ ] Reassess repeated running-state validation in the watchdog upload and checksum-audit
      checks before their next policy change. Keep distinct missing-state, deadline, and
      completed-upload age policies. Consolidate only if a shared primitive reduces complexity
      without hiding those policies.

- [ ] Diagnose the transient October 8 CephFS WebDAV and Mac filesystem stalls. Public and
      direct Pod HEAD requests time out before later passing without a server or ingress
      change. PowerShell previously waits in `statfs`, and one direct file read times out.
      Later startup times vary from 5.7 to 13.6 seconds, including a failed ten-second check.
      Capture useful thread stacks during a fresh stall before assigning its cause. Recovery
      checks, real-file hashes, and isolated writes now pass. Preserve the failed evidence and
      compare future endpoint latency, mount waits, and server filesystem access before
      assigning a network, CephFS, or client cause. See the
      [mount recovery record](storage/recovery/cephfs-webdav-recovery-2026-10-08.md).

- [ ] Diagnose the October 8 East S3 cleanup read timeout. A version-specific deletion of a
      public disposable retention fixture timed out after ten seconds. Retained archive pairs
      and all 63 version readbacks had already passed. Guarded batch deletion removed the
      remaining 42 fixture versions, and the prefix is empty. Preserve the failed request
      before assigning an endpoint or network cause. Evidence is in the CVAT periodic backup
      record.

- [ ] Audit S3 writers that depend on conditional creation. October 8 isolated PUT controls
      confirmed that West, Central, and East accept a second write despite `If-None-Match: *`.
      The CVAT periodic backup now requires ciphertext-hash names and exact-version readbacks.
      Review other callers before claiming atomic create-only behavior. Keep prior versions and
      production objects intact. See the CVAT backup qualification record.

- [ ] Qualify Python 3.14 Kubernetes SDK certificate validation. A guarded cleanup request
      failed with `CERTIFICATE_VERIFY_FAILED: Missing Authority Key Identifier`. The same
      guarded request passes through the existing `kubectl` TLS transport. Keep certificate
      verification enabled and inspect the API certificate chain and SDK defaults before
      adopting that client. See the October 8 CVAT backup evidence.

- [ ] Diagnose the October 7 TimescaleDB StatefulSet UID changes during the isolated native
      recovery run. Six production or retained handoff controllers changed UID with unchanged
      specifications. All 110 original PVC identities and specifications match. The native
      fixture operations did not target these controllers. Capture operator reconciliation,
      ownership, and application continuity before assigning a cause. Do not recreate or roll
      back a controller from its UID alone. Evidence is in
      `../ihv-health-evidence/2026-10-07-regional-storage-preparation-20261008T025546Z/production-preservation.json`
      and `timescale-controller-drift.json`.

- [ ] Diagnose the October 7 fixture startup and replay acknowledgment delays on
      `dtn-gpu2.kreonet.net`. Fresh regional RBD claims first hit CSI mount timeouts, then
      mounted. The Ready fixture hit a five-second SQL timeout. Later instrumented reads
      passed, with slower first reads. The first isolated WAL cycle caught up but exceeded the
      unchanged ten-second acknowledgment target at 10.48 seconds. East took 2.48 seconds.
      Preserve the failed traces and unchanged limits. The same claims later passed eight
      acknowledgment cycles on the maintained Hawaii host. The East UAH path then failed a
      cycle at 16.82 seconds. MGHPCC passed the later bounded run. These observations do not
      identify the storage or node cause. A recovered mount or a green read does not resolve
      this failure. See the
      [isolated qualification record](storage/thingsboard-isolated-recovery-2026-10-07.md).

- [ ] Give the CronJob alert selector lists one maintained owner during rule cleanup. Preserve
      the current namespace scope, age windows, failure ownership, suspension behavior, and
      near-deadline expressions. Retain actual Prometheus lifecycle replays for failure,
      recovery, missing metrics, and first-success grace. Include the qualified Dagster East
      copy without changing existing alert thresholds.

- [ ] Diagnose the intermittent workstation timeout in the Dagster restart API fixture. The
      October 7 aggregate run and one focused replay exceeded the unchanged 10-second
      subprocess limit. Another focused replay passed. The failed aggregate recorded only the
      accepted webserver restart. A later failure stopped before the daemon mutation. Capture
      per-process startup and command timing with workstation load before assigning a cause.
      Preserve replica, identity, version, and strategy guards. Do not widen the timeout merely
      to obtain a passing run. Evidence is in
      `../ihv-health-evidence/2026-10-07-monitoring-gaps-20261008T003126Z/restart-focused-replays.json`
      and `restart-timeout-fixture/`. The final corrected monitoring aggregate passed.

- [ ] Diagnose the delayed October 7 alert-audit return startup on
      `pas.sacr.net.internet2.edu`. The new Pod was scheduled at 23:58:32 UTC, initially had no
      IP address, and recorded canceled taint-manager deletion. It gained an interface at
      00:01:30 UTC and later passed schema and readiness checks with zero restarts. Preserve
      the Pod UID, events, and ten-minute node-condition history in the alert failover
      evidence. The 50-second rollout observation timed out. A later completed rollout is
      recovery proof, not a cause diagnosis. Do not add a broad node exclusion from the initial
      missing IP.

- [ ] Qualify continued East alert-audit writer operation. Make the three backup CronJobs
      follow the active writer instead of the fixed West endpoint. Require native export and
      private regional readback during East operation. Make replay and receiver alarms follow
      the current mirror role. The current expressions always select East. Retain
      missing-target checks, delays, and thresholds. Add actual Prometheus replays for West as
      mirror, East as writer, and unknown roles. Give API and migration connection settings one
      owner without changing the receiver protocol. The October 7 drill qualified API handoff
      and return, with the
      [continued-operation limit](k8s/monitoring/alert-audit-failover.md#drill-scope).

- [ ] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
      Preserve the original 45-candidate approval and 142-file snapshot. Resolve the
      [H4 validity and completion hold](map/DEC16_H4_COG_RECONCILIATION.md) through the
      existing [Map recovery task](map/TODO.md). Qualify a separate recovery manifest against
      explicit product identities, audit-backed aliases, distinct alternate products, and
      retired views. Require negative checks for missing, wrong-source, draft, ambiguous, and
      retired products. Keep the original restore verifier strict. Prove exclusive worker
      ownership before any activation. Do not reactivate the historical approval or infer H4
      completion from its public object. See the
      [reconciliation record](storage/recovery/odm-catalog-reconciliation-2026-10-07.md).

- [ ] Diagnose the October 7 workstation Kubernetes exec stream reset. The read-only 36 MB ODM
      state tar stream failed with `connection reset by peer` through source address
      `100.80.130.247`. A smaller file-hash inventory then passed with all 142 hashes matching.
      Capture bounded API, exec-stream, route, and concurrent VPN state on recurrence before
      assigning a cause. Do not disable or change another VPN without explicit clearance.
      Preserve the trace in
      `../ihv-health-evidence/2026-10-07-odm-catalog-reconciliation-20261007T231442Z/source-stream-failure.json`.

- [ ] Diagnose ThingsBoard telemetry verification retries on October 7. The Studio ledger
      records accepted writes whose source values fail immediate storage verification. Failures
      appear before and after the replay counter rollout. All 30 inspected failed attempts now
      have delivered rows. Capture acknowledgement, verification reads, and retry timings for
      the same event identity. Distinguish storage visibility delay from request, routing, or
      value differences. Preserve exact telemetry checks and immutable attempts. Successful
      retries establish recovery, not the cause. Private evidence is in
      `../ihv-health-evidence/2026-10-07-replay-counters-20261007T203137Z/studio-retry-history.json`.

- [ ] Diagnose the recovered Pacific CVAT backend CSI mount failures. Matched October 6 and
      early October 7 probes failed while West controls passed, including a Hawaii-local pair.
      A later paired Hawaii read recovered without a proven cause. Preserve the failed Jobs,
      volume identities, CSI events, and source inventory. Require fresh failure-path evidence
      before assigning the cause. Keep the original Pacific claim as a recovery source. See the
      [backend cutover record](storage/west-primary-file-migration.md#october-7-backend-recovery-and-west-cutover).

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

  October 9 monitoring still reports the remediation `NoSchedule` and out-of-service
  `NoExecute` taints. Normal admission remains blocked. Do not add tolerations for this probe.

- [/] Diagnose the archived PurpleAir Job `ihv-purpleair-sync-29853870`, failed with
  `DeadlineExceeded` from October 5 20:30 UTC. Its Pod is no longer retained. Preserve the
  archived failure, locate earlier logs or capture a recurrence, and identify its cause. Later
  successful runs prove recovery only. October 9 namespace inventories contain neither the
  original Job nor its Pod. Preserve the saved October 6 identities and evidence. See the
  [retained failure](k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md#retained-earlier-failure).

  Historical monitoring identifies the deleted Pod on Humboldt. Its retained samples show
  `ContainerCreating` throughout the failure window. No sample shows a running collector. A
  current source-only probe starts and completes with zero sink writes. The hardware condition
  is a correlation, not a proved cause. Original events and failure archives are absent. A
  bounded read-only capture completed on October 6 at 20:17 UTC. Preserve the archived failure
  and locate a startup error before cleanup. See the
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

- [/] Reconcile recovered legacy Pacific files and verify mirror repair. October 9 fresh
  read-only mounts and directory reads pass for the original media, CVAT backend, ODM scratch,
  and legacy Dagster claims. The reader runs as UID/GID 1000 on West compute. All 25 original
  backend files pass complete hash reads. A complete 23,185-byte media file matches
  authenticated West S3 bytes and SHA-256. The H4 memory log is recovered with verified length
  and SHA-256. Source inventories, mirror repair, and safe consumer resume decisions remain
  open. Keep the active West cutovers and original claims. See the
  [October 9 verification](storage/recovery/task-status-verification-2026-10-09.md).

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

- [x] Monitor TimescaleDB source and replica health through existing Patroni endpoints. October
      9 readback confirms West, East, and Pacific targets, all eight required metric families
      per region, and volume statistics. West is the sole reported primary. Both replicas
      report streaming. Prometheus has loaded all ten alerts with healthy, inactive
      evaluations. The three-region rules previously passed 30 focused checks. Notification
      delivery and real regional-outage proof remain in the production recovery task. Defer
      added SQL monitoring until core recovery passes. See the
      [October 9 verification](storage/recovery/task-status-verification-2026-10-09.md).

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
