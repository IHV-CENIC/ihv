# West-primary operational status

Verified September 15, 2026, at 19:34–19:40 Pacific (September 16, 02:34–02:40 UTC). This is a
service-recovery checkpoint. Regional failover hardening remains incomplete.

## Verified service state

| Surface                     | Current evidence                                                                                                                                                                                                    | Placement                                                                                                                                                                      |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Sensor API                  | Both replicas pass process and database readiness checks.                                                                                                                                                           | One West and one East compute replica; West Map PostgreSQL writer.                                                                                                             |
| ThingsBoard                 | All native application replicas are ready. The newest sensor record was 18 seconds old.                                                                                                                             | Core replicas and three primary-cluster PostgreSQL instances use West compute. PostgreSQL data uses West block storage. Some transports and supporting replicas run elsewhere. |
| InfluxDB and bridge         | Both servers pass health checks. The watchdog passed eight checks. Both compaction queues are zero.                                                                                                                 | Primary, TimescaleDB, and bridge run in West. The standby runs on East compute with South East storage.                                                                        |
| Map PostgreSQL              | West is writable. East and Pacific replicas stream asynchronously.                                                                                                                                                  | Independent West, East, and Pacific block volumes.                                                                                                                             |
| ThingsBoard regional copies | East, South East, and Pacific copies stream. Device hashes match and replay reached the captured primary position.                                                                                                  | Independent regional data and WAL claims. An additional East expiry-drill instance remains.                                                                                    |
| Dagster                     | GraphQL responds. Seven daemon heartbeats are under 25 seconds old with no errors. The six latest runs succeeded.                                                                                                   | Webserver, daemon, and WebDAV run on West compute. Worker reports use West CephFS.                                                                                             |
| Dagster reports             | Authenticated reads of review, metadata, GPS-reference, and approval reports pass. Direct-ODM schedule is running.                                                                                                  | `map-dagster-data-west-v1`; webserver and daemon startup do not require shared Ceph storage.                                                                                   |
| Historical report archive   | Restore and separate read-only verification passed for 73,357 files and 50,836,637,922 bytes.                                                                                                                       | West CephFS. Verification rehashed 35 files totaling 819,603,213 bytes.                                                                                                        |
| Monitoring                  | All 11 discovered IHV scrape targets are up. Email bridge and archive deadman have fresh successful runs.                                                                                                           | Monitoring jobs still use multiple compute regions.                                                                                                                            |
| Studio archive heartbeat    | The deadman observed a healthy heartbeat 6.5 seconds old. Its transient stale alert cleared.                                                                                                                        | Studio retains local sensor data; cluster-side verification uses the sensor API.                                                                                               |
| Backups and feeds           | West Influx metadata snapshot, snapshot check, watchdog, PurpleAir, weather sync, and Dagster pod-health jobs have current successful runs. ThingsBoard backup completed at 02:35 UTC with a 517,281,553-byte dump. | Active backup claims use West. Some backup jobs run on non-West compute.                                                                                                       |

Live node-label metrics establish compute regions. PVC storage classes establish storage
placement. These are separate facts: an East node can mount South East storage.

No active Pod, controller, Job, or enabled CronJob in either project namespace requires a
Central-class claim. Four Central-only Influx schedules remain suspended. Retained failed Jobs
and terminating Pods are excluded from this active-dependency statement.

## Remaining limitations

The stack is operational with West primary storage. It is not exclusively scheduled on West
compute. Some stateless replicas, Kafka/ZooKeeper members, backup jobs, and monitoring jobs run
in other compute regions. Regional database mirrors intentionally remain outside West.

Monitoring is working, but its alert list is not empty. Retained failed Jobs, old terminating
Pods, a CVAT replica mismatch, CPU throttling, and memory-sizing signals still produce alerts.
The node-exclusion review is overdue. A green retry does not establish the cause of an
intermittent failure. CVAT remains the lowest priority and is outside this service-health
claim.

The Influx restart cleared a stale queue gauge after a completed compaction. It did not patch
the engine defect. The historical archive verification covers the available S3 inventory;
completeness against unavailable Central storage remains unproven. Full sensor-fleet delivery
and regional failover were not rehearsed by this checkpoint.

## Next steps

1. Review overdue node exclusions using current evidence. Classify retained failure alerts
   separately from live service failures without hiding unhealthy workloads.
2. Finish West compute preference for normal workloads while preserving independent regional
   replicas and required hardware constraints. Verify admitted placement after each rollout.
3. Test a permanent Influx idle-shard metric fix. Keep compaction alert thresholds unchanged.
4. Add independent durable backup coverage for direct-ODM approval and history. Complete
   regional artifact copies when a second object endpoint is available.
5. Rehearse writer fencing, failover, catch-up, and reseeding under tenant permissions. Keep
   primary writes available when a remote mirror is unavailable. Resume CVAT work last.

Evidence: `/tmp/ihv-west-health-20260915/` contains the live resource inventory, verified node
regions, placement table, replica checks, Dagster heartbeats/runs, sensor readiness, monitoring
samples, and archive verification. The broader plan remains in [TODO](../../../TODO.md) and the
[regional storage policy](../../../storage/regional-storage-policy.md).

## West job preference rollout

The archive-deadman, alert-bridge, and ThingsBoard PostgreSQL backup CronJobs now prefer
`topology.kubernetes.io/region=us-west` with weight 100. Existing node exclusions remain
required. This is a
[scheduling preference](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/#node-affinity-weight),
not a requirement. The scheduler can use another eligible region when needed. Regional mirrors
and existing running Jobs are unchanged. This preference does not move backup storage or
provide storage failover.

The first verified runs completed on West nodes: archive deadman
`ihv-chirpstack-archive-deadman-29825446` on `chi-dgx-node01.csuchico.edu`, alert bridge
`ihv-prometheus-alert-email-29825446` on `nautilus-it-cpu07.fullerton.edu`, and backup
`thingsboard-backup-west-check-20260916` on that Fullerton node. The deadman confirmed a
healthy Studio heartbeat. The backup produced a validated 517,292,852-byte dump. Other normal
services and jobs still need placement updates. Evidence is in
`/tmp/ihv-west-job-placement-20260915/`.

## West application preference rollout

The sensor API and eight ThingsBoard application deployment templates now prefer West compute.
The rollout changes only preferred node affinity. Live replica counts, images, commands,
resources, required exclusions, and host separation remain unchanged. Each service must reach
its desired ready replica count before the next rollout starts. All nine rollouts reported
ready, but the final independent verification found reduced gateway readiness. Final
verification remains in progress. All 18 focused checks, both configuration reviews, and the
full gate with 3,937 main and 145 Dagster tests passed. Evidence is in
`/tmp/ihv-west-services-20260915/`.

During the rollout, `nautilus-ext-gpu01.fullerton.edu` became NotReady at 02:57:59 UTC. The
JavaScript service temporarily lost its only ready replica. One new rule-engine replica also
became unavailable; another rule-engine replica remained ready. Namespace events showed
NoExecute eviction and ConfigMap registration failures. The local rollout driver was paused.
Kubernetes replaced both affected pods through its taint manager. The guarded manual deletion
made no change because eviction was already underway. The driver resumed after the replacement
JavaScript pod was ready. Sensor records continued to arrive. The underlying node cause and
JavaScript single-replica availability gap remain open in TODO.

The final gateway check found repeated `OOMKilled` exits on `nrp-ai-100-01.sdsc.optiputer.net`.
Nginx used `worker_processes auto` and started more than 200 workers despite its 0.25-CPU and
256-MiB limits. The other gateway replica remained ready. The source configuration now sets one
worker. A regression rejects host-sized worker pools and passed with this change. Deployment
and stable live verification were pending at that checkpoint. The recovery section below
records their subsequent completion.

## Gateway worker recovery

On September 16 at 03:45–03:50 UTC, the one-worker configuration passed on the same high-core
node with the same image and resource limits. Twelve HTTP checks passed, and the container used
4,276,224 bytes of memory. The first probe incorrectly counted Nginx's plural startup header as
a worker. The corrected probe counted numbered worker-start lines and passed.

The guarded ConfigMap patch and rolling update completed. Both production replicas now use one
worker, run on West nodes, and passed four checks with zero restarts. Direct health and Service
UI checks passed. The independent cohort check verified all nine deployments and all current
Pod Ready conditions on West. ThingsBoard and Map sensor records were 22 and 42 seconds old.
This closes the gateway recovery, not the broader regional failover task.

All 11 discovered monitoring targets were up. Dagster had seven error-free heartbeats under 49
seconds old, successful recent direct-ODM runs, and readable reports. The direct-ODM schedule
remained running. Alerts still included the removed gateway Pod, suspended Central backup
failures, and the overdue node review. Other supporting workloads still need West placement.
The Influx read proxy has one Central compute replica, without a Central data mount. Kafka and
ZooKeeper also retain non-West compute members. Regional mirrors stay independent.

The source and regression passed the full gate: 3,938 main tests and 145 Dagster tests. Both
reviews passed before deployment. Evidence is in `/tmp/ihv-gateway-worker-20260916/` and
`/tmp/ihv-west-services-20260915/verified-deployments.json`.

## West supporting-workload preference rollout

Eight more workload templates now prefer West: the Influx read proxy and bridge, standby
reconciliation, node review, PurpleAir, weather observations, and both Dagster schedules.
Server admission and comparison against each saved live specification verified that only
preferred node affinity changed. Existing images, commands, storage, required exclusions,
replica counts, and scheduling constraints were preserved. The bridge still uses `Recreate`.

Both proxy replicas and the bridge reached West with zero restarts. Proxy and upstream Influx
health checks passed. Both bridge target watermarks advanced after replacement. Standby
reconciliation completed on West. Normal PurpleAir and Dagster pod-health runs also completed
on West. The verification restart completed with one replica per Dagster service. Seven
error-free daemon heartbeats were under 27 seconds old, and report reads passed afterward.

Weather sync completed on West and wrote all 309 fetched observations. Standby reconciliation
found two buckets, two replication streams, and zero drift. The full repository gate passed
3,938 main tests and 145 Dagster tests. All 41 focused checks and both reviews passed. Node
review has the admitted preference but awaits execution. Its overdue exclusions remain a
separate open task. Kafka, ZooKeeper, Valkey, TimescaleDB, and other storage-backed services
still need placement review. This rollout does not move regional mirrors or establish regional
storage failover. Evidence is in `/tmp/ihv-west-support-20260916/`.

## Stateful rollout in progress

At 04:42 UTC on September 16, all three ZooKeeper members were Ready on distinct West nodes.
Quorum checks passed after each replacement, and existing claim identities were preserved. The
rolling partition returned to zero. Kafka keeps its `OnDelete` update policy. Its first
replacement, member 0, is loading 509 local partitions on West with zero restarts. The other
two brokers remain Ready. Wait for full replication before replacing another member. Valkey and
TimescaleDB passed admission but have not started their replacements.

A preflight exec request to the former ZooKeeper node timed out. Its application endpoint still
confirmed a leader and two synchronized followers. The management-path cause remains unproven
and has a follow-up task. The Python client's certificate check later rejected a Kafka deletion
before sending it. The standard kubectl transport passed a server dry run and sent the
UID-guarded request. TLS verification remained enabled.

The full source gate passed 3,938 main tests and 145 Dagster tests. All 39 focused checks
passed. Evidence and the rollout journal are in `/tmp/ihv-west-stateful-20260916/`. This
checkpoint does not establish regional failover or complete the stateful rollout.

## September 16 continuation at 14:23 UTC

Kafka member 0 became Ready at 04:53 UTC without a restart. Fresh full-replication checks
passed before member 1 moved to `node-2-1.sdsc.optiputer.net` in West. Member 1 is recovering
its local partitions with zero restarts. Members 0 and 2 remain Ready. The 15-minute observer
expired without another Pod deletion. The resumed observer waits for the same member and allows
up to two hours for Kafka recovery. Valkey retains its original 15-minute observation limit.
Full replication remains required before replacing member 2.

TimescaleDB certificates are issued. An isolated instance passed authenticated TLS, hostname
and CA rejection, and automatic certificate reload after 12 sampled writes without a restart.
The test database and claim were removed. Production TimescaleDB remains unchanged. Its
certificate-mount and bounded-slot-history patch passed admission, both reviews, and the full
gate with 3,938 main tests and 145 Dagster tests. Activation remains gated on completed
stateful placement. The deployment script checks source and StatefulSet identities, replacement
ownership and revision, and actual database mounts. TLS and bridge-progress checks remain
required afterward. Evidence is in `/tmp/ihv-timescale-source-20260916/` and
`/tmp/ihv-timescale-tls-20260916/`.
