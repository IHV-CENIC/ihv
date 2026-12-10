# Memory warning and archive dead-man gap, 2026-09-09

All times are UTC. These are separate incidents in `nrp-thingsboard`.

## TimescaleDB memory warning

Prometheus confirms `IHVWorkloadMemoryWarning` at 09:39:24 and during the investigation near
16:24. The container limit is 8 GiB. Live cAdvisor metrics gave these values:

| Metric                              |         Bytes |
| ----------------------------------- | ------------: |
| Working set                         | 6,132,244,480 |
| Active file cache                   | 4,249,366,528 |
| Working set minus active file cache | 1,882,877,952 |
| Container limit                     | 8,589,934,592 |

The working set is 71.39% of the limit. The estimate without active file cache is 21.92%.
Direct cgroup reads agree with the metrics. `memory.events` reports zero OOM events and zero
OOM kills. PostgreSQL has three idle connections and one active diagnostic query.
`shared_buffers` is 209,664 blocks of 8 KiB. The Pod has not restarted during this incident.

The warning counted filesystem cache as application memory pressure. For this container,
subtract active file cache before deciding whether to suppress the warning. Do not subtract all
cache: that would also remove PostgreSQL shared memory. The critical rule stays at 85%
working-set use. Missing cache metrics retain the original warning.

The kernel documents the distinction between file cache and shared memory in
[memory.stat](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html). PostgreSQL
also relies on the
[operating system cache](https://www.postgresql.org/docs/16/runtime-config-resource.html).

The real Prometheus replay failed before the change for the measured cache case. The updated
rule passes that case and retains warnings for memory pressure and missing cache metrics. It
also retains other workloads' warnings and the critical alert, even with high file cache.

## Archive dead-man scheduling gap

The alert at 15:30:51 reports a real gap in successful cluster checks. It does not prove a Mac
Studio outage. Kubernetes events and historical Prometheus samples give this sequence:

| Time              | Evidence                                                                          |
| ----------------- | --------------------------------------------------------------------------------- |
| 15:26:00          | Job `ihv-chirpstack-archive-deadman-29816126` created its Pod                     |
| 15:26:32          | That Job completed successfully                                                   |
| 15:26:00-15:26:32 | CronJob controller reported `UnexpectedJob` for that Job                          |
| 15:40:00          | Next-schedule metric was still 15:26:00, while the email bridge schedule advanced |
| 15:43:33          | Job `ihv-chirpstack-archive-deadman-29816143` was created                         |
| 15:44:29          | That Job completed successfully                                                   |
| 15:48:09          | Reported recovery notification                                                    |

There are no Job creation events between these two dead-man Jobs in the retained event set. The
last-success age rose above 1,000 seconds, then returned below 180 seconds. This supports a
CronJob scheduling gap rather than a slow heartbeat request in a running Job.

During investigation, multiple later Jobs completed and the stored heartbeat state remained
healthy. At 16:22:54, the cluster-received Mac watchdog heartbeat was 18.1 seconds old. The
exact controller cause is not established. The `UnexpectedJob` event is evidence, not a
root-cause conclusion. Keep the 180-second freshness alert and track the cause in `TODO.md`.
Platform controller logs for 15:25-15:45 are needed to distinguish reconciliation errors from
control-plane disruption. Do not describe the recovered schedule as a proven permanent fix. The
current Kubernetes account cannot read Pods or Pod logs in `kube-system`.

## Second delay during verification

At 16:26, Job `ihv-chirpstack-archive-deadman-29816186` started on `cph-blade14.humboldt.edu`.
Its runtime image pull took 20 seconds including queue time. Its second Python image pull took
2 minutes 26 seconds including queue time. The actual download took 3.725 seconds. The check
then read a healthy heartbeat that was 15 seconds old. The Job completed at 16:29:23. Other
Jobs also waited for startup on Humboldt nodes.

Run the check directly from the existing shared failure runtime image. It already contains
Python and compiled scripts. Remove the copy container, script volume, and second image pull.
Keep the same heartbeat request, security settings, memory limit, CPU limit, and deadlines.
This removes one proven startup delay. It does not repair the earlier controller scheduling
gap.

The live installer came from a patch and was absent from the last-applied configuration.
Deployment used an atomic JSON patch to replace the Job template with the repository template.
A test operation checked the previous template before replacement. Normal apply then recorded
the new template. CronJob state annotations were preserved.

## Verification

The new single-image Jobs at 16:32, 16:33, and 16:34 all completed successfully. Their
completion times were 16:32:48, 16:33:45, and 16:34:45. The last run read a healthy heartbeat
that was 22.2 seconds old. Both target Prometheus rules were healthy and inactive at 16:34. The
bridge also observed zero firing IHV alert series.

`direnv exec . make all` passed with `promtool` on `PATH` and
`INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin`. The suites passed 3,147 main
Python tests and 120 Dagster tests, plus the repository lint, build, shell, and JavaScript
checks. The PromQL replay ran with Prometheus 3.5.0. The deployed manifests match the
repository.

## Diagnostic commands

The `k8s/diagnostics/ihv_alert/` scripts collected this evidence. Commit `4c176d03` holds them.
NRP Prometheus keeps about one week of data. The commands below repeat each check on recent
data. The September values exist only in this record.

- `average_utilization.py` read the 1-hour and 24-hour averages of the TimescaleDB container.
  Use the `workload_usage` query set with `window=1h` or `window=24h`.
- `memory_timeline.py` read memory, file cache, CPU, and disk use for 24 hours.
  `check_memory_pressure.py` read the current memory pressure and the 1-hour rate of memory
  limit hits. Use the `container_memory` query set for both.
- `cache_step.py` read memory and file cache from 08:30 to 10:00 UTC on September 9, at
  15-minute steps. Use the `container_memory` query set with `--start`, `--end`, and
  `--step 15m`. The script also counted the forwarded points for each hour in a saved bridge
  log. That log was local evidence.
- `check_live.py` read the working-set ratio and the cache-adjusted ratio at 09:39:24 UTC. The
  cache-adjusted recording rule did not exist until 16:54 UTC. The script therefore evaluated
  the rule `expr` from `k8s/monitoring/thingsboard-influxdb-alerts.yaml`. Both recording rules
  exist now, so the commands below read the recorded series. The script also read the state of
  both alerts and the age of the dead-man CronJob.
- `check_recovery.py` read the two alert rules, the dead-man CronJob status, and the bridge
  state of both alerts. The rules are in the `ihv-thingsboard-influxdb.resources` and
  `ihv-cronjobs.reliability` groups. The bridge keeps its state in the annotations of the
  `ihv-prometheus-alert-email` CronJob.

```sh
selector='namespace="nrp-thingsboard",pod="thingsboard-timescaledb-0",container="postgres"'
python -m k8s.diagnostics.prometheus_query --query-set container_memory \
  --param "selector=$selector" --since 24h --step 5m --output tmp/timescaledb-memory.json
python -m k8s.diagnostics.prometheus_query --query-set workload_usage \
  --param "selector=$selector" --param window=24h --output tmp/timescaledb-usage.json
python -m k8s.diagnostics.prometheus_query --output tmp/timescaledb-adjusted-ratio.json \
  --query 'ihv_nrp_thingsboard:timescaledb_memory_without_active_file:ratio'
python -m k8s.diagnostics.prometheus_query --output tmp/timescaledb-working-set-ratio.json \
  --query "ihv_nrp_thingsboard:container_memory_limit_utilization:ratio{$selector}"
python -m k8s.diagnostics.prometheus_query --output tmp/memory-deadman-alerts.json \
  --query 'ALERTS{namespace="nrp-thingsboard",alertname=~"IHVWorkloadMemoryWarning|IHVChirpStackArchiveDeadmanStale"}'
python -m k8s.diagnostics.prometheus_query --output tmp/deadman-age.json \
  --query 'ihv:cronjob_last_success_age_seconds:max{cronjob="ihv-chirpstack-archive-deadman"}'
python -m k8s.diagnostics.prometheus_rule_health --output tmp/memory-deadman-rules.json \
  --group ihv-thingsboard-influxdb.resources --group ihv-cronjobs.reliability
kubectl -n nrp-thingsboard get cronjob ihv-chirpstack-archive-deadman \
  ihv-prometheus-alert-email -o json > tmp/memory-deadman-cronjobs.json
```
