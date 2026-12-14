# LoRaWAN delivery alerts

On December 12, 2026 one ThingsBoard rule-engine Pod dropped LoRaWAN messages for 40 hours.
Every Pod stayed ready, and Kafka lag stayed near zero. The cluster deadman sent one alert at
09:24 UTC and then suppressed each repeat. We found the fault by chance. The
[backlog record](../chirpstack-backlog-1214/README.md) has the cause and the fix.

We want an alert for each path that can stop LoRaWAN delivery, and Prometheus stays the only
alert sender. Each Mac watchdog check gets its own Prometheus alert through sensor API metrics.

## Slices

1. ThingsBoard LoRaWAN freshness, read from the ThingsBoard database. Done on December 14.
2. Per-sink delivery checks in the Mac watchdog: `delivery-thingsboard`, `delivery-influxdb`,
   and `delivery-postgres-http`. A check fails when rows stay undelivered 15 minutes after
   their first attempt. It also fails when due rows wait 15 minutes with no success. Done on
   December 14.
3. The heartbeat sends `failures`: the name, summary, and exit code of each failed check. Done
   on December 14.
4. The sensor API exports watchdog metrics, and Prometheus alerts on each failed check. The
   deploy order is watchdog, then API, then rules. Done on December 14.
5. ThingsBoard rule-engine metrics and alerts. Done on December 14.

## Slice 1: ThingsBoard freshness

[00-postgres-monitoring.yaml](../../../../sensors/thingsboard/k8s/native/00-postgres-monitoring.yaml)
holds a CloudNativePG custom query.
[lorawan-freshness-alerts.yaml](../../../../sensors/thingsboard/k8s/native/lorawan-freshness-alerts.yaml)
holds two critical rules. We applied them at 06:13 UTC on December 14:

- `kubectl apply` of the ConfigMap and the PrometheusRule.
- A merge patch of `spec.monitoring.customQueriesConfigMap` on `thingsboard-native-postgres`.
  The patch keeps the operator's `cnpg-default-monitoring` entry, and `00-postgres.yaml` now
  lists both entries.
- `kubectl apply` of the regional ServiceMonitor. Its keep regex now passes
  `cnpg_ihv_thingsboard_lorawan_.*`.

No Postgres Pod restarted. The start times stayed at 2026-11-23T19:47:04Z (`-1`),
2026-11-23T18:14:03Z (`-2`), and 2026-10-09T00:35:10Z (`-5`, primary). The primary's one
restart dates from October 12.

The first query failed with `permission denied for table ts_kv_latest`, because the exporter
connects as `cnpg_metrics_exporter`. We granted that role `SELECT` on `ts_kv_latest` and
`key_dictionary` at 06:14 UTC. `stage_from_backup.sh` now grants the same after a restore.

Exporter output at 06:15 UTC:

```text
cnpg_ihv_thingsboard_lorawan_devices 32
cnpg_ihv_thingsboard_lorawan_newest_reading_timestamp_seconds 1.797126224982e+09
```

The newest stored reading was 2026-12-13T01:43:45Z. So during the drain, ThingsBoard was 28.5
hours behind. A probe Pod read both Prometheus replicas at 06:16 UTC:

```text
prometheus-k8s-0 series [('thingsboard-native-postgres-5', '1797126517.962')]
prometheus-k8s-0 alerts [('IHVThingsBoardLoRaWANStale', 'pending')]
prometheus-k8s-0 rules [('IHVThingsBoardLoRaWANStale', 'pending', 'ok'), ('IHVThingsBoardLoRaWANFreshnessMissing', 'inactive', 'ok')]
prometheus-k8s-1 series [('thingsboard-native-postgres-5', '1797126517.962')]
prometheus-k8s-1 alerts [('IHVThingsBoardLoRaWANStale', 'pending')]
prometheus-k8s-1 rules [('IHVThingsBoardLoRaWANStale', 'pending', 'ok'), ('IHVThingsBoardLoRaWANFreshnessMissing', 'inactive', 'ok')]
```

The stale alert fired, and the email bridge sent it. The alert audit row
`22f5c68d-972b-4e7b-9156-95c661562063` shows `smtp-accepted` at 06:21:33 UTC for
`IHVThingsBoardLoRaWANStale`, to our three addresses. The alert clears when ThingsBoard is
again within 30 minutes of the current time. Until then, the digest every 4 hours lists it
among the firing critical alerts.

The repository audit CLI failed for this check with `No module named 'common.postgres'`. Its
remote code imports `common.postgres.runtime`, and neither live sensor API image has that path.
`ihv-alert-audit` runs `dfad047d` with `map/postgres/postgres_runtime.py`, and
`map-sensor-ingestion` runs the pinned `72126bd6` with `map/postgres_runtime.py`. We ran the
same read-only query with the audit Pod's import path.

## Slice 2: per-sink delivery checks

Commit `5840fdf7` adds `watchdog_delivery_checks`. We ran its query read-only on the Mac before
the deploy. It took 46 ms during the drain and returned these counts:

```text
thingsboard   failing_rows=0 overdue_rows=8528 successes=536 failures=0
influxdb      failing_rows=0 overdue_rows=0    successes=77  failures=0
postgres_http failing_rows=0 overdue_rows=0    successes=77  failures=0
```

We deployed the watchdog from a clean worktree at `5840fdf7` with
`sensors/chirpstack/deploy_local_archive_watchdog.sh`. It finished at 06:39:47 UTC. The first
run returned 22 checks:

```text
delivery-backlog False | deliveries pending=8562, in_progress=1, blocked=0, outstanding=8563, oldest=94730.4s
delivery-thingsboard True | thingsboard over 15 min: failing_rows=0, overdue_rows=8481, successes=516, failures=1. Last error: URLError: <urlopen error timed out>
delivery-influxdb True | influxdb over 15 min: failing_rows=0, overdue_rows=0, successes=77, failures=0
delivery-postgres-http True | postgres_http over 15 min: failing_rows=0, overdue_rows=0, successes=77, failures=0
```

During the drain, ThingsBoard has due rows but keeps delivering, so its check passes. The
`delivery-backlog` check still fails until the drain ends. On December 12 the 145 refused rows
would have failed `delivery-thingsboard` about 15 minutes after their first attempt.

## Slices 3 and 4: failure detail and per-check alerts

The heartbeat now sends `failures`: the name, summary, and exit code of each failed check. The
sensor API checks that the list names the failed checks in order, and its status route returns
the list. Check names must be lowercase hyphenated words, so each name is safe as a Prometheus
label value. All 22 live check names fit that rule.

The sensor API exports three gauges at `/metrics`:

- `ihv_watchdog_heartbeat_age_seconds`, with the dead-man's observation age rule.
- `ihv_watchdog_check_failing`, one series for each failed check.
- `ihv_watchdog_check_exit_code`, when the check has an exit code.

[mac-watchdog-alerts.yaml](../../../../k8s/monitoring/mac-watchdog-alerts.yaml) adds a
ServiceMonitor and three critical rules: `IHVLoRaWANDeliveryFailing`,
`IHVMacWatchdogCheckFailing`, and `IHVMacWatchdogMetricsMissing`. The two ChirpStack dead-man
alerts now stand down while their heartbeat is younger than 180 seconds.

The code review changed three points before the commit:

- The rules do not read the heartbeat age. The email bridge sends recovery emails, so an age
  limit would make every failed check look recovered when the watchdog stops. A stale heartbeat
  now keeps its last failed checks, and the dead-man alerts on the age.
- The rules read both heartbeats. The backup dead-man stands down while its heartbeat is fresh,
  so a backup check must also alert when only the backup heartbeat names it.
- The exported age adds any delay between the Mac observation and the receipt, as the dead-man
  Jobs do. Without it, a heartbeat with an old observation time would hide the dead-man alert.

A follow-up for the tests: `replay_alert_rule()` replays one rule, so
`test_mac_watchdog_alerts.py` runs promtool itself. A list of rules in the shared helper would
remove that copy.

### Deploy

Commit `282283e8` holds slices 3 and 4. We deployed them in this order on December 14:

1. The watchdog, from a clean worktree at `282283e8`, at 07:07 UTC. The live API accepted both
   heartbeats with HTTP 204, and only `delivery-backlog` failed, with 7,826 rows pending.
2. Sensor image `4912bc02` on `map-sensor-ingestion`, at 07:19 UTC. The rollout also applied
   the `ry-gpu-06` exclusion from `c220de37`. `/metrics` in a new Pod returned both heartbeat
   ages and `delivery-backlog` as failing.
3. `mac-watchdog-alerts.yaml` and `ihv-cronjob-alerts.yaml`, at 07:20 UTC. The second file also
   applied the `thingsboard-mirror-refresh` names from `8b398df6`. That CronJob does not exist
   yet, so the names have no effect.
4. The same image on `ihv-alert-audit`, at 07:21 UTC. The schema files changed only their
   imports since `dfad047d`, so the schema Job did not run. `query_alert_delivery_audit.sh`
   works again.

The first image pipeline (97733) pushed `4912bc02` and then failed. Since `84613d01` Kaniko
pushes an OCI manifest, and the digest lookup asked only for Docker v2 manifests, so the
registry answered 404. Commit `a0dd4dda` accepts both types, and pipeline 97734 published the
image.

A probe Pod read both Prometheus replicas at 07:24 UTC:

```text
alerts [('IHVLoRaWANDeliveryFailing', 'delivery-backlog', 'firing')]
rules [('IHVLoRaWANDeliveryFailing', 'firing', 'ok', None), ('IHVMacWatchdogCheckFailing', 'inactive', 'ok', None), ('IHVMacWatchdogMetricsMissing', 'inactive', 'ok', None), ('IHVChirpStackArchiveDeadmanStale', 'inactive', 'ok', None), ('IHVChirpStackArchiveBackupStale', 'inactive', 'ok', None)]
```

Both replicas returned the same alerts and rules. The bridge sent
`IHVLoRaWANDeliveryFailing[check=delivery-backlog]` at 07:24:06 UTC (audit row
`bf94eb34-036e-48db-91f6-4b3ed54f7666`). The alert clears when the drain ends and the check
passes. Until then, the digest every 4 hours lists it.

## Slice 5: rule-engine alerts

Commit `4370cae3` sets `METRICS_ENABLED` and `METRICS_ENDPOINTS_EXPOSE` on the rule engine. We
applied it at 07:33:15 UTC on December 14, and the rolling restart ended at 07:39:44 UTC. The
new Pods `-4q4lj` and `-njppd` logged no RECEIVED INVALID MESSAGE. Each Pod serves these
counters at `/actuator/prometheus` on port 8080:

- `ruleEngine_Main_total`, `ruleEngine_HighPriority_total`, and
  `ruleEngine_SequentialByOriginator_total`, with `statsName` and `tenantId="system"`.
- `jsInvoke_total` and `tbelInvoke_total`, with `statsName`.

Main skips failed messages, so a fault there counts `failedMsgs` or `timeoutMsgs`. HighPriority
retries without limit, so a fault there counts only `tmpFailed` or `tmpTimeout`. LoRaWAN
telemetry goes to Main.

Commit `3a311ad8` adds
[rule-engine-monitoring.yaml](../../../../sensors/thingsboard/k8s/native/rule-engine-monitoring.yaml):
a headless Service, a ServiceMonitor, and three critical rules. The code review changed two
points before the commit:

- `increase()` removes the metric name. The three queues of one Pod then had the same labels,
  and promtool showed that Prometheus rejects the rule at each evaluation. The ServiceMonitor
  now copies the queue and the script engine into the `queue` and `engine` labels. The tests
  apply the relabel steps of the manifest and give each Pod all three queues.
- A 15-minute window with a 10-minute `for` fired on one burst. The rules now use a 5-minute
  window. One burst leaves the window before the `for` ends, and the December 12 rate still
  fires the alert after about 11 minutes.

Nine mutations each failed a test: each relabel step removed, a `labeldrop` step added, an
unanchored emulation, a 15-minute window in each rule, threshold 0, `for: 0m`, and the retry
counters removed.

### Timeouts under the drain

From 07:35 to 07:48 UTC the new Pods logged 10 Save Timeseries timeouts on Main. The drain
replays each reading with its uplink time in the metadata `ts`. All 10 readings are in `ts_kv`
with every key, so the database write ended after the timeout. One reading timed out on both
Pods. At 07:58 UTC `-4q4lj` counted 9 timeouts in 25 minutes and `-njppd` counted 3. The alert
needs more than 10 in 5 minutes. Both Pods showed 0 retries, 0 failed messages, and 0 failed
scripts. The commit message rounds the timeout rate to 0.2 a minute, and the counts here are
exact.

### Rule-engine deploy

We applied `rule-engine-monitoring.yaml` at 07:59:59 UTC. A probe Pod read both Prometheus
replicas at 08:00 UTC:

```text
up [('thingsboard-native-rule-engine-78884cc94f-4q4lj', '1'), ('thingsboard-native-rule-engine-78884cc94f-njppd', '1')]
kept ruleEngine_*_total with queue Main, HighPriority, SequentialByOriginator (16 series each); jsInvoke_total engine js and tbelInvoke_total engine tbel (10 series each)
rules [('IHVThingsBoardRuleEngineFailing', 'inactive', 'ok', None), ('IHVThingsBoardRuleScriptFailing', 'inactive', 'ok', None), ('IHVThingsBoardRuleEngineMetricsMissing', 'inactive', 'ok', None)]
```

With one sample for each series, `increase()` returned nothing, so that probe could not show
the label fix. A second probe at 08:05 UTC read the alert expression on both replicas:

```text
failed-5m [('...-4q4lj', 'HighPriority', 0.0), ('...-4q4lj', 'Main', 0.0), ('...-4q4lj', 'SequentialByOriginator', 0.0), ('...-njppd', 'HighPriority', 0.0), ('...-njppd', 'Main', 1.2), ('...-njppd', 'SequentialByOriginator', 0.0)]
alerts []
rules [('IHVThingsBoardRuleEngineFailing', 'inactive', 'ok', None), ('IHVThingsBoardRuleScriptFailing', 'inactive', 'ok', None), ('IHVThingsBoardRuleEngineMetricsMissing', 'inactive', 'ok', None)]
```

The expression returns one row for each Pod and queue, and each rule has no error.

### Follow-ups

- A Pod whose consumer stops without timeouts adds no failed or timed-out count. A rule node
  that sends a message to its Failure branch counts a success, and only the script alert sees a
  failed script. The freshness alert and the Mac sink checks still see both, more slowly.
- A rolling update moves partitions at each Pod start and stop. Several bursts above 10 within
  a few minutes can fire the alert. The native README states this.
- The queue regex occurs three times in the manifest. The test helpers repeat the resource
  names and the promtool input shape.

## Slice 6: stalled rule-engine Pod

The first follow-up above asks for an alert on a Pod whose consumer stops. The scrape keeps no
Kafka lag, so `IHVThingsBoardRuleEngineStalled` uses the progress of `totalMsgs` on the Main
queue. It fires when one Pod processes no Main message in 15 minutes while the Pods together
still process, for 10 minutes. A stop of all input stays with the freshness alert.

Range queries from 08:02 to 19:50 UTC on December 14, at 1-minute steps:

| Pod     | Lowest Main count in 10 minutes | Lowest in 15 minutes |
| ------- | ------------------------------- | -------------------- |
| `4q4lj` | 132.2                           | 209.9                |
| `njppd` | 64.4                            | 93.4                 |

The full alert expression returned no series over the same 13 hours. Promtool tests cover a
stall that is still pending at minute 30 and fires at minute 36, a slow Pod with one message
each minute, and two idle Pods.

We saved the live PrometheusRule as
[prometheusrule-before-stalled.yaml](prometheusrule-before-stalled.yaml) and applied the
manifest at 19:55:45 UTC. The server diff added only the new rule.
