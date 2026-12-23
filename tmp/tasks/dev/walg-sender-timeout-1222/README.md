# WAL-G sender time-out, December 22

From 05:11 UTC on December 22 the Map PostGIS West receiver restarted 14 times, and the
ThingsBoard native receiver 3 times. Each time the primary ended the `wal-g` walsender after
the CloudNativePG default `wal_sender_timeout` of 5 s.
[Recheck](../alert-audit-1219/README.md#wal-g-receiver-stream-time-outs)

We cannot change a cluster setting for this fault alone. So we tested whether WAL-G 3.0.10 can
set a longer time-out on its own connection. The test passed, and at 17:36 UTC we gave the
walsender of each of the six archives 60 s.

## Test

Job `walg-sender-timeout-test-1222-r2` ran [the test script](sender_timeout_test.sh) in the
pinned `ihv-wal-g` image on `pas.lasv.net.internet2.edu`. [The generator](gen_job.py) copied
the image, the security context, and the placement from the alert-audit receiver. The script
started a local PostgreSQL 18.7 server with `wal_sender_timeout = 2s`. In each case it started
`wal-g wal-receive`, stopped it with `SIGSTOP` for 15 s, and then let it continue.

| Case        | Connection setting                                    | wal-g after the pause | Walsender PID  | New sender time-outs |
| ----------- | ----------------------------------------------------- | --------------------- | -------------- | -------------------- |
| `control`   | none                                                  | stopped, broken pipe  | 61, then none  | 1                    |
| `pgoptions` | `PGOPTIONS="-c wal_sender_timeout=60s"`               | running               | 164, then 164  | 0                    |
| `service`   | service file with `options=-c wal_sender_timeout=60s` | running               | 265, then 265  | 0                    |
| `control2`  | none                                                  | stopped, broken pipe  | 370, then none | 1                    |

After the pause the `pgoptions` and `service` receivers archived two and three more WAL files.
A `psql` replication connection read `2s` without the option and `1min` with it.
[Log](test.log), [Pod](pod-final.yaml), [Job](job-final.yaml)

Attempt 1 failed in setup, because the script did not make the file store folder. Its log
showed the same `2s` and `1min` values. [Attempt 1 log](attempt1.log),
[Attempt 1 Job](attempt1-job.yaml)

After the run we removed an unused loop variable from the script for shellcheck. The
[Job record](job-final.yaml) holds the script that ran.

We deleted both test Jobs after we saved their records. They held only `emptyDir` data.

## Change

We chose `PGOPTIONS`, because it needs no extra file. The receiver, backup, and check
containers of all six archive manifests set `PGOPTIONS` to `-c wal_sender_timeout=60s`. Our
regional ThingsBoard replicas use the same value on their source connections. The setting
applies only to connections that the archive makes. The writers keep their own 5 s time-out for
their standbys. The retention steps do not connect to a database, so they do not get it.

- `k8s/monitoring/alert-audit-postgres-walg.yaml`
- `map/k8s/postgis-west-walg.yaml`
- `sensors/influxdb/runtime/timescaledb-walg.yaml`
- `sensors/thingsboard/k8s/native/postgres-walg.yaml`
- `vision/cvat/k8s/cvat-postgres-walg.yaml`
- `vision/label-studio/k8s/label-studio-postgres-walg.yaml`

The new test `test_the_walsender_of_the_archive_waits_60_seconds_for_a_reply` failed for all
six manifests before the change and passed after it. The existing shared-settings test keeps
the value the same in the receiver, backup, and check. All 142 tests in
`tests/storage/recovery/walg` passed.

TimescaleDB West runs Spilo, and its server already uses `1min`. So the change does not alter
that archive.

## Live probe before the rollout

From the running Map PostGIS West and ThingsBoard native receivers, a replication connection
with the receiver's own settings read `5s`. With `PGOPTIONS` added it read `1min`. So the
CloudNativePG writers accept the option over TLS.

## Rollout

We applied the six manifests at 17:36:08 UTC, after the 17:26 checks and before the 17:41
checks. Each manifest changed its receiver Deployment and its backup and check CronJobs. The
receiver Deployments also took the `walg-archive` exclusion of `nautilus-it-gpu05` and
`nautilus-it-gpu06` that commit `bd14909ad` added and that was not yet live. All six receivers
were Ready by 17:36:50. The slots kept the WAL during the restart.

From each new receiver, `SHOW wal_sender_timeout` over a replication connection read `1min`.
The six checks at 17:41 UTC, the first ones with the new setting, all completed.
[Checks](rollout/checks-1741.txt)

| Receiver                                    | Node                           |
| ------------------------------------------- | ------------------------------ |
| `cvat-postgres-walg-receiver`               | `rci-tide-gpu-02.sdsu.edu`     |
| `ihv-alert-audit-postgres-walg-receiver`    | `exp-19-09.sdsc.optiputer.net` |
| `label-studio-postgres-walg-receiver`       | `rci-tide-gpu-02.sdsu.edu`     |
| `map-postgis-west-walg-receiver`            | `node-2-11.sdsc.optiputer.net` |
| `thingsboard-native-postgres-walg-receiver` | `rci-tide-gpu-02.sdsu.edu`     |
| `thingsboard-timescaledb-walg-receiver`     | `node-2-11.sdsc.optiputer.net` |

[Objects before](rollout/), [apply](rollout/apply.out), [rollout](rollout/rollout.out),
[values](rollout/after-show.txt)

## Watch

The watch ends at 17:37 UTC on December 23. It passes when no receiver restarts and no primary
logs `terminating walsender process due to replication timeout` for `wal-g`. A time-out after
this change means a stall longer than 60 s. A shorter writer setting cannot fix that, so we
would diagnose the stall before we change a writer.

The node class rollout replaced each receiver Pod from 18:22 to 18:26 UTC on December 22
([rollout](../node-classes-1222/README.md#rollout)). The new Pods keep the same `PGOPTIONS`. So
the watch counts container restarts of the new Pods, and the primary logs cover the whole
period.

## Interim check at 01:20 UTC on December 23

No primary logged a `wal-g` walsender time-out after 17:36 UTC. The 6 time-outs in the logs of
the Map PostGIS West and ThingsBoard native primaries ended the walsenders of their own
CloudNativePG standbys, and 2 of them came at 23:08 UTC in both clusters.

Three of the new receiver Pods restarted, 15 times in all. Each restart came while its database
restarted for the node class rollout:

| Receiver                   | Restarts | Last end (UTC) | Last error                                 |
| -------------------------- | -------: | -------------- | ------------------------------------------ |
| `ihv-alert-audit-postgres` |        7 | 21:06:44       | connection refused on the `-rw` Service    |
| `label-studio-postgres`    |        7 | 21:11:33       | connection refused on the `-rw` Service    |
| `map-postgis-west`         |        1 | 19:19:00       | `receive message failed: context canceled` |

The restart counts in Prometheus rose from 21:04 to 21:15 UTC for the two smaller receivers,
and once at 19:19 for Map PostGIS West. We applied the alert-audit and Label Studio clusters
near 21:00 UTC, and both were healthy by 21:13. The step at 21:15 is the last container start
after its back-off, which then stayed up. Map PostGIS West was one of the 9 databases that we
applied from 18:16 to 19:23 UTC. The earlier time-outs logged `unexpected EOF`, not these
errors. So these restarts do not count against the watch, and no receiver restarted after 21:15
UTC.
