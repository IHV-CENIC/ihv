# Kafka memory accounting and placement

The NRP portal showed 284% for broker 0. The one-day query returned seven container
lifetimes, six of them retired. The current container's median RSS was 1.20 GiB.
The live cgroup had a 3 GiB limit and zero memory limit or OOM events.

At 02:00 UTC the node refused the readiness probe's containerd request. The RBD CSI
driver was unavailable at 02:03 UTC. Kubernetes replaced the sandbox and started
a new Kafka container at 02:04 UTC. The broker returned to Ready at 02:12 UTC.

Keep future Kafka replacements off the affected node pending a native runtime
and storage check. The StatefulSet uses the OnDelete strategy. A placement change
does not require restarting the running broker.

The placement hold is live in the StatefulSet and the node review registry. All three
broker Pod and container identities remained the same. All three brokers stayed
Ready. The Kafka quorum retained leader 2 and its three voters. See the
[placement receipt](placement-proof.json).

The proposed portal patch checks the runtime ID of each running container. It reads
only that cgroup's RSS and counts duplicate scrapes once. A stopped container has
zero current RSS. CPU and GPU queries continue to run. The old code failed the
regression at 285%. The corrected code passed the regression and the full upstream
Go suite. Both reviews passed after the mixed-container test and exact query check.

The corrected query gave 40.86% to 41.42% against the current 3 GiB request. The deployed
query gave 284.64% to 286.35% at the same time. Without another restart, the retired
samples should age out enough for the unpatched portal to clear the flag at about
11:40 a.m. Pacific on November 28, plus the portal refresh interval. See the
[three-route replay](comparison.json).

The production deployment is `kube-system/nautilus-portal`. The current cluster
account cannot read or patch it. The correction applies to portal revision
`6cd0c29a10ccd00cb508c65bcd2462806bee6012` and needs deployment by NRP.
See the [upstream patch](nrp-portal-current-container-memory.patch).

The first data replication check found 647 under-replicated partitions. The next
check found six, with zero unavailable partitions and zero below minimum ISR.
The final check found zero under-replicated partitions. Broker 0 retained the
same Pod UID, container ID, and restart count during catch-up.

## Live recheck

At 03:08:57 UTC on November 28, the portal formula gave 286.95% for broker 0.
The same sample gave 41.94% when filtered to its current container ID. The portal
formula included seven container lifetimes. The broker had a 3 GiB request and
limit. The live cgroup used 2.62 GiB, including 1.26 GiB of inactive file cache.
It recorded zero memory limit or OOM events. Since the 02:04 UTC container start,
broker 0 had no new restart. The account still had no permission to patch the
portal deployment.

Between 03:09 and 03:11 UTC, all three brokers stayed Ready. Three native topic
checks returned 653 under-replicated partitions and up to 622 below minimum ISR.
No partition had lost all available replicas during these checks. Broker 1 was
the KRaft controller and timed out on heartbeats from its own broker and broker 0.
The three KRaft metadata voters caught up to the same log offset at 03:10:47 UTC.
Data replication still failed to meet minimum ISR on hundreds of partitions.

All three Kafka volumes use the `rbd` pool in the `rook` Ceph cluster. The cluster
reported `SLOW_OPS` during the Kafka errors. The mounted devices reported mean
completed write latency of 0.92 to 1.36 seconds in a two-minute sample.
The controller cgroup reported 84.89% full I/O pressure over ten seconds and 0.00%
memory pressure. These samples identify a storage stall during the failure.
The account cannot read the Rook Pod logs or change the Ceph cluster.

The 03:00 UTC PurpleAir run recorded one accepted InfluxDB write and an HTTP 500
from ThingsBoard on the sampled attempt. The 03:10 UTC run had already retried
at the time of the Kafka checks. Verify delivery from the scheduled writer after
the Ceph slow operations clear and Kafka replication remains stable.
