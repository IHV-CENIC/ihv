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

<!-- working-on: Make Dragino replay timestamp-safe for the seven already-configured nodes. -->

- [/] Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the
  SDI-12 and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical
  measurement keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with
  duplicate and conflict rejection. Do not issue 0x31 history requests until this is complete;
  the current risk is recording recovered observations as new data. A pure SDI-12 FPort 3
  parser now passes the first two vendor example entries and rejects malformed frames. It
  retains each embedded timestamp and sensor payload without writing to a sink. The pure SE01
  decoder now emits the canonical `data_*` sink keys at embedded timestamps. The shared
  ThingsBoard replay planner now rejects stored numeric values that conflict at the same key
  and timestamp. The Milesight history caller now splits ThingsBoard reads at the per-key
  limit. A pure decoder for SDI units 4–6 now reproduces each deployed profile's flattened keys
  from retained FPort 2 bytes and a constructed history wrapper. A read-only Mac Studio archive
  audit decoded all 1,077 retained SE01 FPort 3 frames into 1,235 observations. Two repeat
  identical device-time values; 1,086 observations carry embedded times after archive arrival.
  Eight candidate FPort 2/FPort 3 pairs across all four SE01 devices passed a read-only
  ThingsBoard value check: the 24 matching values were stored at the normal uplink time, while
  the history times were 26 to 936 seconds later. Retain each embedded time as provenance.
  Admit a replay time only with independent source proof and require event identity before
  skipping a matching value. Hold unmatched or ambiguous history records without a device-wide
  time correction. A paired SE01 FPort 2 and FPort 3 sample exposed a tenfold conductivity
  scale error. The replay decoder and deployed codec now match the normal FPort 2 scale. The
  archive worker now withholds Dragino FPort 3 payload values from receive-time sink writes.
  The archive and replay workers restarted healthy, and delivery counters advanced. The three
  affected SDI/SE01 profiles now return timestamped history with normal measurement keys.
  ChirpStack readback found all profiles current and all downlink queues empty. The live SE01
  script decoded eight retained real FPort 3 frames into 18 timestamped entries. `SE0X-LS`
  needed no change. A new archive plan holds 1,240 SE01 entries and identifies 40 likely gaps.
  Its 387 accepted clock anchors give estimated normal receive times, but cannot prove each
  missing event's source time. The 40 records were stored and read back in both sinks as
  noncanonical candidate JSON with exact source identity and `sample_time_proven=false`. The
  rerun found zero missing candidates and zero conflicts. No canonical soil measurements were
  written. Do not promote these estimates without independent event and source-time evidence.
  No live SDI FPort 3 response has been decoded, and a post-rollout natural SE01 FPort 3 frame
  still needs readback. Keep `0x31` requests blocked. See the
  [SE01 audit](sensors/chirpstack/reconciliation/se01-fport3-archive-audit-2026-09-29.md) and
  [Dragino guardrails](sensors/CHIRPSTACK.md).

- [ ] Complete independent regional artifact copies and East-only readback. Finish the Dagster
      East copy, verify its receipt from an East-only Pod, and then enable the daily schedule.
      Verify regional object access and retained copies without administrator privileges.
      Preserve historical logs and durable approval files.

  - [ ] Finish Dagster historical artifact recovery and East readback. Startup isolation,
        separate-Pod S3 log reads, West worker recovery, and normal direct-ODM execution
        passed. Finish historical-output and log recovery, then prove independent regional
        artifact copies. Preserve database and run-state semantics. Accessible archive
        verification does not prove completeness against unavailable Central storage. A
        dedicated 100 GiB East CephFS claim passed a West-to-East mount probe and a two-run
        version-retention fixture. The first full Job hit its six-hour deadline after copying
        85,472 East files and writing an unpublished source receipt. An 18-hour retry started
        September 30 on West with 86,381 eligible files. Keep the daily schedule suspended
        until that Job publishes a receipt and an East-only Pod verifies it. See
        [startup isolation](storage/dagster-startup-isolation.md).

  - [ ] Establish tenant-owned regional S3 access and deploy verified artifact copies. Existing
        runtime credentials target West. The authenticated NRP portal now shows the West
        account, but reports East temporarily unavailable. Sign-in is no longer the blocker.
        The September 17 authenticated recheck found both East and Central unavailable in the
        portal. All three existing S3 credential Secrets target West. Public HTTPS responses do
        not prove authenticated regional access. Evidence:
        `/tmp/ihv-regional-artifacts-20260917/`. Recheck public-pool access after recovery. The
        September 29 IHV browser recheck reached the portal, but its S3 credential request
        returned `unauthorized` even after Retry; current East and Central availability is
        unverified. Use tenant-owned credentials, not administrator-only HA access. Deploy
        separate destination jobs with retained versions and prove destination reads during
        source unavailability. The ChirpStack archive now has a verified East CephFS copy, made
        with a tenant-owned Job and read without West S3 credentials. A separate Dagster East
        CephFS copy is being populated and still needs full readback. Other artifacts and
        regional S3 access remain open. A Qdrant full snapshot now has an independent East
        CephFS copy and an East-only restore with sampled search parity. The restore also
        served reads while the West Qdrant Service had no endpoints. The daily copy is enabled.
        Production routing and writer fencing remain open. See the
        [Qdrant restore drill](storage/qdrant-east-snapshot-recovery.md). Keep historical logs
        and durable approval files in scope.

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

  - [ ] Finish West compute preference for normal sensor, backup, and monitoring workloads.
        Audit remaining normal services and jobs, then verify admitted regions after each
        rollout. Sensor API, ThingsBoard application services, Kafka, ZooKeeper, Valkey,
        TimescaleDB, proxy, bridge, Qdrant with colocated MCP, and the tested scheduled jobs
        have passed West placement checks. Node-review execution and its overdue exclusions
        remain open above. Preserve regional mirrors, hardware constraints, quorum, and PVC
        identities. Roll quorum members one at a time and verify replication before continuing.
        See the [operational checkpoint](storage/operational-status-2026-09-15.md).

  - [ ] Prepare West primary storage and independent database, object, and filesystem replicas.
        See the [remaining workload inventory](storage/regional-workload-inventory.md). Map and
        ThingsBoard regional copies passed initial TLS, read-only parity, and short
        mirror-outage checks. Verify copies before migrating PVC consumers. Preserve hardware
        constraints, node exclusions, and placement outside West for regional mirrors. Finish
        Map extended-outage and reseed tests with the writer-fencing task below. Retain the
        initial rehearsal connection-failure trace and capture diagnostics if it recurs
        naturally. For ThingsBoard, verify extended outages, expired-history reseeding,
        credential rotation, and controlled promotion. Keep image, settings, and
        credential-reference parity tests. Synchronize credentials before promotion. Use shared
        generation if more templates are added. Mitigate confirmed South East synchronization
        stalls before another expiration drill. September 17 probes reproduced 109–156 second
        fsync stalls on fresh volumes on both Gatech nodes. The live receiver also stalled in
        `WALSync`. The temporary hostname selector is removed. Storage-path diagnosis is
        recorded. A disposable replica with `wal_init_zero=off` still had not flushed or
        replayed the target after 123 seconds. It still waited in `WALSync`. Reject sparse
        initialization as a sufficient mitigation. Qualify another storage path or replacement
        with isolated replay and recovery tests. South East CephFS failed bootstrap. South East
        RBD also exceeded the 60-second replay limit from MGHPCC compute. Neither alternative
        qualified. Keep South East expiration drills paused and preserve its claims. Continue
        independent recovery tests on healthy East and Pacific storage with an isolated writer.
        Do not generate production WAL to retest these failed paths. Evidence:
        `/tmp/ihv-wal-cephfs-20260917/`. A verified mitigation remains open. Evidence:
        `/tmp/ihv-wal-mitigation-20260917/`. Two guarded drills stopped after four WAL
        switches; an alternate Gatech node also failed shared-position checks. Cleanup and
        subsequent parity passed. No drill is running. Preserve both traces, both production
        mirrors, and `thingsboard-postgres-east-expiry-drill`. Do not repeat WAL generation on
        the same failing topology. Post-cleanup parity passed on all five remote copies. The
        original claims remain intact. See
        [Map replication](storage/map-postgis-regional-replication.md) and
        [ThingsBoard replication](storage/thingsboard-regional-postgres.md).

  - [ ] Prove production TimescaleDB promotion, reseeding, and return. West, East, and Pacific
        copies passed TLS, read-only replica checks, replay, and sampled parity. The Pacific
        replica's Patroni metrics endpoint is healthy. The Pacific metrics Service is deployed.
        Prometheus has fresh target, role, streaming, and volume series. The three-region alert
        candidate passed 30 PromQL checks. All ten expressions evaluated empty before the rule
        was created. Prometheus loaded all ten alerts and evaluated them as healthy and
        inactive. Notification delivery and a real regional outage remain open. Short East
        link-outage recovery and an isolated expired-WAL reseed passed. Remaining: extended
        outages, production reseeding, coordinated promotion, and return to West. Verify
        compatible binaries, independent storage, authenticated TLS, parity, and catch-up.
        Preserve West writes, database identities, claims, and bounded source retention.
        Production uses 128 MiB retained WAL and a 4 GiB slot bound. The completed disposable
        test used 16 MiB and 64 MiB respectively. Do not apply those fixture settings to
        production. Evidence: `/tmp/ihv-timescale-recovery-20260916/` and
        `/tmp/ihv-timescale-pacific-20260916/`. An isolated September 30 fixture passed
        West-to-East promotion, continued East writes during a three-minute West mirror outage,
        catch-up on the same West claim, and return through a fresh West claim. It caught a
        promoted-standby password mismatch and verified its repair through TLS Services. See
        the [handoff drill](storage/timescaledb-handoff-drill-2026-09-30.md). Production
        promotion, application routing, and unreachable-writer fencing remain open.

  - [ ] Prove Qdrant and MCP recovery routing through East and return to West. Restore a
        verified East snapshot, fence the West writer before routing reads or index writes to
        East, and measure recovery. Reconcile writes or reseed West before returning traffic.
        Preserve both source claims and require an exclusive writer throughout the drill. See
        the [Qdrant restore drill](storage/qdrant-east-snapshot-recovery.md).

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
        suspended native reload check stays West-pinned. Preserve the original fenced claim.
        See the [controlled cutover](storage/map-postgis-controlled-cutover.md) and
        [Map replication](storage/map-postgis-regional-replication.md).

- [ ] Repair primary InfluxDB field metadata and prove valid-data standby parity before
      promotion. Verify a fresh rollback restore, repair shards 53 and 90 in a maintenance
      window, and compare partitioned source and query rows. Exclude the 22 invalid `327.6`
      temperatures under the quality policy. See the
      [restore drill](storage/influx-full-backup-restore-2026-09-28.md).

- [ ] Complete ChirpStack regional recovery proof. Verify independent recovery-key escrow,
      natural core and state backup runs, aged-file pruning, backup-alert delivery, broker
      client continuity, and East recovery during a West outage. See the
      [backup record](storage/recovery/chirpstack-archive-backup.md) and
      [application recovery check](storage/recovery/chirpstack-application-recovery-2026-09-29.md).

### 3. Maintenance and other active project work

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

### 6. Deferred instrumentation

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
