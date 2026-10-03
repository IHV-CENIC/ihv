# System health and alert audit: October 2, 2026

The system is degraded. Checks ran at 20:24–20:38 UTC, or 13:24–13:38 Pacific, in `ihv-cenic`
and `nrp-thingsboard`. Field telemetry, Map database workflows, email delivery, and several
storage and backup jobs need recovery. A healthy process or landing page did not establish
application health.

The 20:32 UTC Prometheus query returned 93 firing alerts: 13 critical, 79 warning, and one
informational. Counts are a timestamped snapshot. Short-lived Job alerts can change each
minute. No rule was suppressed. No failed Job, Pod, or claim was deleted during this audit.

## Current service evidence

| Surface                           | Result                                                                                                                                           | Limit or failure                                                                                                                                                 |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Prometheus and Alertmanager       | Both health endpoints returned HTTP 200. All 56 scoped IHV alert rules evaluated with health `ok`.                                               | Two of 16 scoped targets were down: West Map PostGIS and ThingsBoard PostgreSQL instance 4.                                                                      |
| STAC and published raster         | Public search and collections returned HTTP 200. TiTiler read metadata for `derived-odm-f-202608171320-004`, sized 21,767 by 19,562 pixels.      | East remains read-only. Its latest replayed transaction is from 10:49:13 Pacific. This is retained catalog delivery.                                             |
| Map database and sensor ingestion | West PostGIS and both ingestion endpoints were unready. The public integration path returned HTTP 503.                                           | The West node at Humboldt remains unavailable. No writable recovery or exclusive writer fencing was proven.                                                      |
| Dagster                           | Both Pods were Ready, but the actual GraphQL request returned HTTP 500.                                                                          | Webserver and daemon logs report connection failures to `map-postgis`. The successful run-Pod health Job does not establish Dagster application health.          |
| Scout and media worker            | Public Scout returned HTTP 500. The worker was in `CrashLoopBackOff`, with 226 recorded restarts.                                                | Its previous container completed in one second with exit code zero and no log output. Its startup contract needs diagnosis.                                      |
| ThingsBoard                       | The primary accepted read-only SQL. Two of three database instances were ready. One local quorum receiver and regional receivers were streaming. | Valkey had no ready endpoint. Core logs repeatedly reported `RedisConnectionFailureException`. The latest device-associated telemetry was from 10:48:44 Pacific. |
| Influx and public sensor reads    | The public health endpoint and read API returned HTTP 200. The 13:07 watchdog passed eight checks, including replication and bridge checks.      | Three allowed field measurements returned no points in the last hour. Healthy storage and HTTP responses do not prove fresh field delivery.                      |
| MCP and Qdrant                    | Authenticated MCP health returned HTTP 200. Qdrant readiness and collection listing returned HTTP 200.                                           | Search quality and fresh-input indexing were not tested in this audit. Anonymous MCP correctly returned HTTP 401.                                                |
| JupyterHub                        | `/hub/health` returned HTTP 200.                                                                                                                 | Notebook spawning was not tested.                                                                                                                                |
| CVAT                              | Public server information returned HTTP 200.                                                                                                     | Consensus, quality-report, and utility workers were unready. This does not establish annotation or worker health.                                                |
| CephFS and backups                | The existing sync and sorter remained blocked. Several backup schedules had stale success alerts.                                                | West Influx snapshot events report a missing CephFS CSI driver on the Fresno node. Pacific backup has an orphaned attachment alert.                              |

## Field telemetry and misleading freshness

A read-only query joined `ts_kv_latest` to `device`. Its newest device record was from 17:48:44
UTC. The eight newest devices were all stale. The samples included SDI, Apogee, SE0X, SE01, and
EM500 devices. Public `temperature`, `uv_a_irradiance_w_m2`, and `atmos_air_temperature_c`
queries returned no readings in the preceding hour.

An unfiltered `ts_kv_latest` maximum was only 38 seconds old. That aggregate included records
that did not join to devices. It must not substitute for field-device freshness. The Influx
watchdog's generic newest-point check also passed. This audit did not identify the source of
those newer non-device records or prove that every field device was delivering before the
outage.

Valkey runs on the same unavailable Humboldt node as West Map PostGIS and ThingsBoard database
instance 4. Core application logs confirm cache connection failures. The timing matches field
staleness, but this audit does not prove that cache loss explains every missing measurement.

## Alert delivery and archive visibility

The email bridge last succeeded at 10:52:41 Pacific. Its latest failed log reports:

```text
RuntimeError: alert delivery audit failed after 2 attempts:
<urlopen error [Errno 111] Connection refused>
```

The required durable audit write failed before the SMTP call. Prometheus evaluation remained
healthy while namespace email delivery was unavailable. Central Alertmanager health does not
prove notification delivery.

Both archive deadmen last succeeded at 10:49 Pacific. Their current checks could not read the
heartbeat through the unavailable sensor API. These alerts establish lost archive visibility.
They do not prove that the Mac archive or encrypted backup stopped.

The Mac hostname did not resolve. A direct SSH attempt to the known local IP timed out. The
independent monitor and current local archive state could not be verified. No test email or
other external message was sent.

## Critical alerts and storage findings

The 13 critical firing alerts comprise three archive/email deadmen, eight stale scheduled-job
success alerts, missing CephFS capacity metrics, and one orphaned volume attachment. The eight
stale schedules are CephFS free-space health, Pacific ODM state backup, PurpleAir, Map database
TLS health, Influx metadata snapshot, West snapshot check, weather observations, and Influx
full backup.

The West metadata snapshot Pod was assigned to `bw6600-01.ts.fresnostate.edu`. Repeated events
report that its CSINode does not contain driver `rook-system.cephfs.csi.ceph.com`. Earlier runs
on that node reached their deadlines. This is distinct from the Pacific claim's mount and
directory-read failures.

The orphaned attachment belongs to `direct-odm-backup-pacific-v1`, using `rook-cephfs-pacific`.
Prometheus reports attachment on `yge-nrp-01.kreonet.net` without a Pod. The claim is still
Bound. Preserve it. No attachment deletion or forced detach occurred.

At the earlier 20:24 snapshot, 34 generic Job-failure alerts were firing. Eighteen referred to
standalone diagnostic or processing Jobs. Fifteen belonged to enabled schedules without a later
success. One had a later successful scheduled run. The last alert is retained failure history,
not evidence that the current schedule is down. Preserve diagnostic history while checking
current execution.

Resource underuse, missing resource metrics, and CPU throttling need separate assessment. No
allocation was reduced to silence a sizing alert.

## Coverage gaps and recovery order

1. Restore exclusive West Map database service, or qualify a fenced recovery. Verify sensor
   ingestion, Dagster, Scout, and the durable notification-audit path afterward.
2. Restore ThingsBoard Valkey and verify fresh active-field telemetry through all stores.
   Preserve healthy database and broker members.
3. Qualify emergency notification delivery with durable auditing that survives Map outages.
4. Restore usable filesystem access and fresh backup execution. Preserve every source claim.
5. Add application and field-freshness checks. Add Dagster East copy freshness after qualifying
   its first scheduled success. Diagnose the media worker's clean-exit loop separately.

The latest Dagster East copy has a CronJob success timestamp, while the coverage guide still
states first success is pending. Its run-failure and near-deadline checks exist, but it is
absent from the last-success freshness rule. Verify the scheduled run before updating that
contract.

Only records changed in this audit. Runtime tests and semantic code review are not needed for
these evidence-only edits. Markdown and prose checks passed. `direnv exec . make lint` passed
the repository documentation gate. The operational probes supply the service evidence.

Evidence: `/tmp/ihv-health-audit-20261002/` holds private raw inventories, API responses, alert
classifications, logs, SQL results, and endpoint probes. The existing
[STAC recovery](2026-10-02-map-stac-readonly-recovery.md) and
[Pacific CephFS incident](2026-10-02-pacific-cephfs-read.md) retain their separate scope.
