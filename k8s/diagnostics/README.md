# Kubernetes diagnostics

Run each command from the repository root. Each Prometheus command writes one JSON report to
the path that you give. It checks for an API success response before it writes the report. Help
and option errors do not contact Prometheus.

## Prometheus queries

Run one read-only query:

```sh
python -m k8s.diagnostics.prometheus_query \
  --query 'up{namespace="nrp-thingsboard"}' \
  --output tmp/prometheus-up.json
```

For a range query, give `--since` with a duration such as `24h`, or give both `--start` and
`--end`. Each time is a Unix timestamp or an RFC 3339 timestamp. Use `--step` for the
resolution, in seconds or as a duration such as `1m30s`. Use `--time` to evaluate an instant
query at an earlier time. Use `--url` for another Prometheus server and `--timeout` for the
HTTP timeout in seconds. NRP Prometheus keeps about one week of data, so a time more than one
week ago returns no series.

## Query sets

A query set is a TOML file in [query_sets/](query_sets/) that names a group of PromQL
expressions. Its placeholders, such as `$selector`, take values from `--param NAME=VALUE`. The
`[parameters]` table of the file gives defaults. The command stops before it contacts
Prometheus when a placeholder has no value, or when a value names no placeholder.

| Query set               | Measures                                                                        | Parameters and defaults                                    |
| ----------------------- | ------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| `container_memory`      | Memory, file cache, CPU, disk I/O, and memory pressure                          | `selector`                                                 |
| `workload_usage`        | Average and peak CPU and memory of each container                               | `selector`, `window=72h`, `resolution=1m`                  |
| `workload_limit_ratio`  | Use against the CPU and memory limits of each container                         | `selector`, `window=1h`, `resolution=5m`, `threshold=0.70` |
| `limit_ratio_episodes`  | Each run at or above 70% of the limits, for a range query                       | `selector`                                                 |
| `gpu_allocation`        | GPU limits now and in a window, and the average GPU use                         | `selector`, `window=72h`                                   |
| `pod_placement`         | The node and UID of each Pod                                                    | `selector`, `window=2h`                                    |
| `pod_utilization_rules` | Series counts of the pod utilization recording rules, and pending IHVPod alerts | None                                                       |

A `selector` is a list of label matchers, for example
`namespace="nrp-thingsboard",pod="influxdb-standby-0",container="influxdb2"`. The report holds
the parameters, each filled expression, and each result.

```sh
python -m k8s.diagnostics.prometheus_query --query-set limit_ratio_episodes \
  --param 'selector=namespace="nrp-thingsboard",pod="influxdb-standby-0",container="influxdb2"' \
  --since 72h --step 5m --output tmp/influx-standby-episodes.json
```

## Rule health

After a PrometheusRule change, check its rule groups:

```sh
python -m k8s.diagnostics.prometheus_rule_health \
  --group ihv-pod-resource-utilization --output tmp/rule-health.json
```

The command exits 1 when a named group is missing, or when one of its rules reports an error.

The [incident records](../monitoring/incidents/) name each retired incident script and the
command or query that repeats its check.

## Other scripts

Other retained scripts preserve specialized incident procedures. Some contain fixed inputs or
change live resources. Review the script and its inputs before running it.

The `cron_alerts/` commands accept explicit job names and report paths. Run each command with
`--help` to list its required inputs. Store reports under `tmp/`.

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
Use `k8s/jobs/check_job.sh JOB NAMESPACE --wait` for status polling and log tails.

On Linux, use `cron_alerts/read-transfer-files.sh PID [path-prefix]` to inspect open data
files. The default prefix is `/data/`. This command reads descriptor metadata, not file
contents.

The retained `namespace_cleanup/` scripts use `CleanupJournal` for resource snapshots and
ordered action reports. Resource selection checks ownership, active pods, replicas, and
volume-retention rules. The journal saves a snapshot and sets mode `0600` before it requests
deletion with the observed UID and resource version. It records success only after the request
returns. Failed requests retain the snapshot without adding a success event.

The journal uses the existing output directory and JSON format. The remaining-cleanup script
loads prior actions before it creates the journal; the initial-cleanup script starts an empty
list. Service-patch actions share the same ordered log.

Both cleanup scripts call `resource_selection.cleanup_remaining_resources` for orphaned viewer
services, the NodeODM service repair, and retired ThingsBoard resources. The initial script
first handles its fixed pod and suspended-job list. The resumed script rereads each selected
viewer service before checking its guards. The shared function retains that choice and the
original sequence of reads, guards, snapshots, changes, and log entries.
