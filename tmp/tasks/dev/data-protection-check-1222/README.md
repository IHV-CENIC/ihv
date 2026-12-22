# Data-protection Job check on December 22

At 09:25 UTC `storage.recovery.protection.data_protection_jobs` checked 46 Jobs in `ihv-cenic`
and found 3 to review. Each of the three CronJobs passed on its next run. [Report](report.json)
[Run](run.log)

| Job                                      | State   | Node                              | Cause                                       |
| ---------------------------------------- | ------- | --------------------------------- | ------------------------------------------- |
| `ihv-alert-audit-backup-west-29965211`   | failed  | `nautilus-it-gpu04.fullerton.edu` | Planned restart of the alert-audit database |
| `ihv-wal-archive-receipt-check-29965416` | failed  | `nautilus-it-gpu06.fullerton.edu` | TLS to NRP S3 times out from this node      |
| `regional-s3-artifacts-central-29965297` | retried | `nautilus-it-gpu06.fullerton.edu` | First Pod failed on this node, retry passed |

## Alert-audit backup West

At 04:11 UTC the backup could not connect to `ihv-alert-audit-postgres-rw`:
`Connection refused`. From 04:09 to 04:13 UTC the node exclusion rollout of a peer session
restarted the one instance of the database cluster, so the database was down for about 4
minutes. [Rollout record](../../k8s/node-restarts-1222/README.md) The new instance started at
04:12:29 UTC, and the hourly backup passed at 09:11 UTC.
[Pod log](logs/0b13dc21-9f84-4f62-a02d-b758fb369232/)

## WAL archive receipt check

At 07:36 UTC the check started on `nautilus-it-gpu06.fullerton.edu`. Its reads of the
`ihv-alert-audit-postgres` and `map-postgis-west-recovery-20261002` archives failed with
`The handshake operation timed out`, and the run stopped at its 240-second limit. The run at
09:21 UTC passed. [Pod log](logs/90de4021-7551-46e6-8714-1a566b7efc0d/)

## Central S3 artifact copy

The first Pod started at 05:37 UTC on `nautilus-it-gpu06.fullerton.edu`. At 05:58 UTC rclone
stopped with
`Failed to create file system for "dest:ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs": is a file not a directory`,
and the repair step then found no failed PUT that it could repair. The retry Pod on another
node copied and compared the same 116,807 objects and passed at 06:49 UTC.
[Pod logs](logs/ee0908fa-dece-49dc-88e7-ddb8ac30c1b9/)

## TLS from Fullerton GPU 06

At 07:08 UTC a peer session found that TLS handshakes from this node to `s3-east`, `s3-west`,
and `gitlab-registry.nrp-nautilus.io` time out, while TCP opens. Commit `bd14909ad` moved the
six WAL-G archives off the node with the new `walg-archive` profile.
[Peer probe](../walg-archiver-1222/retention/gpu06-tls-probe.txt)

At 09:27 UTC our probe Pod on the node got the same result. Each handshake to the three NRP
hosts timed out at 8 seconds. The node was Ready, with only the `nvidia.com/gpu` taint.
[Probe log](gpu06-tls-probe-1222-0927.log) [Pod](gpu06-tls-probe-1222-0927.json)
[Spec](gpu06-tls-probe-1222-0927-spec.json) The `github.com` line shows a fault of the probe
script, not of the node: the handshake passed, and a later call on the detached socket raised
`Bad file descriptor`.

The WAL receipt check uses the `monitoring` profile, and the regional S3 copies use the
`core-services` profile. Neither profile holds GPU 06. The two profiles cover 41 targets, so a
wider exclusion needs our decision and a deploy that we run ourselves.

## TLS from Fullerton GPU 05

At 09:56 UTC five WAL-G check Jobs ran on `nautilus-it-gpu05.fullerton.edu` and failed: CVAT,
alert audit, Map PostGIS West, ThingsBoard native, and TimescaleDB. In each,
`wal-g backup-list` timed out after 240 seconds. Four slot checks also timed out on `psql`. The
Label Studio check ran on `bak-hpc2` at the same minute and passed, and all six checks passed
at 10:11 UTC on other nodes. [Check logs](walg-check-0956z/)

At 10:24 UTC we ran one probe Pod on GPU 05, one on GPU 06, and one control Pod on
`nautilus-it-cpu12.fullerton.edu`. The probe now sets the socket timeout before the TLS
handshake, so the `github.com` fault of the first probe is gone. [Script](node-net-probe.py)

| Target                                      | GPU 05            | GPU 06            | CPU 12 control |
| ------------------------------------------- | ----------------- | ----------------- | -------------- |
| `s3-west`, `s3-east`, `gitlab-registry` TLS | Timeout after TCP | Timeout after TCP | 0.45 to 1.83 s |
| `github.com` TLS                            | 0.34 s            | 0.31 s            | 0.61 s         |
| `cvat-postgresql` TCP 5432                  | 0.26 s            | 0.18 s            | 0.16 s         |
| `thingsboard-native-postgres-rw` TCP 5432   | Timeout           | Timeout           | Timeout        |

The ThingsBoard database timeout also occurs on the control node, so a network policy of
`nrp-thingsboard` causes it, not the node. GPU 05 now has the fault of GPU 06. The
`walg-archive` profile holds only GPU 06, so the WAL-G checks can land on GPU 05. A failed
check leaves its log in the Pod, and the next run 15 minutes later passed, so no backup was
lost. [GPU 05 log](gpu05-net-probe-1222-1024.log) [GPU 06 log](gpu06-net-probe-1222-1024.log)
[Control log](control-net-probe-1222-1024.log) We deleted the three probe Pods after we saved
their specs: [GPU 05](gpu05-net-probe-1222-1024.json),
[GPU 06](gpu06-net-probe-1222-1024.json), [control](control-net-probe-1222-1024.json).

At 12:30 and 12:45 UTC, `map-postgis-tls-health-29965710` and
`cvat-postgres-tls-health-29965725` failed on GPU 05 with "The handshake operation timed out".
The next run of each CronJob at 13:00 UTC passed. We saved both Pod logs and specs:
[map](map-postgis-tls-health-29965710.log) ([spec](map-postgis-tls-health-29965710.json)),
[CVAT](cvat-postgres-tls-health-29965725.log) ([spec](cvat-postgres-tls-health-29965725.json)).

## Decision on the monitoring and core-services profiles

On December 22 we chose to keep the `monitoring` and `core-services` workloads off both
Fullerton GPU nodes. The registry now lists `nautilus-it-gpu05.fullerton.edu` and
`nautilus-it-gpu06.fullerton.edu` in three profiles: `monitoring`, `core-services`, and
`map-tls-health`. The last profile is the `monitoring` profile plus four haosu hosts. The Map
PostGIS TLS check that failed at 12:30 UTC uses it. `make cluster-nodes-sync` added the two
hosts to 64 node lists in 35 manifests and to the placement alert.

At 15:28 UTC `make cluster-nodes-deploy` published the registry ConfigMap in both namespaces
and applied the review CronJob and the placement alert. From 15:28:39 to 15:29:37 UTC we
applied the 35 CronJobs of the three profiles. Before the apply, a dry run of each CronJob
showed only the two added hosts and the generation. After the apply, a dry run showed no
difference in any of the 35 CronJobs, the review CronJob, or the alert rule.
[Script](node-lists-1222/cronjob_node_apply.py), [diffs](node-lists-1222/cronjob-diffs.txt),
[apply](node-lists-1222/cronjob-apply.txt), [after](node-lists-1222/cronjob-diff-after.txt),
[alert rule diff](node-lists-1222/placement-alert.diff)

We did not apply the Deployments, StatefulSets, database clusters, and Helm values of these
profiles, because a new node list restarts their Pods. Each one takes the new list at its next
planned restart. Until then the placement alert fires if one of their Pods runs on either node.
At 15:29 UTC none of our running Pods was on either node.

## Mac Studio service-state backup

The scheduled run started at 09:20:06 UTC with the read retry that we installed at 00:24 UTC.
It read Redis, the primary broker, and the archive broker on the first try each, so it logged
no retry. The primary broker file is 1,477,375,009 bytes. The run uploaded each file to West,
read the broker file back from West for its hash check, and ended with exit code 0 near 09:33
UTC. [Log](mac-service-state-backup-1222.log)

The Mac seven-day retention removed 10 local copies from December 14 and 15. It removed two
days, because the failed run of December 21 did not prune. The West 90-day retention removed no
version.

At 09:36 UTC both ChirpStack archive dead-man CronJobs passed for the first time since 09:20
UTC on December 21. The critical `IHVMacWatchdogCheckFailing` alert cleared, and no IHV alert
was firing.
