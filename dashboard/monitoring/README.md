# IHV Prometheus Reliability Alerts

`thingsboard-influxdb-alerts.yaml` is the live Prometheus monitoring contract for the
`nrp-thingsboard` namespace. It covers the production Docker-in-Docker ThingsBoard Pod, the
native replacement, the TimescaleDB bridge, and both InfluxDB replicas. Reconcile it with:

```bash
make thingsboard-influxdb-monitoring-reconcile
```

The two InfluxDB ServiceMonitors retain only the HTTP request and storage-compaction metrics
needed by these rules. The standby has a dedicated metrics-only Service; it does not alter the
existing read Service or database routing.

`ihv-cronjob-alerts.yaml` adds schedule-aware last-success, latest-run-failure, near-deadline,
and CephFS capacity rules for the maintained `ihv-cenic` and `nrp-thingsboard` workloads. The
complete legacy-to-Prometheus mapping and response windows are in
[MONITOR_COVERAGE.md](MONITOR_COVERAGE.md).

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
runtime. Its instant PromQL query requests only firing `IHV*` series labeled for the
`nrp-thingsboard` or `ihv-cenic` namespace and `ihv` team instead of downloading the
cluster-wide active-alert feed. Alerts labeled for `cronjob=ihv-prometheus-alert-email` are
excluded because the external Mac Studio monitor and central Alertmanager own the bridge's
failure domain; the bridge cannot reliably report itself. Transient `IHVCronJobRunNearDeadline`
diagnostics also remain queryable in Prometheus without generating email; actual latest-run
failures and stale last-success signals retain delivery. When the query finds a firing series,
a separately scoped rule read preserves its operator-authored summary and description. The
bridge then invokes the repository's existing `scripts.send_k8s_failure_alert` harness.
Firing-series records use the sender-owned temporary formatted-JSON attachment lifecycle;
plain-text query-outage diagnostics and all bridge-specific state policy remain local.

Each alert series gets independent transition state on the stable CronJob annotation, so
repeated evaluations bypass the sender and do not rewrite state or resend email. A resolved
series must be absent from three consecutive successful polls before the bridge sends recovery
mail, preventing one incomplete Prometheus instant-vector response from producing a
recovery/failure mail loop. A query poll uses three attempts with a ten-second request deadline
and two-second delays. An outage transition requires three consecutive failed scheduled polls;
an isolated failure is persisted and cleared by the next successful poll without sending
failure or recovery mail. A confirmed query outage is sent through the same path without
falsely resolving the last known alerts, and the poll completes rather than creating a failed
Kubernetes Job every minute. Before SMTP, the sender writes a uniquely identified `prepared`
delivery to the authenticated sensor-ingestion PostgreSQL event archive. After SMTP accepts the
message, that same record becomes `smtp-accepted`; an accepted-record outbox remains in the
transition store until the archive confirms the update. Audit, sender, or state-persistence
errors still fail the Job. Its 360-second active deadline covers the observed 285-second
remote-node Job completion plus bounded query, state, audit, and SMTP operations; the
independent 420-second last-success rule remains the authoritative outage signal. Near-deadline
alerts aggregate by CronJob rather than ephemeral Job name, and the bridge is omitted from that
warning because its external freshness owner already covers a stalled run.
`scripts.prometheus_alert_query` owns scoped query/rule transport, parsing, enrichment, and
retry policy; `scripts.prometheus_alert_contract` owns pure series identity, filtering,
prior-state selection, and operator reasons; the bridge retains SMTP, consecutive-failure
state, outage, and CLI orchestration.

The run-failure warning compares the newest terminally failed Job start with the CronJob's last
successful timestamp and waits two minutes before firing. The last-success recording retains
five minutes of observed kube-state-metrics samples, so a short scrape gap does not erase a
recent success or manufacture a stale or run-failure transition. Active retries are not
terminal, and a Job that completes after one or more failed Pods is excluded because the
recording rule requires Kubernetes' terminal `Failed=True` Job condition rather than a nonzero
failed-Pod count. A later successful run therefore clears an isolated node failure immediately
instead of leaving a warning active for 30 minutes. The alert compares the last five minutes of
the terminal-failure recording so a brief kube-state-metrics scrape gap cannot reset the
two-minute pending interval and rearm an email for one unchanged failed Job. The bridge,
dead-man, and Dagster run-pod checker also exclude `k8s-chase-ci-05.calit2.optiputer.net`, the
two Great Plains Cisco nodes, `gpn-fiona-mizzou-7.rnet.missouri.edu`,
`pas.pitt.net.internet2.edu`, `hcc-chase-shor-c4705.unl.edu`, both HSRN Nautilus nodes, both
CSUB backup nodes, both observed `k8s-3090-01` sites, and `ry-gpu-15`/`ry-gpu-16` at SDSC,
whose observed containerd, ConfigMap cache, Calico, image-pull, startup, or terminal-phase
failures have prevented these small monitoring Jobs from completing. The CVAT autoscaler shares
the incident-supported exclusions. The InfluxDB watchdog runs at minutes 7 and 37 so the
quarter-hour metadata snapshot has time to write its verification marker before the watchdog
evaluates the newest directory.

## Alert delivery audit

The Prometheus email bridge and independent Mac monitor require the same authenticated audit
path. Every attempted message has a UUID that is also its email `Message-ID`. The durable
`chirpstack.events` row stores timestamps, transition identity, failure/recovery kind, subject,
sender, and recipient, but not SMTP credentials or the email body. `deliveryStatus=prepared`
means the audit intent was durable before the SMTP call; `smtp-accepted` means the SMTP server
accepted the message. The shared sender refuses SMTP delivery if this audit path is not
configured. Query newest-first JSON Lines without exposing database credentials:

```bash
dashboard/monitoring/query_alert_delivery_audit.sh \
  --since 2026-08-29T00:00:00Z \
  --limit 100
```

The audit starts when these notification owners are deployed. Older Prometheus `ALERTS` time
series remain available for incident reconstruction, but they cannot prove that SMTP accepted a
historical message sent before the audit contract existed.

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

The dead-man retains shared transition state and diagnostic rendering but suppresses its direct
SMTP path during migration. It attaches heartbeat evidence through the sender-owned temporary
formatted-JSON lifecycle, so the CronJob retains no separate diagnostic-file implementation.
Its ServiceAccount and state Role remain limited to `get` and `patch` on
`ihv-chirpstack-archive-deadman`. Reconciliation copies only `SENSOR_INGESTION_TOKEN` from the
source runtime Secret into `ihv-chirpstack-archive-deadman-token`; it does not duplicate the
source Secret's unrelated values. `concurrencyPolicy: Allow` lets each independent minute
observation finish without killing it when the next schedule arrives; the operation's
transition state keeps overlapping repeated observations idempotent. A 300-second active
deadline gives a scheduled pod time to start on the distributed cluster while bounding slow or
stranded runs. The independent 180-second last-success alert remains the authoritative outage
threshold, so the extra Job-runtime headroom does not delay detection. Its failed Job,
last-success age, and recovery are evaluated by `IHVChirpStackArchiveDeadmanStale`. The
dead-man uses the same unstable-node exclusions as the email bridge so one impaired kubelet
cannot suppress both monitoring paths.

The dead-man also fails when a fresh Mac heartbeat reports `healthy=false`, so its successful
run timestamp is the aggregate contract for the Mac's local Compose, receipt, backlog, disk,
Nextcloud, and nightly-upload checks. Failed-check names remain in the Job output for
diagnosis. The `nextcloud-temp-files` check is a standalone cached audit: it scans the local
unsorted tree at most every six hours and treats exact transfer chunks older than 24 hours as
candidates. A candidate is flagged as orphaned only when path, size, and nanosecond mtime
remain unchanged across two scans at least six hours apart. Sorting reports exclude those names
and do not contain this anomaly inventory. The audit defers while either the nightly S3 upload
or local external-to-NVMe bisync wrapper is active; stale `running` state from a stopped upload
is rejected when its recorded PID no longer exists.

Healthy steady state is an unsuspended minute schedule, a recent successful Job, annotation
state `ok`, and `ageSeconds <= 180`. An endpoint/API/database failure intentionally produces
the same external alarm as a missing Mac heartbeat because neither condition permits
independent proof that the Mac watchdog is alive.

Send a clearly labeled intentional failure/recovery pair through the live SMTP path with:

```bash
make thingsboard-influxdb-monitoring-email-test
```

This delivery test shares the same isolated pair owner as the Mac external cluster monitor and
local archive watchdog. It temporarily uses file-backed transition state and enables both the
intentional failure and recovery messages, then restores the command environment; production
CronJob annotations and steady-state notification policy are not modified.

## Independent external cluster monitor

`com.ihv.external-cluster-monitor` runs every minute on the Mac Studio, outside the Kubernetes
failure domain. It directly checks the public Prometheus and Alertmanager health endpoints, IHV
rule-evaluation freshness and failures, and the email bridge's Prometheus-observed last-success
age. The bridge query retains five minutes of observed last-success samples so a short
kube-state-metrics scrape gap cannot become a false external-monitor failure. It retains direct
transition-aware SMTP because Prometheus and the namespace email bridge cannot reliably report
their own total failure. A failure requires two consecutive observations and a recovery
requires three, preventing brief threshold crossings from rearming repeated failure/recovery
email pairs while preserving the 420-second bridge-freshness threshold. Deploy it with:

```bash
make ihv-external-cluster-monitor-deploy
```

Use the public Prometheus API to verify discovery and evaluation without changing workloads:

```bash
curl -fsSG https://prometheus.nrp-nautilus.io/api/v1/query \
  --data-urlencode 'query=up{namespace="nrp-thingsboard",service=~"(nrp-thingsboard-influxdb-influxdb2|ihv-influxdb-standby-metrics)"}'
curl -fsSG https://prometheus.nrp-nautilus.io/api/v1/query \
  --data-urlencode 'query=ALERTS{alertstate="firing",namespace=~"(ihv-cenic|nrp-thingsboard)",team="ihv",alertname!="IHVCronJobRunNearDeadline",alertname=~"IHV.+",cronjob!="ihv-prometheus-alert-email"}'
```

Healthy steady state is two InfluxDB targets with `up == 1`, both rule groups reporting
`health: ok`, no firing IHV alerts, a zero query-error increase, zero queued compactions, and a
successful `ihv-prometheus-alert-email` CronJob run each minute.
