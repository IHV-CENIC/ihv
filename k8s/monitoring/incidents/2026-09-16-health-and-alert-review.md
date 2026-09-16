# September 16 health and alert review

Update at 21:28 UTC: native ThingsBoard database readiness is restored to three of three.
Reference ingestion remains queued for resources. The earlier checks below retain their
observation times.

Checks ran at 20:25–20:31 UTC (13:25–13:31 Pacific). Sensors and Dagster are serving normally.
ThingsBoard database redundancy is degraded. Do not describe the whole stack as fully healthy.
This review takes priority over the planned Timescale handoff rehearsal.

## Current service evidence

| Surface                     | Verified result                                                                                                                                                                         |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sensor API                  | `/readyz` returned HTTP 200 and `status: ok`.                                                                                                                                           |
| ThingsBoard ingestion       | The newest sensor record was 6.3 seconds old. The West primary and one local replica are healthy.                                                                                       |
| ThingsBoard database        | Two of three West instances are ready. Instance 3 is stuck terminating on an unreachable node.                                                                                          |
| Regional ThingsBoard copies | East, South East, Pacific, and the retained expiry-drill copy are streaming. Observed replay gaps were below 70 KB.                                                                     |
| Influx                      | Both health endpoints passed. The 20:07 UTC watchdog passed all eight checks. Both replication streams reported zero bytes behind. Both compaction queues are zero.                     |
| Timescale                   | West passed transactional writes. East and Pacific slots are active with retained WAL. Both independent replicas passed SQL, TLS, replay, and sampled parity checks.                    |
| West stateful services      | All eight Kafka, ZooKeeper, Valkey, and Timescale Pods passed readiness, West placement, host separation, and retained-claim checks.                                                    |
| Dagster                     | GraphQL and authenticated report reads passed. All seven daemon heartbeats were under 61 seconds old, without errors. The latest 12 runs succeeded. The direct-ODM schedule is running. |
| Monitoring                  | All 12 discovered scrape targets are up. Alert delivery has recent successful runs.                                                                                                     |
| Studio archive              | The deadman reported a healthy heartbeat 9.2 seconds old.                                                                                                                               |

These checks do not prove every sensor is reporting, whole-database parity, or regional
failover.

## Real issues and alert interpretation

**Reduced ThingsBoard redundancy:** `thingsboard-native-postgres-3` became unready at 18:33:41
UTC. The taint manager marked it for eviction at 18:38:49 UTC. Deletion began at 19:08:53 UTC
and remains incomplete. Its node, `ucm-fiona01.ucmerced.edu`, reports Ready `Unknown` and has
unreachable taints. The database cluster reports two ready instances and `Ready=False`.
Instance 2 is streaming in quorum mode. Regional copies are also streaming. Fresh ingestion
proves continued service, not restored redundancy or a resolved node cause.

The installed CloudNativePG 1.29.2 reconciliation path waits for inactive instances before
normal scaling. Raising the desired count alone is not a proven replacement procedure. Preserve
the old claims and avoid forced detach. Restore an independent healthy West copy or use a
verified tenant-owned replacement path before resuming handoff testing. See the
[versioned controller source](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/internal/controller/cluster_controller.go).

**Influx CPU throttling:** About 53% of scheduling periods were throttled during the sampled 15
minutes. Average CPU use was 0.14 cores against a 0.6-core limit. Throttled periods do not
measure lost wall-clock time. Health, fresh ingestion, replication progress, and zero
compaction queues passed. Investigate throughput or latency impact before changing resources.

**Reference ingestion:** `ihv-reference-ingest-nightly-29825940` failed at 11:00 UTC with
`BackoffLimitExceeded`. No later success clears its alert. Its Pod logs are no longer available
through the retained Job. Recover the failure bundle or reproduce the ingestion failure before
claiming a cause. This is separate from live sensor ingestion.

**Recovered failures:** The Dagster pod-health failure at 15:30 UTC reported an
`ImagePullBackOff` worker Pod. Current checks pass and the latest 12 Dagster runs succeeded.
Weather synchronization, CVAT TLS checks, archive deadman, and alert delivery also have newer
successful runs. These recoveries do not establish the original causes.

**Retained outage and test records:** The snapshot contained 45 firing and three pending alert
series. Twenty-seven firing series concern retained failed Jobs, including I360 probes,
recovered operational jobs, and suspended Central jobs. Old Dagster Pod alerts concern
terminating historical Pods, while the current webserver and WebDAV pass application checks.
The detached-attachment alert names the inactive `influx-backup-central` claim. No alert rule
was suppressed and no historical Job was deleted during this review.

**Known lower-priority issues:** Node-exclusion review remains overdue since September 7.
Memory-underuse alerts are sizing signals. CVAT ClickHouse still has no ready replica, and
several CVAT workers report recurring probe timeouts. CVAT remains the lowest priority.

## Next actions

1. Restore ThingsBoard West database redundancy within tenant permissions. Preserve the current
   writer, working replicas, and old claims.
2. Recover reference-ingestion failure evidence and complete the overdue node review. Recheck
   the Dagster image-pull failure if it recurs naturally.
3. Resume the Timescale handoff rehearsal after core health is restored. Only fixture
   certificates and the isolated West resource have been requested. Production promotion has
   not begun.

Evidence: `/tmp/ihv-general-health-20260916/`. The Timescale handoff setup is recorded in
`/tmp/ihv-timescale-handoff-20260916/`. Its source observer remains separate from this health
review. No test alert or external message was sent.

## Recovery and resource update

At 20:52 UTC, the independent West ThingsBoard copy passed streaming, TLS, replay, device
parity, and read-only checks. Source sensor data was 15 seconds old. Three healthy West data
copies now exist. The native cluster still reports two ready members because instance 3 remains
stranded. See the
[copy evidence](../../../storage/thingsboard-regional-postgres.md#september-16-west-recovery-copy).

Both Influx databases now request and allow 1 CPU. The primary retains 2 GiB requested RAM, and
the standby retains 3 GiB. The standby completed its rollout and health check before the
primary restarted. Both databases passed readiness and health checks after rollout. This
confirms recovery with the new allocation, not elimination of all throttling. Workload request
floors are now documented in the [resource policy](../README.md#pod-resource-alerts).

Evidence: `/tmp/ihv-influx-request-floor-20260916/`. Reference ingestion remains open. Native
ThingsBoard recovery passed the later checks below.

## Reference-ingestion diagnosis

At 21:07 UTC, `ihv-reference-ingest-recovery-20260916` remains pending scheduling. No ingestion
container has started. The scheduler reports no eligible node for its requested resources,
including one GPU. Keep observing this Job instead of starting duplicate full runs.

The old Job has no surviving Pods, and its expected S3 failure-log prefix is empty. Separate
West probes passed read-only S3 synchronization and the existing Qdrant index-setup command.
The synchronization probe found no transfer work. Both claims use West `rook-cephfs` storage.
These checks prove current dependency access, not the original failure cause or successful
end-to-end ingestion. Evidence: `/tmp/ihv-reference-recovery-20260916/`.

## Native ThingsBoard recovery verified

At 21:28 UTC, replacement instance 4 passed readiness, native quorum, TLS, WAL replay, device
parity, and read-only checks. The primary holds current sensor data, measured at 1.3 seconds
old. Native readiness is three of three. Healthy Pods and claims retained their identities.

The retired instance 3 Pod and both claims remain preserved without cluster ownership. Its
fence request is retained in the maintained manifest. No object was deleted or volume forcibly
detached. Its physical process state remains unconfirmed while the node is unreachable. Track
that cleanup separately from the verified service recovery. See the
[replacement evidence](../../../storage/thingsboard-regional-postgres.md#native-replica-retirement-and-replacement).
