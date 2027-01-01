# IHV Monitor-to-Rule Coverage

This table is the runbook selected by the `runbook=ihv-monitoring` alert label. Prometheus is
the authoritative outage detector. The namespace-owned `ihv-prometheus-alert-email` CronJob
delivers firing and recovery transitions of critical alerts by email and Slack. The
`ihv-prometheus-alert-digest` CronJob sends all other IHV alerts in one digest at 03, 07, 11,
15, 19, and 23 o'clock Pacific. See
[severity routing](README.md#severity-routing-and-the-warning-digest). Central Alertmanager
retains its cluster-owned routes. The external Mac Studio monitor checks Prometheus and
Alertmanager from outside their Kubernetes failure domain.

## Notification ownership during migration

Independent Splat Jobs use `ihv-batch-job-reliability` in the existing monitoring namespace.
Coverage includes `video-splat-*`, `colmap-sfm-*`, `train-3dgs-*` and `export-splat-*`.
`IHVBatchJobFailed` reports a terminal failure for 6 hours after it occurs, as a warning.
`IHVBatchJobDisappeared` reports an unknown outcome when an active Job's metrics vanish without
a terminal result. `IHVBatchJobNearDeadline` warns after 80 percent of the deadline for one
minute. The email bridge sends critical alerts at once, and the digest lists warning alerts.
The bridge queues external diagnostic capture to S3 for every severity. Pending captures
survive alert expiry and retry independently of notification state. See the
[capture contract](README.md#independent-batch-jobs).

Standalone data-protection Jobs use `IHVDataProtectionJobFailed` in the same PrometheusRule.
This warning goes to the warning digest, and no failure bundle is saved. See
[standalone data-protection Jobs](README.md#standalone-data-protection-jobs).

| Path                         | Detection             | Notification state                                    | Retained purpose                                                     |
| ---------------------------- | --------------------- | ----------------------------------------------------- | -------------------------------------------------------------------- |
| Prometheus rules             | Authoritative         | Email bridge plus central Alertmanager                | State, severity, dedupe, recovery. Bridge self-health stays external |
| Kubernetes failure wrappers  | Dual-run diagnostics  | Suppressed by `FAILURE_ALERT_NOTIFICATIONS_ENABLED=0` | S3 failure bundles and local transition state                        |
| Mac archive watchdog         | Dual-run local checks | Direct SMTP suppressed                                | Local collection and authenticated aggregate heartbeat               |
| Mac external cluster monitor | Independent           | Direct SMTP enabled                                   | Prometheus, Alertmanager, rule evaluation, and email-bridge health   |

The SMTP Secret carries the legacy suppression flag so every wrapper retains the same behavior.
The Prometheus email bridge and external monitor explicitly override it to `1` because they are
notification owners. Both owners also require the authenticated PostgreSQL delivery-audit path.
That path archives every SMTP message under its UUID/`Message-ID` as `prepared` and then
`smtp-accepted`.

The October 3 recovery moved the cluster bridge to independent audit storage. Natural runs
passed, and 17 actual SMTP-accepted records match West and East. The public audit path is
qualified, and the Studio monitor is deployed. Its natural run passed all five external checks.
Exact synthetic audit writes reached West and East, with notification state retained. Archive
heartbeat checks still use the unavailable Map API. See the
[audit recovery record](incidents/2026-10-03-alert-audit-recovery.md).

## Kubernetes CronJobs

`IHVCronJobRunFailed` covers every listed CronJob except `ihv-failed-job-archive`. That sweeper
runs every five minutes, and its next run archives a failed run. Its staleness rule reports an
outage. The run-failed rule fires when the newest failed Job started after the last successful
run and that condition persists for two minutes. Last-success recording retains five minutes of
observed kube-state-metrics samples. Short scrape gaps therefore do not erase success or create
false stale or run-failure transitions. A later success clears the warning for a retained
failure.

A five-minute range over the latest terminal-failure recording preserves the pending/firing
series across short kube-state-metrics scrape gaps. This prevents one unchanged failure from
rearming its email. The recording requires Kubernetes' terminal `Failed=True` Job condition. A
failed Pod followed by an active or successful retry does not alert.

`IHVCronJobRunNearDeadline` also covers Jobs with `activeDeadlineSeconds` after they consume 80
percent of their deadline. It aggregates by CronJob rather than ephemeral Job name. This
warning excludes the email bridge because its independent freshness monitor owns stalled
execution. Near-deadline warnings send no immediate message. The 4-hour digest lists them.
Latest-run failures and last-success outages retain notification ownership.

`IHVCronJobLastSuccessStale` is authoritative for scheduled-service outages. The recording rule
`ihv:cronjob_success_window_seconds` names each CronJob once, with its listed maximum age, and
the alert compares each last-success age with that window. Its grace window for a CronJob that
has never succeeded equals the listed maximum age. A test requires that this table and the rule
list the same CronJobs with the same ages. A row with a dedicated rule or `None` has no window
in the shared rule. Suspension suppresses the alert but does not reset the creation-time grace
clock. If a CronJob has no recorded success after 30 hours of suspension, the regional S3 copy
alert fires as soon as the schedule is enabled. This intentionally reports that no
CronJob-owned copy has succeeded yet. Check its first run and clear the alert with a verified
success.

NRP kube-state-metrics has gaps of up to an hour. In a gap every CronJob series is missing, so
`IHVCronJobLastSuccessStale`, `IHVAlertAuditBackupStale`, `IHVChirpStackArchiveEastCopyStale`,
and `IHVPrometheusAlertEmailStale` hold only while `kube_cronjob_info` reports our CronJobs. On
January 1, 2027 the gaps fired the last three falsely while each backup passed.
`IHVKubeStateMetricsMissing` reports a gap of 20 minutes in the digest, and
`IHVKubeStateMetricsMissingLong` reports a gap of 3 hours at once, longer than the shortest
backup window. The two archive dead-man rules need no guard: they hold only while the Mac
heartbeat is also stale or missing.

The Ceph preflight stops each run of `ihv-data-mirror-pacific` while `rook-pacific` reports
`PG_AVAILABILITY`. `IHVCronJobLastSuccessStale` and `IHVCronJobRunFailed` pause for that
CronJob through `ihv:cronjob_ceph_paused:group` until the flag has been clear for two days. The
first daily run after the repair then has time to finish within its 20-hour deadline. The pause
ends by itself, and it ends too if the Ceph series is missing for two days.

The October 7 Dagster East copy has a retained CronJob-owned success and a published receipt.
Its independent East-only full readback matched all 91,688 files with zero differences. The
30-hour freshness rule is deployed. All three reliability rules loaded with healthy
evaluations. Dagster East has current last-success metrics and no stale alert. See the
[qualification record](incidents/2026-10-07-application-field-monitoring.md).

| Namespace         | CronJob                                      | Schedule            | Maximum last-success age             | Prior/custom monitor                                                                           |
| ----------------- | -------------------------------------------- | ------------------- | ------------------------------------ | ---------------------------------------------------------------------------------------------- |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman`             | Every minute        | 180 seconds, dedicated critical rule | Direct SMTP dead-man                                                                           |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman`      | Every minute        | 180 seconds, dedicated critical rule | Encrypted archive backup state                                                                 |
| `ihv-cenic`       | `chirpstack-archive-backup-east`             | Every hour          | 3 hours, dedicated critical rule     | East CephFS encrypted archive copy                                                             |
| `nrp-thingsboard` | `ihv-prometheus-alert-email`                 | Every minute        | 420 seconds, dedicated critical rule | External monitor and Alertmanager                                                              |
| `nrp-thingsboard` | `ihv-prometheus-alert-digest`                | 4-hourly Pacific    | 10 hours                             | Warning digest at 03, 07, 11, 15, 19, and 23 o'clock Pacific                                   |
| `ihv-cenic`       | `cvat-import-worker-autoscaler`              | Every minute        | 10 minutes                           | Generic cluster Job monitoring only                                                            |
| `ihv-cenic`       | `ihv-failed-job-archive`                     | Every 5 minutes     | 30 minutes                           | Staleness only, because the next run archives a failed run                                     |
| `ihv-cenic`       | `ihv-pull-stall-recovery`                    | Every minute        | 30 minutes                           | S3 evidence in `_logs/pull-stall/`; `IHVPodImagePullStalled` for reported stalls               |
| `ihv-cenic`       | `map-dagster-run-pod-health`                 | Every 10 minutes    | 30 minutes                           | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `map-postgis-tls-health`                     | Every 15 minutes    | 30 minutes                           | Active database certificate expiry                                                             |
| `ihv-cenic`       | `cvat-postgres-tls-health`                   | Every 15 minutes    | 30 minutes                           | Certificate expiry and reload health; suspended before source rollout                          |
| `ihv-cenic`       | `cvat-postgres-walg-check`                   | Every 15 minutes    | 30 minutes                           | WAL-G slot, newest base backup age, and `wal-verify` from that backup                          |
| `nrp-thingsboard` | `thingsboard-timescaledb-walg-check`         | Every 15 minutes    | 30 minutes                           | WAL-G slot, newest base backup age, and `wal-verify` from that backup                          |
| `nrp-thingsboard` | `thingsboard-native-postgres-walg-check`     | Every 15 minutes    | 30 minutes                           | WAL-G slot, newest base backup age, and `wal-verify` from that backup                          |
| `ihv-cenic`       | `map-postgis-west-walg-check`                | Every 15 minutes    | 30 minutes                           | WAL-G slot, newest base backup age, and `wal-verify` from that backup                          |
| `ihv-cenic`       | `ihv-alert-audit-postgres-walg-check`        | Every 15 minutes    | 30 minutes                           | WAL-G slot, newest base backup age, and `wal-verify` from that backup                          |
| `ihv-cenic`       | `label-studio-postgres-walg-check`           | Every 15 minutes    | 30 minutes                           | WAL-G slot, newest base backup age, and `wal-verify` from that backup                          |
| `ihv-cenic`       | `ihv-admin-change-watch`                     | Every 15 minutes    | 30 minutes                           | Writes by other accounts, Pod kills without a cause, and smaller workloads. Not applied yet    |
| `nrp-thingsboard` | `influxdb-metadata-snapshot`                 | Every 15 minutes    | 45 minutes                           | InfluxDB chart watchdog path                                                                   |
| `nrp-thingsboard` | `influxdb-metadata-snapshot-central`         | Every 15 minutes    | 45 minutes                           | InfluxDB chart watchdog path                                                                   |
| `nrp-thingsboard` | `influxdb-watchdog`                          | Minutes 7 and 37    | 3 hours                              | InfluxDB chart watchdog path                                                                   |
| `nrp-thingsboard` | `influxdb-snapshot-check-west`               | Minutes 7 and 37    | 3 hours                              | InfluxDB chart watchdog path                                                                   |
| `nrp-thingsboard` | `influxdb-snapshot-check-central`            | Minutes 7 and 37    | 3 hours                              | InfluxDB chart watchdog path                                                                   |
| `ihv-cenic`       | `ihv-cephfs-free-space-health`               | Hourly              | 3 hours                              | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `ihv-weather-gov-observation-sync`           | Hourly              | 3 hours                              | Generic cluster Job monitoring only                                                            |
| `nrp-thingsboard` | `influxdb-standby-reconcile`                 | Hourly              | 3 hours                              | InfluxDB chart reconciliation path                                                             |
| `ihv-cenic`       | `direct-odm-state-backup-s3`                 | Daily 09:11 UTC     | 30 hours                             | Verified S3 approval and history archive                                                       |
| `ihv-cenic`       | `direct-odm-state-backup-pacific`            | Daily 09:21 UTC     | 30 hours                             | Verified Pacific approval and history archive                                                  |
| `ihv-cenic`       | `direct-odm-state-backup-east`               | Daily 04:31 UTC     | 30 hours                             | Verified East approval and history archive                                                     |
| `ihv-cenic`       | `cvat-backend-backup-west`                   | Daily 06:07 UTC     | 30 hours                             | Verified encrypted CVAT backend files                                                          |
| `ihv-cenic`       | `cvat-backend-backup-central`                | Daily 06:17 UTC     | 30 hours                             | Verified encrypted CVAT backend files                                                          |
| `ihv-cenic`       | `cvat-backend-backup-east`                   | Daily 06:27 UTC     | 30 hours                             | Verified encrypted CVAT backend files                                                          |
| `ihv-cenic`       | `cvat-coordinated-backup-east`               | Daily 06:47 UTC     | 30 hours                             | Matching capture and database/backend restore verified; daily enabled                          |
| `ihv-cenic`       | `map-dagster-artifacts-east`                 | Daily 04:13 UTC     | 30 hours                             | Full East-only receipt readback qualified the scheduled copy                                   |
| `ihv-cenic`       | `regional-s3-artifacts-central`              | Daily 05:37 UTC     | 30 hours                             | Central log and approval copy; enabled after readback                                          |
| `ihv-cenic`       | `s3-bucket-mirror-east`                      | Daily 09:23 UTC     | 30 hours                             | Whole-bucket copy-only mirror to East `ihv-cenic-mirror`; enabled after seed                   |
| `ihv-cenic`       | `regional-s3-artifacts-east`                 | Daily 05:47 UTC     | 30 hours                             | East log and approval copy; enabled after readback                                             |
| `ihv-cenic`       | `ihv-data-mirror-east`                       | Daily 10:13 UTC     | 30 hours                             | East CephFS copy of the shared IHV data                                                        |
| `ihv-cenic`       | `ihv-data-mirror-pacific`                    | Daily 10:13 UTC     | 30 hours                             | Pacific CephFS copy of the shared IHV data; alerts pause on `rook-pacific` PG_AVAILABILITY     |
| `ihv-cenic`       | `qdrant-snapshot-east`                       | Daily 03:43 UTC     | 30 hours                             | Qdrant snapshot on East CephFS                                                                 |
| `ihv-cenic`       | `jhub-proxy-restart`                         | Daily               | 30 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `nrp-thingsboard` | `influxdb-backup`                            | Daily               | 30 hours                             | InfluxDB chart backup path                                                                     |
| `nrp-thingsboard` | `influxdb-backup-central`                    | Daily               | 30 hours                             | InfluxDB chart backup path                                                                     |
| `nrp-thingsboard` | `influxdb-backup-south-east`                 | Daily               | 30 hours                             | InfluxDB South-East full backup path                                                           |
| `nrp-thingsboard` | `thingsboard-native-postgres-backup`         | Daily               | 30 hours                             | Generic cluster Job monitoring only                                                            |
| `nrp-thingsboard` | `thingsboard-mirror-refresh`                 | 04:40 and 16:40 UTC | 30 hours                             | Wakes the South-East mirror (not Pacific), waits for streaming, and hibernates it              |
| `ihv-cenic`       | `ihv-reference-ingest-coordinator`           | Daily               | 40 hours                             | CPU check that starts the GPU writer Job, with generic Job monitoring                          |
| `ihv-cenic`       | `ihv-reference-ingest-nightly`               | On change           | None                                 | Suspended GPU writer Jobs, with failed-run and near-deadline rules only                        |
| `ihv-cenic`       | `ihv-sort-unsorted-nightly`                  | Daily               | 40 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `ihv-s3-to-cephfs-nightly`                   | Daily               | 50 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `cephfs-webdav-restart`                      | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `dagster-webdav-restart`                     | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `ihv-mcp-restart`                            | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `ihv-purpleair-sync-restart`                 | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `jhub-hub-restart`                           | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `map-dagster-restart`                        | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `map-stac-api-restart`                       | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `ihv-cenic`       | `qdrant-restart`                             | Every two days      | 60 hours                             | Wrapper SMTP and S3 diagnostics                                                                |
| `nrp-thingsboard` | `influxdb-restore-drill`                     | Weekly              | 8 days                               | InfluxDB chart restore-drill path                                                              |
| `ihv-cenic`       | `cvat-postgres-walg-backup`                  | Weekly              | 8 days                               | Remote WAL-G base backup of CVAT PostgreSQL West                                               |
| `nrp-thingsboard` | `thingsboard-timescaledb-walg-backup`        | Weekly              | 8 days                               | Remote WAL-G base backup of TimescaleDB West                                                   |
| `nrp-thingsboard` | `thingsboard-native-postgres-walg-backup`    | Weekly              | 8 days                               | Remote WAL-G base backup of the ThingsBoard native PostgreSQL                                  |
| `ihv-cenic`       | `map-postgis-west-walg-backup`               | Weekly              | 8 days                               | Remote WAL-G base backup of Map PostGIS West                                                   |
| `ihv-cenic`       | `ihv-alert-audit-postgres-walg-backup`       | Weekly              | 8 days                               | Remote WAL-G base backup of the alert-audit PostgreSQL                                         |
| `ihv-cenic`       | `label-studio-postgres-walg-backup`          | Weekly              | 8 days                               | Remote WAL-G base backup of the Label Studio PostgreSQL                                        |
| `nrp-thingsboard` | `influxdb-restore-drill-central`             | Weekly              | 8 days                               | InfluxDB chart restore-drill path                                                              |
| `ihv-cenic`       | `ihv-image-parity`                           | Monday 16:30 UTC    | 8 days                               | Live images and workloads that differ from the repository. Not applied yet                     |
| `nrp-thingsboard` | `ihv-cluster-node-review`                    | Monday 16:00 UTC    | 8 days                               | Node registry review deadlines                                                                 |
| `ihv-cenic`       | `cvat-postgres-walg-retention`               | Monthly on day 2    | 33 days                              | Restore check of the WAL-G archive of CVAT PostgreSQL West, then the 30-day purge              |
| `nrp-thingsboard` | `thingsboard-timescaledb-walg-retention`     | Monthly on day 3    | 33 days                              | Restore check of the WAL-G archive of TimescaleDB West, then the 30-day purge                  |
| `nrp-thingsboard` | `thingsboard-native-postgres-walg-retention` | Monthly on day 4    | 33 days                              | Restore check of the WAL-G archive of the ThingsBoard native PostgreSQL, then the 30-day purge |
| `ihv-cenic`       | `map-postgis-west-walg-retention`            | Monthly on day 5    | 33 days                              | Restore check of the WAL-G archive of Map PostGIS West, then the 30-day purge                  |
| `ihv-cenic`       | `ihv-alert-audit-postgres-walg-retention`    | Monthly on day 6    | 33 days                              | Restore check of the WAL-G archive of the alert-audit PostgreSQL, then the 30-day purge        |
| `ihv-cenic`       | `label-studio-postgres-walg-retention`       | Monthly on day 7    | 33 days                              | Restore check of the WAL-G archive of the Label Studio PostgreSQL, then the 30-day purge       |
| `ihv-cenic`       | `ihv-alert-audit-backup-west`                | Hourly at :11       | 3 hours, `IHVAlertAuditBackupStale`  | Independent alert audit backup in West                                                         |
| `ihv-cenic`       | `ihv-alert-audit-backup-central`             | Hourly at :21       | 3 hours, `IHVAlertAuditBackupStale`  | Independent alert audit backup in Central                                                      |
| `ihv-cenic`       | `ihv-alert-audit-backup-east`                | Hourly at :31       | 3 hours, `IHVAlertAuditBackupStale`  | Independent alert audit backup in East                                                         |

## Direct metric replacements

| Existing monitor                                  | Prometheus rule                                  | Source metric                                          | Cutover state                     |
| ------------------------------------------------- | ------------------------------------------------ | ------------------------------------------------------ | --------------------------------- |
| CephFS hourly `statvfs` threshold at 500 GB       | `IHVCephFSFreeSpaceLow`                          | `kubelet_volume_stats_available_bytes`                 | Dual-run. Wrapper mail suppressed |
| Missing CephFS capacity observation               | `IHVCephFSFreeSpaceMetricsMissing`               | `absent(kubelet_volume_stats_available_bytes)`         | Prometheus authoritative          |
| ThingsBoard/InfluxDB workload and database alerts | Existing `IHVWorkload*` and `IHVInfluxDB*` rules | kube-state-metrics, cAdvisor, InfluxDB ServiceMonitors | Prometheus authoritative          |

## Application and active field checks

`map-dagster-run-pod-health` checks launcher Pods and a database-backed GraphQL run read. It
requires the configured repository as well as a passing HTTP response. The Influx service
watchdog requires every approved source timestamp across the 25 active LoRaWAN devices. Its 105
fields retain the existing 240-minute limit. A recent diagnostic or unrelated point cannot hide
missing field telemetry. ATMOS and matric response checks measure packet arrival. They do not
qualify every decoded scalar or historical completeness. See the
[monitoring record](incidents/2026-10-07-application-field-monitoring.md).

## PurpleAir collector

`ihv-purpleair-sync` is a Deployment. Its service runs the one-shot sync every 10 minutes and
publishes cycle metrics. The rules in the `ihv-purpleair-sync-reliability` PrometheusRule alert
in three cases. No cycle succeeded for 30 minutes, Prometheus has not scraped the metrics for
15 minutes, or the container restarts. One failed cycle sends no alert. Each failed cycle saves
its log under `_logs/deployment/ihv-cenic/ihv-purpleair-sync/` in S3. The
`ihv-purpleair-sync-restart` CronJob restarts the Deployment every two days. See the
[PurpleAir README](../../sensors/purpleair/README.md).

## Mac Studio archive checks

The local watchdog continues to evaluate these checks because they require host, Docker
Compose, local PostgreSQL, filesystem, or internal state access:

- `primary-broker-process`
- `private-broker-process`
- `archive-consumer-process`
- `replay-worker-process`
- `mqtt-bridge`
- `application-receipt-freshness`
- `gateway-receipt-freshness`
- `post-rollout-qos`
- `delivery-backlog`
- `delivery-thingsboard`
- `delivery-influxdb`
- `delivery-postgres-http`
- `container-restarts`
- `disk-utilization`
- `nextcloud-temp-files`
- `media-sidecars`
- `media-trash`
- `media-holds`
- `nightly-upload`
- `media-landing`
- `nextcloud-push`
- `upload-bisync`
- `archive-parity`
- `archive-backup`
- `core-backup`
- `service-state-backup`
- `checksum-audit`

The cluster heartbeat stores the aggregate `healthy` state, the failed-check names, and the
summary and exit code of each failed check. The sensor API exports the heartbeat age, the
failed-check names, and their exit codes at `/metrics`. The summaries stay out of the shared
Prometheus. [mac-watchdog-alerts.yaml](mac-watchdog-alerts.yaml) gives each failed check its
own critical alert, so a second failure is not hidden behind the first:

- `IHVLoRaWANDeliveryFailing` covers the `delivery-*` checks.
- `IHVMacWatchdogCheckFailing` covers every other check, and shows its exit code.
- `IHVMacWatchdogMetricsMissing` fires when Prometheus has no heartbeat series for 10 minutes.

The rules read both the `chirpstack-archive` and `chirpstack-archive-backup` heartbeats, and a
backup check that fails in both sends one alert. A stale heartbeat keeps its last failed
checks, so a stopped watchdog sends no recovery email. The dead-man alerts
`IHVChirpStackArchiveDeadmanStale` and `IHVChirpStackArchiveBackupStale` now fire only when the
heartbeat is older than 180 seconds or its metrics are missing. The exported age counts from
the Mac observation time, as the dead-man Jobs do. The authorized
`/chirpstack-integration/watchdog-heartbeat` route returns the summary of each failed check.

## LoRaWAN delivery

The Mac archive replay is the only path from ChirpStack to ThingsBoard. Three kinds of check
watch it:

- `IHVThingsBoardLoRaWANStale` and `IHVThingsBoardLoRaWANFreshnessMissing` are critical
  Prometheus rules. They read the newest LoRaWAN reading that ThingsBoard stored, through a
  CloudNativePG exporter query. See
  [the native ThingsBoard README](../../sensors/thingsboard/k8s/native/README.md#lorawan-freshness-alert).
- The Mac watchdog checks each delivery sink: `delivery-thingsboard`, `delivery-influxdb`, and
  `delivery-postgres-http`. Prometheus sends `IHVLoRaWANDeliveryFailing` for each failed sink
  check.
- `IHVThingsBoardRuleEngineFailing` and `IHVThingsBoardRuleScriptFailing` read the queue and
  script counters of each rule-engine Pod. They name the Pod that fails messages, also when the
  other Pods keep storing data. `IHVThingsBoardRuleEngineStalled` names a Pod that processes no
  Main message in 15 minutes while another Pod still processes.
  `IHVThingsBoardRuleEngineMetricsMissing` fires when Prometheus cannot scrape a rule-engine
  Pod. See
  [the native ThingsBoard README](../../sensors/thingsboard/k8s/native/README.md#rule-engine-alerts).

On December 12, 2026 a rule-engine Pod refused LoRaWAN messages for 40 hours while every Pod
stayed ready. The sink check now fails about 15 minutes after the first refused attempt. The
freshness alert fires about 35 minutes after the last stored reading. At the December 12 rate,
the rule-engine alert fires about 11 minutes after a Pod starts to fail messages. See
[the delivery alert record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/sensors/lorawan-delivery-alerts-1214/README.md).

## External failure-domain checks

`com.ihv.external-cluster-monitor` runs every minute on the Mac Studio and sends
transition-based SMTP notifications directly for:

- public Prometheus health.
- public Alertmanager health.
- maximum IHV rule-group evaluation age.
- IHV rule evaluation failures in the last five minutes.
- `ihv-prometheus-alert-email` last-success age as observed by Prometheus.

This path deliberately remains outside Prometheus. It is the independent detector for a total
Prometheus outage, a stopped rule evaluator, an Alertmanager outage, or failure of the
namespace email adapter itself. Its bridge-freshness query retains the latest five minutes of
last-success samples so a short kube-state-metrics scrape gap does not look like a missing
CronJob.

Failure delivery requires two consecutive bad observations, and recovery requires three
consecutive healthy observations. This detects sustained outages. It prevents a new email pair
when a minute-level bridge Job briefly crosses the 420-second freshness boundary.

## Verification

Reconcile rules and the bridge:

```bash
make thingsboard-influxdb-monitoring-reconcile
```

Deploy the independent monitor:

```bash
make ihv-external-cluster-monitor-deploy
```

For a controlled rule test, create a short-lived fixture CronJob. Alternatively, temporarily
evaluate the rule expression against a fixture metric. Do not suspend or delay a production
CronJob merely to manufacture staleness. Confirm both the firing series and its later recovery
through the public Prometheus API. Confirm the corresponding email transition.

## TimescaleDB regional monitoring

`sensors/influxdb/runtime/timescaledb-monitoring.yaml` discovers West, East, and Pacific
Patroni metrics. October 9 readback confirms all three targets, eight required metric families
per region, and volume statistics. The deployed `timescaledb-alerts.yaml` has ten healthy,
inactive evaluations. The rules cover missing targets or metrics, role mismatch, competing
writers, stopped streaming, paused replay, replay byte lag, timeline mismatch, and missing or
low volume space. Thirty focused PromQL checks previously passed. Notification delivery and an
actual regional outage remain untested. Our October 12 acceptance closes the regional recovery
task without those exercises. Existing monitoring stays active. Manual TLS, slot, and replay
checks remain required for actual recovery. No new drill or notification test is required for
closeout. See the
[acceptance record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/native-regional-and-notebook-closeout-2026-10-12.md)
and the
[verification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

See the
[TimescaleDB monitoring procedure](../../sensors/influxdb/runtime/README.md#timescaledb-regional-monitoring)
for expected-role labels, idle-source behavior, and the remaining SQL monitoring gaps.

## Independent audit database monitoring

`alert-audit-monitoring.yaml` includes regional metrics discovery and four reliability rules.
They cover failed or missing targets, stopped or missing East WAL receivers, replay lag above
60 seconds or missing lag data, and WAL claims below 30 percent free or without statistics.
Target and receiver failures must persist for two minutes. Lag and WAL failures must persist
for five minutes. The WAL check uses actual PVC capacity statistics. The lag metric reports
zero when received and replayed WAL positions match, so a caught-up idle source stays healthy.
The rules retain the existing notification owner and do not change writer ownership. All four
deployed rules loaded with healthy, inactive evaluations. The focused suite passed 27 actual
Prometheus replays of failure, missing data, threshold boundaries, and recovery. No production
failure was injected for alarm qualification.

The October 7 tenant drill qualified a partition and controlled withdrawal of West audit
dependencies. Promotion required actual shutdown acknowledgment and a usable East copy. Two
East receiver endpoints passed exact prepared-record readback in 3.86 minutes after ownership
proof. The drill returned the writer and API to West. All five audit rules were then healthy
and inactive, with East streaming and zero replay lag. See the
[handoff procedure](alert-audit-failover.md) and
[drill record](incidents/2026-10-03-alert-audit-recovery.md#october-7-regional-handoff-qualification).

Continued East writer operation remains a separate task. Backup Jobs still select West, and
receiver and lag alarms still assume East is the mirror. An unreachable writer without shutdown
acknowledgment must keep the copy read-only. The drill did not power off a whole region.

## Regional PostgreSQL monitoring

Deployed from `sensors/thingsboard/k8s/regional/`: three metrics Services, one ServiceMonitor,
and alerts for missing regional targets, stopped WAL receivers, replication lag, WAL usage, and
low volume space. Deployment verification remains pending. See
[the regional rollout](../../storage/thingsboard-regional-postgres.md).

Map replica monitoring uses `map/k8s/postgis-regional-monitoring.yaml` and
`map/k8s/postgis-regional-alerts.yaml`. It covers both regional copies and disk space on the
West data claim. Metrics Services and the ServiceMonitor are deployed, and Prometheus found
both regional targets. The source metrics role reached both replicas. Live checks passed for
five metric families and all seven alert expressions. The seven alert rules are deployed.
Prometheus loaded all seven rules with healthy, inactive evaluations. The native West WAL and
sender metrics retired with the native writer on December 18, 2026, and we removed
`map/k8s/postgis-source-monitoring.yaml`. See
[Map replication](../../storage/map-postgis-regional-replication.md).
