# Rolling restarts onto the current node exclusion lists, December 22

We approved the restarts on December 22. Each running workload keeps the hostname lists that it
started with. On December 22 the live drift check found 24 old lists in 18 objects. Each one
lacked `service-01.nrp.mghpcc.org`, which the registry added on December 21. Some CloudNativePG
lists also kept hosts that the registry had released.

## Method

1. [local_drift.py](local_drift.py) runs the drift report from a workstation. It reads each
   consumer of the index ([consumers.json](consumers.json)) with `kubectl get --raw`
   ([before](drift-before.json)).
2. [patch_drift.py](patch_drift.py) writes one JSON Patch per object. Each replace follows a
   test of the old value. The patches passed server dry runs ([patches](patches/),
   [summary](patches/summary.txt)).
3. The Dagster instance ConfigMap holds its lists as text, so we applied its document from
   `ingestion/deploy/dagster/k8s/dagster.yaml`. Only the two `*_AVOID_NODES` lines changed
   ([diff](patches/ConfigMap-diff.txt)).
4. [rollout.sh](rollout.sh) patched one object at a time, in the order of
   [order.txt](order.txt). It waited for each rollout, and for each database Cluster until it
   was healthy and every instance Pod had the new list. A `STOP` file would have ended it.

## Timeline (UTC)

| Time           | Objects                                                                                                                                                            |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 03:45:16       | ConfigMap `map-dagster-instance-west-v2`                                                                                                                           |
| 03:45 to 03:56 | Deployments `map-frontend`, `map-better-auth`, `map-field-capture-api`, `map-sensor-ingestion`, `ihv-alert-audit`, `cvat-backend-server`, and the Dagster services |
| 03:50 to 03:55 | Deployment `thingsboard-native-rule-engine`, 4.5 min, because its new Pods start slowly                                                                            |
| 03:55 to 03:56 | Deployments `proxy` and `hub`                                                                                                                                      |
| 03:56 to 04:01 | StatefulSets `influxdb-standby`, `thingsboard-native-valkey-v3`, and `cvat-clickhouse-shard0`                                                                      |
| 04:01 to 04:02 | Cluster `cvat-postgres18-pacific`                                                                                                                                  |
| 04:02 to 04:09 | Cluster `map-postgis-west-recovery-20261002`: the standby restarted, then a switchover made instance 1 the primary                                                 |
| 04:09 to 04:13 | Cluster `ihv-alert-audit-postgres`: its one instance restarted, so the database was down for about 4 min                                                           |

The script ended at 04:13:21 with exit 0 ([log](rollout.log)).

## Result

At 04:15 the drift report showed no drift and no stricter list in 81 consumers
([after](drift-after.json), [index](consumers-after.json)). It named two absent consumers: the
WAL-G check CronJobs of Map PostGIS West and alert audit, which we added after their first
backups.
