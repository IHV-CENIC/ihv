# ThingsBoard and InfluxDB Reliability Alerts

`thingsboard-influxdb-alerts.yaml` is the live Prometheus monitoring contract for the
`nrp-thingsboard` namespace. It covers the production Docker-in-Docker ThingsBoard Pod, the
native replacement, the TimescaleDB bridge, and both InfluxDB replicas. Reconcile it with:

```bash
make thingsboard-influxdb-monitoring-reconcile
```

The two InfluxDB ServiceMonitors retain only the HTTP request and storage-compaction metrics
needed by these rules. The standby has a dedicated metrics-only Service; it does not alter the
existing read Service or database routing.

| Alert                                  | Severity | Condition                                                         |
| -------------------------------------- | -------- | ----------------------------------------------------------------- |
| `IHVWorkloadMemoryWarning`             | warning  | working set is 70-85% of the container memory limit for 5 minutes |
| `IHVWorkloadMemoryCritical`            | critical | working set is at least 85% of the memory limit for 2 minutes     |
| `IHVWorkloadOOMKilled`                 | critical | an OOM-killed termination was observed in the last 15 minutes     |
| `IHVWorkloadEvicted`                   | critical | an eviction was observed in the last 15 minutes                   |
| `IHVWorkloadRestarted`                 | warning  | any container restart was observed in the last 10 minutes         |
| `IHVInfluxDBMetricsMissing`            | critical | neither InfluxDB metrics target exists for 5 minutes              |
| `IHVInfluxDBMetricsScrapeDown`         | critical | an InfluxDB target is unreadable for 2 minutes                    |
| `IHVInfluxDBQueryErrorsWarning`        | warning  | 1-2 query HTTP 5xx responses in 5 minutes                         |
| `IHVInfluxDBQueryErrorsCritical`       | critical | at least 3 query HTTP 5xx responses in 5 minutes                  |
| `IHVInfluxDBCompactionQueueBacklogged` | warning  | 1-19 compactions remain queued for 15 minutes                     |
| `IHVInfluxDBCompactionQueueCritical`   | critical | at least 20 compactions remain queued for 5 minutes               |

The `prometheus: k8s` and `role: alert-rules` labels are required by the Nautilus central
Prometheus selectors. Prometheus forwards firing rules to the cluster's replicated
Alertmanager. Receiver configuration is cluster-owned: the namespace can create
`PrometheusRule` and `ServiceMonitor` objects but cannot create `AlertmanagerConfig` objects.
The current central configuration sends critical alerts to Matrix and discards unmatched
warnings, so it is not the email-delivery owner.

`prometheus-email-bridge.yaml` closes that notification gap with a one-minute, 25-millicore,
64-MiB Guaranteed-QoS CronJob on the repository-standard, digest-pinned Python 3.14 slim
runtime. It selects firing `IHV*` alert series labeled for the `nrp-thingsboard` namespace and
`ihv` team, then invokes the repository's existing `scripts.send_k8s_failure_alert` harness.
Each alert series gets independent transition state on the stable CronJob annotation, so
repeated evaluations do not resend email and resolved series send recovery mail. A Prometheus
API outage is itself sent through the same path without falsely resolving the last known
alerts. After that outage transition is delivered and persisted, the poll completes rather than
creating a failed Kubernetes Job every minute; sender or state-persistence errors still fail
the Job. Its 120-second active deadline leaves startup and state-update headroom beyond the
bounded 20-second Prometheus read and 30-second SMTP operation.
`scripts.prometheus_alert_contract` owns pure series identity, filtering, prior-state
selection, and operator reasons; the bridge retains API/SMTP/state orchestration and CLI
behavior.

The reconciler stages only the shared alert-harness Python modules and copies the existing
`ihv-cenic/jhub-hub-restart-email` SMTP configuration into the namespace-scoped
`ihv-prometheus-email-smtp` Secret without printing credential values. Reconcile credential
rotations and all monitoring resources together with:

```bash
make thingsboard-influxdb-monitoring-reconcile
```

## Mac Studio archive dead-man

`chirpstack-archive-deadman.yaml` adds an external liveness owner for the Mac Studio's
minute-level archive watchdog. The Mac posts through the public authenticated sensor-ingestion
heartbeat endpoint after each local observation; the endpoint persists the event in PostgreSQL
and reports its age using the database receive clock. The cluster CronJob reads that persisted
status through the sensor-ingestion ClusterIP every minute, retries transient transport
failures three times, and fails closed when all reads fail or the heartbeat is older than 180
seconds.

The dead-man uses the shared SMTP sender, recovery mail, and Kubernetes-annotation
deduplication but has its own ServiceAccount and state Role, limited to `get` and `patch` on
`ihv-chirpstack-archive-deadman`. Reconciliation copies only `SENSOR_INGESTION_TOKEN` from the
source runtime Secret into `ihv-chirpstack-archive-deadman-token`; it does not duplicate the
source Secret's unrelated values. `concurrencyPolicy: Forbid` prevents overlapping minute runs,
and the 120-second active deadline accommodates a cold image pull, three 10-second HTTP
attempts, and bounded SMTP operations.

Healthy steady state is an unsuspended minute schedule, a recent successful Job, annotation
state `ok`, and `ageSeconds <= 180`. An endpoint/API/database failure intentionally produces
the same external alarm as a missing Mac heartbeat because neither condition permits
independent proof that the Mac watchdog is alive.

Send a clearly labeled intentional failure/recovery pair through the live SMTP path with:

```bash
make thingsboard-influxdb-monitoring-email-test
```

Use the public Prometheus API to verify discovery and evaluation without changing workloads:

```bash
curl -fsSG https://prometheus.nrp-nautilus.io/api/v1/query \
  --data-urlencode 'query=up{namespace="nrp-thingsboard",service=~"(nrp-thingsboard-influxdb-influxdb2|ihv-influxdb-standby-metrics)"}'
curl -fsS 'https://prometheus.nrp-nautilus.io/api/v1/rules?type=alert'
```

Healthy steady state is two InfluxDB targets with `up == 1`, both rule groups reporting
`health: ok`, no firing IHV alerts, a zero query-error increase, zero queued compactions, and a
successful `ihv-prometheus-alert-email` CronJob run each minute.
