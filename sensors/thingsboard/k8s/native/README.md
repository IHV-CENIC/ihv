# Native ThingsBoard runtime

**[Open ThingsBoard](https://tb.nrp-nautilus.io/)** ·
[Public dashboards](../../../../ACCESS.md#thingsboard-public-dashboards). Sign in with a
project account for tenant access.

## Public dashboard routes

The web UI uses an SPA history fallback for `/dashboard/<id>` links. That fallback requires an
`Accept` header. The gateway supplies `*/*` when a UI request omits this header. It keeps
explicit headers intact and forwards API requests without this default. Missing JavaScript
files still return 404. Public dashboard IDs and anonymous permissions remain unchanged.

## Supporting services

| Service     | Role in this deployment                                                             |
| ----------- | ----------------------------------------------------------------------------------- |
| Kafka       | Queues messages between ThingsBoard transports, core services, and rule processing. |
| ZooKeeper   | Coordinates ThingsBoard service instances. Kafka uses its own KRaft controllers.    |
| Valkey      | Provides the shared Redis-compatible cache configured by ThingsBoard.               |
| TimescaleDB | Stores the PostgreSQL mirror of Influx readings used for SQL access and repair.     |

ThingsBoard's main PostgreSQL database is separate from TimescaleDB. These services are not
interchangeable backups. Their regional recovery requirements depend on the state they hold.

## Credential-safe gateway logging

The HTTP access log records only the client address, time, method, status, response size and
duration. Do not add request paths, query strings, headers or referrers: ThingsBoard device
credentials occur in `/api/v1/{token}/...` paths. Device-route error logs are suppressed
because NGINX upstream errors can include the original URI. Access status and timing remain
available.

This policy covers the native gateway, not the shared HTTPS ingress or historical logs. The
verified `https://tb.nrp-nautilus.io` endpoint serves the same tenant, but shared ingress
logging must be verified separately before treating device-token logging as resolved.

## Recovery after a dependency outage

The rule-engine deployment sets `ACTORS_SYSTEM_MAX_ACTOR_INIT_ATTEMPTS=0`. In ThingsBoard
4.3.1.3, zero removes the attempt limit for recoverable actor startup failures. The actor keeps
the upstream retry delay, which increases with each attempt. Errors that ThingsBoard classifies
as unrecoverable still stop the actor. This setting does not make an unavailable Kafka service
healthy; it allows the rules to recover when their dependency does.

The readiness probe waits for the application to listen on port 8080. The deployment then
requires 30 seconds of readiness before retiring another replica. This replaces a process-only
probe that could mark the pod ready before application startup. TCP readiness does not prove
that every rule works; verify stored telemetry after changes.

### September 6, 2026 incident

All times below are UTC. Historical Prometheus metrics and retained service logs show:

- The JavaScript service reported Kafka timeouts from 13:22:14.
- Kafka host `hcc-nrp-shor-c5825.unl.edu` rebooted at 13:23:38. Its kernel changed from
  `6.8.0-137-generic` to `6.8.0-139-generic`.
- Rule-engine host `hcc-nrp-shor-c5934.unl.edu` rebooted at 13:25:32. Its kernel changed from
  `6.8.0-136-generic` to `6.8.0-139-generic`.
- Four script rules each failed ten initialization attempts between 13:30:48 and 13:36:50.
  Every recorded failure was a script-engine timeout.
- The JavaScript service still reported refused Kafka connections after 13:38. The worker had
  already reached the default ten-attempt limit and stopped those rule actors.
- The process-only readiness check stayed green while messages failed before storage.

The kernel transitions establish that the hosts rebooted into newer kernels. Host maintenance
is the likely trigger; the metrics do not identify who scheduled it or the host-level reboot
command. The application failure path is established independently by its persisted errors and
the versioned actor implementation.

Replacing the failed worker restored processing. The recovery then restored 3,935 LoRa frames
and 54,979 values. All 25 active sensors passed fresh measurement checks. Weather.gov history
was recovered separately. Source/storage checks distinguished escaped line endings from changed
measurements.

### Validation and operational checks

A fault test ran against the libraries inside the exact deployed `thingsboard/tb-node:4.3.1.3`
image. A test actor's dependency failed eleven times, then recovered. With the default limit of
ten, the actor stopped and discarded its queued message. With zero, attempt twelve succeeded
and processed the message. The test shortened retry delays; it did not modify the actor-system
implementation or connect to production Kafka, databases, or devices.

The implementation is pinned in
[TbActorMailbox.java at v4.3.1.3](https://github.com/thingsboard/thingsboard/blob/v4.3.1.3/common/actor/src/main/java/org/thingsboard/server/actors/TbActorMailbox.java).
The associated retry delay is in
[TbActor.java](https://github.com/thingsboard/thingsboard/blob/v4.3.1.3/common/actor/src/main/java/org/thingsboard/server/actors/TbActor.java).
Recheck these semantics before changing the ThingsBoard version.

After a rollout, check each worker's initialization errors and queue statistics, then compare
new sensor timestamps, frame counters, and measurement values against retained ChirpStack
receipts. A successful HTTP upload or a ready pod is not storage proof. The existing native
stack validator also checks PostgreSQL replication, Kafka durability, routing, and resources.

## LoRaWAN freshness alert

Ready Pods do not prove that ThingsBoard stores LoRaWAN data. On December 12, 2026, one
rule-engine Pod dropped LoRaWAN messages for 40 hours while every Pod stayed ready. So we watch
the stored result instead.

- [00-postgres-monitoring.yaml](00-postgres-monitoring.yaml) holds a CloudNativePG exporter
  query for the primary. It reports the time of the newest stored `f_cnt` value and the number
  of devices that have one. `00-postgres.yaml` lists it after the operator's default queries.
- [lorawan-freshness-alerts.yaml](lorawan-freshness-alerts.yaml) holds the two rules. Apply it
  with `kubectl apply -f`. `stage_from_backup.sh` does not apply it.
- `IHVThingsBoardLoRaWANStale` is critical. It fires when the newest reading stays more than 30
  minutes old for 5 minutes.
- `IHVThingsBoardLoRaWANFreshnessMissing` is critical. It fires when Prometheus has no
  freshness series for 10 minutes.

The exporter role `cnpg_metrics_exporter` needs `SELECT` on `ts_kv_latest` and
`key_dictionary`. `stage_from_backup.sh` grants it after the migration, because
`pg_restore --no-privileges` drops grants. If a ThingsBoard upgrade recreates either table, the
grant is lost and the missing-series alert fires.

The alert uses the newest reading from any device, so one working device keeps it quiet. The
Mac archive watchdog reports the delivery backlog, which includes messages that ThingsBoard
refused.

## Rule-engine alerts

The freshness alert sees a fault only when no device stores data. The rule-engine alerts see
one faulty Pod. The rule engine sets `METRICS_ENABLED` and `METRICS_ENDPOINTS_EXPOSE` in
`04-application.yaml`, so each Pod serves its queue statistics at `/actuator/prometheus` on
port 8080. The core keeps metrics off.

[rule-engine-monitoring.yaml](rule-engine-monitoring.yaml) holds a headless Service, a
ServiceMonitor, and four critical rules. The ServiceMonitor keeps only `ruleEngine_*_total`,
`jsInvoke_total`, and `tbelInvoke_total`, because NRP Prometheus is shared. It copies the queue
name into a `queue` label and the script engine into an `engine` label. Apply the file with
`kubectl apply -f`. `stage_from_backup.sh` does not apply it.

- `IHVThingsBoardRuleEngineFailing` fires when one queue of one Pod fails or times out more
  than 10 messages in 5 minutes, for 10 minutes. It also counts the attempts that a queue
  retries, because HighPriority retries without limit. On December 12 the faulty Pod timed out
  about 35 messages each minute. A rolling update moves partitions each time a Pod starts or
  stops. Several bursts above 10 within a few minutes can fire the alert. On December 14 a new
  Pod timed out 3 messages after its start.
- `IHVThingsBoardRuleScriptFailing` fires when one Pod counts more than 10 failed or timed-out
  JavaScript and TBEL calls in 5 minutes, for 10 minutes.
- `IHVThingsBoardRuleEngineStalled` fires when one Pod processes no Main message in 15 minutes
  while another Pod still processes, for 10 minutes. A stopped consumer adds no failed or
  timed-out count. On December 14 each Pod processed at least 64 Main messages in every 10
  minutes. A stop of all input is left to the freshness alert.
- `IHVThingsBoardRuleEngineMetricsMissing` fires when Prometheus has no rule-engine target, or
  cannot scrape one, for 10 minutes.

## Regional PostgreSQL replicas

See [the regional plan](../../../../storage/thingsboard-regional-postgres.md) for West, East,
and South East placement. West stays primary. Each remote replica uses its own storage. The
primary waits for one local replica when possible. Remote replicas do not hold up writes. If
replicas are down, writes can continue. The plan tracks setup, log limits, and recovery tests.
This stack check still tests full health.

## WAL archive

The West cluster archives WAL and base backups to
`s3://ihv-cenic/IHV/BACKUPS/cnpg-wal/thingsboard-native-postgres` on the East S3 endpoint. A
recovery reads them with the server name `thingsboard-native-postgres`. The manifest uses the
in-tree `barmanObjectStore` settings. A ready standby takes each base backup. If no standby is
ready, the primary takes it. The manifest sets no `retentionPolicy`, so CloudNativePG deletes
no archived object. Each deletion needs our approval.

See the [daily base backup schedule](../../../../storage/README.md#postgresql-base-backups),
the retention rule, and the plan for a namespace-owned archive writer. The admission warning of
CloudNativePG 1.29.2 says that version 1.31.0 removes in-tree archiving. If CloudNativePG stops
reading the in-tree settings, its archive command does nothing and reports success, as it did
before the manifest had a `backup` section. The failure alert cannot see that case. The CronJob
[`ihv-wal-archive-receipt-check`](../../../../storage/k8s/wal-archive-receipt-check.yaml) sees
it. Every 15 minutes it compares the newest object in the archive path with the last archive
time of the primary. A failed run pages.

Run `sync_wal_archive_secret.sh` before the first apply, and again after the keys in
`ihv-cenic/s3-credentials` change. It copies the two S3 keys into `thingsboard-wal-archive-s3`
and prints no key value.

To take a base backup, create a `Backup` object for the cluster `thingsboard-native-postgres`
with `method: barmanObjectStore`. A backup on a standby starts at the last restartpoint of that
standby, which can be 15 minutes old. The first archived segment is the segment in the first
`Archived WAL file` message in the primary log after the apply. Before the first base backup,
do these steps:

1. Run `CHECKPOINT` on the primary.
2. Run `CHECKPOINT` on each standby.
3. On each standby, make sure that `redo_wal_file` in `pg_control_checkpoint()` is the first
   archived segment or a later one.

On December 7, 2026 the first base backup `20261207T173712` started one segment before the
first archived segment. No recovery can use it, and we deleted it on December 19, 2026. The
second base backup `20261207T183640` ended at 19:15:08 UTC. On that day a drill cluster in East
recovered from it, and its rows matched the West rows up to the last segment that it replayed.
A recovery target must be after that time. An earlier target finds no base backup that ended
before it, so the recovery stops.

`IHVThingsBoardWALArchiveFailing` pages when the newest archive attempt on the primary failed
and the primary archived no segment for ten minutes. While archiving fails, WAL stays on its 10
GiB volume. On December 7, 2026 the database wrote about 8 MB of WAL a minute, so the free
space would fill in about 17 hours. The metric `cnpg_collector_pg_wal_archive_status` with
`value="ready"` counts the WAL files that wait for upload. A hung archive command fails
nothing, so the alert also pages when a file waits for ten minutes and the primary archived
nothing for 30 minutes.

### WAL archive after a promotion

The regional copies run the same image as the West cluster, so they have the barman-cloud
tools. A promoted copy archives no WAL until these steps are complete:

1. Add the `backup` section of the West cluster. End its `destinationPath` with the name of the
   promoted copy, so that its WAL stays apart from the West WAL.
2. Change the `service` filter of `IHVThingsBoardWALArchiveFailing` to the metrics Service of
   the promoted copy, for example `thingsboard-postgres-east-metrics`.
3. Change the entry of the cluster in `WAL_ARCHIVES` of `ihv-wal-archive-receipt-check` to the
   promoted copy. Use its name, `destinationPath`, namespace, and metrics Service.
4. Before the first base backup, do the `CHECKPOINT` steps above.

## West stateful placement

Kafka and ZooKeeper prefer Nautilus `us-west` compute. Kafka also uses its scoped node
exclusions from `k8s/config/cluster-node-exclusions.json`. A template change retains `OnDelete`
and requires a separate guarded replacement of the affected member. Valkey generation 3
requires West compute and uses a fresh West block claim. Host separation and required node
exclusions remain enforced. Placement rules do not create independent regional data copies.

### Kafka readiness client

The manifest and all three live Kafka brokers use a 1,330-millicore CPU request and a
1,596-millicore limit. Each broker has 3 GiB of memory and a 1 GiB JVM heap. The readiness
probe keeps the same broker API command, 10-second timeout, 15-second period and six-failure
threshold. Its shell uses `exec` so the probe owns the client process. A timeout must stop that
client without leaving an orphan process.

On November 26, all 645 partitions had three replicas in sync. The two lower-CPU brokers led
204 and 226 partitions. Broker 1 sent the most traffic. Both Prometheus replicas found 16
failed readiness probes across the three brokers in 24 hours. Every sampled Pod stayed Ready,
and restart counts stayed constant. The final CPU budget passed retained-volume startup and
full partition recovery on November 27. See the
[broker and probe comparison](../../../../tmp/tasks/dev/kafka-utilization-2215-20261126-3RQWjh/README.md)
and the
[final rollout](../../../../tmp/tasks/dev/kafka-rollout-1352-gRg0Ea5p/README.md#final-broker).

Broker 1 began recovering 623 logs on its November 25 restart. Kubernetes marked it Ready after
6 minutes 4 seconds. The first retained two-minute CPU rates start 90 to 120 seconds after
container start. Neither replica had throttling metrics or retained the other two brokers'
startup samples. See the
[startup comparison](../../../../tmp/tasks/dev/kafka-startup-2316-20261126-SK55Ik/README.md).

Keep the guarded, one-member replacement procedure below when applying this template. Retain
each claim and require complete topic replication before replacing another member.

Run `make thingsboard-native-validate` after a broker recovers. The read-only check accepts
mixed revisions during an `OnDelete` rollout when all three brokers are Ready. It checks quorum
health, topic durability, static broker settings, and Pod QoS. Planning or changing topic
settings requires an approved operator context and three updated brokers.

For a placement rollout, capture controller UIDs, complete specifications, Pod ownership, and
bound PVC identities before changes. Reject unexpected identity or specification drift. Record
each requested mutation and completed member so an interrupted rollout can resume from
evidence. Do not restart the whole rollout after an observation timeout.

- ZooKeeper: set the rolling-update partition to three with the template change. Lower it one
  member at a time. Before each step, require all three members ready, one leader, and two
  synchronized followers. Query each named service endpoint. Return the partition to zero after
  all members rejoin.
- Kafka: preserve `OnDelete`. Replace one observed Pod UID at a time, with followers before the
  current leader. Require all three voters, bounded metadata lag, and every topic partition
  fully replicated before the next replacement. Preserve the cluster ID and claims.
- Valkey: verify healthy append-only persistence. Check a unique, expiring canary before and
  after the normal graceful restart, then remove it. Verify the controller and Pod ownership
  before writing the canary.
- TimescaleDB: use its operator resource and the
  [West preference patch](../../../influxdb/runtime/README.md#timescaledb-west-preference).
  Verify retained database identity and claims, transaction writes, and advancing bridge
  watermarks after reconciliation. The operator can recreate its StatefulSet for affinity
  changes. Verify the cluster resource identity and exact expected controller specification
  before accepting a new controller UID. Verify Pod ownership and retained PVCs afterward.

Afterward, verify each admitted node region, Pod readiness, application progress, and retained
claims. A ready Pod alone does not prove quorum health, data continuity, or regional recovery.

On September 16, all eight stateful Pods passed West region, readiness, zero-restart, and
retained-claim checks. Kafka had 336 fully replicated topics, and ZooKeeper had full quorum.
TimescaleDB retained its database identity and passed a transactional write/read/rollback
check. The latest ThingsBoard reading was 4.9 seconds old at verification. These checks
complete this placement rollout. Regional replication and failover tests remain pending.
Evidence is in `/tmp/ihv-west-stateful-20260916/`.

### Valkey loading readiness

Valkey startup and readiness probes require a successful `PONG` response. An open TCP socket
does not prove that persisted data is loaded. The probes reject a loading response even if
`valkey-cli` exits with status zero. They also reject a failed CLI call. Liveness keeps its
existing TCP check, and all probe periods and failure thresholds remain unchanged.

The September 16 move exposed the old probe behavior. The Pod became Ready at 14:45:31 UTC, but
AOF loading finished at 14:46:09.895 UTC. The rollout read its persistence canary during that
interval and stopped. The same key was verified after loading finished. This was premature
readiness. The corrected Pod finished loading at 14:56:26.809 UTC and became Ready at 14:56:30
UTC, 3.191 seconds later. Loading took 30.792 seconds, within the existing startup allowance.
The original canary survived the restart and was removed. Storage claims were unchanged, and
the replacement had zero restarts. Evidence is in `/tmp/ihv-valkey-readiness-20260916/`.

### October 2 cache recovery

The generation 2 cache was on an unreachable Humboldt node. Generation 3 started on Calit2 with
a new West block claim. Its expiring canary survived a normal Pod replacement. The canonical
Service retains its UID and ClusterIP and selects only generation 3. Generation 2 is scaled to
zero, and its claim remains retained. No database or broker claim changed.

ThingsBoard uses Valkey for cache and Kafka for queues. Device telemetry resumed after the
Service switch. The later Studio replay matched 1,581 retained packets across 25 devices in
ThingsBoard and both Influx databases. Public reads matched all 13,820 expected points. Fresh
packets also passed readback after the permanent replay fix. Map deliveries remain pending
until safe writer recovery. See the
[cache record](../../../../k8s/monitoring/incidents/2026-10-02-west-service-recovery.md) and
[packet record](../../../../k8s/monitoring/incidents/2026-10-02-studio-packet-replay.md).
