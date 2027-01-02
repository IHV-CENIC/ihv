# IHV Prometheus Reliability Alerts

**[Open Prometheus](https://prometheus.nrp-nautilus.io/)** ·
[Alert coverage and response windows](MONITOR_COVERAGE.md).

`thingsboard-influxdb-alerts.yaml` is the live Prometheus monitoring contract for the
`nrp-thingsboard` namespace. It covers the production Docker-in-Docker ThingsBoard Pod, the
native replacement, the TimescaleDB bridge, and both InfluxDB replicas. Reconcile it with:

```bash
make thingsboard-influxdb-monitoring-reconcile
```

The two InfluxDB ServiceMonitors retain only the HTTP request and storage-compaction metrics
needed by these rules. The standby has a dedicated metrics-only Service. It does not alter the
existing read Service or database routing.

`ihv-cronjob-alerts.yaml` adds schedule-aware last-success, latest-run-failure, near-deadline,
and CephFS capacity rules for the maintained `ihv-cenic` and `nrp-thingsboard` workloads. The
complete legacy-to-Prometheus mapping and response windows are in
[MONITOR_COVERAGE.md](MONITOR_COVERAGE.md).

| Alert                                  | Severity | Condition                                                         |
| -------------------------------------- | -------- | ----------------------------------------------------------------- |
| `IHVWorkloadMemoryWarning`             | warning  | working set is 70-85% of the container memory limit for 5 minutes |
| `IHVWorkloadMemoryCritical`            | critical | working set is at least 85% of the memory limit for 2 minutes     |
| `IHVWorkloadOOMKilled`                 | critical | metrics show an OOM-killed termination in the last 15 minutes     |
| `IHVWorkloadEvicted`                   | critical | metrics show an eviction in the last 15 minutes                   |
| `IHVWorkloadRestarted`                 | warning  | metrics show any container restart in the last 10 minutes         |
| `IHVInfluxDBMetricsMissing`            | critical | neither InfluxDB metrics target exists for 5 minutes              |
| `IHVInfluxDBMetricsScrapeDown`         | critical | an InfluxDB target is unreadable for 2 minutes                    |
| `IHVInfluxDBQueryErrorsWarning`        | warning  | 1-2 query HTTP 5xx responses in 5 minutes                         |
| `IHVInfluxDBQueryErrorsCritical`       | critical | at least 3 query HTTP 5xx responses in 5 minutes                  |
| `IHVInfluxDBCompactionQueueBacklogged` | warning  | 1-19 compactions remain queued for 15 minutes                     |
| `IHVInfluxDBCompactionQueueCritical`   | critical | at least 20 compactions remain queued for 5 minutes               |

For `thingsboard-timescaledb-0/postgres`, the memory warning also checks the working set minus
active filesystem cache. It suppresses the warning only when that estimate is below 70%. This
keeps PostgreSQL shared memory in the estimate. A missing active-file metric retains the
original warning. The 85% critical rule and OOM rules still use their original signals. See the
[2026-09-09 incident](incidents/2026-09-09-memory-deadman.md) for the measured values.

The native ThingsBoard Kafka brokers and every CNPG `postgres` container use one estimate: the
working set minus active file cache. CNPG instance Pods are the Pods that run the
`bootstrap-controller` init container, so Spilo TimescaleDB Pods do not get it. The estimate
counts only when one cgroup supplies matching samples from every working-set scrape source.
Missing, stale, or inconsistent cache data and overlapping cgroups leave the original alerts
eligible. An estimate below 70% suppresses the warning for both, and the 85% critical alert for
CNPG only. On December 15, 2026 a CNPG replica's file cache filled 91.6% of its limit with 35
MiB RSS. The Kafka critical alert and the OOM rules keep their original signals.

Run the memory regression with `promtool` on `PATH`:

```bash
direnv exec . python -m pytest -q tests/k8s/monitoring/test_thingsboard_influxdb_monitoring.py
```

The PromQL replay test skips when `promtool` is absent. The other manifest tests still run.

The Nautilus central Prometheus selectors require the `prometheus: k8s` and `role: alert-rules`
labels. Prometheus forwards firing rules to the cluster replicated Alertmanager. Receiver
configuration is cluster-owned: the namespace can create `PrometheusRule` and `ServiceMonitor`
objects but cannot create `AlertmanagerConfig` objects. The current central configuration sends
critical alerts to Matrix and discards unmatched warnings, so it is not the email-delivery
owner.

## Suspended CronJob schedules

The generic stale-success rule excludes a schedule only when its suspension metric equals one.
A resumed schedule uses its existing last-success time and the normal alert delay. Missing
suspension metrics do not suppress an overdue schedule. Failed-run alerts and the dedicated
archive dead-man and email-bridge checks retain their existing behavior.

## Pod resource alerts

`pod-resource-alerts.yaml` monitors all running pods in `ihv-cenic` and `nrp-thingsboard`. The
shared reconcile target applies it before the memory-pressure rules. The existing email and
Slack adapter selects these alerts by team and namespace. Recovery uses the same path.

The CPU exemption is a summed pod request at or below 1 CPU. The RAM exemption is a summed pod
request at or below 2 GiB (2,147,483,648 bytes). Evaluate each resource separately. A pod can
be exempt for CPU and eligible for RAM. Any requested NVIDIA GPU is eligible. Completed pods
and pods marked for deletion do not enter these resource rules.

RAM underuse skips standby databases. A standby keeps the memory budget of the writer that it
can replace. CNPG gives each instance of a Cluster one budget, so the rule skips a Pod with
`cnpg_pg_replication_in_recovery` equal to 1. The regional TimescaleDB standbys
`thingsboard-timescaledb-east` and `thingsboard-timescaledb-pacific` must hold the West
writer's load after a promotion, so the rule skips them by StatefulSet owner.

Use 1 CPU and 2 GiB RAM as the default workload request floors. Requests below these floors
need a documented workload reason. Low observed use alone is not a reason to reduce an exempt
allocation. Keep larger requests when the workload needs them. Set limits at least as high as
requests, with additional headroom when measured bursts require it.

| Signal              | Condition                                                    | Sustained duration |
| ------------------- | ------------------------------------------------------------ | ------------------ |
| CPU underuse        | At or below 20% of the pod CPU request                       | 1 hour             |
| CPU pressure        | At or above 80% of the pod CPU limit                         | 15 minutes         |
| RAM underuse        | At or below 20% of the pod RAM request, including file cache | 6 hours            |
| RAM warning         | Container working set at 70% to below 85% of its limit       | 5 minutes          |
| RAM critical        | Container working set at or above 85% of its limit           | 2 minutes          |
| GPU underuse        | Mean device use at or below 40%                              | 1 hour             |
| GPU capacity review | Mean device use at or above 95%                              | 30 minutes         |
| Missing metrics     | Eligible pod lacks complete CPU, RAM, or GPU samples         | 30 minutes         |

The RAM warning and critical alerts now cover all pod names in both namespaces. Their pod RAM
exemption applies before the per-container pressure check. The TimescaleDB warning still
accounts for active file cache. OOM, eviction, and restart alerts retain their existing scope
and are independent of these allocation exemptions.

CPU uses a five-minute rate. RAM underuse includes cache to preserve useful database memory.
The CPU and RAM totals require samples for every regular container. GPU means require one valid
sample for each requested device. Duplicate scrapes are collapsed before aggregation. Missing
data never counts as zero use. New rules must pass their full sustained duration before they
fire. Short jobs can finish before that duration and require a separate batch review.

The CPU underuse and pressure warnings stay firing for three minutes after their conditions
stop matching. This delays recovery during brief telemetry gaps or changes across a threshold.

For underuse, compare the last 72 hours and check whether the pod does useful intermittent
work. Reduce a request only when its peaks and cache needs leave room. For pressure, inspect
workload latency, throttling, OOM events, and queue depth before increasing capacity. High GPU
use can be healthy. For missing metrics, check the kubelet or NVIDIA exporter and restore
telemetry. These alerts are sizing signals, not a guarantee of platform compliance.

### GPU startup idle time

Kubernetes binds a GPU when it schedules the Pod. Image pulls, volume mounts, and init
containers then run before the idle clock in the worker can start. The `ihv-gpu-startup` group
measures this interval from the scheduling time of the Pod. It counts only Pending Pods that
request a GPU and have no running main container.

| Alert                   | Wait after scheduling                     | Severity |
| ----------------------- | ----------------------------------------- | -------- |
| `IHVGPUPodStartSlow`    | 300 seconds to below 900 seconds          | warning  |
| `IHVGPUPodStartStalled` | 900 seconds or more, held for two minutes | critical |

The rules use 25-minute windows to bridge kube-state-metrics scrape gaps. If the exporter still
reports other Pods but not this one, the rule treats the Pod as deleted and clears. A Pod that
stays in deletion still holds its GPU, so it can still page.

The Dagster executor and the Splat COLMAP recovery release their own stalled GPU Pods at 900
seconds, before the critical alert fires. The executor deletes the Pod, and Job backoff limits
the retries. The COLMAP recovery deletes the attempt Job only when no main container of it
runs, and then submits its single retry. Both record the wait and the time until the Pod was
ready to start containers. That time includes volume mounts and sandbox setup. For a Job that
we submit by hand, delete the Pod or suspend the Job. No main container ran, so no checkpoint
is lost.

The guarded Splat trainer reads its own Pod as `splat-gpu-worker` and starts its idle clock at
scheduling. One 300-second soft and 900-second hard budget then spans the whole allocation. The
trainer logs a `gpu_startup` record with the wait and the mount delay. If the read fails, its
clock starts with Python, and the release above still limits the time before the start. When
the worker ends for any reason, the trainer logs a `gpu_allocation` record and writes it to
`gpu-allocation.json` in its work folder. The record keeps the outcome, each idle span of 60
seconds or more from scheduling, the CPU and memory figures of the container, and the peak used
GPU memory of the worker's two-second `nvidia-smi` trace. The `phase_profile` record of each
Nerfstudio command also keeps the peak bytes that the CUDA allocator held and reserved. The
COLMAP recovery records the wait of an attempt that starts after 300 seconds in its receipt.
The executor adds the GPU wait to the log line of a Pod that the mount retry replaces.

Run the real Prometheus replay with `promtool` on `PATH`:

```bash
direnv exec . python -m pytest -q tests/k8s/monitoring/test_pod_resource_alerts.py tests/k8s/monitoring/test_pod_resource_alerts_gpu_startup.py tests/k8s/monitoring/test_thingsboard_influxdb_monitoring.py
```

## Prometheus email bridge

### Severity routing and the warning digest

The bridge sends immediate messages only for alerts with `severity="critical"`. Each critical
series gets one email and one Slack post when it fires, and the same when it clears. All other
IHV alerts get no immediate message. This includes alerts without a severity label. They go to
one digest that `ihv-prometheus-alert-digest` sends at 03, 07, 11, 15, 19, and 23 o'clock
America/Los_Angeles. `k8s.monitoring.prometheus_alert_contract` holds this rule in one
constant, `IMMEDIATE_SEVERITY`.

Failure capture does not use this routing. The bridge archives failed Jobs to S3 for every
severity. Only a critical terminal Job failure enters the pending delivery queue. The bridge
drops a queued warning entry without a message.

A series that fires as critical and then fires as a warning keeps its failing record. The
bridge sends its recovery message when the series stops. It sends no immediate message for a
new warning series.

The bridge and the digest read the same scope settings once for each run, as one `AlertScope`
value from `prometheus_alert_scope`: `PROMETHEUS_ALERT_NAMESPACE`,
`PROMETHEUS_ALERT_NAMESPACES`, `PROMETHEUS_ALERT_TEAM`, and `PROMETHEUS_ALERT_STATE_OWNER`. The
last one names the bridge CronJob. That CronJob holds the bridge state, and both scoped queries
exclude its own alerts. A blank namespace list selects `nrp-thingsboard`.
`AlertScope.require_namespaces` rejects a list that names no namespace. The bridge records that
error as a query outage, and the digest run fails before it reads its state.

Before this routing, the bridge sent immediate messages for every severity. A one-time
migration cleared those warning records. On December 9, 2026, the live bridge state held the
`prometheus_alert_routing` marker of that migration. This change removes the migration code.
The marker stays in the state, and no code reads it.

`prometheus-alert-digest.yaml` runs the digest with the bridge image pins, node exclusions,
Secrets, security context, and resources. It keeps its state on its own CronJob annotation. Its
Role can read and patch only that CronJob. Each digest covers the time since the last delivered
digest, up to 24 hours:

- The window ends at the latest digest hour at or before the run.
- The window starts where the last delivered digest ended. The first run starts at the previous
  digest hour.
- A window longer than 24 hours keeps only the last 24 hours, and the message says so.
- A rerun after a delivered digest finds no open window and sends nothing.

The digest reads `max_over_time(ALERTS{...}[60s])` with `query_range` at a 60-second step. Its
selector is the bridge selector with `severity!="critical"`. It reads both Prometheus replicas.
Both must answer, and their samples join into one series. One email and one Slack post show
these values for each warning series:

- The alert name, the namespace, and the target labels. Routing labels are not shown.
- The rule summary.
- The first start and the last end, or "still firing".
- The count of firing windows. A pause of more than five minutes starts a new window.
- The total firing minutes.

Series that still fire come first. All times are Pacific. One line counts the critical alerts
that fire at run time by alert name. A failed count read prints "unknown" and does not stop the
digest.

Each digest has the subject `[WARNING][IHV][Prometheus] Alert Digest`. The first body line
gives the window end time and the series count. A digest is a warning message, so all digests
continue one email thread. See "Email threads" in
[FAILURE_LOGGING_IMPLEMENTATION.md](../FAILURE_LOGGING_IMPLEMENTATION.md#email-threads).

The Slack post gives the same facts as Slack blocks. A header gives the window end time and the
series count. A context line gives the window, the still-firing count, and the critical count.
Each alert type has one section with its summary, its alert name, and one line for each series.
A firing series has the `:red_circle:` mark, and types with a firing series come first. A post
that is longer than 50 blocks ends with the count of types that only the email lists. The
notification text of the post is the subject and the first body line.

The email goes through the audited path with the notification kind `digest`. The state records
the window end with the accepted email in one write. A failed Prometheus read or a failed email
fails the Job and keeps the state. The next run sends the same window again. A failed Slack
post prints a warning and is not retried. A window without warning alerts sends nothing and
still moves the state forward.

`FAILURE_ALERT_NOTIFICATIONS_ENABLED=0` stops the digest email and still records the window. A
blank `SLACK_WEBHOOK_URL` or `FAILURE_ALERT_WEBHOOK_URL` stops that post. The node-review probe
copies set all three, so a probe copy sends nothing. They also use a file state backend, so
they do not change the live state. `SEND_FAILURE_ALERTS=0` in the manifest stops only the
failure-logging wrapper mail, as in the bridge.

The digest CronJob has its own monitoring. `IHVCronJobRunFailed` reports a failed run in the
next digest. `IHVCronJobRunNearDeadline` covers its 600-second deadline. The critical
`IHVCronJobLastSuccessStale` rule fires after 10 hours without a success. That limit allows one
missed run and the five-hour interval on the day of a time change.

### Independent batch Jobs

`batch-job-alerts.yaml` adds Splat batch failures, missing outcomes and deadline warnings to
the existing bridge. It does not require a CronJob owner. Terminal failures remain visible
while their failed metric is present in the last 30 minutes. The bridge confirms the native
`Failed=True` condition and assigns the Kubernetes Job UID to the notification identity. It
retains each terminal failure acknowledgment across metric gaps and process restarts. Metric
absence does not send a recovery or rearm that UID. A replacement Job has a new UID and can
produce its own failure notification. Native read failures preserve existing state. An active
Job whose metrics disappear has an unknown outcome. A completed or failed Job does not also
trigger that missing-outcome alert. Complete namespace metric loss suppresses the disappearance
rule rather than classifying every Job as missing.

The `IHVBatchJobNoPod` warning waits until the Job start time is more than two minutes old. It
then requires the same state for one minute. This warning covers Jobs with positive parallelism
and zero observed Pods. It excludes suspended Jobs, terminal Jobs and Jobs with prior Pod
results. The existing collector saves Job controller events by UID, including any
`FailedCreate` response. A direct API rejection of the Job create request leaves no Job for
this warning. The submitter must retain that response.

Confirmed critical terminal failures enter a durable pending queue before delivery. A warning
terminal failure goes to the digest and does not enter the queue. SMTP rejection leaves the
event pending across missing metrics, Job deletion and bridge restarts. An accepted UID
acknowledgment removes its pending entry without rearming the failure. A crash after the
accepted acknowledgment is persisted cannot resend that UID. Pending events retain the first
confirmed failure details.

With `PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES=1`, the bridge reuses the shared Kubernetes
collector and S3 uploader. It retains the alert, Job JSON, Pod termination state, recent events
and current and previous logs under the standard `_logs/job/ihv-cenic/` prefix. The collector
runs outside the failed worker, so an OOM kill does not kill its collector. Capture uses
namespace read permissions and cannot change workloads or read Secrets. The immutable failure
package supplies the bridge and capture code in the existing image.

Job captures keep only Pods owned by the captured Job UID. Because Pod log requests use a name,
the collector checks the Pod UID before and after each set of log reads. Events go to
`events.json` in the same form as the failed-Job sweeper writes. The collector lists the
namespace Events and keeps those of the Job and its Pods. A Pod that NRP already deleted
matches by its generated name, if its Event is no older than the Job, so the Pods of an earlier
Job with the same name stay out. If a Job was deleted or its name was reused, the collector can
still archive Events for the alert's confirmed UID. A failure or disappearance alert without a
valid Job UID keeps the alert alone and records an unknown outcome. The no-Pod warning can use
the observed Job creation time to confirm the Job identity.

For the `ihv-cenic` scope, the bridge also reads native Job controller `FailedCreate` events.
It queues the event even if a Pod later starts before the no-Pod warning fires. Native event
capture continues through a Prometheus outage and stays outside the email transition state.
Each Event UID has a fixed archive path under its Job name. The queue retains the observed
event through retry and Kubernetes event expiry. The reader processes a bounded API page each
poll and resumes when the queue has space. An unavailable read keeps recent receipts. The
[local and delegated submitters](../../splat/README.md#colmap--splat-job-flow) capture
rejections that happen during Job apply.

The bridge attempts at most two captures per poll, each with a 45-second limit. It publishes a
completion marker only after all artifact uploads succeed. Failed captures retry independently
of notification delivery. Pending captures are saved before helper execution and remain queued
after their alerts expire. Retries rotate so a failed destination cannot starve later Jobs.
Confirmed terminal capture receipts stay with the Job UID across metric gaps and changes in
alert activation time. The bridge checks up to four inactive receipts per poll. It retires each
receipt after Kubernetes confirms deletion or replacement. Failed or invalid reads keep the
receipt. A replacement UID gets a separate capture. Alerts without a confirmed UID keep their
activation time as part of the capture identity. Safe API or object-store error classes and
HTTP status codes remain in retry state. A capture timeout also records the last known capture
stage. A capture failure fails the scheduled monitor run. Existing monitor-health checks retain
that failure signal. The alert details contain the archived bundle location after successful
capture.

If the Job is already absent, the bundle preserves the alert and an explicit unknown outcome.
It cannot reconstruct deleted logs or prove why the Job disappeared. Retain Jobs and
checkpoints until evidence is archived. A cleared alert does not qualify the failed
reconstruction as successful.

Recovery requires three missing-series polls and a successful scoped rule read. A firing or
pending rule blocks recovery. A failed rule read defers recovery without clearing the saved
failure status. This prevents missing query samples from creating false recovery messages.

`prometheus-email-bridge.yaml` closes that notification gap with a one-minute, one-CPU, 256-MiB
Guaranteed-QoS CronJob on the repository-standard, digest-pinned Python 3.14 slim runtime. Its
instant PromQL query does not download the cluster-wide active-alert feed. It requests only
firing `IHV*` series labeled for the `nrp-thingsboard` or `ihv-cenic` namespace and `ihv` team.

The bridge queries both named Prometheus replicas through their in-cluster Services. It keeps
an alert when either replica reports it firing. Recovery requires both scoped rule reads to
succeed and both replicas to clear the identity. A failed replica query records an outage. The
bridge can still deliver terminal Job failures from an available replica after it verifies the
native Job UID and failed condition. It also retries durable pending terminal deliveries. Query
and rule URL lists must contain matching pairs, with at most four sources. Single-source
operator overrides remain available when those lists are empty.

Replica transport labels do not change an alert's logical identity. API warnings reject a
partial response. Existing transition state and pending diagnostic captures remain intact. The
external monitor retains its public endpoint and independent failure domain. Shared scrape and
evaluator repair still belongs to the monitoring owner.

The bridge uses 256 MiB of memory and keeps its original deadlines. Native collector controls
complete in 40.9 seconds at 25 millicores and 2.8 seconds at one CPU under the same 45-second
limit. The CPU increase gives capture and notification work room without extending that limit.

The query excludes alerts labeled for `cronjob=ihv-prometheus-alert-email`. The external Mac
Studio monitor and central Alertmanager own the bridge failure domain, because the bridge
cannot reliably report itself. `IHVCronJobRunNearDeadline` is a warning, so the bridge sends no
immediate message for it, and the 4-hour digest lists it. Actual latest-run failures and stale
last-success signals retain delivery.

When the query finds a firing series, a separately scoped rule read preserves its
operator-authored summary and description. The bridge then invokes the repository existing
`k8s.alerting.send_failure_alert` harness. Firing-series records use the sender-owned temporary
formatted-JSON attachment lifecycle. Plain-text query-outage diagnostics and all
bridge-specific state policy remain local.

### Standalone data-protection Jobs

`IHVDataProtectionJobFailed` in `batch-job-alerts.yaml` reports a failed data-protection Job
that no CronJob owns. These Jobs carry the `app.kubernetes.io/part-of=ihv-data-protection`
label, but kube-state-metrics exports no Job labels in `ihv-cenic`. The rule therefore matches
Job name families: readback Jobs, `regional-s3-report-*` Jobs, and `ihv-*-seed-*` Jobs. A test
requires each labeled Job manifest in `storage/k8s` to match the selector. The IHV CronJob
alerts cover Jobs that a CronJob owns.

This alert is a warning, so it goes to the warning digest by Job name. The bridge sends no
immediate message for it. It saves no failure bundle, so save the Pod logs at once. NRP removes
finished Pods within hours. The alert clears 30 minutes after the failed Job is deleted. The
digest then shows its last end, which does not mean a repair. A Job that fails again under the
same name before that time continues the same digest series.

The daily [data-protection Job check](../../storage/README.md#check-data-protection-jobs) still
finds each labeled Job by its label, including one-off names outside these families.

### Transition and outage state

Each alert series gets independent transition state on the stable CronJob annotation. Repeated
evaluations therefore bypass the sender and do not rewrite state or resend email. A resolved
series must be absent from three consecutive successful polls before the bridge sends recovery
mail. That rule stops one incomplete Prometheus instant-vector response from producing a
recovery/failure mail loop.

A query poll uses three attempts with a ten-second request deadline and two-second delays. An
outage transition requires three consecutive failed scheduled polls. The bridge persists an
isolated failure and clears it on the next successful poll. It sends no failure or recovery
mail for that case. The bridge sends a confirmed query outage through the same path and does
not falsely resolve the last known alerts. The poll then completes rather than creating a
failed Kubernetes Job every minute.

The annotation state backend retries a throttled GET up to twice, after one and two seconds.
Each request keeps its 20-second timeout. Three rejected reads fail the Job with the original
HTTP error. Other read errors and state writes keep their single-attempt behavior. The retry
path preserves the loaded annotation and sends no notification by itself.

Before SMTP, the sender writes a uniquely identified `prepared` delivery to the authenticated
sensor-ingestion PostgreSQL event archive. After SMTP accepts the message, that same record
becomes `smtp-accepted`. An accepted-record outbox remains in the transition store until the
archive confirms the update. Audit, sender, or state-persistence errors still fail the Job.

Its 360-second active deadline covers the observed 285-second remote-node Job completion plus
bounded query, state, audit, and SMTP operations. The independent 420-second last-success rule
remains the authoritative outage signal. Near-deadline alerts aggregate by CronJob rather than
ephemeral Job name. That warning omits the bridge, because its external freshness owner already
covers a stalled run.

These owners split the bridge and the digest:

- `k8s.monitoring.prometheus_alert_scope` reads the alert scope settings once for each run as
  one `AlertScope` value.
- `k8s.monitoring.prometheus_alert_query` owns the scoped query and rule reads, parsing,
  enrichment, and retry policy. `common.io.prometheus` sends the requests and rejects a partial
  answer.
- `k8s.monitoring.prometheus_alert_history` owns the digest's range read from every source and
  joins the series of the replicas.
- `k8s.monitoring.prometheus_alert_contract` owns pure series identity, filtering, severity
  routing, prior-state selection, and operator reasons.
- `k8s.monitoring.prometheus_terminal_job_alerts` owns terminal Job confirmation and the
  pending delivery queue.
- `k8s.monitoring.prometheus_failure_targets` selects the owned Splat batch failures and turns
  native Job-controller rejections into alerts.
- `k8s.monitoring.prometheus_failure_capture` keeps the capture queue in the bridge state. It
  runs each capture attempt as a child process with a 45-second deadline.
- `k8s.monitoring.prometheus_failure_archive` is that child process. It archives one alert to
  S3 and reports its stage and archive-scan cursor on stderr.
- `k8s.monitoring.prometheus_alert_poll_state` keeps the consecutive-failure and
  recovery-confirmation counts in the bridge state.
- The bridge itself retains SMTP, outage, and CLI orchestration.
- `k8s.monitoring.prometheus_alert_digest` owns the digest window, summary, email text, and
  Slack blocks. `k8s.alerting.send_digest` sends it through the audited path.

### Job-failure recording rules

The run-failure warning compares the newest terminally failed Job start with the CronJob last
successful timestamp. It waits two minutes before firing. The last-success recording retains
five minutes of observed kube-state-metrics samples. A short scrape gap therefore does not
erase a recent success or manufacture a stale or run-failure transition.

Active retries are not terminal. The recording rule requires the terminal Kubernetes
`Failed=True` Job condition rather than a nonzero failed-Pod count. It therefore excludes a Job
that completes after one or more failed Pods. A later successful run clears an isolated node
failure immediately instead of leaving a warning active for 30 minutes.

The alert compares the last five minutes of the terminal-failure recording. A brief
kube-state-metrics scrape gap therefore cannot reset the two-minute pending interval. It also
cannot rearm an email for one unchanged failed Job.

### Excluded nodes

The bridge, dead-man, and Dagster run-pod checker exclude these unstable nodes:

- `k8s-chase-ci-05.calit2.optiputer.net`
- `gpn-fiona-mizzou-7.rnet.missouri.edu`
- `pas.pitt.net.internet2.edu`
- `hcc-chase-shor-c4705.unl.edu`
- `ry-gpu-15` and `ry-gpu-16` at SDSC

They also exclude the two Great Plains Cisco nodes, both HSRN Nautilus nodes, and both CSUB
backup nodes. The exclusions cover both observed `k8s-3090-01` sites. Each one showed
containerd, ConfigMap cache, Calico, image-pull, startup, or terminal-phase failures that
stopped these small monitoring Jobs from completing. The CVAT autoscaler shares the
incident-supported exclusions.

The InfluxDB watchdog runs at minutes 7 and 37. That offset gives the quarter-hour metadata
snapshot time to write its verification marker before the watchdog evaluates the newest
directory.

Database alert rules for Map, regional ThingsBoard PostgreSQL and TimescaleDB carry the
`team=ihv` routing label. Their rule objects carry both central discovery labels. The bridge
retains its namespace and team filters. A missing routing label excludes an alert from email
delivery even when Prometheus shows it firing. The deployment regression checks every alert in
these three manifests against the real bridge selector.

## Alert delivery audit

The Prometheus email bridge and independent Mac monitor require the same authenticated audit
path. Every attempted message has a UUID that is also its email `Message-ID`. The durable
`chirpstack.events` row stores timestamps, transition identity, failure/recovery kind, subject,
sender, and recipient. It does not store SMTP credentials or the email body.

A `deliveryStatus=prepared` value means the audit intent was durable before the SMTP call. A
`smtp-accepted` value means the SMTP server accepted the message. The shared sender refuses
SMTP delivery if this audit path is not configured. Query newest-first JSON Lines without
exposing database credentials:

```bash
k8s/monitoring/query_alert_delivery_audit.sh \
  --since 2026-08-29T00:00:00Z \
  --limit 100
```

The query defaults to the independent archive through `deployment/ihv-alert-audit`. Use
`--source map-history` for the retained rows through `deployment/map-field-capture-api`:

```bash
k8s/monitoring/query_alert_delivery_audit.sh --source map-history --limit 1000
```

The archive and Map history retain separate delivery identities. Query both sources when the
required period crosses their history boundary. An archive result does not prove coverage of
the retained Map rows. Keep `map-history` until a verified migration covers those identities.

Both sources use verified TLS and a read-only transaction. The archive requires its existing
non-superuser application role. Map history uses its existing application role. Database
credentials stay inside the selected Pod.

Each query has a five-second connection limit, a 20-second statement limit, and a 35-second
client limit. The command emits complete JSON Lines only after the selected query succeeds. It
preserves the 14 fields, newest-first order, `--since` filter, and limit from one through 1000.

The `IHV_ALERT_AUDIT_NAMESPACE`, `IHV_ALERT_AUDIT_SINCE`, and `IHV_ALERT_AUDIT_LIMIT` defaults
still apply. Select `archive` or `map-history` through their existing application Pods. The
command uses only these application-backed sources.

The [history index](alert-delivery-history-index.sql) supports the received-time order of the
Map query. Build it outside a transaction with `CREATE INDEX CONCURRENTLY`. Confirm the active
writer and database identity before execution. Keep the query read-only. If a build fails,
record the index state before another migration. Do not drop an invalid index automatically.

See the
[history qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-history-2026-10-09.md).

Query the sources separately. Preserve original Map history and current archive records. A
prepared qualification record with no SMTP acceptance time is not an accepted email.

The October 9 Map query and first index build exceeded their execution limits. The guarded
October 10 [index repair](alert-delivery-history-reindex.sql) passes in 9.5 minutes. The
original 1000-row Map query passes in 2.8 seconds, and its plan uses the index without a sort.
The archive query returns 381 rows. Query fields, ordering, and deadlines remain unchanged. See
the
[repair record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-history-repair-2026-10-10.md).

The audit starts when we deploy these notification owners. Older Prometheus `ALERTS` time
series remain available for incident reconstruction. They cannot prove that SMTP accepted a
historical message from before the audit contract existed.

The reconciler stages only the shared alert-harness Python modules. It copies the existing
`ihv-cenic/jhub-hub-restart-email` SMTP configuration into the namespace-scoped
`ihv-prometheus-email-smtp` Secret without printing credential values. Reconcile credential
rotations and all monitoring resources together with:

```bash
make thingsboard-influxdb-monitoring-reconcile
```

## Mac Studio archive dead-man

`chirpstack-archive-deadman.yaml` adds an external liveness owner for the Mac Studio
minute-level archive watchdog. The Mac posts through the public authenticated sensor-ingestion
heartbeat endpoint after each local observation. The endpoint persists the event in PostgreSQL
and reports its age using the database receive clock. The cluster CronJob reads that persisted
status through the sensor-ingestion ClusterIP every minute. It retries transient transport
failures three times. It fails closed when all reads fail or the heartbeat is older than 180
seconds.

The dead-man retains shared transition state and diagnostic rendering but suppresses its direct
SMTP path during migration. It attaches heartbeat evidence through the sender-owned temporary
formatted-JSON lifecycle, so the CronJob retains no separate diagnostic-file implementation.
Its ServiceAccount and state Role remain limited to `get` and `patch` on
`ihv-chirpstack-archive-deadman`.

Reconciliation copies only `SENSOR_INGESTION_TOKEN` from the source runtime Secret into
`ihv-chirpstack-archive-deadman-token`. It does not duplicate the unrelated values in the
source Secret. The `concurrencyPolicy: Allow` setting lets each independent minute observation
finish instead of killing it when the next schedule arrives. The operation transition state
keeps overlapping repeated observations idempotent.

A 300-second active deadline gives a scheduled pod time to start on the distributed cluster. It
also bounds slow or stranded runs. The independent 180-second last-success alert remains the
authoritative outage threshold, so the extra Job-runtime headroom does not delay detection. The
`IHVChirpStackArchiveDeadmanStale` alert evaluates its failed Job, last-success age, and
recovery. The dead-man uses the same unstable-node exclusions as the email bridge so one
impaired kubelet cannot suppress both monitoring paths.

The dead-man also fails when a fresh Mac heartbeat reports `healthy=false`. Failed-check names
remain in the Job output for diagnosis. While the heartbeat is fresh, the per-check rules in
[mac-watchdog-alerts.yaml](mac-watchdog-alerts.yaml) send one alert for each failed check, and
`IHVChirpStackArchiveDeadmanStale` stays quiet. It fires when the heartbeat is stale or the
sensor API exports no heartbeat metrics.

The watchdog also posts `chirpstack-archive-backup`, which contains only the `archive-backup`
check. `ihv-chirpstack-archive-backup-deadman` reads that identity every minute. The separate
`IHVChirpStackArchiveBackupStale` rule alerts after its last success is older than 180 seconds,
while the backup heartbeat is stale or its metrics are missing. The per-check rules alert on a
failed backup check. Both dead-men use the same 180-second receipt and observation age rule,
and the age that the sensor API exports at `/metrics` uses it too. A failed backup heartbeat
post also fails the aggregate Mac heartbeat.

The `ihv-cenic/chirpstack-archive-backup-east` CronJob copies encrypted files from West S3 to
East CephFS each hour. It then picks the newest UTC day that has both database dumps and all
three service-state files, and verifies those files. It runs the 30-day East retention only
when that day is at most two days old. The Mac Studio deadman checks report a missing backup on
a newer day. `IHVChirpStackArchiveEastCopyStale` alerts when that Job has no successful run for
three hours. Its own critical alert can fire while the Studio backup and its deadman remain
healthy. The East readback Job mounts the claim without the West S3 Secret.

The `nextcloud-temp-files` check is a standalone cached audit. Its own LaunchAgent,
`com.ihv.nextcloud-temp-audit`, runs it every five minutes, and the watchdog reads only its
last verdict. So a long scan no longer holds back the heartbeat, as it did by 173 to 460
seconds every six hours until December 16. The check fails when that verdict is older than one
hour. The audit scans the NVMe and external `IHV-UPLOAD` trees and the external `IHV` tree at
most every six hours. It treats exact transfer chunks older than 24 hours as candidates. The
audit marks a candidate as orphaned only when path, size, and nanosecond mtime remain
unchanged. The two scans must be at least six hours apart. Sorting reports exclude those names
and do not contain this anomaly inventory.

The audit defers while either the nightly S3 upload or local external-to-NVMe bisync wrapper is
active. During a deferral the check repeats the verdict of the last audit, so a busy tree does
not read as a recovery. The audit rejects stale `running` state from a stopped upload when its
recorded PID no longer exists. A folder that the audit cannot list fails the audit, because a
skipped folder would read as empty.

Healthy steady state is an unsuspended minute schedule, a recent successful Job, annotation
state `ok`, and `ageSeconds <= 180`. An endpoint/API/database failure intentionally produces
the same external alarm as a missing Mac heartbeat. Neither condition permits independent proof
that the Mac watchdog is alive.

Send a clearly labeled intentional failure/recovery pair through the live SMTP path with:

```bash
make thingsboard-influxdb-monitoring-email-test
```

This delivery test shares the same isolated pair owner as the Mac external cluster monitor and
local archive watchdog. It temporarily uses file-backed transition state and enables both the
intentional failure and recovery messages, then restores the command environment. The test does
not modify production CronJob annotations or steady-state notification policy.

To qualify a new failure runtime in the bridge before its rollout, give the runtime with its
digest:

```bash
RUNTIME_IMAGE=REGISTRY/ihv-failure-runtime@sha256:<64 hex> make thingsboard-influxdb-monitoring-email-test
```

The validation Job then copies the scripts of that runtime in its init container.
`k8s/monitoring/email_validation_job.jq` makes the Job, and it fails when no init container
uses the runtime. The script refuses a reference without a digest before it calls kubectl. The
test sends a real pair to our addresses, so we run it only when we choose to.

## Independent external cluster monitor

`com.ihv.external-cluster-monitor` runs every minute on the Mac Studio, outside the Kubernetes
failure domain. It checks public Prometheus health, Alertmanager replica readiness, IHV
rule-evaluation freshness and failures, and the Prometheus-observed last-success age. The
bridge query retains five minutes of observed last-success samples. A short kube-state-metrics
scrape gap therefore cannot become a false external-monitor failure.

The default Alertmanager probe uses the public Prometheus query endpoint. It requires all three
expected Pods to report ready and have successful process scrapes. Both metric inventories must
match, and their source samples must be at most 120 seconds old. Missing, stale, nonfinite or
malformed data fails the check. This observes replica readiness through Prometheus. It does not
qualify external access to Alertmanager's API or notification delivery.

Set `IHV_EXTERNAL_ALERTMANAGER_EXPECTED_REPLICAS` when the maintained replica count changes.
`IHV_EXTERNAL_ALERTMANAGER_MAX_SAMPLE_AGE_SECONDS` controls the sample-age ceiling. An explicit
`IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL` retains direct HTTP probing and must return `OK`. An
unrelated HTTP 200 response does not qualify Alertmanager health.

It retains direct transition-aware SMTP because Prometheus and the namespace email bridge
cannot reliably report their own total failure. A failure requires two consecutive
observations, and a recovery requires three. The Prometheus-derived Alertmanager check uses at
least seven failure observations. This gives short scrape and public-query interruptions time
to clear while the direct Prometheus and bridge checks keep their usual timing.

Rule freshness, rule failures, and bridge freshness share one notification for query timeouts.
An affected check keeps its prior alert state until it has a new observation. Readable
unhealthy values still raise separate alerts. The shared alert can recover after all three
queries return usable values.

The NRP kube-state-metrics scrape can stop for hours while Prometheus keeps answering. The
monitor checks for `kube_pod_info` in the `monitoring` namespace to tell that gap from a fault.
In a gap, a missing bridge series leaves the bridge check unobserved, and it keeps its prior
alert state. The Alertmanager check then judges only the process scrapes and their freshness,
because the readiness series comes from kube-state-metrics. When kube-state-metrics answers, a
missing series still fails each check. The in-cluster rules `IHVKubeStateMetricsMissing` and
`IHVKubeStateMetricsMissingLong` report the gap itself.

Deploy the monitor with the repository target.

```bash
make ihv-external-cluster-monitor-deploy
```

Use the public Prometheus API to verify discovery and evaluation without changing workloads:

```bash
curl -fsSG https://prometheus.nrp-nautilus.io/api/v1/query \
  --data-urlencode 'query=up{namespace="nrp-thingsboard",service=~"(nrp-thingsboard-influxdb-influxdb2|ihv-influxdb-standby-metrics)"}'
curl -fsSG https://prometheus.nrp-nautilus.io/api/v1/query \
  --data-urlencode 'query=ALERTS{alertstate="firing",namespace=~"(ihv-cenic|nrp-thingsboard)",team="ihv",alertname=~"IHV.+",cronjob!="ihv-prometheus-alert-email"}'
```

Healthy steady state has six signals:

- two InfluxDB targets with `up == 1`
- both rule groups reporting `health: ok`
- no firing IHV alerts
- a zero query-error increase
- zero queued compactions
- a successful `ihv-prometheus-alert-email` CronJob run each minute

The alert bridge copies scripts from the pinned failure runtime image into its read-only script
mount. The archive dead-man runs directly from that image at `/opt/ihv-runtime`. It needs no
script-copy container or second Python image pull. The reconciler does not stage a source
ConfigMap. See
[the image deployment steps](../../k8s/FAILURE_LOGGING_IMPLEMENTATION.md#deployment-steps).

## Anonymous sensor API

`influx-public-api.yaml` scrapes both public sensor API replicas and alerts on sustained
throttling, repeated standby query failures, and missing metrics. The shared reconcile script
applies it. Rules use `team=ihv` and `namespace=nrp-thingsboard` for the existing email bridge.

A throttling alert requires at least 30 rejections in a five-minute window for ten minutes. A
short burst stays silent. See the [API runbook](../../sensors/influxdb/public_api/README.md)
for limits and response steps. Run its PromQL replay with
`tests/sensors/influxdb/public_api/test_monitoring.py`.

## Independent alert audit during Map recovery

The October 3 recovery prepares a separate database and internal authenticated event receiver.
Its native East copy uses independent regional claims. West writes do not wait for that mirror.
The metrics Services and ServiceMonitor expose replica lag and WAL use. The production bridge
now uses the independent audit endpoint. Natural scheduled runs and actual SMTP-accepted
records passed verification on West and East. The exact public path
`/alert-delivery-audit?event=alert_delivery` uses the receiver's existing bearer check and
event contract. The original field-packet route is retained. The Studio monitor now uses this
URL. Its natural LaunchAgent run and exact synthetic audit writes passed after Teleport
reconnection. Notification state and all other environment settings are retained. See the
[recovery record](incidents/2026-10-03-alert-audit-recovery.md).

The audit reliability rules in `alert-audit-monitoring.yaml` alert after two minutes of failed
or missing scrapes or an unavailable WAL receiver. Replay lag above 60 seconds or missing lag
data alerts after five minutes. Each mirror target needs its own lag metric. The rule reports
one alert per region. A current primary scrape can clear the lag condition when the streaming
client reports a replay position with zero pending bytes. The client address must match the
mirror that reports lag. Missing or ambiguous samples leave the mirror's lag signal in effect.
This check works with either region as the primary. WAL claims alert after five minutes below
30 percent free space or without capacity statistics. The existing bridge selects the IHV alert
names and team labels.

Apply the maintained monitoring resources and inspect the rule object. Both audit PostgreSQL
Cluster manifests refer to the custom query ConfigMap in this file.

```bash
kubectl apply -f k8s/monitoring/alert-audit-monitoring.yaml
kubectl -n ihv-cenic get prometheusrule ihv-alert-audit-reliability
```

### Independent encrypted audit backups

The [backup manifest](alert-audit-backup.yaml) defines active hourly Jobs for West, Central,
and East object storage, at UTC minutes 11, 21, and 31. Each uses the independent audit
application role over verified PostgreSQL TLS. The native dump streams directly into age. No
private decryption identity or database claim is mounted in a backup Pod.

Each Job reads back the complete private archive and receipt before completion. It keeps the
current pair and the newest 719 other complete pairs, about 30 days of hourly versions.
Retention deletes only explicit versions of older pairs under the owned audit prefix. Unknown
and incomplete files remain intact. A failed destination does not block the other CronJobs. The
receipt records source snapshot counts and fingerprints. It does not claim restore verification
or production roles and grants.

Central reads retry at most twice when the HTTP 302 Location matches the exact request URL. The
archive and receipt uploads use create-only PUTs. These PUTs retry at most twice if the
Location matches or is missing. After an HTTP 412, the writer checks the saved object's exact
version, bytes, and private ACL. Other HTTP 302 targets fail before the SDK can forward a
signed request. The writer publishes the receipt only after it verifies the archive and its
privacy.

Use the CronJob's scheduled timestamp, the Job and Pod UIDs, and the writer log to trace a
failed run. If the receipt upload fails, check for the private archive and receipt separately.
Preserve the archive if the receipt is missing. A later successful run has its own receipt.

Central retention checks the selected version after each delete. An explicit not-found result
confirms removal. A self-redirect permits another delete only after readback confirms that the
same version is still present. At most three explicit delete calls occur. Unknown readbacks and
mismatched version identities stop retention. Retention never issues an unversioned delete.

`IHVCronJobRunFailed` warns after two minutes when a regional backup Job has a terminal failure
newer than the schedule's last success. It also warns on a first terminal failure before any
success. `IHVAlertAuditBackupStale` alerts when a region's last scheduled success is over three
hours old for ten minutes, or its success metric is absent for ten minutes. Check native Job
status, source access, and regional object readback. Keep prior versions while resolving a
failure. Native restore qualification and activation evidence belong in the
[recovery record](incidents/2026-10-03-alert-audit-recovery.md). The
[Central runtime recovery](incidents/2026-11-11-alert-audit-central-recovery.md) shows how a
completed export can still block scheduled success during failed container cleanup.

## Retained OOM reasons

The OOM alert uses the native termination timestamp to enforce its 15-minute window. A retained
last-termination reason alone does not show a recent kill. Pair each reason with its timestamp
before taking the historical maximum. A later ordinary exit cannot refresh an old OOM, and a
recent OOM stays visible until its own window expires. The rule retains its namespace, workload
scope, severity, and time window. A recent kill still triggers the alert.

## Terminal Pod waiting alerts

The shared `KubeContainerWaiting` rule can alert on a retained terminal Pod whose regular
container remains in `PodInitializing`. Its owner is `monitoring/kubernetes-monitoring-rules`,
outside tenant write permissions.

[The tested replacement](patches/kube-container-waiting.rules.yaml) excludes active `Failed`
and `Succeeded` phase samples for `ihv-cenic` and `nrp-thingsboard`. It matches cluster,
namespace, Pod name, and UID. Missing phase metrics retain the alert. Other namespaces keep the
original behavior. The original one-hour delay and CrashLoopBackOff exclusion remain.

This file is a candidate fragment for the existing shared rule. It is not an additional rule or
a Kubernetes manifest. The tenant reconciler does not deploy it. Failed Jobs, Pods, logs, and
historical metrics remain available. See the
[verification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/terminal-pod-waiting-alerts-2026-10-16/README.md).
We skipped deployment on October 16. Retain the candidate for reference.

Replay the candidate with `promtool` on `PATH`:

```bash
.venv/bin/python -m pytest -q tests/k8s/monitoring/patches/test_container_waiting_alert.py
```

## Workload availability alerts

`workload-availability-alerts.yaml` holds `IHVDeploymentUnavailable` and
`IHVStatefulSetUnavailable`. Each fires as a critical alert when a Deployment or StatefulSet in
`ihv-cenic` or `nrp-thingsboard` has had fewer available or ready replicas than its replica
count for 30 minutes. The shared `KubeDeploymentReplicasMismatch` and `KubePodCrashLooping`
rules give the same signal, but they carry no `team` label, so the bridge does not forward
them. On December 12 the `splat-review` viewer had been down for about 25 hours, and no alert
had reached us.

The kube-state-metrics scrape often fails for up to 20 minutes. Each side of the rule uses
`last_over_time` with a 25-minute window. A gap therefore keeps the last observed value and
does not reset the pending time. A longer gap resets it. A workload scaled to zero does not
alert.

Apply the rule with `kubectl apply -f k8s/monitoring/workload-availability-alerts.yaml`. Replay
it with `promtool` on `PATH`:

```bash
.venv/bin/python -m pytest -q tests/k8s/monitoring/test_workload_availability_alerts.py
```

## Attachment alert continuity

The shared `VolumeAttachmentNoPod` rule lost its Pacific attachment timers during
kube-state-metrics proxy OOM kills. The candidate records each `ihv-cenic` attachment condition
from a healthy main proxy. It can use up to three minutes of observations when that proxy
reports a failed scrape and its cluster has no healthy main proxy. A pending alert can fire
during that interval when it reaches 15 minutes. See the
[candidate replacement](patches/volume-attachment-no-pod.rules.yaml).

In `ihv-cenic`, a scheduled Pod clears the alert for its own claim and node. Terminal Pods do
not clear alerts. Other namespaces keep claim-wide matching. The candidate keeps the original
alert labels and 15-minute delay. The monitoring owner must replace the existing alert in
`monitoring/custom-alert` and add both recording rules before it in `custom.rules`.

Run the candidate replay with `promtool` on `PATH`:

```bash
.venv/bin/python -m pytest -q tests/k8s/monitoring/patches/test_volume_attachment_no_pod_alert.py
```

## Durable diagnostics for direct monitoring commands

The CVAT import autoscaler, CVAT TLS check, Weather.gov sync, backup deadman and email bridge
use the shared Python failure harness. The wrapper captures failed command output during the
Job and sends the artifacts to the existing private S3 bucket. It skips Kubernetes resource
capture. Existing application notification owners remain active.

Each retained stdout and stderr tail has a 1 MiB limit. Live console output is unchanged. The
wrapper removes the configured secret environment values from retained output and command
metadata. It does not archive the environment. Each logging helper has a thirty-second limit.
The original Job deadline stays unchanged, so an exhausted deadline can still prevent complete
diagnostic upload. Container termination is forwarded to the application.

The pinned failure runtime image includes the failure-logging code package. This ZIP contains
Python source files. The direct archive deadman runs the ZIP from that image. The bridge uses
its existing runtime installer to copy the ZIP with the other helper files. CVAT, PurpleAir,
and Weather.gov use an init container to copy the ZIP into a size-limited volume. Their
application containers mount the volume read-only. Helper subprocesses import the archive. Each
application keeps its arguments, working directory, and Python path.

To deploy the pinned manifest into its declared namespace, run:

```bash
kubectl apply -f vision/cvat/k8s/cvat-postgres-tls-health.yaml
```

The deployers bind any requested namespace before applying their manifests. Publish a new
`failure-runtime` image and update the image pins after a wrapper source change.

The three archive keys come from the existing S3 credential. The monitoring reconciler copies
only those keys into `nrp-thingsboard/ihv-monitoring-log-s3`. It does not rotate credentials.
The collectors in `ihv-cenic` retain the existing `s3-credentials` reference. Provision those
Secret references before deploying into another namespace. Keep role permissions unchanged.

Diagnostic upload is a failure path. Native controls must disable application notifications and
use isolated state. Private artifact readback is separate from natural schedule success.

## Failed-Job evidence sweeper

The `ihv-failed-job-archive` CronJob runs `k8s.failure_logging.archive_failed_jobs` every five
minutes from the pinned failure runtime image. Each run archives the Jobs in `ihv-cenic` and
`nrp-thingsboard` that failed in the last day, with their Pods, logs, and events. This includes
Jobs that fail before their containers start and Jobs without the wrapper. In each namespace,
its Role can only get and list Jobs, Pods, Pod logs, and events. The sweeper changes no
Kubernetes object and deletes nothing in S3. A namespace that it cannot list fails the run, and
the other namespace is still archived.

To find a bundle, list `s3://ihv-cenic/_logs/job/<namespace>/<Job name>/`. Each folder has the
time of a `FailureTarget` or `Failed` condition as its name.
`python3 -m k8s.failure_logging.read_bundles` lists and fetches the bundles of a Job or a
CronJob in a reader Pod with the read-only keys. A complete folder contains
`capture-complete.json`. A Pod that is deleted before the next run keeps only its events.

At its Job deadline the Job controller deletes the running Pod. So each running CronJob with a
Job deadline sets a Pod `activeDeadlineSeconds` 60 s below it. The kubelet then ends a stalled
Pod first, and the failed Pod keeps its log for the sweeper.
`tests/k8s/failure_logging/test_cronjob_pod_deadlines.py` checks each tracked CronJob, also in
a `List`. The `mcp` repository tests its two reference ingest CronJobs. A kubelet that cannot
stop a container keeps the Pod `Terminating`, and a Pod deadline does not help there.

A failed sweeper run is itself a failed Job, so the next run archives it. The staleness rule
reports a sweeper that has not succeeded for 30 minutes. To deploy the manifest, run:

```bash
kubectl apply -f k8s/monitoring/failed-job-archive.yaml
```

## Stalled image pulls

From December 28 to 31 image pulls stalled on a few nodes for three days. containerd cancels a
pull after 5 minutes without progress, and the kubelet then tries again on the same node. The
record is `tmp/tasks/dev/pull-stalls-0101/README.md`. A Pending Pod can already have completed
init containers. A replacement runs them again.

The `ihv-pull-stall-recovery` CronJob runs `k8s.failure_logging.pull_stall_recovery` each
minute from the failure runtime image. It reads the Pending Pods and the events of `ihv-cenic`
and `nrp-thingsboard`. A container stalls when one of these is true:

- The kubelet reports `ErrImagePull` or `ImagePullBackOff` with a message that another node can
  fix, such as the cancel of containerd (`common.values.image_pull`).
- The first `Pulling` event of its image is older than the pull budget of the image, and no
  `Pulled` event came after it.

The pull budget is 180 s of queue time plus the image size at 2 MB/s
(`k8s.images.pull_budget`). An image that the size file does not name counts as 1 GB.
`k8s/config/image-sizes.json` has the compressed linux/amd64 size of each repository that our
tracked files pin. After a pin changes, run `python3 -m dev.tools.image_sizes update`.
`python3 -m dev.tools.image_sizes check` reads no registry, and a test runs it. The Pod
deadline of each CronJob also leaves the pull budget of each of its images
(`tests/k8s/failure_logging/test_cronjob_pod_deadlines.py`).

The outcome follows the workload of the Pod, as we decided on January 1, 2027:

| Workload                                         | Outcome   | Change                                                                 |
| ------------------------------------------------ | --------- | ---------------------------------------------------------------------- |
| CronJob with 24 runs a day or more               | `end-run` | Delete the Job. When the run before also failed, fail the Job instead. |
| Other CronJob, such as a backup or a restart     | `replace` | Evict the Pod, so the Job makes a new one.                             |
| Deployment                                       | `replace` | Evict the Pod, so the ReplicaSet makes a new one.                      |
| StatefulSet, database cluster, Dagster run, etc. | `report`  | None. `IHVPodImagePullStalled` fires after a wait of 10 to 15 minutes. |

So one lost run of a frequent check stays quiet, and the second lost run in a row fires
`IHVCronJobRunFailed`. An eviction honors each PodDisruptionBudget. Each Job of a `replace`
CronJob has a Pod failure policy that ignores an eviction, or a try left, or its stall is only
reported. `tests/k8s/failure_logging/test_pull_stall_recovery.py` checks each tracked CronJob.
A Job or ReplicaSet gets at most two evictions, which its annotation
`ihv.io/pull-stall-replacements` counts. The scheduler can put the new Pod on the same node,
and then the limit ends the replacements. The Pod label `ihv.io/pull-stall-outcome` (`end-run`,
`replace`, or `report`) sets another outcome.

If proposed changes span 4 or more named nodes, the run reports the stalls and makes no
changes. Pods that already require only a report do not count toward this limit. A run changes
at most 6 Pods. Before each change, the run saves the Pod, its events, and the decision under
`s3://ihv-cenic/_logs/pull-stall/`. If an upload fails, the run skips the change for that Pod.
It continues with the other Pods and exits with status 1. To see the decisions without a
change, run the module with `--dry-run` in a copy of the CronJob.

To deploy the manifest, run:

```bash
python3 -m k8s.dev.apply_committed apply k8s/monitoring/pull-stall-recovery.yaml
```

## Probe timeout evidence

Use the read-only timeline command after a CVAT server or Kafka broker 2 probe timeout:

```bash
python -m k8s.diagnostics.probe_timeline \
  --output tmp/ihv-health-evidence/probe-capture-UNIQUE --minutes 30
```

Choose a new output directory for every capture. To inspect an earlier incident, add `--end`
with its UTC Unix timestamp. The window can cover 1 to 120 minutes. All queries share a
thirty-second sample grid and twenty-second HTTP timeouts. CPU rates cover five minutes.

The capture preserves probe counters by Pod identity, readiness, restarts, CPU use, throttling,
memory and available database exporter signals. It includes replaced CVAT Pod series still
retained by Prometheus. It uses the existing query tool and changes no workload or database.

Read `manifest.json` before comparing the timelines. A failed query makes the command fail
while preserving other results. Missing or nonfinite telemetry remains an explicit gap. Query
coverage describes the whole result. Inspect each Pod and container for partial coverage. A
complete capture does not prove health or identify a cause. The command runs on demand.

The primary database signal selects `cvat-postgresql` exporter series. It requires a PostgreSQL
exporter. If none is deployed, absent `pg_up` data is expected. Regional CNPG signals select
the stable metrics Services, so versioned Pod names do not hide their samples. Missing series
do not establish database failure. Preserve probe deadlines, database cache, requests and
limits until evidence supports a change.
