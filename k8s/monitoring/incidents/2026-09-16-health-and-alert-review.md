# September 16 health and alert review

Update at 23:35 UTC: core application checks pass. Reference recovery and fresh-state PDF
indexing passed. The archive monitor now completes in seconds, and its near-deadline alert
cleared. Native ThingsBoard readiness is three of three. Earlier checks retain their times.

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

## Reference-ingestion recovery observed

The same recovery Job completed at 22:04:59 UTC. Both init containers and the indexer exited
zero without restarts. Captured logs confirm S3 synchronization and both Qdrant keyword-index
setup commands completed. The indexer reported:

```text
Indexed PDFs: processed=0, skipped=542, failed=0, collection=ihv_chunks, state=/storage/data/reference_papers_state.json
```

This verifies the unchanged-input path. No new PDF was indexed, so new-document extraction,
embedding, and writes remain untested by this run. The original failure remains unexplained. No
runtime fix or duplicate recovery Job was introduced.

The CronJob now records `lastSuccessfulTime=2026-09-16T22:04:59Z`. The live Prometheus query
still returns a firing `KubeJobFailed` series for the retained morning Job. A newer success
does not remove that historical Job condition. No alert was suppressed and no Job was deleted.

The indexer emitted two ONNX execution-provider warnings about node placement and verbose
logging. These warnings remain unreviewed, so this is not a warning-free runtime check. The
synchronization log also reports that rclone used defaults without a local config file.

Retain the open investigation until original failure evidence or a natural recurrence permits
diagnosis. Verify new-PDF indexing separately before claiming full coverage. Evidence:
`/tmp/ihv-reference-task-20260916/` contains the Job, Pod, CronJob, logs, and alert snapshot.

## Fresh-state PDF verification

At 23:25 UTC, `ihv-reference-newpdf-probe-20260916` exercised the deployed GPU image on
`k8s-gpu-1.ucsc.edu`. The source papers volume was read-only. The probe copied one 80,444-byte
PDF to temporary storage and used fresh index state with an isolated Qdrant collection.

The first run reported `processed=1, skipped=0, failed=0`. Qdrant readback verified 20 points
with nonempty vectors and both parent and child payload levels. The second run reported
`processed=0, skipped=1, failed=0`, with those points still present. Cleanup deleted only the
probe collection and verified HTTP 404 on readback. Production index state was not mounted.

The same ONNX warnings appeared during both successful runs. The
[upstream provider-placement check](https://github.com/microsoft/onnxruntime/blob/v1.29.0/onnxruntime/core/framework/session_state.cc)
returns success after these warnings. It reports fallback to an additional execution provider,
which can affect performance. For this recovery check, accept these two warnings with the
successful extraction, embedding, and persisted-vector evidence. This does not establish
optimal GPU placement or explain the morning failure. Reopen their performance review if
measured throughput regresses. No warning was suppressed.

Recovery now has both unchanged-input and fresh-state indexing evidence. Move the missing
original failure evidence to watch-only review. Capture logs and termination reasons on natural
recurrence. The retained failed Job condition remains separate from current ingestion health.
Probe script, submitted manifest, logs, and Job status are in
`/tmp/ihv-reference-task-20260916/`.

## Native ThingsBoard recovery verified

At 21:28 UTC, replacement instance 4 passed readiness, native quorum, TLS, WAL replay, device
parity, and read-only checks. The primary holds current sensor data, measured at 1.3 seconds
old. Native readiness is three of three. Healthy Pods and claims retained their identities.

The retired instance 3 Pod and both claims remain preserved without cluster ownership. Its
fence request is retained in the maintained manifest. No object was deleted or volume forcibly
detached. Its physical process state remains unconfirmed while the node is unreachable. Track
that cleanup separately from the verified service recovery. See the
[replacement evidence](../../../storage/thingsboard-regional-postgres.md#native-replica-retirement-and-replacement).

## Core-service refresh and archive-check CPU repair

At 23:27 UTC, Sensor API readiness and both Influx health endpoints returned HTTP 200. All
seven Dagster daemons reported healthy, and the latest 12 runs succeeded. Neither namespace had
a Deployment or StatefulSet replica deficit. Native ThingsBoard readiness remained three of
three. All 13 discovered Prometheus scrape targets were up.

The 23:07 Influx watchdog passed all eight checks. Both replication streams reported zero bytes
behind, sensor data was current, and both bridge watermarks were current. Retained Central
failures, old terminating Pods, node-review staleness, and deferred CVAT issues remain separate
from current core-service health.

The archive monitor had a current latency problem. Minute-level runs overlapped and raised
`IHVCronJobRunNearDeadline`, although completed checks found healthy Mac Studio heartbeats. A
completed 25m-CPU container ran for 139 seconds. A paired probe on the same Fullerton node used
the same image, memory allocation, and heartbeat request. It did not call the alert sender.

| CPU limit | Import time | Heartbeat request time | Heartbeat result |
| --------- | ----------- | ---------------------- | ---------------- |
| 25m       | 170.27 s    | 7.53 s                 | Healthy          |
| 1 CPU     | 1.56 s      | 2.79 s                 | Healthy          |

The 25m container recorded 1,419 throttled periods out of 1,463, with 132.28 seconds throttled.
This confirms CPU throttling during import as a cause of the slow checks. It does not establish
the cause of earlier scheduling gaps or the reference-ingestion failure.

The maintained and deployed archive CronJob now request and allow 1 CPU and 2 GiB RAM. The CPU
change addresses measured throttling. The memory change follows the repository default floor
and is not evidence of memory pressure. The guarded resource patch preserved the schedule,
180-second freshness threshold, 300-second deadline, state owner, and notification settings.
The first two normal scheduled containers completed in three seconds and one second. The first
reported a healthy heartbeat 11.8 seconds old. Older 25m Jobs were allowed to drain.

The 20 focused deadman tests passed. CPU probe scripts, manifests, counters, application
responses, and normal-run evidence are in `/tmp/ihv-health-continuation-20260916/`.

## Node-review scheduling evidence recovered

Historical Prometheus samples identify `ihv-cluster-node-review-29823360`. Its creation time
was September 14 at 16:00:09 UTC, and its start time was 16:00:11 UTC. Samples from 16:02 UTC
report `BackoffLimitExceeded=1` and `succeeded=0`. The other failure-reason series are zero.
This establishes Job creation and failure, rather than a missing schedule.

The current deployed ConfigMap checker exits 1 and lists 30 overdue exclusions. This is a
current reproducible result, not proof of the historical container error. Preserve the overdue
dates until each exclusion is reviewed. The next normal schedule is September 21 at 16:00 UTC.
The last successful run remains September 7. Historical samples and the deployed-checker replay
are saved in `/tmp/ihv-health-continuation-20260916/`.

At 23:35 UTC, no archive-check Job remained active. The instant alert query returned no archive
series. The rule endpoint reported healthy evaluation at 23:35:16 UTC, without an active
archive near-deadline alert. No rule was suppressed. This completes the core-service recovery
check while node-review staleness, deferred CVAT work, and Central recovery remain separately
tracked. Evidence: `archive-alerts-after.json` and `archive-rule-after.json` in the same
folder.
