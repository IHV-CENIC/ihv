# InfluxDB standby writer timeouts at 00:56 UTC

The primary recorded eight replication timeouts from 00:56:28 to 00:58:50 UTC on November 28.
Both monitoring replicas recorded eight HTTP 500 writes that averaged 20.012 seconds and 16
storage writer timeouts. The new reverse bridge container started at 00:59:34 UTC.

The standby observer took 15 profiles. Eleven showed WAL writes and waiters on the WAL mutex.
The current 100 GiB standby claim uses the southeast Ceph block class. The standby mounts its
data on `/dev/rbd0`. Two one-minute samples each recorded two completed writes. Their mean
write times were 30.654 and 67.719 seconds. The southeast Ceph slow-operation flag was active
throughout the timeout interval.

The disk and Ceph samples do not identify which operation held the WAL mutex. The project
account cannot read persistent volumes to trace the backing image. Replication returned HTTP
204 with about 1 MB queued at recheck. The writer observer remains active.

- [Profile, response, and disk comparison](comparison.json)
- [Current replication state](influx-remote-recheck.json)
- [Standby claim](standby-claim.json)
