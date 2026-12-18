# ThingsBoard Upgrade Runbook

**[Open ThingsBoard](https://tb.nrp-nautilus.io/)** ·
[Public dashboards](../../ACCESS.md#thingsboard-public-dashboards). Sign in with a project
account for tenant access.

This runbook records the `nrp-thingsboard` deployment's move from ThingsBoard CE 4.2.1 to
4.3.1.3. The earlier cloned-database rehearsal did not upgrade production. The production
cutover completed on 2026-08-21. We paused the unchanged 4.2.1 application. Its PostgreSQL and
Kafka data stayed intact for the rollback window that we controlled. After that window closed,
we retired the legacy Deployment. Its dated backup and data PVCs remain bound only for the
normal backup-retention period.

The target and transition follow the official
[ThingsBoard Docker 4.3.x instructions](https://thingsboard.io/docs/installation/upgrade-instructions/docker/v4-3-x/).
Those instructions permit a direct 4.2.1.x to 4.3.1.3 upgrade and require one run with
`UPGRADE_TB=true`. They also warn that 4.3.1 moves from Angular 18 to Angular 20, so custom
widgets and CSS need staging validation.

## Verified Pre-Cutover Topology

Evidence captured on 2026-08-05 shows that the active path is not the scaled-to-zero native
Kubernetes stack:

| Layer            | Active object                                           | Current state                                                                                                          |
| ---------------- | ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Kubernetes owner | `deployment/thingsboard-dind-auto` in `nrp-thingsboard` | One ready Pod with three containers                                                                                    |
| Application      | Nested Compose service `thingsboard-ce`                 | `thingsboard/tb-node:4.2.1`, official digest `sha256:eb8e5b98c7ed84573ea1011ff34d62d71111f930c584ee6674dab39a2316c6ef` |
| Database         | Nested Compose service `postgres`                       | PostgreSQL 16, database `thingsboard`, about 13.3 GB                                                                   |
| Queue            | Nested Compose service `kafka`                          | `bitnamilegacy/kafka:4.0`, persistent data                                                                             |
| Public endpoint  | `thingsboard.nrp-nautilus.io:8080`                      | HTTP 200 and authenticated tenant access                                                                               |
| Tenant baseline  | Live API and database                                   | 14 tenant dashboards, 35 devices, 7 rule chains, and 2 tenant widget types                                             |

The dormant `tb-core1`, transport, Kafka, Redis, ZooKeeper, and legacy PostgreSQL Kubernetes
objects are scaled to zero. Changing their 4.2.0 image tags would not upgrade production.

Kubernetes container metrics do not describe the active workload accurately here because the
`dind` container runs three nested Compose services. A 2026-08-20 `docker stats` sample
measured about 9.0 GiB for ThingsBoard, 6.9 GiB for PostgreSQL, and 1.9 GiB for Kafka (about
17.8 GiB in total), with all three consuming CPU. Keep the current Pod memory reservation until
production is migrated out of Docker-in-Docker. Its three data PVCs are `ReadWriteOnce`, and
moving only a child or the raw-file backup into another Pod would add same-node attachment
coupling without creating a transaction-consistent database backup. Resource changes to this
Deployment also restart the production application, so apply them only through the maintenance
gates below.

## Current Production State

Both HTTP Ingresses and the public HTTP, edge, MQTT, and CoAP Service ports now select the
native gateway. The production application is the digest-pinned 4.3.1.3 native stack with three
CloudNativePG instances, three Kafka voters, separately scalable services, and the final
verified bundle at `/backup/docker/thingsboard-upgrade/20260821T193928Z`. Direct credential
login, tenant inventory, dashboard definitions, a live telemetry WebSocket, HTTPS ingestion,
MQTT QoS-1 acknowledgement, rule-chain processing, and direct PostgreSQL persistence passed
after routing changed. Authentik is not deployed and is intentionally outside this acceptance
contract. The retired Docker-in-Docker Deployment no longer reserves production resources or
supplies Service endpoints.

## Backup Contract

The `backup-manager` sidecar's daily `rsync` copies PostgreSQL's files while PostgreSQL is
running. That copy is not transaction-consistent and is **not** an upgrade or rollback backup.
Keep it only as historical best-effort media until an approved restart permits replacement.

Create the actual pre-upgrade bundle from the repository root:

```bash
make thingsboard-upgrade-backup
```

The command validates parsed operator settings through the direct `upgrade_backup/policy.py`
owner before cluster access. That policy confines bundle paths to the backup PVC and requires
pinned numeric target releases. It permits existing-bundle reuse only for a clone drill below
the configured root. It selects exactly one fully ready Pod from the read-only Pod response. It
derives the reconstruction-resource snapshot from the Deployment.

The direct `upgrade_backup/kubernetes_io.py` owner runs namespace-scoped kubectl reads through
`common.io.kubectl`. It streams the checked-in helpers into the selected manager container. It
writes the reconstruction snapshot with a private umask. The command retains only backup
sequencing, arguments, diagnostics, and output. It does not re-export policy or transport APIs.

The command keeps production online while it:

1. selects the sole fully ready live Pod.
2. creates a custom-format `pg_dump` and compressed role dump.
3. snapshots the active Compose files and reconstruction-critical Kubernetes objects.
4. checks the archive table of contents and SHA-256 hashes.
5. restores every table into a disposable PostgreSQL 16 container.
6. runs the 4.3.1.3 `UPGRADE_TB=true` migration against only that restored clone.

Bundles are mode `0600` below `/backup/docker/thingsboard-upgrade/<UTC timestamp>` on the
separate 300 GiB `thingsboard-dind-docker-backup` PVC. They contain credentials in the Compose
and Kubernetes snapshots. Never copy them into Git, logs, or chat. The command removes its
disposable clone and internal Docker network at exit, including on failure.

The following file documents the verified 2026-08-05 bundle:
[thingsboard-upgrade-readiness.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/thingsboard-upgrade-readiness.json).

Before a later production cutover, create a fresh bundle and require these files to agree:

```text
backup-status.txt
upgrade-drill-status.txt
entity-counts.tsv
restored-entity-counts.tsv
migrated-entity-counts.tsv
widget-catalog-change.tsv
SHA256SUMS
```

The target migration intentionally replaces its system widget catalog. Total widget-type counts
may change. Tenant entity counts and tenant-owned widget counts may not.

## No-Go Gates

Do not start the production maintenance until all of the following are true:

- a fresh backup and cloned migration drill exit successfully.
- the backup PVC has at least twice the live database allocation free.
- the current 4.2.1 image remains locally available by its recorded digest.
- we have validated all 14 tenant dashboards on a 4.3.1.3 staging clone, including both tenant
  widget types, browser console output, date/time controls, aliases, and current telemetry
  rendering.
- we have named a maintenance window and rollback owner.
- we expect ChirpStack/HTTP writers to tolerate the short service outage, or have paused them.
- no unrelated nested Docker or Kubernetes rollout is active.
- the operator record contains a copy of the rollback bundle path and `SHA256SUMS`.

The database-only rehearsal does not satisfy the Angular 20 browser gate.

## Public Transport Contract

The read-only 2026-08-21 audit resolved the public transport gate without changing production
routing. The legacy LoadBalancer advertises ten ports, but MQTT TLS `8883` has no live TCP
listener and refuses connections. The database has four `DEFAULT` device profiles assigned to
all 35 devices, no `LWM2M` profile, and only access-token device credentials. Exact MQTT
TLS/SSL and LwM2M signatures were absent from the preceding 720 hours of application logs.

The native cutover therefore retains HTTP `8080/TCP`, edge `7070/TCP`, MQTT `1883/TCP`, and
CoAP `5683/UDP`. It omits the unused MQTT TLS `8883/TCP`, CoAP DTLS `5684/UDP`, and LwM2M
`5685-5688/UDP` bindings instead of routing them to incompatible native protocols. The
credential-free evidence is in
[thingsboard-public-transport-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/thingsboard-public-transport-audit.json).
`public_transport_contract.py` owns procfs/PostgreSQL parsing, Service normalization, and the
fail-closed decision. `audit_public_transport_contract.py` retains live
Kubernetes/Docker/socket collection, report persistence, and CLI failure policy.

Re-run the fail-closed audit immediately before cutover. Any new listener, LwM2M-assigned
profile, exact protocol log evidence, TLS acceptance, or native port mismatch reopens this
gate:

```bash
.venv/bin/python -m sensors.thingsboard.audit_public_transport_contract
```

## Native Kubernetes Replacement

The replacement manifests live in `sensors/thingsboard/k8s/native`. They use new names and new
volumes. They do not reuse the undersized, scaled-to-zero 2025 Kubernetes objects. Applying the
staging manifests does not change either production Ingress or the public LoadBalancer.

| Component           | Minimum topology           | Resource and availability contract                                                                   |
| ------------------- | -------------------------- | ---------------------------------------------------------------------------------------------------- |
| PostgreSQL 16       | 3 CloudNativePG instances  | 1 synchronous standby, managed PDB, separate data/WAL volumes, 1.5 CPU and 12 GiB per Guaranteed Pod |
| Kafka 4.0           | 3 KRaft broker/controllers | 3 replicas, 2 minimum in-sync replicas, PDB 2, 1,330m CPU request, 1,596m CPU limit, 3 GiB memory    |
| ZooKeeper           | 3 instances                | cross-node anti-affinity, PDB 2, persistent state                                                    |
| Valkey              | 1 instance                 | persistent append-only cache on an RWO Ceph volume. Database truth remains in PostgreSQL             |
| Core                | 2-4 Pods                   | requests 500m/3584 MiB, limits 600m/4 GiB, slow scale-down, PDB 1                                    |
| Rule engine         | 2-4 Pods                   | requests 500m/3584 MiB, limits 600m/4 GiB, slow scale-down, PDB 1                                    |
| HTTP and MQTT       | 2-5 Pods each              | independent CPU autoscaling with a two-Pod availability floor                                        |
| CoAP and JavaScript | 1-3 and 1-4 Pods           | independent CPU autoscaling from a low idle floor                                                    |
| Web UI and gateway  | 2 Pods each                | redundant stateless frontend path. Gateway has PDB 1                                                 |

Each image uses a digest. PostgreSQL, ZooKeeper, Valkey, and smaller stateless services use
Guaranteed QoS. Kafka, Core, and rule engine use Burstable QoS. Their limits leave room for
load peaks and recovery. Only stateless components use HPAs.

The validator checks resources and QoS for each Kafka broker against its StatefulSet revision.
It checks the kubelet resource report when present.

PostgreSQL, Kafka, ZooKeeper, and Valkey remain continuously running. The PostgreSQL Pods
retain 12 GiB each because the restored 13.3 GB database warmed about 6.4 GB of combined shared
buffers and file cache on an active member. Although the file cache is reclaimable, the larger
limit preserves headroom for active connections and `work_mem` spikes.

The 2026-08-29 NRP resource-use report showed core at 4% CPU and 41-42% memory and rule-engine
at 4-6% CPU and 39-40% memory against their former 1.5 CPU/5 GiB reservations. Four-day
Prometheus maxima were 111m CPU/2.11 GiB for core and 114m CPU/2.07 GiB for rule-engine. The
current 500m/3584 MiB requests retain headroom over the 276m CPU observed during a live rolling
startup as well as over 60% memory headroom. 600m/4 GiB limits preserve that startup margin and
the 3 GiB Java heap contract.

The primary InfluxDB Pod separately uses 500m/2 GiB requests and 600m/2400 MiB limits after
eight-day maxima of 108m and 678 MiB. Its explicit 1 GiB query ceiling remains unchanged, and
the standby retains its separate measured Guaranteed budget.

The active `thingsboard-native-valkey-v3` template excludes `bak-hpc2.csub.edu`, where
sustained storage latency left the original cache process unreachable despite repeated kubelet
liveness kills. Generation 2 used a fresh RWO claim when the original node attachment could not
be verified. Generation 3 uses another fresh West claim after the October 2 Humboldt outage.
The Service selects only generation 3. Both older claims remain retained, and PostgreSQL
remains the database truth. Keep the node exclusion until independent checks confirm storage
and container-runtime health.

The Java services use `TB_KAFKA_ACKS=all`, while `tb-js-executor` 4.3.1.3 converts that setting
with JavaScript `Number(...)` and therefore requires the equivalent numeric value `-1`. Keep
the JS-only override together with its one-result batch and bounded request timeout. Passing
the Java spelling to the Node process produces repeated response-write timeouts.

The three KRaft voters run on separate Nautilus sites. Keep the controller quorum election,
election-backoff, and request timeouts at 10 seconds and the follower fetch timeout at 30
seconds. The live one- and two-second paths caused continuous controller elections, unavailable
coordinators, and rejected writes during ordinary inter-site stalls.

Kafka uses an `OnDelete` StatefulSet update strategy so a template change cannot automatically
remove a healthy voter while another broker is already unavailable. The staging deployer
restarts stale-revision brokers one at a time, highest ordinal first, and requires all three to
be Ready before beginning. Its two-hour startup allowance preserves progress during a storage
slowdown. The broker can read hundreds of Ceph-backed partitions. Readiness still keeps a
loading broker out of client service.

### Kafka Topic Durability

ThingsBoard 4.3.1.3 owns topic creation through 17 `TB_QUEUE_KAFKA_*_TOPIC_PROPERTIES`
settings. Its image defaults embed `min.insync.replicas:1`, which becomes a dynamic per-topic
override and takes precedence over Kafka's broker default of 2. The native runtime ConfigMap
pins every topic-property family to 2 while preserving its upstream retention, segment,
partition, and compaction settings.

Plan a reconciliation before any mutation and retain the credential-free report as the exact
rollback boundary:

```bash
make thingsboard-kafka-topic-durability \
  KAFKA_TOPIC_DURABILITY_ARGS='--report /tmp/kafka-topic-durability.json'
```

The planner accepts only the `nrp-ordingj` operator context or the namespace-scoped `ihv-cenic`
operator context and refuses anything else. It requires exactly three desired, Ready, and
updated Kafka replicas. It rejects broker durability drift, a missing KRaft voter or leader,
and excessive metadata follower lag. It also rejects a replication factor other than 3 and any
offline or under-replicated partition.

`kafka/state.py` owns output parsing and topic-state records. `kafka/plan.py` owns validation
and deterministic hashing. `kafka/kubernetes_io.py` owns checked live capture and bounded topic
mutations. `kafka/topic_durability.py` retains durable reports and CLI sequencing. The plan
SHA-256 covers the complete topic inventory, not only the proposed changes.

Apply only the current reviewed hash to a durable repository reconciliation report:

```bash
make thingsboard-kafka-topic-durability \
  KAFKA_TOPIC_DURABILITY_ARGS='--apply \
    --approved-plan-sha256 REVIEWED_SHA256 \
    --report tmp/tasks/sensors/thingsboard/evidence/kafka-topic-durability.json'
```

Before the first Kafka change, the tool writes the report with `status=applying`. The report
includes every topic's exact prior override plus a complete rollback command. Apply
`k8s/native/03-config.yaml`. Restart the ThingsBoard Java services and JavaScript executor
before reconciling existing topics. This prevents newly created topics from reintroducing the
value 1.

`make thingsboard-native-validate` independently re-reads the broker defaults, topic config
sources, replication factor, ISR membership, KRaft voters, and topic count. It fails if any
topic does not explicitly or implicitly use the required minimum ISR of 2.

The hourly Weather.gov reference writer must enforce its requested time window after decoding
every source page. Weather.gov's first observations page honors `start` and `end`, while the
returned cursor URL can omit both bounds and expose the source's default eight-day history.
Keep the collector's explicit window filter, one-day overlap, small write batches, inter-batch
delay, and `Forbid` concurrency together so an hourly refresh cannot flood the global
rule-chain JavaScript filters.

The shared rules in `k8s/monitoring/thingsboard-influxdb-alerts.yaml` cover every long-running
native component. They warn after five minutes at 70% of a container memory limit, become
critical after two minutes at 85%, and detect OOM kills, evictions, and restarts. After its
rollback window closed, the cutover removed the retired Docker-in-Docker selector.

Create or refresh isolated staging from a verified bundle:

```bash
make thingsboard-native-stage \
  THINGSBOARD_BACKUP_DIR=/backup/docker/thingsboard-upgrade/YYYYMMDDTHHMMSSZ
make thingsboard-native-validate
kubectl -n nrp-thingsboard port-forward service/thingsboard-native-staging 18080:8080
```

The staging helper verifies the bundle and dump SHA-256, then creates a bounded restore Pod
that mounts the legacy backup PVC directly. A short root init container copies the root-only
dump from that read-only PVC to the native backup PVC. The non-root PostgreSQL 16 client
verifies the copied byte count and SHA-256 before running `pg_restore` inside the cluster. It
does not discover, execute in, or share node affinity with a live legacy runtime Pod. The
restore never uses a workstation port-forward or Docker network path. It compares tenant entity
counts before and after the one-time 4.3.1.3 migration.

Two bounded workers use session-only asynchronous commit during the reproducible load. Ordinary
synchronous production settings are unchanged. The helper then starts the independently
scalable services and runs the live validation. It refuses a nonempty target unless we
explicitly supply `--replace`. Use `stage_from_backup.sh <bundle> --verify-only` to mount and
validate a retained source bundle without restoring or migrating the current database.

The daily logical backup connects to the CloudNativePG read-write Service deliberately. A long
`pg_dump` through a hot standby can be canceled when recovery removes row versions required by
its snapshot. Each backup uses low-level zstd compression so the telemetry-heavy database
finishes inside its two-hour deadline. It writes a private partial file and validates its
archive list. It then atomically renames the file and records SHA-256. It removes the partial
on failure.

## Native Production Cutover

Do not combine this procedure with ordinary staging. It requires the No-Go Gates above, a named
maintenance window, and a rollback owner.

1. Validate the staging login, every tenant dashboard and widget, WebSocket updates, HTTP and
   MQTT test ingestion, and rule-chain output. Re-run the public transport audit and require
   the checked-in retained/omitted port contract to remain resolved.
2. Capture the live API inventory, latest telemetry timestamps, current Ingresses, both public
   Services, and the nested Compose container state. Confirm the old 4.2.1 application and its
   PostgreSQL/Kafka data remain available for rollback.
3. Pause external writers or confirm their bounded retry behavior. Stop only the nested
   `thingsboard-ce` container. Keep the outer Pod and its PostgreSQL and Kafka containers
   running. This preserves the rollback system without schema changes.
4. Run `make thingsboard-upgrade-backup` while the old application is quiesced. Record the new
   bundle path and require all backup and migration status checks to pass.
5. Refresh the native database from that final bundle with
   `stage_from_backup.sh <bundle> --replace`. Require exact tenant entity-count parity,
   `Upgrade finished successfully!`, three healthy PostgreSQL instances, a three-voter Kafka
   quorum, and zero OOM/restart evidence.
6. Point the two HTTP Ingresses at `service/thingsboard-native-staging:8080`. Move only HTTP
   `8080/TCP`, edge `7070/TCP`, MQTT `1883/TCP`, and CoAP `5683/UDP` on the public Service to
   the native gateway. Remove the audited-unused TLS, DTLS, and LwM2M ports. Never route them
   to a different protocol.
7. Verify authenticated login, all current dashboards, both tenant widget types, current
   telemetry, WebSockets, HTTP/MQTT ingestion, rule-chain output, consumer lag, PostgreSQL
   replication, and error logs. Keep the nested 4.2.1 system stopped but intact through the
   rollback window.
8. After the rollback window closes, require a verified native logical backup newer than the
   final restore. Remove the Docker-in-Docker Deployment. Retain its volumes as a dated
   recovery boundary until the normal backup-retention policy permits their deletion. The
   cutover completed this step on 2026-08-22.

## Native Rollback

The old PostgreSQL schema was never migrated in place, so recovery does not point ThingsBoard
4.2.1 at a 4.3.1.3 schema. After retirement of the legacy Deployment, recovery first requires
reconstructing that Deployment from the final bundle's Kubernetes snapshot and retained PVCs.

1. Stop external writers and the native ThingsBoard Deployments. Preserve their logs and Kafka
   state for reconciliation.
2. Restore both HTTP Ingress backends and the public Service selector to the captured
   Docker-in-Docker values.
3. Start the nested `thingsboard-ce` 4.2.1 container against its unchanged PostgreSQL and Kafka
   volumes. Verify authenticated health and the pre-cutover entity counts before reopening
   writers.
4. Reconcile telemetry timestamps and Kafka offsets across the cutover interval. Writes
   accepted by 4.3.1.3 after routing changed are not present in the old database and must be
   replayed deliberately.
