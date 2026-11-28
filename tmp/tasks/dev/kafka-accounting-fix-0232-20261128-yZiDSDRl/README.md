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
