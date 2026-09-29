# West Influx snapshot check mount failure: September 29, 2026

The West snapshot-check CronJob runs at minutes 7 and 37. Its 01:07, 03:37, and 04:37 UTC Jobs
failed after their 600-second deadlines. The 04:07 UTC Job ran on
`bw6600-01.ts.fresnostate.edu` and exited zero. The 05:07 UTC Job scheduled on
`gpu-01.csusb.edu` and also reached its deadline without starting its watchdog container.

The retained 04:37 and 05:07 Pod events on `gpu-01.csusb.edu` report `MountVolume.MountDevice`
failure for the `influx-backup` RBD claim: Ceph CSI returned `Aborted` because an operation
with that volume ID already existed. The 05:07 Pod stayed in `ContainerCreating`, without a Pod
IP or application log. Cluster cleanup had removed the earlier failed Pods, so this record does
not assign their causes. The 04:07 watchdog read the backup claim and snapshot data from
another West node. It does not prove that the `gpu-01.csusb.edu` mount path has recovered.

The deployed CronJob is generation 2. Live readback retained the West region selector and
showed only `gpu-01.csusb.edu` in its hostname exclusion. A fresh Job from that template
completed on `bw6600-02.ts.fresnostate.edu` at 05:22 UTC. The retained Job reports success, and
its Pod shows that the watchdog exited zero. We saved those records and removed the disposable
Job.

The 05:37 UTC scheduled Job then completed on `bw6600-02.ts.fresnostate.edu`. Its saved
watchdog log verified 192 metadata snapshots, including `2026-09-29T051506Z`, and reported one
pass with zero problems. Job and Pod records show completion and exit zero. The CronJob
last-schedule and last-success times both advanced to 05:37 UTC. This proves one natural run
with the new placement rule. It does not prove that the RBD mount works on the affected node.

The deployed node-review ConfigMap now matches the 46-record registry, including this exclusion
and its October 1 review date. A fresh Job from the review CronJob returned `due: []` on
September 29. We saved its log and terminal state, then removed the manual Job.

This change did not alter the backup writer or database placement. Retain the exclusion until a
separate-day read-only mount and snapshot check pass on the affected node, then review by
October 1. The node-side Ceph CSI operation needs operator diagnosis if it persists.

Evidence: `/tmp/ihv-sections-1-2-20260929/influx-snapshot-mount/` contains the CronJob and Job
snapshots, retained Pods, the natural watchdog log, node-review result, and namespace events.
It is local working evidence, not a backup.

## 07:00 UTC metadata snapshot recurrence

The separate `influxdb-metadata-snapshot` CronJob scheduled its 07:00 UTC Job on the same node.
Its Pod stayed in `ContainerCreating`, with no IP or container log. Repeated Pod events
reported the same `MountVolume.MountDevice` RBD operation-already-exists error for
`influx-backup`. The prior 06:45 scheduled metadata snapshot had completed on a different West
node. This is a second workload affected by the node's mount path, not evidence of a database
or backup-content failure.

The maintained metadata snapshot now uses the existing `influx-snapshot-west` node exclusion
profile. The deployed CronJob is generation 7 and still selects `us-west`; its required
hostname rule excludes only `gpu-01.csusb.edu`. The deployed node-review ConfigMap includes
this target and the same one-node profile. The 07:00 Job predates the change and failed at its
900-second deadline without starting a container. The next natural Job, scheduled at 07:15 UTC,
completed on `bw6600-01.ts.fresnostate.edu`. Its retained log reports three fetched metadata
parts, a verified 86,016-byte Bolt file, and snapshot `2026-09-29T071515Z` stored with 192
snapshots retained. Its Pod exited zero, and the CronJob's `lastSuccessfulTime` advanced to
07:15:18 UTC. This establishes recovery of the metadata snapshot schedule on another West node;
it does not qualify the affected node's mount path.

Evidence for this recurrence is in `/tmp/ihv-sections-1-2-20260929/metadata-snapshot-mount/`,
including the pre-change Pod events, failed Job, and successful natural Job, Pod, log, and
CronJob readbacks. The registry evidence and removal criteria now cover both snapshot
schedules. No production database placement changed.
