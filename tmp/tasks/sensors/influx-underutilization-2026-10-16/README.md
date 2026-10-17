# Influx utilization and Timescale recovery

## Result

The public API keeps both replicas with smaller reservations. Their CPU alerts clear after the
rollout. Each replica now requests and limits 1 CPU and 2 GiB, down from 2 CPUs and 3 GiB. The
change releases 2 CPUs and 2 GiB across the two replicas.

The investigation also finds a Timescale writer outage. Invalid data directory permissions
prevent PostgreSQL from starting. A guarded directory permission repair restores SQL, bridge
progress, and both regional replication streams. The next scheduled watchdog passes all eight
checks at October 17 00:37 UTC.

The user approves the writer resource reduction. The replacement becomes Ready, and all CPU
underuse alerts clear. The pending standby and regional memory warnings do not justify removing
their cache or failover capacity.

## Scope and baseline

The user requests investigation and correction of Influx-related pods with low utilization. The
investigation uses tenant access in `nrp-thingsboard` and read-only queries from `ihv-cenic`.
The image pipeline work continues separately. Existing staged Map and firmware work remain
outside this slice. The ignored `baseline/` directory retains the public API source and project
records before this change.

The running components have active owners and distinct roles:

| Component                 | Purpose                             | Decision                                            |
| ------------------------- | ----------------------------------- | --------------------------------------------------- |
| Public API, two replicas  | Anonymous standby reads             | Keep both replicas and reduce excess reservations   |
| Read proxy, two replicas  | Existing read routing               | Keep its 100m CPU and 64Mi per replica              |
| Influx primary            | Ingestion and replication source    | Keep its current capacity                           |
| Influx standby            | Public reads and recovery copy      | Keep 3Gi memory and useful cache                    |
| Influx/Timescale bridge   | Forward and reverse synchronization | Restore its blocked SQL dependency                  |
| Timescale writer          | SQL mirror and replication source   | Permissions repaired and resource reduction applied |
| East and Pacific standbys | Independent SQL recovery copies     | Restore streaming and retain failover capacity      |

Completed and failed Job pods are retained history. Their terminated containers do not reserve
running capacity. The failed watchdog Jobs remain available for diagnosis and normal retention
cleanup.

## Measurements and public API change

The initial live probe reproduces two firing public API CPU alerts. Each replica uses about
0.0004 CPU and 25 MiB during the initial snapshot. Retained seven-day public API memory peaks
at 82,378,752 bytes, about 79 MiB. The API retains eight concurrent queries and its 16 MiB
response bound. The new reservation preserves headroom for concurrent responses.

A guarded JSON patch changes only four resource values on the live Deployment. The patch checks
its UID, resource version, container name, and original resources. Server dry-run and the final
readback preserve every other Deployment spec field. Both replicas are Ready after the rollout.
The observer starts after the fast rollout and records one completed sample. It does not prove
continuous readiness throughout the rollout. A separate 150-second observation records 28
successful public reads and no errors. The original public API utilization alerts then clear.

The [NRP policy](https://nrp.ai/documentation/userdocs/start/policies/) describes CPU and
memory utilization requirements. The exemptions are thresholds, not resource caps. This change
leaves the shared alert rules unchanged.

See the [initial alerts](evidence/live-alerts-metrics-before.json),
[history](evidence/history-and-health.json), [resource plan](evidence/api-resource-plan.json),
[rollout result](evidence/api-rollout-complete.json), and
[public read observation](evidence/api-availability.jsonl).

## Timescale failure and repair

The bridge fails SQL connections through `thingsboard-timescaledb-ready`. The writer Pod is
Running but unready, and its application Service has no endpoints. The SQL readiness probe
correctly blocks application traffic. PostgreSQL logs repeatedly reject
`/home/postgres/pgdata/pgroot/data` with invalid permissions. The directory has mode `2770`,
owner `101:103`, device `64288`, and inode `133`. PostgreSQL requires mode `0700` or `0750`.

The repair checks the exact Pod and PVC identities, directory identity, ownership, control-file
hash, and version-file hash. Only a refused local SQL connection permits the repair. Other
connection errors abort it. The repair opens the directory with `O_NOFOLLOW` and changes its
mode to `0750` through that descriptor. It retains the inode and owner. It does not change
database file contents or run a recursive permission change. Patroni starts PostgreSQL through
its normal recovery path.

The same writer Pod becomes Ready at 00:35:26 UTC with the master role and a ready application
endpoint. SQL through the bridge reports `pg_is_in_recovery() = false`. East and Pacific stream
with active slots and zero measured replay lag. The bridge advances its watermark from the
outage interval to current time. The 00:37 scheduled watchdog reports both buckets current, all
105 source fields current, and eight successful checks.

See the [failure logs](evidence/timescale-postgres.log),
[repair plan](evidence/timescale-permission-repair-plan.json),
[repair result](evidence/timescale-permission-repair-applied.json),
[routing readback](evidence/timescale-routing-after.json),
[SQL and streaming proof](evidence/timescale-qualification.json), and
[fresh watchdog](evidence/watchdog-recovered.log).

The cause of the permission drift remains unknown. Directory timestamps do not identify the
actor. A future restart or volume mount can expose a recurrence. The follow-up requires a
tenant-owned prevention and recurrence test. The existing historical mirror parity audit
remains open. Current progress does not prove historical parity.

## Approved capacity change

Before the resize, the writer reserves 1 CPU and 16Gi. Its readiness sidecar separately
reserves 1 CPU and 2Gi. The retained seven-day writer CPU peak is 0.149 CPU. Its memory peak is
about 6.63 GiB. The readiness sidecar records a memory peak below 10 MiB with no OOM events.
The approved resize keeps the writer cache at 16Gi, assigns PostgreSQL 900m CPU, and assigns
the probe 100m CPU and 64Mi. Requests equal limits. The combined reservation becomes 1 CPU and
16Gi plus 64Mi. Server dry-run accepts only the six planned resource changes and preserves the
remaining operator resource spec. The user approves the resize. The operator resource changes
at 00:49:27 UTC. The replacement becomes Ready at 00:55:43 UTC with the master role and a ready
application endpoint. The rollout includes the existing five-minute termination grace period
and a move to another West node. The first five-minute observer expires before replacement.
Continued observation follows the same rollout without another mutation. The resource
comparison then accepts the operator's unchanged ephemeral-storage fields.

The new Pod UID is `863a71be-bc44-4f4a-b73c-6483edc74580` on
`k8s-gen4-05.calit2.optiputer.net`. The original PVC and volume remain bound, and both
container image digests remain unchanged. Both containers have zero restarts. The readiness
sidecar records a memory peak near 13 MiB and no OOM events. Normal startup sets owner-only
permission bits, with full directory mode `2700`, on the original inode and owner. SQL is
writable, both regional streams show zero replay lag, and both bridge watermarks are current.

All eight service watchdog checks pass with reporting functions excluded. Public reads pass all
28 checks during the SQL maintenance observation. The first direct watchdog invocation uses the
bridge environment without mapping its token name and returns authorization errors. The
corrected invocation maps `INFLUXDB_TOKEN` to `INFLUX_TOKEN` in memory and uses the scheduled
watchdog's freshness settings. It changes no Secret or workload configuration.

The Influx standby reaches about 3 GiB in retained history, close to its current 3Gi
reservation. East and Pacific retain their SQL recovery capacity. Their low demand during the
writer outage is not representative recovery demand. Do not infer that current idle memory can
support a promoted workload with a smaller limit. See the
[database history](evidence/database-history-and-health.json),
[probe demand](evidence/readiness-cgroup.json), and
[original resource proposal](evidence/timescale-resource-proposal.json),
[approved application](evidence/timescale-resource-applied.json),
[replacement resources](evidence/timescale-resize-complete.json), and
[post-resize service checks](evidence/post-resize-watchdog-checks-only.log).

## Validation and review

The public API test group passes all 54 tests with normal access. The sandbox attempt cannot
bind local test sockets. The unchanged normal-access run passes in 6.81 seconds. All three SQL
readiness and routing tests pass after the resource change. The resource request/limit ratio
check passes. Standards and Intent reviews accept the API resource change and guarded
permission repair. Intent review identifies an overbroad connection exception guard. The final
guard catches only `ConnectionRefusedError`. Both reviews accept the writer and readiness
resource split. The user then approves its availability impact. The full repository gate
passes. It reports 5,387 main test passes, eight skips, and 148 Dagster test passes. All nine
JavaScript tests and three shell checks pass, along with format, lint, types, prose, and
frontend build. See the
[final validation](../../dev/image-push-pipeline-2026-10-16/evidence/validation.json).

## Standards

No current-slice blockers remain. One runtime follow-up concerns the SQL probe's CFS
throttled-period ratio. The 100m quota produces a high ratio during short periodic checks. The
six initial measured probes all succeed in 0.29-0.39 seconds, well within the three-second
deadline. Their CPU demand is 0.032-0.035 CPU-seconds per check. The ratio alone does not
justify taking CPU from the writer. The completed observation measures deadline compliance,
sustained throttled time, and OOM state through the alert window.

## Intent

No current-slice blockers remain. One runtime follow-up requires heavier-load qualification and
resolution of the quota-driven throttling signal. Current function passes, but the initial six
probes do not prove performance under heavier SQL load. Deadline misses, readiness failures, or
worsening latency require escalation. A different writer/probe resource split needs separate
assessment and availability approval before another SQL interruption. The approved 900m/100m
allocation stays in place. The shared alert thresholds stay unchanged. See the
[initial probe timings](evidence/readiness-probe-budget.json) and the separate Maintenance
TODO.

## Final alert window

The final readback at 01:12:28 UTC has no CPU underuse alerts or database failure alerts. The
01:07 scheduled watchdog passes all eight checks, and its success time advances to 01:07:13
UTC. All 18 extended SQL checks pass over 516 seconds. The longest check takes 0.58 seconds
against the three-second deadline. There are no OOM events. The observation process raises the
sidecar memory peak to about 20 MiB, within its 64Mi limit.

The informational `CPUThrottlingHigh` alert fires after its evaluation window. About 61 percent
of active CFS periods are throttled, while throttled time totals about 5.2 percent of observed
wall time. Average observed CPU use is about 0.0085 CPU, including the extra checks. The
Maintenance TODO retains this finding for heavier-load qualification and a separate resource or
probe design decision. The approved writer allocation remains in place. No alert threshold
changes occur.

Three memory warnings remain pending for the Influx standby and the two regional SQL copies.
Their cache and failover capacity remain intentional. The writer's memory warning clears as its
normal work warms the cache. Three failed-Job alerts still refer to retained watchdog failures
from before the repair. Their historical Jobs remain under normal retention. See the
[observation summary](evidence/readiness-steady-summary.json),
[raw checks](evidence/readiness-steady-observation.jsonl),
[natural watchdog](evidence/watchdog-natural-post-resize.log), and
[final alerts](evidence/live-alerts-metrics.json).
