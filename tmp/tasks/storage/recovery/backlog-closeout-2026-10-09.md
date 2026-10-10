# October 9 backlog closeout

The user requested bounded backlog work and an end to exhaustive transient-outage diagnosis.
This record retires 20 historical investigation tasks from the active queue. It preserves
reported evidence and unknown causes. Retirement is a scope decision, not a root-cause finding.
No failure threshold, node exclusion, production object, or recovery requirement changes.

Reopen an incident when it blocks a current service, threatens data integrity, or supplies a
useful failure capture. Use one bounded reproduction with a control before deeper work. Keep
unqualified storage paths and affected node exclusions until their workload checks pass. The
current Dagster restart fixture task retains the shared test-hardening work from two older
records. The recurring PurpleAir DNS task remains open.

## Migration completion and remaining gates

The CVAT backend migration and independent file backups are complete within their verified
scope. The [backup record](../../../../storage/recovery/cvat-backend-backup.md) retains file,
metadata, ownership, retention, natural-run, and restoration evidence. The
[worker record](../../../../storage/recovery/cvat-worker-mounts-2026-10-08.md) retains live
application canaries. A separate task preserves unfinished coordinated restore frame and export
checks. The user's stopped CVAT drill is not restarted for this closeout. Production regional
handoff, unreachable-writer fencing, and large report copies remain open.

## Bounded current inventory

October 9 inventories cover `ihv-cenic` and `nrp-thingsboard`. The three CVAT file backup
schedules are enabled. Their latest successful times are 06:07:27, 06:17:22, and 06:27:30 UTC.
Both regional S3 artifact schedules completed today. West Influx metadata and snapshot checks
completed today. These are scheduler and Pod status checks, not fresh archive or application
restore checks. Existing detailed records retain the stronger readback evidence.

Fresh Studio backup receipts also report `ok` on October 9. The archive receipt completes at
08:06:30 UTC with 372,948,738 ciphertext bytes. The core receipt completes at 08:10:12 UTC with
4,241,503 bytes. The service-state receipt completes at 08:25:44 UTC. Source-bound SSH uses the
saved Teleport connection. This checks receipt state only. It does not replace regional archive
readback, key escrow, retention deletion, broker continuity, or outage recovery checks. The
parent ChirpStack recovery task stays open.

The literal `ihv` namespace denies Pod listing under the current tenant identity. The working
namespace is `ihv-cenic`. No broader permission or administrator action was used. Sanitized
inventories and the immutable local baseline are in `/tmp/ihv-backlog-closeout-20261009/`. The
only initial local change removed 77 completed task lines from `TODO.md`. Those deletions are
preserved.

## Retired investigations

Each section preserves the prior task text. Its diagnostic request is retired under the scope
decision above. Historical paths retain their original meaning and can expire independently.

### Central S3 redirects

Diagnose Central S3 self-redirects during paginated listings and object reads. October 9
inventory attempts fail with HTTP 302 to the same Central hostname. Exact-token replay and
bounded same-endpoint retries pass. The completed regional client drill records five listing
retries and five object-read retries. Their cause remains unknown. Preserve failed response
metadata and request tokens. Test gateway routing, caching, and connection reuse without
following a redirect to West or changing shared infrastructure. See the
[client outage record](regional-s3-read-drill-2026-10-09.md).

### WebDAV and workstation stalls

Diagnose the transient October 8 CephFS WebDAV and Mac filesystem stalls. Public and direct Pod
HEAD requests time out before later passing without a server or ingress change. PowerShell
previously waits in `statfs`, and one direct file read times out. Later startup times vary from
5.7 to 13.6 seconds, including a failed ten-second check. Capture useful thread stacks during a
fresh stall before assigning its cause. Recovery checks, real-file hashes, and isolated writes
now pass. Preserve the failed evidence and compare future endpoint latency, mount waits, and
server filesystem access before assigning a network, CephFS, or client cause. See the
[mount recovery record](cephfs-webdav-recovery-2026-10-08.md).

### East S3 cleanup timeout

Diagnose the October 8 East S3 cleanup read timeout. A version-specific deletion of a public
disposable retention fixture timed out after ten seconds. Retained archive pairs and all 63
version readbacks had already passed. Guarded batch deletion removed the remaining 42 fixture
versions, and the prefix is empty. Preserve the failed request before assigning an endpoint or
network cause. Evidence is in the CVAT periodic backup record.

### TimescaleDB controller identities

Diagnose the October 7 TimescaleDB StatefulSet UID changes during the isolated native recovery
run. Six production or retained handoff controllers changed UID with unchanged specifications.
All 110 original PVC identities and specifications match. The native fixture operations did not
target these controllers. Capture operator reconciliation, ownership, and application
continuity before assigning a cause. Do not recreate or roll back a controller from its UID
alone. Evidence is in
`../ihv-health-evidence/2026-10-07-regional-storage-preparation-20261008T025546Z/production-preservation.json`
and `timescale-controller-drift.json`.

### Unqualified fixture storage paths

Diagnose the October 7 fixture startup and replay acknowledgment delays on
`dtn-gpu2.kreonet.net`. Fresh regional RBD claims first hit CSI mount timeouts, then mounted.
The Ready fixture hit a five-second SQL timeout. Later instrumented reads passed, with slower
first reads. The first isolated WAL cycle caught up but exceeded the unchanged ten-second
acknowledgment target at 10.48 seconds. East took 2.48 seconds. Preserve the failed traces and
unchanged limits. The same claims later passed eight acknowledgment cycles on the maintained
Hawaii host. The East UAH path then failed a cycle at 16.82 seconds. MGHPCC passed the later
bounded run. These observations do not identify the storage or node cause. A recovered mount or
a green read does not resolve this failure. See the
[isolated qualification record](../thingsboard-isolated-recovery-2026-10-07.md).

### Earlier Dagster restart fixture timeout

Diagnose the intermittent workstation timeout in the Dagster restart API fixture. The October 7
aggregate run and one focused replay exceeded the unchanged 10-second subprocess limit. Another
focused replay passed. The failed aggregate recorded only the accepted webserver restart. A
later failure stopped before the daemon mutation. Capture per-process startup and command
timing with workstation load before assigning a cause. Preserve replica, identity, version, and
strategy guards. Do not widen the timeout merely to obtain a passing run. Evidence is in
`../ihv-health-evidence/2026-10-07-monitoring-gaps-20261008T003126Z/restart-focused-replays.json`
and `restart-timeout-fixture/`. The final corrected monitoring aggregate passed.

### Alert audit startup

Diagnose the delayed October 7 alert-audit return startup on `pas.sacr.net.internet2.edu`. The
new Pod was scheduled at 23:58:32 UTC, initially had no IP address, and recorded canceled
taint-manager deletion. It gained an interface at 00:01:30 UTC and later passed schema and
readiness checks with zero restarts. Preserve the Pod UID, events, and ten-minute
node-condition history in the alert failover evidence. The 50-second rollout observation timed
out. A later completed rollout is recovery proof, not a cause diagnosis. Do not add a broad
node exclusion from the initial missing IP.

### Workstation exec reset

Diagnose the October 7 workstation Kubernetes exec stream reset. The read-only 36 MB ODM state
tar stream failed with `connection reset by peer` through source address `100.80.130.247`. A
smaller file-hash inventory then passed with all 142 hashes matching. Capture bounded API,
exec-stream, route, and concurrent VPN state on recurrence before assigning a cause. Do not
disable or change another VPN without explicit clearance. Preserve the trace in
`../ihv-health-evidence/2026-10-07-odm-catalog-reconciliation-20261007T231442Z/source-stream-failure.json`.

### ThingsBoard verification retries

Diagnose ThingsBoard telemetry verification retries on October 7. The Studio ledger records
accepted writes whose source values fail immediate storage verification. Failures appear before
and after the replay counter rollout. All 30 inspected failed attempts now have delivered rows.
Capture acknowledgement, verification reads, and retry timings for the same event identity.
Distinguish storage visibility delay from request, routing, or value differences. Preserve
exact telemetry checks and immutable attempts. Successful retries establish recovery, not the
cause. Private evidence is in
`../ihv-health-evidence/2026-10-07-replay-counters-20261007T203137Z/studio-retry-history.json`.

### Recovered Pacific CVAT mounts

Diagnose the recovered Pacific CVAT backend CSI mount failures. Matched October 6 and early
October 7 probes failed while West controls passed, including a Hawaii-local pair. A later
paired Hawaii read recovered without a proven cause. Preserve the failed Jobs, volume
identities, CSI events, and source inventory. Require fresh failure-path evidence before
assigning the cause. Keep the original Pacific claim as a recovery source. See the
[backend cutover record](../west-primary-file-migration.md#october-7-backend-recovery-and-west-cutover).

### Mypy deadline

Diagnose the negative type-contract Mypy timeout. `direnv exec . make lint build test` passed
lint and build, then stopped when `odm_protocol_writes` exceeded its 120-second Mypy deadline.
The focused rerun passed unchanged. The full gate rerun also passes. Compare host contention,
cache state, and fixture behavior before claiming a cause. Preserve the deadline and typing
assertions. See the
[validation record](../west-primary-file-migration.md#october-7-validation-timeout-and-recheck).

### CVAT TLS health deadline

Diagnose the CVAT TLS-health Job's deadline failure after a successful Pod exit. Job
`cvat-postgres-tls-health-29855760` reports `DeadlineExceeded`. Its Pod on
`exp-19-11.sdsc.optiputer.net` completed the certificate check and exited zero within five
seconds. The failure condition appeared over three minutes later. Compare Job controller status
timing with Pod events and retained logs. Preserve the failed Job and current deadline. Later
successes establish recovery only. See the
[retained evidence](../west-primary-file-migration.md#october-6-notebook-home-storage-repair).

### PostgreSQL controller identities

Investigate periodic recreation of PostgreSQL StatefulSet objects. The October 4 audit found
new UIDs for six ThingsBoard database controllers and `coder-postgres`, with unchanged
specifications and retained Pod and PVC identities. Six creation timestamps advanced by about
30 minutes. Each records the PostgreSQL operator as its creator. Identify the deletion and
recreation path before changing controller ownership or desired state. Preserve existing
writers and do not treat controller recreation as a database restart. See the
[cleanup follow-up](../../../../k8s/monitoring/incidents/2026-10-04-completed-failed-followup.md).

### Earlier full-suite Dagster timeout

Diagnose the intermittent Dagster restart contract-test timeout under the full suite. The first
October 1 `make test` stopped after 1,629 passes and 19 skips when the
`strategy_changed_before_restart` shell case exceeded its 10-second limit. Ten focused runs
passed in 2.5–5.5 seconds, and the next full run passed. Build a repeatable load-sensitive
check before changing the test timeout or the restart script.

### Studio Map retries

Diagnose the Studio-to-Map HTTP timeout window at 20:32–20:33 UTC on October 4. The retry
ledger retained 25 read-timeout attempts. All affected packets later delivered successfully.
Compare Studio network, ingress, ingestion, and PostgreSQL latency at those timestamps. Verify
the cause with captured requests or a repeatable load check. Successful retries and current
readiness establish recovery, not the cause.

### East audit native export

Diagnose the intermittent East audit-backup native export failure. Its 01:31 UTC Job on October
4 failed before publication. The next natural run, ten complete same-node backups, and 100
held-snapshot native exports passed. Preserve the failed Job evidence. Use bounded, redacted
process diagnostics on recurrence. Successful retries do not establish its cause. See the
[audit record](../../../../k8s/monitoring/incidents/2026-10-03-alert-audit-recovery.md).

### West file reader startup

Diagnose the West file-qualification startup delay on `k8s-chase-ci-07.calit2.optiputer.net`.
The volume attached, but the pinned Python init container remained at image pulling until its
180-second deadline. The corrected permission check passed on Haosu, and a fresh read passed on
Fullerton. Retain the failed Job, Pod status, and events. Both image-only diagnostics passed
with cached images. Capture pull, runtime, and mount timing on recurrence before assigning a
cause or changing exclusions. See the
[qualification record](../west-primary-file-migration.md#october-5-west-qualification-and-staging).

### Archived PurpleAir startup

Diagnose the archived PurpleAir Job `ihv-purpleair-sync-29853870`, failed with
`DeadlineExceeded` from October 5 20:30 UTC. Its Pod is no longer retained. Preserve the
archived failure, locate earlier logs or capture a recurrence, and identify its cause. Later
successful runs prove recovery only. October 9 namespace inventories contain neither the
original Job nor its Pod. Preserve the saved October 6 identities and evidence. See the
[retained failure](../../../../k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md#retained-earlier-failure).

Historical monitoring identifies the deleted Pod on Humboldt. Its retained samples show
`ContainerCreating` throughout the failure window. No sample shows a running collector. A
current source-only probe starts and completes with zero sink writes. The hardware condition is
a correlation, not a proved cause. Original events and failure archives are absent. A bounded
read-only capture completed on October 6 at 20:17 UTC. Preserve the archived failure and locate
a startup error before cleanup. See the
[startup evidence](../../../../k8s/monitoring/incidents/2026-10-06-purpleair-startup-failure.md).

## Validation

The three owned Markdown files pass formatting, Markdown lint, and prose checks. All thirteen
local links in this record resolve. The complete `direnv exec . make lint` command exits zero,
including all three type-check groups. No runtime source changes, so runtime tests and reloads
are outside this slice. The immutable review excludes the initial 77-line task-history
deletion. The Intent review reports no findings. The Standards review requests removal of the
completed migration entry from the active tracker. Its history remains here and in
`CHANGELOG.md`. The corrected tracker keeps only the unfinished application restore task.

## Additional recovered investigations

The October 9 continuation retires two more historical investigations. Existing exclusions and
scheduled node-review dates remain unchanged. This does not report a passing test on either
excluded node or classify the original failed Jobs.

The current West Influx metadata schedule last succeeded at 23:00:35 UTC. Its snapshot check
last succeeded at 22:37:12 UTC. Both schedules are enabled with no active Job in that
inventory. These are fresh controller status checks. The existing recovery record retains the
stronger read-only snapshot evidence. Central schedules remain suspended. Pacific recovery,
full restore, and the reproduced native Flux duplicate-row defect remain open.

### East audit backup node probe

The dedicated manual node investigation leaves the active queue under the user's bounded-work
request. The `audit-backup-east` profile still excludes the original node. The registry retains
its October 12 review date. The October 9 controlled handoff independently verified all three
backup destinations from East, including private readback. That proves regional backup paths on
their selected compute. It does not qualify SQL from the excluded AMNH node or prove its
network cause. A passing workload SQL path remains necessary before its exclusion can change.
See the [continued operation record](../../k8s/monitoring/alert-audit-continued-2026-10-09.md).

Prior task:

> Recheck East audit-backup access from `nrp-fiona-001.sdmz.amnh.org` by October 12.
> Verified-TLS SQL timed out through both Service and direct Pod addresses while TCP connects
> passed. A control-node SQL read, full backup retry, and the next natural East backup passed.
> Keep the scoped exclusion until the original SQL path passes. The network cause and restore
> verification remain unproven. See the
> [tenant cleanup](../../../../k8s/monitoring/incidents/2026-10-05-tenant-cleanup.md).

### West Influx historical snapshot failures

The request to classify the earlier failed checks leaves the active queue. Their failure
records and the September 29 and October 2 recovery evidence remain intact. Fresh schedule
success does not establish their causes. Retain the scoped Fresno exclusion and reopen this
investigation only for a current blocker or useful fresh failure. Keep the separate reproduced
native duplicate-row defect and its isolated engine-fix requirement active.

Prior task:

> Diagnose intermittent West Influx snapshot-check failures. The October 2 Fresno driver
> failure has a scoped exclusion. A fresh metadata Job and read-only snapshot check passed on
> the original claim at Fresno's other node. The next natural metadata and readback schedules
> also passed. Classify the earlier failures before closing this task. See the
> [recovery record](../../../../k8s/monitoring/incidents/2026-10-02-west-service-recovery.md).
> Three of the four retained checks before 22:08 Pacific on October 1 failed, while metadata
> snapshots completed. Classify each retained failed Job using its Pod, events, and logs. Keep
> metadata success separate from full snapshot readback. Compare the
> [September 29 mount failure](../../../../k8s/monitoring/incidents/2026-09-29-influx-snapshot-mount.md).
> Initial Job states are in `/tmp/ihv-west-task-20261001-recheck/nrp-thingsboard-jobs.json`.

## CronJob inventory consolidation

The earlier selector-owner task now includes the duplicate request below. Its distinct alert
scopes, two deadman regexes, coverage table, test inventories, and exact image-reference guard
remain in the active requirement. No inventory implementation or alarm behavior changed. This
consolidates queue ownership rather than claiming the shared owner is implemented.

Prior duplicate task:

> Check whether one declared CronJob inventory can keep monitoring lists in step. The backup
> deadman required edits to two alert owner regexes, the coverage table, and test inventories.
> Preserve each alert's different scope and the exact image-reference guard if these lists are
> generated.
