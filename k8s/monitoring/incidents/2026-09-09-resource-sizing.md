# Resource sizing on 2026-09-09

## Evidence and scope

Review the preceding 72 hours in the public Nautilus Prometheus service. CPU is the five-minute
rate of container CPU seconds. Memory working set excludes inactive file cache. Total memory
includes that cache. Sample the range at one-minute intervals for the sizing table. Peaks are
sampled peaks, not guarantees about future demand. Pod replacements divide each service history
into shorter series.

Apply our thresholds: CPU and RAM use above 20%, and GPU use above 40%. We exempt allocations
at or below 1 CPU and 2 GB RAM. These are minimum use thresholds. A larger allocation lowers
the use fraction for the same work.

## Changes

Requests and limits are equal at the new allocations below. Memory uses binary GiB units.

| Workload           | Previous request / limit    | New request and limit | Evidence                                         |
| ------------------ | --------------------------- | --------------------- | ------------------------------------------------ |
| JupyterHub hub CPU | 2 / 2 CPU                   | 1 CPU                 | Peak 0.039 CPU                                   |
| JupyterHub proxy   | 6 / 6 CPU and 10 / 10 GiB   | 1 CPU and 1 GiB       | Peak 0.002 CPU and 0.108 GiB total memory        |
| Qdrant             | 2.5 / 3 CPU and 8 / 9.6 GiB | 1 CPU and 2 GiB       | Peak about 0.001 CPU and 0.148 GiB total memory  |
| PostGIS CPU        | 2 / 2 CPU                   | 1 CPU                 | Peak 0.294 CPU                                   |
| TimescaleDB CPU    | 2 / 4 CPU                   | 1 CPU                 | Peak 0.284 CPU                                   |
| Influx standby RAM | 2.344 / 2.344 GiB           | 3 GiB                 | Average 0.740 GiB and working-set peak 1.802 GiB |
| S3 mirror sync     | 0.5 / 0.6 CPU and 2 / 2 GiB | 1 CPU and 3 GiB       | Recovery peak: 0.617 CPU, 1.922 GiB working set  |

Keep PostGIS at 4 GiB RAM. Its total memory peaked at 3.163 GiB, although its working-set
average was only 0.169 GiB. Keep TimescaleDB at the newly increased 16 GiB RAM. Its historical
replay and cache have not reached a steady state. Do not shrink these caches to improve the
reported use fraction.

At unchanged demand, the standby would average about 24.7% RAM use. The manual S3 recovery run
would average about 21.9%. Normal S3 runs were smaller, so the recovery-run projection does not
establish compliance for every scheduled run. It leaves room for peaks.

The JupyterHub hub manages servers and the proxy routes connections. Spawned notebook servers
have separate pods and allocations. This change preserves their resource profiles.

## Limits and follow-up

This change does not establish continuous compliance across the cluster. PostGIS and
TimescaleDB still have low working-set averages. Retain their memory for cache performance and
reassess steady demand. Short sorter and backup jobs need measurements during representative
work.

GPU samples reported zero use for short reference-ingest jobs. The latest job completed
successfully in four seconds and holds no running GPU allocation. These samples do not measure
a representative embedding run. Retain the one-GPU job configuration until that run is
measured.

Five running pods had no usable resource samples in the review window. These were the Nuclio
controller, Nuclio dashboard, CVAT serverless gateway, map field-capture API, and ZooKeeper
replica 2. They were on `v100-cc-star-01.noc.ucsb.edu`, whose kubelet metrics endpoint was
unreachable. Do not infer zero use from these missing samples.

Source allocations remain in the workload YAML and JupyterHub Helm values. Apply only resource
fields to live workloads. Update the JupyterHub release with its existing values and resource
overrides. Update TimescaleDB through its Zalando PostgreSQL resource. The S3 change affects
future jobs and it does not change completed jobs.

## Restart effect on the archive check

The PostGIS restart interrupted the heartbeat API. Ingestion API logs show refused database
connections and failed readiness checks. The dead-man job
`ihv-chirpstack-archive-deadman-29816304` then failed at 18:24:39 UTC with a refused HTTP
connection. This was an indirect effect of the resource change, not proof of a stopped Mac
Studio watchdog.

PostGIS recovered, and the ingestion API passed a direct readiness check. The next dead-man
job, `ihv-chirpstack-archive-deadman-29816305`, succeeded at 18:26:03 UTC. Future database
maintenance must account for this dependency when interpreting archive alerts.

## Volume placement

The standby moved to `bw6600-02.ts.fresnostate.edu` during the resize. Its Ceph volume
attachment succeeded, but the mount timed out. Return it to its previous healthy node,
`nrp-c16.nysernet.org`, with a node selector in the resource patch. Review this temporary
constraint after the mount issue is resolved.

## Validation

The final `make all` run passed, including 3,147 main Python tests and 120 Dagster tests.
Resource ratio checks and server dry runs also passed. JupyterHub returned HTTP 200 through its
public health route. Qdrant, the ingestion API, and Influx standby passed direct HTTP health
checks. The standby completed shard loading on its previous node.

TimescaleDB became ready with requests and limits of 1 CPU and 16 GiB RAM. Its memory cgroup
limit was 17,179,869,184 bytes. The main backfill checkpoint advanced after the restart at
18:38:14 UTC. The archive dead-man continued to complete successful checks after recovery. The
S3 sync resource change is ready for the next scheduled job; no extra data sync was started.

## Diagnostic commands

The `k8s/diagnostics/ihv_rightsize/` and `ihv_util_alerts/` scripts collected this evidence.
Commit `4c176d03` holds them. NRP Prometheus keeps about one week of data. The commands below
repeat each check on recent data.

- `absolute.py` read the 72-hour average and peak of CPU, working set, and total memory for the
  Pods in the selector below. Use the `workload_usage` query set. Its defaults are the 72-hour
  window and one-minute samples.
- `gpu.py` read the GPU limits and use in `ihv-cenic` and `nrp-thingsboard`. Use the
  `gpu_allocation` query set.
- `placement.py` read the node of `influxdb-standby-0` and the `hub-` Pods. Use the
  `pod_placement` query set.
- `verify_live.py` checked the `ihv-pod-resource-utilization` and
  `ihv-thingsboard-influxdb.resources` rule groups and their recording rules. Use
  `prometheus_rule_health.py` with both groups and the `pod_utilization_rules` query set.

```sh
pods='hub-.*|proxy-.*|qdrant-0|map-postgis-0|thingsboard-timescaledb-0|influxdb-standby-0|ihv-s3-to-cephfs-nightly.*'
python -m k8s.diagnostics.prometheus_query --query-set workload_usage \
  --param "selector=namespace=~\"ihv-cenic|nrp-thingsboard\",pod=~\"$pods\"" \
  --output tmp/rightsize-usage.json
python -m k8s.diagnostics.prometheus_query --query-set gpu_allocation \
  --param 'selector=namespace=~"ihv-cenic|nrp-thingsboard"' --output tmp/rightsize-gpu.json
python -m k8s.diagnostics.prometheus_query --query-set pod_placement \
  --param 'selector=namespace=~"ihv-cenic|nrp-thingsboard",pod=~"influxdb-standby-0|hub-.*"' \
  --output tmp/rightsize-placement.json
python -m k8s.diagnostics.prometheus_rule_health --output tmp/rightsize-rules.json \
  --group ihv-pod-resource-utilization --group ihv-thingsboard-influxdb.resources
python -m k8s.diagnostics.prometheus_query --query-set pod_utilization_rules \
  --output tmp/rightsize-recording-rules.json
```

Three scripts read other sources:

- `inventory.py` listed the resource fields of each controller in `ihv-cenic` and
  `nrp-thingsboard`. Use `kubectl get deployment,statefulset,cronjob -o json` in each
  namespace.
- `health.py` made direct HTTP checks from a Pod in the cluster. It read
  `http://qdrant.ihv-cenic.svc.cluster.local:6333/readyz`,
  `http://map-sensor-ingestion.ihv-cenic.svc.cluster.local:8080/readyz`, and
  `http://influxdb-standby.nrp-thingsboard.svc.cluster.local:80/health`.
- `database_health.py` confirmed that the backfill checkpoint advanced. It ran this query:

```sql
select bucket, watermark, advanced_at from telemetry.bridge_targets order by bucket;
```
