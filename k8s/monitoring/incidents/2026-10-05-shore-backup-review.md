# Shore backup exclusion review: October 5, 2026

Remove `hcc-nrp-shor-c5226.unl.edu` from the ThingsBoard PostgreSQL backup exclusion profile.
The September 29 full dump and fresh-Pod read passed. Today's separate-day read-only mount,
checksum, and archive-list check also passed. Retain `hcc-nrp-shor-c5930.unl.edu` for review by
October 12. Its original image-pull failure remains unqualified.

## Fresh backup checks

Both nodes were Ready with no blocking NoSchedule taint. No active Pod held the
`thingsboard-native-backups` claim before testing. The probes ran sequentially, with normal
hostname scheduling and no added tolerations. Each used the deployed PostgreSQL 16.9 digest, 1
CPU, 2 GiB memory, and the existing ephemeral-storage requests and limits. Each had a
600-second deadline, no API token, and no database or notification credentials.

The claim and container mount were both read-only. Each probe selected the latest natural
backup, verified its stored SHA-256, and ran `pg_restore --list`. Neither probe ran a dump,
retention deletion, or database connection. Both verified `thingsboard-20261005T023020Z.dump`,
which contains 539,933,430 bytes.

| Node                         | Container start UTC | Completion UTC | Result                                   | Decision                                   |
| ---------------------------- | ------------------- | -------------- | ---------------------------------------- | ------------------------------------------ |
| `hcc-nrp-shor-c5226.unl.edu` | 14:31:03            | 14:32:55       | Exit 0, checksum and archive list passed | Remove only its backup exclusion           |
| `hcc-nrp-shor-c5930.unl.edu` | 14:34:19            | 14:36:08       | Exit 0, checksum and archive list passed | Retain backup exclusion through October 12 |

The c5226 checksum process briefly showed kernel disk wait. Two I/O samples showed progress
from 257,890,912 to 316,611,168 bytes read. The full check completed within its deadline. A
disk-wait sample alone does not establish a stalled read. This fresh mount did not reproduce
the earlier MountDevice timeout. It qualifies the remaining separate-day check after the
[September 29 writable backup](2026-09-28-node-review-follow-up.md#september-29-shore-backup-write-checks).

The c5930 image resolved with Always pull policy in 21 ms. Its separate-day startup and archive
read passed, but this does not prove a fresh layer download or explain the September 10
two-hour image-pull failure. Keep its exclusion until that original path is qualified. The
[structured evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-05-shore-backup-review.json)
preserves both former node records, probe specifications, node conditions, terminal states,
events, and logs.

## Scoped deployment

The generated backup YAML changes only the hostname exclusion list. It retains c5930 and keeps
the West preference, claim, image, command, resources, schedule, retention, and Secret
references. The applied live patches changed only that exclusion list and the two reviewed
ConfigMap entries. UID and resource-version tests protected both resources. The ConfigMap patch
preserves its other profiles, targets, records, and review script, including pending source
drift. Fresh API readback matched both reviewed patches.

Job `ihv-shore-review-payload-20261005` completed at 14:51:24 UTC on
`k8s-nvme-01.ultralight.org` in West. It verified the mounted registry hash and ran the native
checker. The native checker exited 1 with exactly the expected 29 due nodes. The wrapper exited
zero because that unfinished backlog matched its assertion. This proves the deployed payload,
not a successful natural weekly review.

The source deadline checker now reports 29 due reviews and exits 1. This is an unfinished
review backlog, not a green weekly review. Removing c5226 restores an eligible fallback node.
It does not move a running backup or prove that the next natural run will select this node. The
latest natural backup completed on West at 02:31:30 UTC and produced the archive verified by
both probes.

Both backup probe Pods received normal UID- and resource-version-guarded deletion after
evidence capture. Job deletion removed the payload Pod's owner reference and changed its
resource version. The initial guarded Pod delete therefore hit a conflict. A fresh UID and
resource-version check allowed normal Pod deletion. Final inventory confirmed all observed
probe names were absent. No deletion used force or zero grace.

All 106 claim names and UIDs match the initial inventory. Every controller specification
matches except the owned backup exclusion. Six unrelated ThingsBoard TimescaleDB StatefulSet
UIDs changed during the interval, with identical specifications. The record captures those
changes without attributing their cause. The Pacific file pause remains intact.

The 39 focused registry and native ThingsBoard tests passed. The full lint, build, and test
gate passed with 4,650 Python tests and 38 skips. Both independent review axes found no
blockers. A naming heuristic in the private payload command was corrected before execution.
Keep the parent West placement task in progress. Natural sorter and sync proof still depends on
file recovery. See the
[placement record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-compute-preference-2026-10-01.md).

Private evidence and the immutable slice baseline are in
`/tmp/ihv-shore-task-20261005T142938Z/`. No Secret resource was read.
