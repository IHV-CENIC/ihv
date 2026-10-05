# Pod and Job triage: October 4, 2026

The main repair priorities are Qdrant/MCP availability and usable Pacific filesystem access.
The audit cleared ten terminal scheduled Jobs with later completed runs. It preserved all 106
PVC identities in the two main namespaces.

## Scope and evidence

Checks ran at 14:15–14:25 Pacific, or 21:15–21:25 UTC. The initial inventories contain 630 Pods
and 581 Jobs across `ihv-cenic`, `nrp-thingsboard`, and `ihv-cenic-coder`. The Coder database
has three Ready Pods and no Jobs. The two main namespaces contain 43 non-complete Jobs: ten
cleared failures, fifteen suspended Jobs, six failed standalone imagery Jobs, ten unresolved
scheduled Jobs, and two normal short scheduled executions. Completed Job Pods remain under
their existing history and TTL policies, except for the requested step cleanup recorded below.

The Pod table includes current failures, terminating Pods, transient startup, and three Ready
Pods with high restart counts. It also includes one terminating completed CVAT worker. Healthy
historical restart counts alone did not trigger deletion.

Private definitions, events, logs, owner identities, node states, and readbacks are in
`/tmp/ihv-pod-job-triage-20261004/`. No Secrets were read. Cluster-wide node listing worked.
CSINode listing returned HTTP 403. The audit used namespace operations and existing tenant
permissions. It did not contact platform operators or send manual notifications.

## Repairs in order

1. Recover Qdrant and MCP after the Sacramento node outage. Node `pas.sacr.net.internet2.edu`
   last reported at 02:40:35 UTC on October 3. Its Ready condition is Unknown. Qdrant and the
   old MCP Pod remain terminating there. Qdrant has no Ready endpoint. MCP requires same-node
   Qdrant placement. Reference ingestion and the East snapshot schedule also fail. Verify old
   writer isolation and the usable recovery copy before any replacement writer or routing
   change. Do not relax colocation merely to start MCP.
2. Recover usable Pacific filesystem access. Current CVAT, WebDAV, sync, and health events show
   mount timeouts or existing-operation errors for `ihv-data-cephfs`. The utilities worker also
   cannot mount its keys claim. Preserve existing consumers and claims. Qualify complete reads
   before retrying the sorter or changing worker placement.
3. Review the weekly Influx metadata restore timeout. Its failed Pod and events are gone. The
   new read-only probe passed on Fresno's previously qualified second node. This verifies
   current metadata restore capability but does not identify the old timeout's cause.
4. Review old writer and fixture termination separately. Preserve the original Map writer,
   ClickHouse data, retired Valkey claim, and isolated TimescaleDB fixture. Inspect fixture
   ownership before winding down its still-enabled one-instance controller. No force deletion
   or forced detach occurred.
5. Reconcile the six failed imagery Jobs with saved outputs and the existing Map tasks.
   Preserve paused controllers and migration work. The two May 27 controllers are retirement
   candidates because the later v9 publication is documented. Current artifact provenance must
   support their removal before clearing them.

Force deletion can remove an API object while its process still runs. Follow the
[Kubernetes StatefulSet deletion guidance](https://kubernetes.io/docs/tasks/run-application/force-delete-stateful-set-pod/)
when assessing unavailable-node writers. Tenant-owned isolated recovery remains the required
path. Shared infrastructure changes are outside this audit.

## Current application checks

Dagster's previous containers failed against the unavailable Map database. Both current Pods
are Ready. Restart counts stayed at 458 and 444 through the observation. A fresh local GraphQL
query read persisted runs and returned a successful run. Daemon logs still show code-server
heartbeat shutdown messages. That separate behavior needs review if it affects active runs.

CVAT Redis is Ready. Its previous exit followed SIGTERM and exited zero. Current logs report
slow AOF fsync. Preserve it while assessing storage latency. The media-worker Deployment is
currently scaled to zero. Its earlier startup task still requires production queue and idle
verification. Pod absence does not prove that task complete.

## Pod dispositions

| Namespace         | Pod                                                    | Action and evidence                                                                                                         |
| ----------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| `ihv-cenic`       | `cvat-backend-worker-consensus-5bdb6f6859-fk5kr`       | Repair Pacific filesystem mount.                                                                                            |
| `ihv-cenic`       | `cvat-backend-worker-qualityreports-756f4c5c9b-jn4ss`  | Repair Pacific filesystem mount. Keep the older terminating completed Pod for termination review.                           |
| `ihv-cenic`       | `cvat-backend-worker-utils-79757b8b6f-zfphs`           | Repair Pacific mounts. Both the data and keys claims have existing-operation errors.                                        |
| `ihv-cenic`       | `cvat-backend-worker-webhooks-8685db87b6-d47pg`        | Repair Pacific filesystem mount. Node is Ready, but the container ended with Unknown status.                                |
| `ihv-cenic`       | `cvat-clickhouse-shard0-0`                             | Retain data and verify exclusive ownership. Humboldt node is Unknown. Analytics remains disabled.                           |
| `ihv-cenic`       | `cvat-redis-master-0`                                  | Keep. Ready now. Last exit followed SIGTERM. Current logs report slow AOF fsync.                                            |
| `ihv-cenic`       | `ihv-alert-audit-backup-east-29851291-7qlj8`           | Cleared with its terminal owner Job. Native export/encryption failed. Later backups completed.                              |
| `ihv-cenic`       | `ihv-cephfs-webdav-bc46ffbff-6hhr5`                    | Repair Pacific mount. Existing replica is Ready, but the new rollout replica cannot mount.                                  |
| `ihv-cenic`       | `ihv-mcp-77b5fb64b4-lbwxj`                             | Repair Qdrant and writer ownership first. Old Pod terminates on an Unknown node. New Pod lacks a healthy colocation target. |
| `ihv-cenic`       | `ihv-mcp-77b5fb64b4-xhdr7`                             | Repair Qdrant and writer ownership first. Old Pod terminates on an Unknown node. New Pod lacks a healthy colocation target. |
| `ihv-cenic`       | `ihv-reference-ingest-nightly-29851860-275cz`          | Retain with failed ingest Job. Qdrant payload-index init exited 7 in both attempts.                                         |
| `ihv-cenic`       | `ihv-reference-ingest-nightly-29851860-qjddn`          | Retain with failed ingest Job. Qdrant payload-index init exited 7 in both attempts.                                         |
| `ihv-cenic`       | `ihv-s3-to-cephfs-nightly-29851320-lh679`              | Repair Pacific mount. No init container started.                                                                            |
| `ihv-cenic`       | `ihv-sort-unsorted-nightly-29848800-vqccx`             | Retain. Pod never started and still terminates on an Unknown Humboldt node.                                                 |
| `ihv-cenic`       | `map-dagster-daemon-6d9cbb6dd4-wfckd`                  | Keep. Ready with 458 restarts. Previous logs show Map connection refusal. Restart count stayed unchanged during this audit. |
| `ihv-cenic`       | `map-dagster-webserver-8fbdb59d5-645th`                | Keep. Ready with 444 restarts. Previous logs show Map connection refusal. Fresh database-backed GraphQL returned SUCCESS.   |
| `ihv-cenic`       | `map-postgis-tls-health-29852400-2w22c`                | Cleared with terminal owner Jobs. One connection refusal and one TLS handshake timeout preceded later passes.               |
| `ihv-cenic`       | `map-postgis-tls-health-29852415-vkdxg`                | Cleared with terminal owner Jobs. One connection refusal and one TLS handshake timeout preceded later passes.               |
| `ihv-cenic`       | `map-postgis-tls-health-29852475-8rvzh`                | Normal startup in the first snapshot. Job later completed at 21:15:41 UTC.                                                  |
| `ihv-cenic`       | `map-postgis-west-1`                                   | Retain original fenced writer and claim. Node is Unknown. The independent replacement serves production.                    |
| `ihv-cenic`       | `qdrant-0`                                             | Repair safely. Terminating on Unknown Sacramento node. Both service endpoints are unready.                                  |
| `ihv-cenic`       | `qdrant-snapshot-east-29851423-nb2jl`                  | Retain with failed owner Job. Snapshot request failed with connection refused.                                              |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman-29852408-5cg6x` | Cleared with terminal owner Jobs. Two connection refusals and one stale-heartbeat failure preceded later passes.            |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman-29852409-nbz65` | Cleared with terminal owner Jobs. Two connection refusals and one stale-heartbeat failure preceded later passes.            |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman-29852410-zp2dp` | Cleared with terminal owner Jobs. Two connection refusals and one stale-heartbeat failure preceded later passes.            |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman-29852443-8vlvr`        | Cleared with terminal owner Jobs. Fresh heartbeats reported delivery-backlog before later passes.                           |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman-29852444-gnv6b`        | Cleared with terminal owner Jobs. Fresh heartbeats reported delivery-backlog before later passes.                           |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman-29852445-qrgvh`        | Cleared with terminal owner Jobs. Fresh heartbeats reported delivery-backlog before later passes.                           |
| `nrp-thingsboard` | `ihv-prometheus-alert-email-29852368-n9n2k`            | Cleared with terminal owner Job. Gatekeeper timeout caused HTTP 500 during alert-state PATCH. Later runs completed.         |
| `nrp-thingsboard` | `influx-read-proxy-848c69b899-75ksq`                   | Retain old terminating Pod. Humboldt node is Unknown. Current Deployment has two Ready replacements.                        |
| `nrp-thingsboard` | `thingsboard-native-valkey-v2-0`                       | Retain old terminating Pod and claim. Controller is scaled to zero. Generation 3 serves the cache.                          |
| `nrp-thingsboard` | `thingsboard-ts-handoff-930-west-return-0`             | Retain isolated test data. Old Pod terminates on Unknown Sacramento node. Fixture controller still requests one instance.   |
| `ihv-cenic`       | `cvat-backend-worker-qualityreports-756f4c5c9b-svz56`  | Retain for termination review. Container exited zero. Pod is already deleting on a currently Ready node.                    |

## Job dispositions

Every non-complete Job from the initial inventory has an action below. A failed Job without its
Pod cannot supply container or node failure evidence. Preserve that limit during review.

| Namespace         | Job                                                               | Action and evidence                                                                                          |
| ----------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `ihv-cenic`       | `direct-odm-state-backup-pacific-29851761`                        | Repair Pacific backup access. Deadline failure. Its Pod is gone, so this run has no retained mount evidence. |
| `ihv-cenic`       | `ihv-alert-audit-backup-east-29851291`                            | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `ihv-cenic`       | `ihv-cephfs-free-space-health-29852340`                           | Repair Pacific filesystem access. Five-minute deadline. Latest retained probe events confirm mount failure.  |
| `ihv-cenic`       | `ihv-cephfs-free-space-health-29852400`                           | Repair Pacific filesystem access. Five-minute deadline. Latest retained probe events confirm mount failure.  |
| `ihv-cenic`       | `ihv-cephfs-free-space-health-29852460`                           | Repair Pacific filesystem access. Five-minute deadline. Latest retained probe events confirm mount failure.  |
| `ihv-cenic`       | `ihv-reference-ingest-nightly-29851860`                           | Repair Qdrant first. Both payload-index init attempts exited 7. Container logs are unavailable.              |
| `ihv-cenic`       | `ihv-s3-to-cephfs-nightly-29849880`                               | Retain failure evidence. Deadline exceeded before the current blocked sync began.                            |
| `ihv-cenic`       | `ihv-s3-to-cephfs-nightly-29851320`                               | Repair Pacific mount path. Init containers never started. Current events show existing-operation errors.     |
| `ihv-cenic`       | `ihv-sort-unsorted-nightly-29848800`                              | Retain until process stop is known. FailureTarget is set, but its unavailable-node Pod still terminates.     |
| `ihv-cenic`       | `ihv-weather-gov-observation-sync-29852475`                       | Normal short scheduled execution. Keep under the CronJob history policy.                                     |
| `ihv-cenic`       | `map-h4-cog-bounded-cache-20260928`                               | Keep for the open H4 review. Deadline exceeded. Review memory samples and output before a new trial.         |
| `ihv-cenic`       | `map-h4-cog-reviewed-range-20260927`                              | Keep with H4 evidence. The recorded COG stage was OOM-killed. The later bounded-cache trial also failed.     |
| `ihv-cenic`       | `map-july27-disjoint-probe-20260928`                              | Review saved imagery evidence. Backoff limit reached. No Pod remains to establish the exact cause.           |
| `ihv-cenic`       | `map-odm-july27-1308-opensfm-20260925`                            | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `map-odm-march25-004-boundary-test-20260920`                      | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `map-odm-metadata-drone-multispectral-20260724-dji-2026-1ef422e6` | Review saved July 24 preflight provenance before retirement. Backoff limit reached. No Pod remains.          |
| `ihv-cenic`       | `map-postgis-tls-health-29852400`                                 | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `ihv-cenic`       | `map-postgis-tls-health-29852415`                                 | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `ihv-cenic`       | `may27-big2-controller-v2-20260925`                               | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `may27-big2-controller-v3-20260925`                               | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `may27-big2-controller-v7-20260927`                               | Retirement candidate after output reconciliation. The documented v9 run supersedes this failed controller.   |
| `ihv-cenic`       | `may27-big2-controller-v8-20260928`                               | Retirement candidate after output reconciliation. The documented v9 run supersedes this failed controller.   |
| `ihv-cenic`       | `ortho-completion-controller-v10-20260920`                        | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `ortho-completion-controller-v12-20260920`                        | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `ortho-completion-controller-v13-20260920`                        | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `ortho-completion-controller-v6-20260918`                         | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `ortho-completion-controller-v7-20260919`                         | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `qdrant-snapshot-east-29851423`                                   | Repair Qdrant first. Snapshot request failed with connection refused.                                        |
| `ihv-cenic`       | `storage-layout-migration-20260921`                               | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `storage-layout-migration-v2-20260921`                            | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `storage-layout-migration-v3-20260921`                            | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `storage-layout-retirement-20260921`                              | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `ihv-cenic`       | `verify-march3-native-coverage-v4-20260922`                       | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman-29852408`                  | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman-29852409`                  | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-chirpstack-archive-backup-deadman-29852410`                  | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman-29852443`                         | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman-29852444`                         | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-chirpstack-archive-deadman-29852445`                         | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-prometheus-alert-email-29852368`                             | Cleared after saved evidence and later completed runs. No active or terminating Pods.                        |
| `nrp-thingsboard` | `ihv-prometheus-alert-email-29852476`                             | Normal short scheduled execution. Keep under the CronJob history policy.                                     |
| `nrp-thingsboard` | `influxdb-metadata-snapshot-central-29825325`                     | Retain paused work. No Pods remain. Suspension has no terminal TTL countdown.                                |
| `nrp-thingsboard` | `influxdb-restore-drill-29851523`                                 | Investigate weekly timeout. Original Pod and logs are gone. A fresh read-only metadata restore passed.       |

## Cleanup and restore proof

Each cleared Job was terminal, had no active or terminating Pods, and had a later completed Job
from the same CronJob UID. Failure logs and object definitions were saved first. Normal
background deletion tested both Job UID and resource version. Fresh lists confirmed all ten
Jobs absent. Their dependent terminal Pods were also removed. All 47 `ihv-cenic` and 59
`nrp-thingsboard` PVC names and UIDs stayed unchanged.

The read-only Job `influx-restore-triage-20261004` completed at 21:23:09 UTC on
`bw6600-02.ts.fresnostate.edu`. It used the maintained restore image, resources, credentials,
West selector, and read-only snapshot mount. Only this disposable probe selected the known
node. The production CronJob did not change.

The probe restored metadata snapshot `2026-10-04T211514Z`. Its Bolt file has 86,016 bytes. The
disposable database recovered one org, three users, six tokens, and four buckets. Its container
exited zero. This metadata-only test does not restore time-series shards or prove full data
recovery. The completed probe and Pod were removed with an identity guard after saving terminal
state and logs. The original weekly failure remains for diagnosis.

Only evidence and task records changed in the repository. Live readbacks establish the cleanup
and probe results. Markdown and prose checks passed. The broader `make lint` run passed
formatting, lint, and shell checks, then spent over 20 minutes in Mypy without a result. That
owned run was stopped. The full lint gate remains incomplete. No runtime source changed.

## Requested Dagster step cleanup

The later inventory found 459 `dagster-step*` Jobs and 456 matching Pods. Every Job had
completed successfully. No step Job had active or terminating Pods. The sorted-media metadata
report created 390 step Jobs, and the operator review table created 69. All step Jobs had a
24-hour TTL after completion. This explains the large retained batch of completed Pods.

At the user's request, the audit saved all 456 available Pod logs and the fresh object
definitions. Normal background deletion removed all 459 owning Jobs with UID and resource
version guards. Garbage collection removed their 456 Pods. Fresh full namespace lists found
zero `dagster-step*` Jobs or Pods. All 106 PVC identities stayed unchanged. Dagster's daemon
and webserver kept their Pod identities and remained Ready.

The logs total 2,471,137 bytes and remain private in the evidence folder. The cleanup did not
change the executor or its TTL. Future runs can create new step Jobs under the existing policy.
