# November 28 Ceph stalls affecting Kafka and CVAT

## Kafka volumes and storage hosts

The mounted RBD device on each broker matched the CSI handle from both Prometheus replicas. The
broker devices reached two-minute mean write latencies of 2.89, 5.59, and 8.52 seconds. Both
replicas identified `osd.192` as the largest write-latency outlier, at 40 to 47 seconds.

At 03:29 UTC both replicas reported 2,366 slow operations in `rook`. By 03:33 UTC they reported
1,368. Both replicas showed two UCR nodes as NotReady. Their node exporters were also down. The
named OSDs reported down and in.

| Node                    | OSDs and devices                                     |
| ----------------------- | ---------------------------------------------------- |
| `k8s-storage-1.ucr.edu` | `osd.192` on `/dev/dm-26`, `osd.199` on `/dev/dm-22` |
| `dtn-main.ucr.edu`      | `osd.270` on `/dev/dm-17`, `osd.272` on `/dev/dm-20` |

Broker 0 lost readiness. A native check at 03:33 UTC found 653 partitions below minimum ISR and
zero unavailable partitions. The Kafka account cannot read Rook Pod logs or change these nodes.
The storage owner can use the exact CSI handles to identify the acting placement groups and
check the UCR hosts.

- [Broker RBD identities and latency](rook-kafka-summary.json)
- [OSDs and UCR host status](rook-disks-0333.json)

## CVAT backend

Redis restarted after its liveness probe failed and replayed its original AOF. It was ready
again at 03:25:54 UTC. Three direct requests to the application socket returned HTTP 200 in
under 0.17 seconds. The sole nginx endpoint stayed unready, and the public route returned
HTTP 503. Kubernetes exec could reach the backend container and reported the nginx container
missing.

A read-only test on `nautilus-it-gpu06.fullerton.edu` used the same CVAT image and the two
original claims. Both attachments succeeded. CSI timed out while mounting both claims, then
reported outstanding mount operations. The probe hit its deadline before the container started.
The production Pod and both claims remain in place. Verify both mounts before a placement
change.

- [Public and local probes](cvat-probes.txt)
- [Read-only probe result](cvat-probe-job.json) and [CSI events](cvat-probe-events.json)
