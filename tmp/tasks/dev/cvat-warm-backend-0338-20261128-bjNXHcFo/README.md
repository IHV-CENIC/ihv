# CVAT claim mount checks and Dagster Pod delays

## CVAT

The public API still returned HTTP 503 with zero ready nginx endpoints. The existing CVAT Pod
retained both mounted claims. A fresh read-only Pod on the same node timed out during CSI setup
for both claims. That Job reached its deadline before its container started.

A separate read-only test ran on `rci-tide-cpu-03.sdsu.edu`, where a CVAT worker already uses
the backend claim. Both mounts timed out after Kafka regained minimum ISR. The test Job reached
its deadline before its container started. The original backend Pod remains in place. Require
both mounts before moving the deployment.

- [Same-node result](mount-job.json) and [CSI events](mount-events.json)
- [Tide result](tide03-job.json) and [CSI events](tide03-events.json)

## Dagster and West capacity

Two original Dagster run Pods recorded CSI mount timeouts on `map-dagster-data-west-v1`. The
scheduled checker detected both. Its failure-log upload also timed out. Both original Pods
later started and succeeded. The original Jobs completed at 04:06:25 and 04:09:13 UTC.

The 03:00 UTC West free-space Job reached its deadline. A separate read through the running
West refresh found 2.07 TB available on the original claim. The configured threshold is 500 GB.
At the time of the read there was space above the threshold.

- [Original Dagster run Pods](dagster-waiters.json)
- [Terminal Pod records](dagster-pods-terminal-1129.json)
- [Terminal Job records](dagster-terminal-1129.json)
- [West check deadline](west-health-events.json)
