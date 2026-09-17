# InfluxDB standby reconcile timeout review

## Finding

The 06:37 UTC reconcile attempt failed while reading an HTTP response on September 17. The
retry recovered. The two latest retained scheduled runs report zero drift. The endpoint and
underlying cause remain unknown. No runtime or timeout change was justified.

## Retained evidence

The failed Pod was `influxdb-standby-reconcile-29827117-v249z`, on
`nautilus-it-gpu06.fullerton.edu`. Its container started at 06:37:07 UTC and exited with code
one at 06:38:08 UTC. The traceback excerpt observed during the earlier West review ended in
`http.client._read_status`, socket `recv_into`, and `TimeoutError: timed out`.

The retry Pod, `influxdb-standby-reconcile-29827117-rbvmd`, ran on
`bw6600-01.ts.fresnostate.edu`. It started at 06:38:19 UTC and exited with code zero at
06:38:20 UTC. Both used the same pinned runtime image. The earlier captured Pod snapshot
preserves these identities and termination states. The Job reported success at 06:38:23 UTC.

The failed Pod is no longer available. A fresh log request returned `NotFound`. The retained
traceback excerpt does not identify the caller, host, or path. The maintained client uses a
60-second HTTP timeout, consistent with the failed container's 61-second lifetime. That timing
does not establish which request failed or explain why it failed.

The reconciler uses these configured endpoints:

- Primary: `http://nrp-thingsboard-influxdb-influxdb2:80`
- Standby: `http://influxdb-standby:80`

The code reads organizations, buckets, users, remotes, and replication streams. It can also
create missing buckets and streams. The available evidence does not select one of these calls.
Recovery on another node does not prove a node defect.

## Current verification

The 12:37 and 13:37 UTC runs both report two buckets, two replication streams, and zero drift.
Both primary and standby list `ihv` and `ihv-lsn50`. The CronJob's last successful time is
13:37:06 UTC. This verifies current metadata reconciliation, not historical data parity or
recovery time during a future outage.

Evidence is in `/tmp/ihv-influx-reconcile-review-20260917/`. The termination evidence comes
from `/tmp/ihv-archive-backlog-review-20260917/pods.json`. The earlier Job-success readback is
in `/tmp/ihv-west-interruption-20260917/recovered-jobs.json`.

## Recurrence capture

Keep this incident watch-only. On another failure, capture the complete traceback and preceding
operator lines before Job cleanup. Record the Pod UID, node, image, start and end times, and
retry result. Identify the HTTP method, host, and path without recording tokens or response
payloads. Correlate same-time endpoint health and namespace events before changing exclusions
or timeouts. Preserve the existing Job retry policy and replication state.
