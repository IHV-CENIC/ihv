# Kubernetes diagnostics

Run each command from the repository root. Each Prometheus command writes one JSON report to
the path that we give, or to standard output for `--output -`. It checks for an API success
response before it writes the report. Help and option errors do not contact Prometheus. Before
we write a read script in `tmp/`, we look for its tool in
[Cluster reads](../README.md#cluster-reads).

## Prometheus queries

Run one read-only query, and print one line for each series:

```sh
python -m k8s.diagnostics.prometheus_query \
  --query 'up{namespace="nrp-thingsboard"}' --output - --format table
```

A table line gives the metric name, the sorted labels, and the value. For a range query, it
gives the sample count, the last value, and the largest number of each series. Without
`--format table`, the report is the JSON response. Keep a report as evidence with an output
path in the task folder, such as `--output tmp/tasks/<area>/<task>/up.json`.

For a range query, give `--since` with a duration such as `24h`, or give both `--start` and
`--end`. Each time is a Unix timestamp or an RFC 3339 timestamp. Use `--step` for the
resolution, in seconds or as a duration such as `1m30s`. Use `--time` to evaluate an instant
query at an earlier time. Use `--url` for another Prometheus server and `--timeout` for the
HTTP timeout in seconds. NRP Prometheus keeps about one week of data, so a time more than one
week ago returns no series.

## Query sets

A query set is a TOML file in [query_sets/](query_sets/) that names a group of PromQL
expressions. Its placeholders, such as `$selector`, take values from `--param NAME=VALUE`. The
`[parameters]` table of the file gives defaults. Use one literal namespace name for
`$namespace`. The optional `[fragments]` table names reusable PromQL expressions. The command
inserts each referenced fragment once before it fills parameters. Fragments can refer to
parameters only. An unknown or missing parameter stops the command before any request.

| Query set               | Measures                                                                        | Parameters and defaults                                       |
| ----------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `container_memory`      | Memory, file cache, CPU, disk I/O, and memory pressure                          | `selector`                                                    |
| `pod_memory_policy`     | Pod RSS as a fraction of requested memory above 2 GiB                           | `namespace`                                                   |
| `workload_usage`        | Average and peak CPU and memory of each container                               | `selector`, `window=72h`, `resolution=1m`                     |
| `workload_limit_ratio`  | Use against the CPU and memory limits of each container                         | `selector`, `window=1h`, `resolution=5m`, `threshold=0.70`    |
| `limit_ratio_episodes`  | Each run at or above 70% of the limits, for a range query                       | `selector`                                                    |
| `gpu_allocation`        | GPU limits now and in a window, and the average GPU use                         | `selector`, `window=72h`                                      |
| `pod_placement`         | The node and UID of each Pod                                                    | `selector`, `window=2h`                                       |
| `pod_utilization_rules` | Series counts of the pod utilization recording rules, and pending IHVPod alerts | None                                                          |
| `ihv_firing_alerts`     | Our firing and pending alerts, and IHV alerts that fire in other namespaces     | `namespaces=ihv-cenic\|nrp-thingsboard`                       |
| `container_restarts`    | Containers that restarted in a window, with the reason of their last end        | `namespaces=ihv-cenic\|nrp-thingsboard`, `window=24h`         |
| `job_pods`              | The Pods, waiting reasons, and outcomes of the Jobs whose names match `jobs`    | `jobs`, `namespace=ihv-cenic`, `window=6h`                    |
| `node_state`            | The readiness, taints, Pod counts, and image pull time of one node              | `node`, `namespaces=ihv-cenic\|nrp-thingsboard`, `window=24h` |

A `selector` is a list of label matchers, for example
`namespace="nrp-thingsboard",pod="influxdb-standby-0",container="influxdb2"`. The report holds
the parameters, each filled expression, and each result.

```sh
python -m k8s.diagnostics.prometheus_query --query-set limit_ratio_episodes \
  --param 'selector=namespace="nrp-thingsboard",pod="influxdb-standby-0",container="influxdb2"' \
  --since 72h --step 5m --output tmp/tasks/<area>/<task>/influx-standby-episodes.json
```

## Check memory use against NRP policy

Run one on-demand query for each approved namespace. Choose a window that covers the workload.

```sh
python -m k8s.diagnostics.prometheus_query --query-set pod_memory_policy \
  --param namespace=ihv-cenic --since 6h --step 5m --output -
```

Compare each `rss_request_ratio` sample with the
[NRP policy](https://nrp.ai/documentation/userdocs/start/policies/) range of 0.20 to 1.50.
Check the portal for violations in the same window. Use
[resident set size (RSS)](https://nrp.ai/documentation/userdocs/running/monitoring/) for this
check. Keep total memory with file cache for sizing and working set for pressure near the
limit.

The query matches regular containers and running native sidecars by Pod UID and container name.
It takes the maximum of duplicate scrapes per container before it divides total RSS by total
requested bytes. It skips terminating Pods and requests of 2 GiB or less. Check the result
against the running Pod inventory by namespace, name, UID and time. An absent sample for an
eligible Pod means unknown coverage. Check for missing RSS, missing or zero requests and
overlapping Pod UIDs. Verify replacements separately because the RSS series can lack a UID.

## Read one replica

The public URL can answer from either Prometheus replica. To compare the replicas, send the
request from a Pod in the cluster with `--via-pod NAMESPACE/POD[:CONTAINER]`. POD can also be a
name that `kubectl exec` takes, such as `deploy/map-sensor-ingestion`. The Pod needs `python3`,
and runs a short program of the standard library. The request goes to the in-cluster URL of one
replica:

```sh
python -m k8s.diagnostics.prometheus_query --query-set ihv_firing_alerts \
  --url http://prometheus-k8s-0.prometheus-operated.monitoring.svc:9090 \
  --via-pod ihv-cenic/deploy/map-sensor-ingestion:api --output - --format table
```

Give replica 1 with `prometheus-k8s-1`. The exec only reads, so keep to small queries in a
service Pod. `prometheus_rule_health` takes the same option.

## Rule health

After a PrometheusRule change, check its rule groups:

```sh
python -m k8s.diagnostics.prometheus_rule_health \
  --group ihv-pod-resource-utilization --output tmp/rule-health.json
```

The command exits 1 when a named group is missing, or when one of its rules reports an error.

The [incident records](../monitoring/incidents/) name each retired incident script. For each
read-only check, they also give the command or query that repeats it.

## Memory audit

`prometheus_memory_audit.sh` samples the cgroup memory of named Pods with `kubectl exec`. Use
it to compare a Prometheus memory alert with the values in the Pod. Each row gives the current
memory, the limit, the inactive file cache, the working set, and the memory events. Each Pod
must have a memory limit. The script reads the default container of each Pod. This example
repeats the first audit, of the ThingsBoard PostgreSQL and Kafka Pods. Labels select the Pods,
because PostgreSQL instance names change:

```sh
SAMPLE_COUNT=4 SAMPLE_INTERVAL_SECONDS=15 k8s/diagnostics/prometheus_memory_audit.sh nrp-thingsboard \
  $(kubectl -n nrp-thingsboard get pods -o name -l cnpg.io/cluster=thingsboard-native-postgres) \
  $(kubectl -n nrp-thingsboard get pods -o name -l app=thingsboard-native-kafka) \
  > tmp/memory-audit.tsv
```

## CronJob alert commands

The `cron_alerts/` commands accept explicit job names and report paths. Some of them create
Jobs. Run each command with `--help` to list its required inputs. Store reports under `tmp/`.

- `probe.py` renders a Ceph and DNS probe from a CronJob JSON snapshot.
- `runtime-smoke.py` renders a runtime smoke job from that fresh probe JSON.
- `retry.py` reads the current CronJob and checks its runtime image. Use `--lease` to require
  an expired lease before a retry. The command also rejects an active CronJob.
- `verify-recovery.py` reads mirror completion, lease removal, and alert recovery state. Supply
  each exact bridge resource name with `--alert-resource`. Namespace and name must match.
- `check-cached-login.py` checks cached OIDC access and removes its private temporary
  kubeconfig.

Probe, smoke, and retry commands write JSON by default. Add `--apply` to create the rendered
job. A retry preview reads the cluster. Review its inputs and current state before applying it.
Use `k8s/jobs/check_job.sh JOB NAMESPACE --wait` for status polling and log tails. Use
`python -m k8s.jobs.follow_job --job JOB --out DIR` to keep the logs and events of a Job after
NRP deletes its Pods.

On Linux, use `cron_alerts/read-transfer-files.sh PID [path-prefix]` to inspect open data
files. The default prefix is `/data/`. This command reads descriptor metadata, not file
contents.
