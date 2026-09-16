# September 14 alert investigation

Status at 14:23 UTC (07:23 Pacific): storage failures remain active. No workload, resource, or
alert configuration was changed. No infrastructure repair is claimed.

## Central storage failures

The Influx snapshot and watchdog fail before their application containers start. Both target
`nrp-c16.nysernet.org` and mount `influx-backup-central` in `nrp-thingsboard`. Snapshot runs
since 13:15 UTC exceed their 900-second deadline. Watchdog runs at 13:37 and 14:07 exceed their
600-second deadline.

The repeated event is:

```text
MountVolume.MountDevice failed for volume "pvc-8a0b78bf-45c1-48b1-b245-b110fefaceb9"
rpc error: code = Aborted desc = an operation with the given Volume ID
0001-000c-rook-central-0000000000000002-5574983f-588e-4346-8062-359f25d2c316 already exists
```

The last snapshot success was 13:00:52. The last watchdog success was 13:07:42. The active
snapshot pod at capture was `influxdb-metadata-snapshot-29823255-mfrr8`. The affected PVC is
RWO, storage class `rook-ceph-block-central`. Do not move its consumers independently without
checking all volume users and attachment state.

The Dagster health checker itself runs successfully enough to report the fault, then exits 1 as
designed. Its 14:10 run reported this pending application pod:

- Namespace: `ihv-cenic`
- Pod: `dagster-run-3d7b1172-0213-4733-b6e5-ff6072f39bf0-dqlhh`
- Node: `tu.gp-engine.greatplains.net`
- PVC: `map-dagster-data-v6`, RWX, `rook-cephfs-central`
- PV: `pvc-20153166-c094-4f68-8aa4-11c2c39e798d`
- CSI volume: `0001-000c-rook-central-0000000000000001-17511340-040b-42c2-9f6c-7d29293d24c7`
- Event: `Aborted`, an operation with this volume ID already exists.

An existing mount also fails a read-only probe on `cph-blade16.humboldt.edu`. The running
webserver executes `python -c 'print(...)'` successfully, but this filesystem probe prints its
start marker and exceeds the 15-second timeout:

```sh
gtimeout 15 kubectl -n ihv-cenic exec deploy/map-dagster-webserver -- \
  python -u -c 'import os; print("starting PVC stat", flush=True); print(os.stat("/var/lib/map-ingestion/reports").st_mode)'
```

Observed output: `starting PVC stat`. Exit status: 124. This distinguishes a blocked storage
operation from an unavailable exec transport. It does not prove whether the fault is in the
storage backend, CSI, node client, or their network.

## Dagster daemon unavailable

`map-dagster-daemon-85c75bc8cb-bsqvf` on `cph-blade16.humboldt.edu` was OOM-killed at 13:39:07
UTC and still had no running container at 14:23. Its limit is 2 GiB. Prometheus recorded a
maximum working set of 2,088,443,904 bytes in the preceding eight hours. The last logs include
user-code-server timeouts and a lost heartbeat.

The direct runtime probe returns `container not found ("daemon")`. The Deployment has no
available replica. This prevents normal scheduling. The OOM is confirmed. The cause of its
growth and failure to restart is not yet established. Storage stalls may contribute, but that
connection is unproven. Increasing memory alone would not establish that the blocked filesystem
is healthy.

## Archive dead-man scheduling gaps

Historical Prometheus Job creation and completion samples show two matching gaps:

| Last Job created | Last success | Next Job created | Creation gap |
| ---------------- | ------------ | ---------------- | ------------ |
| 11:18:00         | 11:18:54     | 11:23:44         | 5m 44s       |
| 12:53:00         | 12:53:55     | 12:58:44         | 5m 44s       |

Ten-minute lookbacks of `kube_job_created` contain no intervening dead-man Jobs. These gaps
explain the stale-success alerts and implicate cluster scheduling. They do not establish a Mac
watchdog outage or the underlying controller cause. At 14:23:44, last success was 14:22:50 and
the 14:23 Job was running. Recovery is confirmed for the recent check, not for the intermittent
scheduling fault.

## ThingsBoard memory

The specific PostgreSQL underuse alert was no longer firing at the live check.
`thingsboard-native-postgres-1` is currently a standby: `pg_is_in_recovery()` is true.
PostgreSQL reserves 12 GiB and reports `shared_buffers=1536MB`. Current working-set use was 145
MiB. The three-instance cluster reports healthy.

A 72-hour maximum of `container_memory_usage_bytes` for the same pod name was 10,376,073,216
bytes (9.66 GiB), from its previous container on `hcc-nrp-shor-c5317.unl.edu`. The current
replacement is on `storage-03.ts.fresnostate.edu`. Thus the low current sample does not justify
shrinking capacity without accounting for replica replacement and role changes. No database
memory allocation was changed.

## Platform handoff and verification

The current account cannot read nodes or pods/logs in `rook-central`. Platform operators need
to inspect the listed CSI volume operations and node clients, central Ceph health, and the
CronJob controller timeline at both scheduling gaps. They also need to inspect why the
OOM-killed daemon container has not restarted. No support message was sent during this
investigation.

After intervention, rerun the exact filesystem probe, verify both affected PVCs mount, confirm
a real snapshot and watchdog execution completes, and verify the Dagster daemon heartbeat
advances and the pending run progresses. A healthy Pod phase or cleared alert alone is
insufficient. Preserve the controller/CSI cause and repair evidence separately from application
recovery.

Evidence captured locally under `/tmp/ihv-alert-investigation-20260914/` and
`/tmp/ihv-alerts-20260914-*.json`: namespace Job/Pod snapshots, events, daemon logs, PostgreSQL
status, current alerts, and historical Prometheus samples.

## User-requested pod restart

After the initial investigation, the user authorized a deliberate restart. Deleted these three
pods with normal graceful deletion and `--wait=false`:

- `dagster-run-3d7b1172-0213-4733-b6e5-ff6072f39bf0-dqlhh`
- `map-dagster-daemon-85c75bc8cb-bsqvf`
- `map-dagster-webserver-664d4447df-8vrd4`

Their controllers created replacements on `sdsmt.gp-argo.greatplains.net`:

- `dagster-run-3d7b1172-0213-4733-b6e5-ff6072f39bf0-gclsn`
- `map-dagster-daemon-85c75bc8cb-wvq6l`
- `map-dagster-webserver-664d4447df-xnhc2`

The volume attachment succeeded, but after approximately two minutes the new webserver reported
the same `FailedMount` / `Aborted` / volume operation already exists error for
`pvc-20153166-c094-4f68-8aa4-11c2c39e798d`. All three replacements remained in
`ContainerCreating`. The old daemon remained `Terminating`. The old webserver container exited.
No force deletion was used. Application pod restart on a different node therefore did not
restore storage access. This result does not identify the underlying Ceph or CSI cause.

Evidence: `/tmp/ihv-dagster-restart-before.json`, `/tmp/ihv-dagster-restart-after.json`, and
`/tmp/ihv-dagster-restart-events.json`.
