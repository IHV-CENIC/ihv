# Pacific mirror stall on December 22

Job `ihv-data-mirror-pacific-29965573` started at 17:50 UTC on December 22 on
`nautilus-it-gpu06.fullerton.edu`. Its inventory found 1,050,395 files and 9.04 TB, and the
`initial` stage started at 18:11 UTC. [Stages](mirror-log-stages.txt), [Job](job.json), and
[Pod](pod.json)

## Stall

The `initial` stage runs one `rclone copy` with 8 checkers from the West source to the Pacific
claim. From 18:14 UTC to 00:44 UTC on December 23, each rclone stats line showed `0 B / 0 B`.
So no file was queued for transfer in 6.5 hours.

At 00:45 UTC all 8 checker threads of rclone waited in `ceph_mdsc_wait_request`, in state `D`.
The process had used 9.4 s of user CPU in total, and the count did not change in 30 s. The read
counters did not change in 20 s. [Threads](rclone-threads.txt)

## Pacific Ceph health

At 00:43 UTC the public Prometheus showed these health checks for `rook-pacific`:
`MDS_SLOW_METADATA_IO`, `MDS_SLOW_REQUEST`, `MDS_TRIM`, `PG_AVAILABILITY`, `SLOW_OPS`, and the
two scrub warnings. It also showed 5 incomplete placement groups.
[Health](pacific-health-0043.json) This is the state of December 3, when the previous retry
expired with a writer in the same wait.
[December 3](../pacific-retry-end-1202-jHLagzzP/README.md)

West Ceph showed no MDS check, and our other West CephFS Pods ran. So the checkers most likely
wait on the Pacific metadata server. The December 22 probes passed because they read and wrote
a few paths only.

## Decision

The Job cannot finish before NRP repairs the 5 incomplete placement groups. We leave it
running. It holds no West resource that other work needs, and its deadline ends it at 17:50 UTC
on December 25. Only we can report the fault to NRP. The daily schedule at 10:13 UTC would
start a new run after that deadline, and the run would most likely stall the same way.
