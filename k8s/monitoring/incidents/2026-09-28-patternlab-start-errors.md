# September 28 Patternlab container start errors

## Reference ingestion recurrence

The scheduled `ihv-reference-ingest-nightly-29843220` Job started at 11:00:15 UTC. It failed at
11:21:48 UTC after two Pod attempts. Both Pods ran on `patternlab.calit2.optiputer.net`. Both
init containers exited zero in each Pod. The main `index-papers` container did not start.
Containerd returned exit 128, `StartError`, and `failed to create shim task: context canceled`.
The main process wrote no log. The init logs show the S3 sync start and both Qdrant indexes.
Pod events had expired by the time of the readback.

The September 16 failure still has no Pod-level cause evidence. The new error shows that the
September 28 Job failed before indexing. It does not explain the earlier Job.

## Alert bridge on the same node

`ihv-prometheus-alert-email-29843787` ran on Patternlab at 20:27 UTC. Its init container failed
to start at 20:29:08 UTC with the same containerd shim message. The Job failed. A later bridge
Job completed on `nrp-01.laccd.edu` at 20:44 UTC. It handled 14 firing alert series. That run
shows recovery on another node. It does not explain Patternlab's error or prove that the new
backup alert reached its recipient.

Prometheus reported Patternlab `Ready=true` and schedulable. Tenant RBAC denied a direct Node
read. Ready status does not verify the container start path.

## September 29 archive deadman recurrence

The dedicated ChirpStack backup deadman Jobs scheduled at 03:35 and 04:54 UTC each failed on
Patternlab before the `deadman` process started. Their Pods recorded `StartError` and
`failed to create containerd task: failed to create shim task: context canceled`. Neither Pod
wrote an application log. The 08:22 UTC Job completed and read a healthy Mac backup heartbeat
with no failed checks; this does not qualify Patternlab.

The registry now has a narrow `archive-deadman` exclusion for Patternlab. Both ChirpStack
archive deadman CronJobs use it. Their existing monitoring exclusions remain in place. The
deployed CronJobs and node-review ConfigMap match the maintained files. Their first natural
08:33 UTC Jobs completed on `nautilus-it-cpu07.fullerton.edu`; the backup check read a healthy
heartbeat with no failed checks. This validates the alternate scheduled path. Review the two
deadman start paths on Patternlab on a separate day before removing its exclusion.

## Scoped recovery

A one-off ingestion Job used the deployed CronJob template with a Patternlab hostname
exclusion. The source S3 prefix, claims, Qdrant collection, index state, and image stayed the
same. The Job ran on `cph-dgx-node9.humboldt.edu`. The 4.2 GB indexer image pulled in 128
seconds. Its container started, and the Job completed at 20:53:26 UTC. The indexer reported
`processed=0, skipped=744, failed=0`. This proves the maintained path can finish on that node.
It does not explain Patternlab's error or test indexing a new PDF.

The registry excludes Patternlab from the ingestion and email-bridge CronJobs only. Other
monitoring and database placements stay intact. Recheck both workloads on separate days. Seek
node-side containerd evidence before removing the exclusions. The review is due October 5.

The deployed registry ConfigMap matches the maintained JSON byte for byte. Both live CronJob
templates contain the new exclusion, and `kubectl diff` reports no drift. The first natural
email-bridge Job from the changed template, `ihv-prometheus-alert-email-29843818`, completed at
20:58 UTC on `nrp-01.laccd.edu`. It handled 14 firing alert series. The next scheduled
reference-ingestion Job has not run yet. Neither check proves the new backup alert reached an
email recipient.

## Evidence

The Job and Pod JSON, descriptions, init logs, recovery log, and Ready sample are under
`/tmp/ihv-sections-1-2-20260928/reference-recurrence/`. The failed Jobs and Pods remain in
their namespaces. The checks did not change a node setting or production PVC.
