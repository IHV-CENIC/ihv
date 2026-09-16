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

- [/] Investigate the September 16 reference-ingestion failure. Job
  `ihv-reference-ingest-nightly-29825940` failed with `BackoffLimitExceeded` at 11:00 UTC. Its
  Pod logs are unavailable, and no newer success clears the alert. Recover its failure bundle
  or reproduce the failure. Verify normal ingestion before closing this item. The controlled
  rerun `ihv-reference-ingest-recovery-20260916` is pending scheduling. Separate West probes
  passed read-only S3 synchronization and Qdrant index setup. The original error remains
  unproven. Observe this same rerun and capture its logs. Evidence:
  `/tmp/ihv-reference-recovery-20260916/`.

- [ ] Recheck the Dagster worker image-pull failure if it recurs naturally. The September 16
      15:30 UTC pod-health run found `dagster-run-9adbcbcb-f8f5-4a1f-b0fd-a74b3b23f2e0-8tjdc`
      in `ImagePullBackOff`. Subsequent health checks and the latest 12 runs succeeded. Capture
      image identity, pull events, registry response, and node before attributing a cause.

- [x] create a document ACCESS.md that covers how to access this project's data, from the
      perspective of an external user; start with an overview of the types of data available
      (i.e. imagery - sources, types, etc, sensor data; talk about how it's sorted (blocks,
      etc), and then how to access/view it: map webapp, thingsboard public dashboards, postgis,
      etc, plus the publicly accessible read-only storage (IHV/SORTED/, IHV_UPLOAD/_unsorted/);
      also mention the mcp; link to relevant topic documentation for more specific details,
      keep this more general

- [x] configure opencode to use the ihv mcp

  Add the global OpenCode connection through the existing IHV proxy and Keychain credential.
  Verify the connection and the search/fetch tool list.

- [ ] Diagnose IHV MCP search latency. The authenticated proxy lists search/fetch, but an `IHV`
      search did not finish before cancellation after 130 seconds on September 15. Compare
      direct server and proxy requests, inspect retrieval logs, and verify a bounded search
      response before closing this item.

- [x] Document the West-primary regional storage policy and track its rollout. See
      [regional storage policy](storage/regional-storage-policy.md). Record the accepted
      direction separately from migration and failover completion.

- [ ] Audit workload requests against the default 1 CPU and 2 GiB RAM floors. Keep larger
      allocations when needed. Require a documented workload reason for lower requests. Low use
      within an exempt allocation is not sufficient justification. Influx primary and standby
      CPU requests now meet the floor, and both databases passed rollout health checks. The
      September 16 inventory found 52 templates below at least one floor, before exception and
      init-container review. Evidence:
      `/tmp/ihv-influx-request-floor-20260916/below-floor-inventory.json`. Preserve service
      health during further rollouts.

<!-- working-on: Implement West-primary operation with independent regional replicas and tested failover. -->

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
  - [x] Restore the third healthy West ThingsBoard database instance after the September 16
        node interruption. At 21:28 UTC, the native cluster reports three of three ready.
        Replacement instance 4 uses fresh West claims on `nrp-01.laccd.edu`. Both native
        replicas stream in quorum mode over TLS. Replay, all 35 device identifiers and names,
        read-only rejection, and fresh ingestion passed. The primary and healthy copies kept
        their identities and claims. Retired instance 3 and its bound claims remain preserved
        without cluster ownership, with its fence request retained. No object was deleted or
        volume forcibly detached. Verify its physical retirement separately. See the
        [health review](k8s/monitoring/incidents/2026-09-16-health-and-alert-review.md).
  - [ ] Verify retirement of `thingsboard-native-postgres-3` after its node returns. The
        September 16 recovery preserved its Pod and both bound PVCs without cluster ownership.
        Keep its fence request and do not reuse its claims while its process state is unknown.
        Verify process stop, retained-object state, and continued native health before cleanup.
        Evidence: `/tmp/ihv-native-replica-retirement-20260916/`.
  - [/] Stabilize sensor ingestion, Dagster, and their storage and monitoring dependencies.
    Restore working service before further regional hardening. During Central maintenance, no
    active workload should require Central storage. Move required work to verified West
    storage. Central-only Influx schedules are suspended, and West equivalents remain active.
    Dagster now uses verified West report storage. Its recovered direct-ODM approval passed a
    normal batch run, and the schedule is running. These services take priority over CVAT. The
    scheduled restart failure is fixed and verified. Guarded sensor migration and read-only
    startup are deployed. Sensor data is fresh and both Map replicas received the verification
    event. Historical archive verification passed. Current health and remaining work are in the
    [September 15 checkpoint](storage/operational-status-2026-09-15.md). Continue alert review.
    The Studio nightly upload completed successfully in 11 minutes. Keep CVAT monitoring
    deployment paused.
  - [x] Investigate and clear the persistent Influx standby compaction warning. Shard 126
        completed its full compaction in 451 ms. Its idle worker left a stale queue gauge. A
        graceful standby-only restart cleared the gauge. Fresh Prometheus samples show zero
        queued compactions and no compaction alert. The watchdog passed all eight checks. See
        the
        [diagnosis](k8s/monitoring/incidents/2026-09-15-health-and-alert-reconciliation.md#influx-standby-stale-compaction-gauge).
  - [ ] Prevent recurrence of the InfluxDB idle-shard queue gauge defect. The current standby
        restart is recovery, not an engine patch. Verify an upstream fix or a tested patch that
        clears queued metrics after compaction workers stop. Reproduce the compact-to-idle
        transition before deployment. Keep existing alert thresholds and do not hide
        single-file shards: tombstones can still require real compaction.
  - [x] Remove active Central volume dependencies during maintenance. Suspend the four
        Central-only Influx schedules while retaining their successful West equivalents.
        Restore and verify 371 current report files on West. Switch Dagster workers and WebDAV
        to the recovered claim, verify shared-file access, and restore all seven daemon
        heartbeats. The live scan found no active Central-class claim consumer in either
        namespace. Retain old claims and terminating Pods without forced detach. See
        [West recovery](storage/dagster-startup-isolation.md#west-worker-recovery-during-central-maintenance).
  - [x] Recover direct-ODM approval and verify its existing catalog before resuming its
        schedule. Restore the original approval and 138 history files from retained Pacific
        storage to West. The live PostGIS catalog was intact. All 44 completed candidates have
        published records, STAC entries, and accessible COG files. Preserve the one previously
        failed H4 candidate. Run `abd62b39-31be-4485-ac53-5e0a8899d93e` succeeded on West with
        all candidate records unchanged. Verify the West mount and configuration, then resume
        the original schedule.
  - [x] Verify the completed historical archive restore. Original Job
        `dagster-west-recovery-20260915` verified 73,357 files and 50,836,637,922 bytes.
        Read-only Job `dagster-west-recovery-verify-20260915` passed inventory coverage and
        file-size checks on a second West node. It rehashed 35 files totaling 819,603,213
        bytes. Completeness against unavailable Central storage remains unproven.
  - [/] Finish West compute preference for normal sensor, backup, and monitoring workloads.
    Current primary data and Dagster compute use West, but some normal jobs and stateless
    replicas run elsewhere. Preserve regional mirrors and required hardware constraints. Verify
    admitted node regions after each rollout. The archive deadman, alert bridge, and
    ThingsBoard backup now prefer West. New runs completed successfully on West nodes. Other
    normal services and jobs still need placement updates. The sensor API and all eight
    ThingsBoard application deployments now pass ready-Pod and West-region checks. The gateway
    worker fix is deployed and verified. Remaining placement includes Kafka, ZooKeeper, Valkey,
    TimescaleDB, and other storage-backed services. West preferences are deployed for the
    proxy, bridge, standby reconciler, node review, PurpleAir, weather observations, and both
    Dagster schedules. Both proxy replicas and the bridge passed West checks, and both bridge
    watermarks advanced. Five Jobs completed on West, including a safe Dagster restart.
    Node-review execution remains pending. Its overdue exclusions still require evidence
    review. Kafka, ZooKeeper, Valkey, TimescaleDB, and other storage-backed services remain in
    scope. West preferences are prepared for Kafka, ZooKeeper, Valkey, and the TimescaleDB
    operator resource. Roll quorum members one at a time, verify full replication between
    members, and retain PVC identities. All four changes passed admission. ZooKeeper now runs
    on three West nodes with full quorum and unchanged claims. All three Kafka members now run
    on West with all 336 topics fully replicated. Valkey also passed West placement and
    persistence checks. TimescaleDB now runs on West with the generated preference. All eight
    stateful Pods passed region, readiness, zero-restart, and retained-claim checks.
    TimescaleDB kept its identity and passed a transactional write/read check. Its operator
    recreated the StatefulSet with only the expected affinity change. TLS rollout guards now
    validate the expected replacement specification and preserve resource and storage identity.
  - [x] Require Valkey protocol readiness after loading persisted data. The September 16 move
        reported Ready 38.9 seconds before AOF loading finished. The initial canary read failed
        during that interval, but the retained key was verified afterward. Startup and
        readiness probes now require a successful PONG response. The replacement became Ready
        3.191 seconds after loading finished. The original canary survived and was removed.
        Claims were unchanged, with zero restarts. Full validation passed 3,955 main tests and
        145 Dagster tests.
  - [/] Add independent TimescaleDB replicas and verify recovery. The September 16 preflight
    found PostgreSQL 16.6, TimescaleDB 2.17.2, a 24.4 GB database, and no replication slots or
    connected replicas. Slot WAL retention was unlimited at preflight. Retention is now bounded
    before slot creation. Verify compatible binaries, authenticated TLS, independent storage,
    parity, catch-up, reseeding, and coordinated promotion while preserving West writes. The
    old source certificate had the unrelated name `spilo.example.org` and no DNS SANs.
    Namespace-owned CA and service certificates are issued. An isolated instance passed
    authenticated TLS, hostname and CA rejection, and automatic certificate reload after 12
    sampled writes without a restart. Production mounting is complete. Authenticated TLS for
    all four service names, hostname and CA rejection, a committed write and
    separate-connection read, retained identity and claims, and the effective 4,096 MB WAL
    limit passed. Both bridge streams advanced after SQL recovered. The East candidate passed
    admission with the source image, independent storage, verified TLS settings, and a distinct
    slot. Full validation passed 3,955 main tests and 145 Dagster tests. Both reviews passed.
    The East certificate, matching credentials, source slot, and cluster resource were created.
    The independent East PVC is Bound. At 17:35 UTC, the base backup had copied 16.1 GB of 24.5
    GB on `service-02.nrp.mghpcc.org`. The initial operator label wait expired, but PostgreSQL
    subsequently completed the copy. SQL recovery mode and streaming are confirmed. Verified
    peer identity and sampled parity now pass. Catch-up, reseeding, monitoring, and coordinated
    recovery tests remain pending. The September 16 short East link-outage test passed. West
    committed three canary writes and received newer sensor data while East replay stayed fixed
    for 35 seconds. Verified TLS streaming and all three rows recovered without Pod or PVC
    replacement. The isolation policy and owned canary were removed, including replica cleanup.
    Extended outages, expired-history reseeding, and coordinated promotion remain unproven.
    Prepare the planned Pacific copy before replacement testing. The candidate preserves West
    and East and uses a separate 100 GiB Pacific claim, the proven TLS startup override, and a
    dedicated bounded slot. Hawaii compute and Pacific storage mapping passed live preflight.
    The resource passed admission. The guarded bootstrap succeeded, and the separate Pacific
    claim is Bound on Hawaii compute. The 24.5 GB copy completed. SQL recovery, verified TLS,
    rejected writes, replay, and sampled parity passed. Counts and hashes matched 3,752 current
    `ihv` records and 116 legacy `ihv-lsn50` records in their latest one-hour windows. The
    original Pod and claim were retained. All eight West stateful Pods remained ready, the
    transactional database check passed, and sensor data was fresh. Prepare an isolated
    West/East Timescale recovery rehearsal on separate 10 GiB claims. Its source uses a
    distinct database identity. Installed Patroni 4.0.4 requires at least 16 MiB for
    `wal_keep_size`; zero falls back to 128 MiB. The fixture uses 16 MiB and a 64 MiB slot
    bound. Production retention is unchanged. Initial fixture replication passed. After five
    WAL switches during isolation, the old East slot lost required history. West retained six
    canary rows while East retained one. The actual missing-WAL error was verified after fixing
    an evidence parser. A fresh East copy on a separate claim recovered all six rows, then
    received a seventh write. Verified TLS, rejected writes, replay, and complete canary parity
    passed. All recorded fixture resources were removed, and production state remained
    unchanged. The borrowed CA and startup ConfigMap were preserved. Production reseeding,
    coordinated promotion, and return to West remain unproven. Evidence is in
    `/tmp/ihv-timescale-recovery-20260916/`.
  - [x] Preserve replication TLS settings through Spilo startup. The replica-only override now
        retains `verify-full` and `/tls/ca.crt`. It removes unrelated secrets and stops startup
        if environment enumeration fails. The live receiver verifies the West hostname and CA.
        Recovery mode, rejected writes, replay beyond a captured source position, and sampled
        parity passed. The samples matched 3,842 `ihv` records and 116 `ihv-lsn50` records. The
        latter sample uses its latest stored July window. Pod configuration, startup-file hash,
        database identity, and independent East PVC passed checks. West remained healthy. Both
        reviews passed. Full validation passed 3,957 main tests and 145 Dagster tests.
  - [/] Monitor TimescaleDB source and replica health through existing Patroni endpoints.
    Discovery is deployed. Both targets and eight metric families are fresh, both volume
    statistics are fresh, and the database Pods are unchanged. Ten candidate expressions are
    clear. The alert resource is not deployed. Stop expanding this work until core regional
    recovery is verified, per the September 16 scope correction. The candidate has 20 passing
    focused checks and a full gate with 3,977 main and 145 Dagster tests. Both reviews passed.
  - [ ] Diagnose the unchanged East TimescaleDB StatefulSet recreation observed at 18:23 UTC on
        September 16. The operator replaced its UID with an identical specification and
        retained the healthy Pod, revision, and PVC. SQL/TLS verification passed afterward.
        Preserve the evidence in `/tmp/ihv-timescale-replication-tls-20260916/`. Check natural
        recurrence and the tenant-visible reconciliation path without requesting shared
        operator changes. Pacific showed the same pattern at 19:53:51 UTC. Its specification,
        original Pod, revision, and claim were retained. Final SQL/TLS and sampled parity
        passed. Pacific evidence is in `/tmp/ihv-timescale-pacific-20260916/`. Do not equate
        successful readoption with a proven root cause.
  - [ ] Add a tenant-controlled TimescaleDB readiness check. The generated Pod has no readiness
        probe. During the September 16 TLS restart, Kubernetes reported Ready before PostgreSQL
        accepted connections. Database checks later passed. Use an operator-supported
        per-cluster setting or a reconciled tenant-owned design. Verify that service readiness
        waits for SQL access without making administrator changes a prerequisite. Operator 1.14
        has no per-cluster readiness setting and drops sidecar probes. A namespace service
        account cannot read nodes or namespaces, and our user cannot create cluster bindings. A
        stock tenant operator does not fit existing permissions. Keep explicit SQL checks
        during rollouts while designing the tenant-controlled repair.
  - [ ] Recheck the September 16 ZooKeeper management-path timeout if it recurs naturally. Exec
        to `v100-cc-star-01.noc.ucsb.edu` at `128.111.68.135:10250` timed out during preflight.
        The member remained leader with two synchronized followers through its service
        endpoint. Preserve the trace and distinguish management reachability from application
        health. The underlying cause is unproven. No rollout mutation occurred before that
        failed preflight.
  - [ ] Review the September 16 West node interruption on `nautilus-ext-gpu01.fullerton.edu`.
        Namespace events showed NodeNotReady, NoExecute eviction, and ConfigMap registration
        failures. Kubernetes replaced the affected JavaScript and rule-engine pods. Recovery
        does not prove the node cause. Correlate natural recurrence before changing exclusions.
        Review the JavaScript HPA minimum of one replica as an availability gap.
  - [ ] Add durable backup coverage for direct-ODM approval and history files. The accessible
        S3 inventory omitted these files. Include source hashes, independent copies, and a
        restore check that reconciles approval state against the live PostGIS catalog.
  - [x] Prevent a scheduled Dagster restart from leaving services scaled to zero. The deployed
        restart preserves desired counts and skips stopped services. A live job completed with
        one ready replica per service, no daemon overlap, and seven fresh daemon heartbeats.
        The full gate passed 3,889 main tests and 144 Dagster tests. See
        [restart verification](storage/dagster-startup-isolation.md#scheduled-restart-recovery).
  - [ ] Investigate the intermittent writer-guard test startup timeout if it recurs naturally.
        The September 15 full gate timed out waiting three seconds for the directory-fence
        marker. All ten focused cases then passed. Capture child startup diagnostics on the
        next failure. Recovery does not establish a cause or justify changing production
        fencing.
  - [x] Harden scheduled Dagster restarts against concurrent deployment-strategy changes. Each
        restart atomically checks identity, resource version, strategy, and replica count. All
        12 focused checks, both reviews, and the full gate passed with 3,947 main tests and 145
        Dagster tests. The deployed verification Job completed on West. Both services kept one
        replica, seven fresh error-free heartbeats returned, and report reads passed.
  - [ ] Update CVAT PostgreSQL patch releases and assess a PostgreSQL 18 migration after sensor
        and Dagster stabilization. The existing source and physical replicas use 15.2. Test
        application and extension compatibility, upgrade recovery, and replica reseeding.
        Keeping the same major version for physical replication does not justify an old patch.
  - [x] Record the accepted write policy: keep primary writes available during mirror outages
        with asynchronous replication and verified catch-up or full resync. Do not promise a
        fixed data-loss window when a mirror is unavailable. See the regional storage policy.
  - [x] Add an independent Pacific ThingsBoard PostgreSQL copy. The Hawaii instance has
        separate bound Pacific data and WAL volumes. TLS streaming, device count/hash parity
        and replay beyond the captured source position, current sensor data, and write
        rejection passed. Existing cluster identities and specifications are unchanged. Six
        metric families are fresh, and all five regional alert rules are healthy and inactive.
        This completes initial deployment, not regional failover. See
        [Pacific verification](storage/thingsboard-regional-postgres.md#pacific-copy-deployment).
  - [x] Derive the regional PostgreSQL connection namespace from primary metadata. The
        generator uses the source namespace for both replica placement and its connection
        hostname. The different-namespace regression covers all three regions. Existing
        generator output is unchanged. All nine focused checks, both reviews, and the full gate
        with 3,941 main tests and 145 Dagster tests passed.
  - [ ] Set recovery-time targets, replica placement, and lag alerts per workload. Define
        change-history retention, free-space limits, and full-resync procedures so a stale
        replica cannot fill primary storage. Verify parity after an extended outage and after
        retained history expires. Target independent copies in other accessible regions.
        Exclude replication mechanisms that require administrator setup.

  - [x] Separate Influx metadata snapshot destinations into independent jobs. Preserve
        validation, retention, independent monitoring, and Central RWO placement. Verify a West
        snapshot while Central is unavailable.

  - [x] Separate Influx full-backup destinations into independent jobs. Preserve verification
        and retention. Verify a full West backup during known Central maintenance.

  - [x] Separate the remaining Influx watchdog and restore-drill destinations. A failed
        regional mount must not block the healthy region. Keep regional backup manifests
        aligned when images, schedules, or retention settings change. West service, snapshot,
        and metadata restore checks passed during Central maintenance. See the runtime README
        for evidence.
  - [ ] Verify Central snapshot checks and metadata restores after maintenance. Do not count
        configured jobs as successful regional recovery. Preserve the separate full-data
        restore requirement and investigate the existing shard omissions.

  - [/] Add independent regional copies for the active CVAT database. The September 15
    preflight found PostgreSQL 15.2, a 13 MB database, no replicas, TLS off, and unlimited slot
    retention. Bound retained WAL before creating slots. Verify authenticated TLS, compatible
    replica binaries, independent storage, parity, and coordinated recovery. Keep West as the
    sole writer. Preserve the current primary and source claims. See
    [CVAT preflight](storage/regional-workload-inventory.md#cvat-dependency-preflight). The
    candidate uses explicit TLS authentication rules and projected certificates. A TLS-only
    mode reuses the existing reloader without Map-specific metrics. Both Issuers and all three
    Certificates are Ready. The initialized-source probe passed password access, certificate
    replication, TLS rejection cases, and reloader health. Fresh initialization with the
    candidate rules fails before the first password is assigned; this overlay targets the
    existing source. Isolated rotation passed with 41 successful sampled writes and no restart.
    Source health monitoring passed its one-off run and is enabled. Both reviews and the full
    gate passed. Prometheus loaded the exact rules with healthy evaluations. Independent
    regional copies remain pending. The source TLS rollout passed: identity, table hashes, CVAT
    access, bounded WAL, certificate replication, and missing-certificate rejection. The 18:30
    scheduled monitor passed. West relocation passed with retained data, application access,
    TLS, and replication authentication verified. Both reviews cleared the corrected rollout
    observer. Upgrade guards passed the full gate with 3,874 main tests and 144 Dagster tests.
    The source-compatible replica image built in the cluster. Isolated operator startup,
    locale, audit library, and write/read checks passed. Test resources are absent. Both image
    reviews passed. The full gate passed 3,875 main tests and 144 Dagster tests. Physical
    replication now passes on East and Pacific. Both copies passed protected-table parity. The
    combined check verified both live secure asynchronous receivers, distinct regional volumes,
    bounded source retention, and unchanged West writer routing. The regional full gate passed
    3,877 main tests and 144 Dagster tests. Both reviews passed. Application password access,
    regional server identity, and write rejection passed on both copies. The test Pod is
    absent. Metrics collection fails because the copied database lacks `cnpg_metrics_exporter`.
    Add its restricted role on West and verify replicated metrics before enabling alerts. The
    PostgreSQL 15 role script and regional monitoring manifests are prepared. Role privilege
    tests and seven alert replay scenarios passed. Deployment, monitoring verification, and
    recovery tests remain pending. See
    [CVAT replication](storage/cvat-postgres-regional-replication.md).

  - [ ] Harden CVAT deployment checks for deleting legacy resources. Reject deletion before
        selecting bootstrap or regional values. Document the resource inputs and return modes
        in `yolo/cvat_postgres_deployment.py`. Review found these gaps after the West move.

  - [ ] Keep regional job pairs aligned as the fleet grows. Use shared generation or scoped
        checks for images, schedules, and retention. Consolidate watchdog mode policy before
        adding more modes. These are review follow-ups, not deployment blockers.

  <!-- working-on: Remove avoidable shared Ceph mounts from Dagster service startup. -->
  - [/] Remove avoidable shared Ceph mounts from Dagster service startup. Use disposable
    scratch storage and replicated durable artifacts. Preserve database and run-state
    semantics. See [startup isolation](storage/dagster-startup-isolation.md). Verify service
    startup first, then migrate worker outputs and historical logs and prove independent object
    copies before closing this subtask. Service startup, independent-Pod S3 log readback, and
    the deployed approval-file probe passed. The later scheduled restart failure is fixed. Both
    services now have one ready replica, and restart and heartbeat verification passed. Workers
    and approval access are recovered on West. A normal direct-ODM run succeeded, and its
    original schedule is running. Historical recovery and independent regional copies remain
    required before closing this subtask.
  - [ ] Establish tenant-owned regional S3 access and deploy verified artifact copies. Existing
        runtime credentials target West. The authenticated NRP portal now shows the West
        account, but reports East temporarily unavailable. Sign-in is no longer the blocker.
        Recheck East public-pool access after recovery. Use tenant-owned credentials, not
        administrator-only HA access. Deploy separate destination jobs with retained versions
        and prove destination reads during source unavailability. Keep historical logs and
        durable approval files in scope.
  - [ ] Resolve operational instance ConfigMap references from the active Deployment, with an
        expected-name guard. Avoid literal-name drift during future versioned rollouts.

  <!-- working-on: Prepare West primary storage and independent database, object, and filesystem replicas. -->
  - [/] Prepare West primary storage and independent database, object, and filesystem replicas.
    See the [remaining workload inventory](storage/regional-workload-inventory.md). Map PostGIS
    preflight found a single West RBD database with no replica and unbounded slot retention
    configured, but no existing slots. Prepare matching PostGIS binaries, bounded retention,
    and encrypted transport before replication. The exact image passed an isolated CNPG
    bootstrap and spatial SQL probe, and probe cleanup passed. Namespace-owned TLS identities
    are deployed, and their public-certificate verification passed. A certificate health probe
    prototype passed local and live TLS checks. The reload image build and both code reviews
    passed. The full gate passed 3,754 main tests and 144 Dagster tests. The isolated rehearsal
    verified application passwords, client-certificate replication, rejected access, and
    certificate rotation without a server restart. Source TLS, reload health, guarded roles,
    WAL limits, and the monitor CronJob are now live. The integration gate passed 3,756 main
    tests and 144 Dagster tests. Encrypted application access, writes, PostGIS, and the manual
    monitor job passed. The first scheduled monitor check passed at 08:45 UTC on September 15.
    East and Pacific replica Clusters now preserve the source database and owner. Both have
    bound regional data and WAL claims. Physical bootstrap and initial parity checks passed.
    Both standbys reject writes and wrong passwords while accepting existing application
    credentials. The deployment gate passed 3,757 main tests and 144 Dagster tests, and both
    reviews passed. East Pod admission rejected a storage-node toleration. Removing it passed
    admission and scheduling. Keep credentials synchronized before promotion. Failover remains
    pending. Replica metrics and alert definitions passed fifteen focused checks and server
    admission. The full gate passed 3,772 main tests and 144 Dagster tests, and both reviews
    passed. Metrics Services and the ServiceMonitor are deployed. Prometheus discovered both
    replica targets. The missing `cnpg_metrics_exporter` role is now deployed on West and
    replicated to both standbys. The role gate passed 3,773 main tests and 144 Dagster tests,
    and both reviews passed. Live checks verified five metric families and seven healthy alert
    expressions. The seven alert rules are deployed. Prometheus loaded all seven rules with
    healthy, inactive evaluations. Verify canonical endpoint TLS before routing applications to
    a regional writer. Native West WAL and sender metrics are deployed. The integration gate
    passed 3,793 main tests and 144 Dagster tests. Both reviews and the cluster build passed.
    Source identity, storage, writes, TLS health, and replica catch-up passed after rollout.
    Five fresh metric families and six healthy alert expressions passed. The six source rules
    are deployed. Prometheus loaded all six with healthy, inactive evaluations. Record the
    first post-restart parity query timeout as watch-only after its successful recheck. Capture
    timing and wait events if it recurs. Preserve the initial unexpected rehearsal connection
    failure as a watch-only note and capture diagnostics if it recurs. Empty East and Pacific
    probes passed spatial writes, checkpoints, and readback. Cleanup verified removal of both
    Clusters and all four owned claims. See
    [Map replication](storage/map-postgis-regional-replication.md). Application routing and the
    source data claim are unchanged. A short disconnection test passed: West committed three
    records while both replicas stayed disconnected for 21.85 seconds. Both copies caught up
    after policy removal. Test-table cleanup and unchanged Pod identities passed. Extended
    outages, reseeding, fencing, promotion, and failback remain pending. Verify copies before
    migrating existing PVC consumers. Prefer `us-west` compute while preserving hardware
    constraints, node exclusions, and placement outside West for replicas. ThingsBoard
    PostgreSQL rollout uses East and South East RBD copies, preferred local sync, bounded WAL
    retention, and separate metrics. See
    [regional PostgreSQL](storage/thingsboard-regional-postgres.md). Both copies passed initial
    read-only streaming and shared-position data checks. A short outage of both mirror links
    passed: West kept storing sensor data and both replicas caught up after reconnection. Test
    extended replica outages, expired-history reseeding, credential rotation, and controlled
    promotion before closing this work. Keep the replica parity tests for image, settings, and
    credential references. Use shared generation if more templates are added. An additional
    East copy, `thingsboard-postgres-east-expiry-drill`, completed bootstrap for the
    expired-WAL drill. South East then failed the shared-position check during recurring sender
    timeouts. The remote timeout mitigation is deployed and parity checks passed, but the drill
    reproduced the timeout with South East waiting in `WALInitSync`. It stopped after four
    switches and verified policy cleanup. The alternate Gatech node also showed `WALInitSync`
    waits, a sender timeout, and failed shared-position checks after startup. A second guarded
    drill stopped after four switches with another South East timeout. Cleanup and subsequent
    parity passed. No drill is running. Preserve both traces and avoid repeating WAL generation
    on the same failing topology. Reconcile the temporary live hostname selector after
    diagnosis. Expiration and reseeding remain unproven; preserve both production mirrors.
  - [x] Rehearse native Map recovery with disposable West/East databases. Setup, TLS, and
        initial read-only parity passed. The bounded expiration drill produced the expected
        missing WAL error after 136 writes. A fresh East copy matched all 139 records.
        Controlled promotion to East passed in 30.43 seconds. A fresh West copy then passed
        parity, and controlled return to West passed in 27.40 seconds. A fresh East standby
        matched all 143 retained records. An actual replication-link partition passed: West
        committed three writes during 19.40 seconds of stalled East replay. The guard refused
        the observed live writer. East caught up after policy removal. Test-data cleanup and
        final retained-record parity passed. Control-plane access remained available, so
        unreachable-writer fencing remains unproven. Cleanup removed all 21 owned resources and
        generated certificate requests with UID guards. The borrowed production CA and Issuer
        were preserved. Both temporary API relays stopped, and the private task kubeconfig was
        removed. Initial Service and network-route failure traces are retained. See
        [Map replication](storage/map-postgis-regional-replication.md).
  - [/] Implement storage selection and application-level writer fencing within tenant
    privileges. Keep recovery read-only if exclusive write ownership cannot be established.
    Canonical endpoint certificates and shared replication trust are deployed on both Map
    targets. TLS identity, rejected credentials, read-only replication, retained-data parity,
    and monitoring checks passed. Both Pod UIDs are unchanged. The full gate passed 3,795 main
    tests and 144 Dagster tests, and both reviews passed. Test certificate renewal. Later
    rehearsals passed the Pacific-from-East and East-from-Pacific replication paths. Test
    primary outage, mirror outage, and network partition. Verify application progress and
    measured recovery. Reconcile replicas before a planned return to West. Keep this task open
    until production fencing and failover tests pass. A persistent native writer startup guard
    passed a disposable West rehearsal: the durable fence survived container and Pod restarts,
    checkpoint inspection proved clean shutdown, and marker removal alone did not release it.
    An explicit restart preserved three records and accepted a fourth. The full gate passed
    3,805 main tests and 144 Dagster tests. The production guard rollout passed with unchanged
    database identity, PVC, and Service routing. Both replicas passed parity, TLS, and catch-up
    checks. Regional monitoring recovered after the restart. Production fencing, promotion, and
    failback remain pending. The guard alone does not prove an unreachable writer stopped.
    Alternate regional sources are deployed. Pacific followed East in 12.31 seconds and
    returned to West in 10.97 seconds. Actual receiver and sender connections, replay,
    read-only state, and unchanged Pacific Pod/PVC identities passed. Parity passed in both
    phases. The full gate passed 3,806 main tests and 144 Dagster tests. Both reviews passed.
    East also followed Pacific in 11.97 seconds and returned to West in 11.68 seconds.
    Receiver, sender, replay, read-only state, and unchanged East Pod/PVC identities passed.
    Parity passed in both phases. Source and regional monitoring passed after return.
    Production promotion and failback remain separate requirements. Controlled production
    fencing passed: both replicas replayed beyond the stopped West writer's shutdown
    checkpoint, and guarded release preserved identity, timeline, Pod, PVC, and routing. Parity
    passed before and after release. Unreachable-writer fencing, production promotion, and
    failback remain unproven. A fresh West CNPG replica completed bootstrap on separate bound
    data/WAL claims. Identity, parity, TLS, and replay checks passed. West monitoring and
    three-region alert rules are deployed. Fresh metrics for all three regions and all seven
    loaded alert rules passed verification. Preserve the native writer and original claim.
    Fifty-six focused checks, both reviews, and the full gate passed: 3,835 main tests and 144
    Dagster tests. Direct West return-source definitions are deployed for East and Pacific.
    Live checks confirm both replicas remain read-only and stream from the native writer. All
    four source-change pairs through the new West copy passed, including catalog/sample parity
    after all eight phases and return to native. Final monitoring passed. Post-copy
    verification and guarded monitoring activation passed. Expected-role monitoring is deployed
    and verified. Sixty-five focused checks, both reviews, and the full gate passed: 3,856 main
    tests and 144 Dagster tests. Fresh metrics for all three replicas and the native writer
    passed. All ten loaded rules evaluated successfully. Separate canonical certificate and
    native reload health checks are deployed. Both owned verification Jobs and live alert
    coverage passed. Forty-six focused checks, both reviews, and the full gate passed: 3,857
    main tests and 144 Dagster tests. Both scheduled executions at September 15, 13:45 UTC
    passed. An earlier Job timed out during a 61-second image pull including queueing. The
    three-minute total Job deadline is deployed, and both new verification Jobs passed. Socket
    timeouts remain five seconds. Twenty-seven focused checks, both reviews, and the full gate
    passed: 3,857 main tests and 144 Dagster tests. Health Jobs still select West compute;
    include their scheduling in regional failover. Retire native source metrics and suspend
    native reload checks only after fencing and deliberate retirement of the native writer.
    Both 14:00 UTC scheduled Jobs passed with the new limit. Read-only production preflight
    passed all three replicas, STAC collections/search, and sensor readiness. The controlled
    cutover and recovery sequence is in `storage/map-postgis-controlled-cutover.md`. Draft
    promotion, routing, write-probe, monitoring, and retirement scripts now exist under
    `/tmp/ihv-map-production-cutover/`. Twenty offline checks pass. Recovery now handles
    accepted routing and cleanup requests, and final verification uses an independent East Pod.
    Its live canonical SQL/TLS, seven STAC collections, search, and sensor readiness checks
    passed. Retirement checks native Pod absence and the retained PVC UID/volume. Exact final
    manifest changes and guarded installation are prepared. Final Cluster and alert specs pass
    server-side validation. Inactive self references are deployed to all three clusters, so
    CNPG admits self-promotion requests. The full gate passed 3,857 main tests and 144 Dagster
    tests; 21 cutover checks pass. Repeat both reviews on the complete package before fencing.
    After the cutover, delete only the verifier Pod UID in `runner-created.json`; its admitted
    lifetime is six hours. Controlled production handoff through East and back to CNPG West
    passed. Database identity, catalog/sample parity, replicated writes, credentials, TLS, and
    regional monitoring passed. Native is scaled to zero with its original fenced PVC retained.
    Final manifests, both reviews, and the full gate passed: 3,846 main tests and 144 Dagster
    tests. The scheduled canonical health check passed. Verifier cleanup confirmed its UID is
    absent. Unreachable-writer fencing, extended outages, and reseeding remain open.

- [x] Make sensor ingestion reconnect when its database becomes read-only after failover.
      During the September 15 handoff, both persistent sessions reconnected to East before the
      canonical Service moved to West. Readiness used `SELECT 1` and stayed green on the
      replica. Closing the two idle East sessions restored both connections to West. Require
      writable readiness and bounded reconnect on a read-only transaction. Add regressions,
      build in the cluster, deploy, and verify actual writes after a controlled endpoint
      change. The regression reproduces the read-only write failure. The candidate checks
      writable readiness and reconnects once on `ReadOnlySqlTransaction`. The full gate passed
      3,851 main tests and 144 Dagster tests. Both reviews and the cluster build passed. Two
      canaries recovered readiness and an authenticated write through an isolated East-to-West
      Service change without restart. Both replicas received the row. Production deployment
      exposed a stale migration command, then migration table locks blocked ingestion during
      `ANALYZE`. The prior deployment was restored, the two migration sessions were terminated,
      and fresh sensor writes were verified. Rehearsal cleanup passed. Migration startup is now
      fixed and the reconnection image is deployed. Both API replicas are ready. An
      authenticated write is visible in West, East, and Pacific. The latest full gate passed
      3,934 main tests and 144 Dagster tests. Controlled endpoint-change evidence:
      `/tmp/ihv-sensor-readonly-reconnect/`. Production rollout evidence:
      `/tmp/ihv-sensor-production-runner-20260915/rollout-verified.json`.

- [ ] Make the nightly payload installation test independent of live PyPI availability.
      Preserve real dependency installation and isolated CLI import checks, using a verified
      local wheel source for the test. The September 15 full gate failed on PyPI DNS
      resolution. DNS recovered and all 17 focused installer tests passed. Do not skip the
      installation check or claim the transient network failure was a production defect.

- [ ] Review the 30 overdue node exclusions in the deployed registry. Check the incident
      evidence for each node and use tenant-accessible workload checks where needed. Record
      whether to retain or remove each exclusion, with its reason and evidence. Update
      `last_reviewed` and `review_due` only after that review. Synchronize the maintained
      registry, affected workload manifests, and deployed review ConfigMap. Verify the weekly
      review result. Do not remove exclusions or advance dates merely to clear an alert.

- [ ] Investigate the September 14 node-review schedule without a retained Job. The last
      successful run was September 7. Check scheduling evidence and the next run before
      claiming recovery. See the
      [September 15 health note](k8s/monitoring/incidents/2026-09-15-health-and-alert-reconciliation.md).

- [ ] Recover CVAT ClickHouse through tenant-owned controls. Its Pod has been stuck terminating
      since September 12 after a node taint. The Service has no ready endpoint. Verify
      exclusive storage ownership before any replacement. Node inspection is outside current
      tenant permissions. Preserve existing data and use no administrator prerequisite. The
      live backend has analytics disabled and no ClickHouse database alias. Its server API and
      read-only task query passed. ClickHouse is not a current annotation-service blocker.
      Resolve the retained Helm dependency before reactivation. Preserve historical data. See
      [CVAT preflight](storage/regional-workload-inventory.md#cvat-dependency-preflight).

- [x] Respect suspended schedules in CronJob freshness alerts. The deployed rule excludes
      confirmed suspended schedules. The retired native Map check no longer fires. The active
      Central and node-review alerts remain visible. Both reviews passed. Prometheus replay
      covers suspension, resume, metric loss, and namespace isolation. The full gate passed
      3,859 main tests and 144 Dagster tests. Live rule adoption and recovery passed. Evidence:
      `/tmp/ihv-cronjob-suspension-20260915/verified.json`.

- [x] Prevent sensor startup migrations from blocking live ingestion. The previous init command
      ran schema DDL and `ANALYZE chirpstack.events` in one transaction. September 15 PID 10006
      held relation locks while analyzing. PID 10010 waited on an index statement, and
      ingestion inserts waited behind both. Run schema migration outside ordinary Pod startup,
      separate statistics refresh from DDL locks, and bound database waits. Preserve fresh
      installation, all indexes, planner statistics, and autovacuum settings. Verify concurrent
      startup and uninterrupted ingestion writes before deploying the reconnection image again.
      The live rollback restored the prior image and legacy command together. Align future
      startup with maintained `ingestion.sensors` module paths. Evidence:
      `migration-lock-rollback-requested`, `migration-session-stop-requested`, and
      `rollback-verified` JSON files under `/tmp/ihv-sensor-readonly-reconnect/`. The new image
      passed the isolated cluster test: four concurrent startup checks and ten writes completed
      during the statistics lock. The slowest write took 70 ms. The probe Pod is removed. Its
      database is absent from all three regions. The guarded production migration completed DDL
      and statistics refresh while API write probes passed. Both API replicas now use the
      candidate image and read-only startup checks. A new authenticated event is visible in
      West, East, and Pacific. The runner passed isolated bootstrap, failed-write cancellation,
      and forced local timeout/resume checks. Controller deletion and all rehearsal cleanup are
      verified. Both reviews passed. The full gate passed 3,934 main tests and 144 Dagster
      tests. The journal retains synthetic event identities. Evidence:
      `/tmp/ihv-sensor-migration-runner-20260915/cluster/` and
      `/tmp/ihv-sensor-production-runner-20260915/rollout-verified.json`.

- [x] Fix sensor-ingestion rolling updates under the tenant PDB admission policy. Deploy
      `maxSurge: 2` and rollout `maxUnavailable: 0`, with PDB `maxUnavailable: 1`. Both new
      Pods became ready, and the controller scaled the old ReplicaSet to zero. Both ingestion
      sessions connect to West, with none on either standby. The PDB protects one healthy
      replica during voluntary eviction. Both reviews and the full gate passed: 3,846 main
      tests and 144 Dagster tests. Evidence: `/tmp/ihv-map-sensor-pdb/verified.json`.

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

- [ ] Reconcile Map PostGIS extension definitions after verified recovery copies exist. The
      running image has PostGIS 3.6.4 libraries, while the installed catalog definitions remain
      3.6.3. `postgis_full_version()` reports that core and topology definitions need an
      upgrade. Rehearse the extension update on a restored copy and verify map, Dagster, and
      archive consumers before changing production. Keep the replication bootstrap free of
      implicit extension upgrades.

- [ ] Investigate the 13 pre-existing Influx shard omissions in full backups. Both the old
      03:17 backup and the isolated West backup warn for IDs 59, 91, 100, 109, 118, 125, 127,
      128, 129, 132, 133, 134, and 136. These IDs have no current shard data directory.
      Determine whether metadata references empty or deleted shards and prove restore coverage
      before declaring the backup complete for recovery. Do not delete metadata or recreate
      shards without evidence. See `/tmp/ihv-full-backup-split/` and the runtime README.

- [ ] Resolve the September 14 Ceph outage and verify Dagster and Influx recovery. See
      [incident evidence](k8s/monitoring/incidents/2026-09-14-alert-investigation.md). Pod
      replacement on another node reproduced the mount failure. Central storage maintenance is
      ongoing, as confirmed by the user. Track restoration without treating that known outage
      as an unexplained incident. Obtain available CSI and backend evidence, verify real
      filesystem access, restore daemon scheduling, and complete a snapshot and watchdog run.
      Investigate the daemon OOM and repeated dead-man Job creation gaps.

<!-- working-on: packet-storage-diagnostics -->

- [/] Share packet-permanent storage diagnostics through one standalone payload. Preserve the
  common query, device filtering, output fields, and detailed renamed-device errors.

- [x] Audit the code moved from `tmp/`, organize it by owner, and remove obsolete or redundant
      files. Keep only logs and historical data in `tmp/`. Remove or redact secrets,
      credentials, and sensitive data from all retained source. Check every moved file against
      maintained code before deciding to delete it or keep its unique functionality.
  - [x] Convert useful diagnostics and comparisons to reusable tools with explicit inputs.
        Prometheus, BM25, gateway terrain analysis, documentation edits, and Dagster admission
        checks now accept inputs. Numeric, type-contract, and notebook cases have regression
        tests. Cron probes and retries now preview jobs. Recovery checks use exact alert
        identities. Review and aggregate checks pass. Seven images are published with matching
        manifest pins.
  - [x] Move ingestion code to `ingestion/` and Dagster code to `ingestion/dagster/`.
  - [x] Move sensor code to `sensors/`. Keep `sensors/dashboard/` focused on dashboard content.
  - [x] Keep general Kubernetes manifests, configuration, and scripts in `k8s/`. Keep
        subsystem-specific manifests in their owner's `k8s/` directory and remove duplicates.
  - [x] Retire the root `scripts/` directory. Move unique tools to their owners and remove
        obsolete or redundant files. Verify all updated callers and build contexts.

- [ ] Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the
      SDI-12 and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical
      measurement keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with
      duplicate and conflict rejection. Do not issue 0x31 history requests until this is
      complete; the current risk is recording recovered observations as new data. See the
      Dragino and SenseCAP guardrails in [sensors/CHIRPSTACK.md](sensors/CHIRPSTACK.md).

- [ ] Diagnose repeated CVAT worker liveness timeouts. A direct annotation-worker probe passed
      in 9.413 seconds against a ten-second limit. Check probe startup cost and current restart
      rates before changing health limits.

- [ ] Complete the namespace inventory for `ihv-jupyterlab` and `ihv-llm` with authorized read
      access. Current Kubernetes requests return HTTP 403.

- [ ] Confirm that the old gateway process on `nautilus1.sox.net` has stopped, then remove Pod
      `thingsboard-native-gateway-55b4cbc68b-xdlvv`, stuck terminating since August 30. The
      namespace cleanup removed 29 obsolete objects and preserved storage. See the
      [cleanup audit](k8s/monitoring/incidents/2026-09-10-namespace-cleanup.md).

- [ ] Verify the September 11 Dagster event-tailer mitigation under representative demand. A
      real PostgreSQL replay reproduced a missed late commit. The configured reread recovers it
      without duplicates. Confirm the next operator report completes. Identify the Mac archive
      container restart and obtain southeast Ceph logs for the replication timeout. See the
      [September 11 investigation](k8s/monitoring/incidents/2026-09-11-alert-recovery.md).

- [ ] Close the remaining September 10 platform alert causes. Obtain image-pull, Ceph, DNS, and
      CronJob controller logs for the recorded windows. Review the new node exclusions by
      September 17. Reassess PostgreSQL memory under representative demand. Backup recovery,
      idle NodeODM suspension, PostgreSQL CPU sizing, and the deployed Dagster health fix are
      complete. Mac alerts matched credential maintenance, and fresh local checks passed. See
      the [alert investigation](k8s/monitoring/incidents/2026-09-10-alert-causes.md).

- [ ] Make the collector-token maintenance helper resumable before reuse. Reconcile old/new
      server and Secret states while keeping incomplete producers suspended. The September 10
      cutover completed for both collectors; this is failure-recovery hardening for the helper
      in `tmp/task-credential-containment/rotate-collector-tokens.py`.

- [ ] Diagnose the combined credential inventory helper's remote timeouts before reuse. Three
      runs stopped before any remote output. Separate SSH, input, database and exact
      remote-stage probes passed. The cause is unproven. Scripts and evidence are in
      `tmp/task-credential-containment/`.

- [/] generate a list of sensors (including their 'nice' labels and block/slope) that are
  dropping packets due to rf signal issues; give a brief summary of things we have done to
  mitigate these issues, and how effective they have been; give a brief list of additional
  steps we could take to improve without adding new hardware.

  The September 6–9 report covers 25 active devices. See the
  [sensor RF report](sensors/chirpstack/sensor-rf-summary-2026-09-09.md) for 12 likely RF-loss
  candidates, labels, trial results, and recommendations. Each quad counts as one device.

  Attribution remains open. Obtain Kona receiver/forwarder logs to exclude loss before primary
  broker acceptance. Of 1,141 candidate gaps, 1,140 are absent from the gateway archive.
  ChirpStack rejected the remaining packet after reception.

- [ ] Audit ThingsBoard time-range boundaries in `thingsboard_telemetry_window_reads.py` and
      callers. Equal start/end timestamps returned no data for a known stored point; a window
      from one millisecond before to one millisecond after returned it. Correct the
      inclusive-bound contract and add a meaningful regression before using exact-point reads
      as overwrite guards. The ATMOS recovery preflight limitation is in the incident.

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

- [ ] Resolve the cause of the 2026-09-09 archive dead-man scheduling gap. The last Job
      completed at 15:26:32 UTC. The next Job was created at 15:43:33 UTC. Scheduling
      recovered, but the controller cause is unproven. Obtain platform controller logs for that
      window. See [incident evidence](k8s/monitoring/incidents/2026-09-09-memory-deadman.md).

- [ ] Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
      counter, FPort, raw payload, and receive metadata. This prevents another situation where
      only sink-arrival timestamps survive and canonical backfill becomes impossible. Much of
      this work has been done, confirm the implementation and complete any remaining steps.

- [x] create jupyter notebook for exporting sensor data
  - [x] support filtering in various ways, such as by date range, sensor type, block, etc.
  - [x] support different export formats: CSV, JSON, and Excel.
  - [x] pull from public-readable source so this can be run without needing authentication.

  The Sensor Data profile is deployed in JupyterHub release 27. Its pinned image includes the
  notebook and all dependencies. A full run in the user server exported 64,179 observations to
  CSV, JSON, and Excel, with matching row counts and no warnings. The notebook and exporter
  hashes match the checkout. Outputs and the executed notebook remain in the user's persistent
  home. Evidence is in `tmp/task-sensor-export/hub-execution-summary.json`.
  `direnv exec . make all` passed: 3,128 general tests, 17 skips, and 120 Dagster tests.
  Standards and Intent reviews found no blockers.

- [x] Audit the subsystem documentation for accuracy.

- [x] Audit the repository-level documentation for accuracy.

- [x] Deploy and verify the ThingsBoard gateway worker limit. The September 16 West rollout
      exposed repeated OOM exits on `nrp-ai-100-01.sdsc.optiputer.net`, where Nginx started
      more than 200 workers. One worker passed a same-node test at about 4.1 MiB. Both
      production replicas rolled to West and passed four checks with zero restarts, one worker,
      direct health, and Service UI access. All nine application deployments passed West
      readiness checks. The full gate passed 3,938 main tests and 145 Dagster tests. See the
      [gateway recovery](storage/operational-status-2026-09-15.md#gateway-worker-recovery).
