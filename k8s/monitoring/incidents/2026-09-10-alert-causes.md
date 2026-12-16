# Alert causes on September 9-10, 2026

All times are UTC. The investigation used retained Jobs, live logs, Prometheus history,
resource measurements, and monitored recovery runs. Raw evidence is in `tmp/alerts-20260910/`.

The [platform follow-up](2026-09-10-platform-followup.md) adds reproduced image and DNS
failures, node runtime evidence, Ceph latency measurements, and a narrower scheduling gap.

## PostgreSQL backup

The September 10 backup reached its 7,200-second deadline without starting its container.
Historical metrics identify `hcc-nrp-shor-c5930.unl.edu`. Every running-state sample was zero.
The waiting states were `ErrImagePull` and `ImagePullBackOff`. The Pod and its pull-error
message were no longer retained. This was a startup failure, not a slow database dump.

The first recovery attempt landed on `hcc-nrp-shor-c5226.unl.edu`. Volume attachment succeeded,
but Ceph `MountDevice` timed out. The attempt was stopped and its events were retained. The
replacement used `nrp-c15.nysernet.org`, where the September 9 backup had succeeded. That node
also had a temporary mount timeout, then mounted the volume and started the dump.

Job `thingsboard-native-postgres-backup-recovery-20260910b` completed at 16:26:57. It produced
`/backup/thingsboard-20260910T162516Z.dump`, with 510,788,376 bytes. The existing backup
command validated the archive with `pg_restore --list` and wrote its SHA-256 file. The CronJob
success time advanced to the same timestamp. Existing backups were preserved.

Future backup Jobs exclude the two nodes implicated in the failed attempts. The exclusions have
a September 17 review date. The one-off recovery node selector is not part of the CronJob. This
restores backup service and avoids the observed placements. It does not prove a platform
image-pull or Ceph repair. Platform logs are needed for those underlying failures.

## Other scheduled jobs

| Workload and run                          | Evidence                                                                               | Change                                          |
| ----------------------------------------- | -------------------------------------------------------------------------------------- | ----------------------------------------------- |
| PurpleAir `29817480`                      | `ContainerCreating` for its entire five-minute deadline on `hcc-nrp-pki-c1703.unl.edu` | Add a scoped node exclusion                     |
| PurpleAir `29816330`                      | Delayed startup on `hcc-nrp-sec-c1109.unl.edu`, then deadline failure                  | Add a scoped node exclusion                     |
| CVAT autoscaler `29816311` and `29816322` | Repeated `ContainerCreating` on `hcc-nrp-sec-c1109.unl.edu`                            | Add that node to its existing exclusion profile |
| Dagster Pod health `29817300`             | Main container remained in `PodInitializing` on `tusk-ps.sox.net`                      | Add a scoped node exclusion                     |

Keep the existing execution deadlines. The failed containers did not establish a need for
longer application runtimes. These exclusions avoid observed startup failures. Their platform
causes still need investigation. The registry owns the lists and their review dates.

## Resource warnings

The NodeODM alert came from old Job `nodeodm-a5789c77`, created on July 31. It was separate
from the bounded NodeODM Deployment. Its API returned an empty task list and a queue count of
zero. Its Pod requested 256 GiB and limited memory to 512 GiB. The Job was suspended after
saving its definition. This releases its idle reservation and prevents automatic replacement.
The separate Deployment remains at its existing zero replicas.

PostgreSQL CPU peaks over 72 hours were 0.0052, 0.2581, and 0.0044 cores across the three
instances. Requests and limits were reduced from 1.5 to 1 CPU per instance. The operator
completed its rolling update. All three instances became ready, with instance 1 as primary. The
memory allocation remains 12 GiB per instance.

Preserve PostGIS and standby memory. Direct 72-hour container metrics show peaks of 3.163 GiB
for PostGIS and 2.127 GiB for the standby. Their low current values do not justify removing
capacity needed by recent work. PostgreSQL memory and cache still need a representative demand
review. No utilization thresholds were weakened.

## InfluxDB

The standby scrape gap overlapped its September 9 restart and shard loading. Its store finished
opening at 18:35:52. This agrees with the existing resource-change incident.

The watchdog failure at 02:37 reported a real replication HTTP 500: the standby timed out while
writing points. Standby logs also contain a canceled write at 02:07. At 06:23, a 420-byte index
compaction finished after 221.790 seconds. A separate TSM compaction at 07:13 finished in 0.194
seconds. These observations do not establish one common cause.

At 16:28, three bounded 4-KiB fsync probes took 0.148-0.291 seconds on the standby and
0.151-0.273 seconds on the primary. Probe files were removed. The standby had no cgroup OOM or
memory-limit events, and its compaction queues were zero. Current recovery does not prove the
earlier write and compaction stalls are repaired. Retain the existing alerts and obtain storage
and node evidence for the failing windows.

## Archive watchdog

Three stale-check alerts included gaps in new scheduled Pods. For example, Job `29816482`
completed at 21:22:43 on September 9. Its success was visible in Prometheus, but the next Pod
was from schedule `29816487`. The next success was at 21:28:49. Similar five-minute gaps appear
around 03:51-03:56 and 12:12-12:17 on September 10.

The 05:24 heartbeat-read failure separately reported a DNS `EAI_AGAIN` error on
`starlightdtn108.scidmz.northwestern.edu`. The reader already retries transient transport
errors three times. The next scheduled read recovered. No permanent DNS repair is established.

This is evidence of missed cluster checks. It does not establish a stopped Mac watchdog. The
controller cause remains open, as in the September 9 incident. The current account cannot read
platform controller or node logs.

The later external notifications match the documented credential-maintenance actions. The
watchdog saw the replay container replaced at 15:26, absent from 15:35 through 15:40, and then
processing its accumulated backlog. The rotation procedure deliberately stopped replay while
the raw archive stayed active. These checks reported real maintenance effects.

The initial SSH route failed. Binding SSH to the existing VPN address `192.168.2.6` restored
access. Three local watchdog observations at 16:36, 16:37, and 16:38 passed every check. The
latest application receipt was 6.3 seconds old, four deliveries remained with an oldest age of
30 seconds, and no deliveries were blocked. The cluster accepted each heartbeat with HTTP 204.
No further Mac restart or alert suppression was needed. See the
[credential-maintenance record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/99e5d44bef810ee113c160c21c763a877e1b69a5/sensors/chirpstack/credential-transport-review-2026-09-09.md).

## Dagster run waiting for a lost step

Run `c0bd3ada-f4cd-4389-b6d5-7c548b9aa820` reached its 12-hour Job deadline at 16:01:30. Its
`operator_review_table_job` had one unfinished glasses-photo extraction step. The first worker
recorded `STEP_START`. A replacement worker then reported that the step was already started and
exited without running it again. No terminal step event followed. Other steps finished by about
05:48, leaving the run idle until its deadline.

The custom health adapter accepted a successful Kubernetes replacement Job without checking
Dagster's persisted step state. This left the executor waiting for an event that would never
arrive. The regression uses real Dagster event storage: a started step and successful
replacement must fail health, while a step with a persisted success remains healthy. It failed
before the change. All 14 executor and mount-recovery tests pass after the change.

The adapter now checks persisted step status when a Job succeeds. It reports an unfinished step
as unhealthy. Kubernetes retries for workers that have not started remain unchanged. Historical
Kubernetes metrics confirm one successful replacement Job. The original worker was on
`nautilus-ext-gpu01.fullerton.edu`, already excluded by the current step policy. The
replacement was on `cph-dgx-node2.humboldt.edu`. The original worker loss needs node evidence.

The cluster build published immutable image
`sha256:d4718f3e265f09d9c8635f6934a47b3033fb174078fc85ed9682f9572f957b5d`. The webserver,
daemon, and future run launcher reference that image. Both Deployments completed their
rollouts. A read-only check in the deployed webserver used the original run events and the
retained successful-Job status. It rejected the unfinished step and accepted a completed
control step from the same run. The deployed adapter matches the local Python AST.

## Validation

The initial focused check caught the changed Dagster exclusion list in its manifest contract.
The contract was updated. The 27 focused registry, Dagster manifest, and dead-man tests passed.
Server-side dry runs accepted the backup, PurpleAir, and Dagster scheduling patches. The 40
focused configuration tests also passed. The live node-review ConfigMap matches the registry.

All three PostgreSQL instances are ready. Later PurpleAir, autoscaler, and Dagster health Jobs
succeeded. Dagster returned HTTP 200 after rollout. The final live alert query contained only
memory-underutilization warnings for PostGIS and the Influx standby. PostgreSQL memory warnings
can return after the restarted Pods complete their evaluation window.

The final `direnv exec . make all` passed with
`INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin`. It passed 3,155 main Python
tests and 122 Dagster tests, plus formatting, lint, type, build, shell, JavaScript, and
manifest checks. The separate PostgreSQL runtime suite passed all 20 tests. The new incident
record also passed Markdown checks. `git diff --check` passed.

## Diagnostic commands

The `k8s/diagnostics/ihv_row_audit/` scripts reviewed workload use for these alerts. Commit
`4c176d03` holds them. NRP Prometheus keeps about one week of data. The commands below repeat
each check on recent data.

- `workload_utilization.py` compared the 1-hour use of each container in `ihv-cenic` and
  `nrp-thingsboard` with its limits. Use the `workload_limit_ratio` query set with `window=1h`
  and `resolution=1m`. For the raw 1-hour averages, use the `workload_usage` query set with
  `window=1h`. The script also read the firing IHV alerts.
- `workload_utilization_72h.py` made the same comparison over 72 hours at 5-minute steps. Use
  the `workload_limit_ratio` query set with `window=72h`.
- `high_utilization_episodes.py` found the runs at or above 70% for each container in the
  table, at 5-minute steps. Use the `limit_ratio_episodes` query set with `--since 72h` and
  `--step 5m`.
- `high_utilization_episodes_fine.py` did the same at 30-second steps. It also printed the
  average, the peak, and the minutes above 70% for the full range. Use `--step 30s`, and
  calculate those values from the saved results.

| Resource       | Namespace         | Pod                                                      | Container    |
| -------------- | ----------------- | -------------------------------------------------------- | ------------ |
| Memory         | `nrp-thingsboard` | `influxdb-standby-0`                                     | `influxdb2`  |
| CPU            | `ihv-cenic`       | `cvat-clickhouse-shard0-0`                               | `clickhouse` |
| Memory and CPU | `ihv-cenic`       | `ihv-s3-to-cephfs-nightly-manual-permissions-0908-sdz8p` | `sync`       |

```sh
namespaces='namespace=~"ihv-cenic|nrp-thingsboard"'
python -m k8s.diagnostics.prometheus_query --query-set workload_limit_ratio \
  --param "selector=$namespaces" --param window=72h --output tmp/workload-limit-ratio.json
python -m k8s.diagnostics.prometheus_query --query-set limit_ratio_episodes \
  --param 'selector=namespace="nrp-thingsboard",pod="influxdb-standby-0",container="influxdb2"' \
  --since 72h --step 5m --output tmp/influxdb-standby-episodes.json
python -m k8s.diagnostics.prometheus_query --output tmp/ihv-firing-alerts.json \
  --query "ALERTS{$namespaces,alertstate=\"firing\",team=\"ihv\"}"
```

Three scripts read other sources:

- `current_workloads.py` listed Pod phase, readiness, and owners. Use
  `kubectl get pods -o json` in each namespace.
- `compare_fields.py` compared the counts for February 1, 2026 in `telemetry.bridge_points` and
  in the InfluxDB `ihv` bucket. Run the SQL query with `psql -v org="$INFLUXDB_ORG"`, and run
  the first Flux query.
- `measurement_inventory.py` listed the InfluxDB measurements with the second Flux query.

```sql
select measurement_name, count(*) from telemetry.bridge_points
where organization = :'org' and bucket = 'ihv'
  and time >= '2026-02-01T00:00:00Z' and time < '2026-02-02T00:00:00Z'
group by measurement_name order by count(*) desc;
```

```flux
from(bucket: "ihv")
  |> range(start: 2026-02-01T00:00:00Z, stop: 2026-02-02T00:00:00Z)
  |> count()
  |> group(columns: ["_measurement", "_field"])
  |> sum()
```

```flux
import "influxdata/influxdb/schema"

schema.measurements(bucket: "ihv", start: 2026-01-22T00:00:00Z)
```

The bounded reverse repair in
[the InfluxDB runtime](../../../sensors/influxdb/runtime/README.md#bounded-reverse-repair) now
compares bucket row counts on each pass.

The `k8s/diagnostics/alerts/` scripts made the final checks in the Validation section. Commit
`4c176d03` holds them.

- `verify-cluster.py` compared the live affinity with the manifest for the PurpleAir Deployment
  and three CronJobs: `thingsboard-native-postgres-backup`, `map-dagster-run-pod-health`, and
  `cvat-import-worker-autoscaler`. Use `kubectl diff -f` with each manifest:
  `sensors/purpleair/k8s/purpleair-sync.yaml`, `sensors/thingsboard/k8s/native/07-backup.yaml`,
  `ingestion/deploy/dagster/k8s/dagster.yaml`, and
  `vision/k8s/cvat-import-worker-autoscaler.yaml`. The script also confirmed three ready
  PostgreSQL instances with a CPU request and limit of `1000m`. It also confirmed that Job
  `nodeodm-a5789c77` was suspended, and it read the firing IHV alerts with the `ALERTS` query
  above.
- `mac-watchdog-evidence.py` read `/Users/ihv/Library/Logs/ihv/chirpstack-archive-watchdog.log`
  on the Mac Studio, over the SSH route in the Archive watchdog section. Each log line is one
  JSON observation with `observed_at`, `healthy`, and `checks`. The script printed the failed
  checks from 15:20 to 15:59 UTC and the last three observations, with each URL removed.
