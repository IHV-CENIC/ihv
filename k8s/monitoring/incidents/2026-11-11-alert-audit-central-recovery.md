# Central alert-audit backup recovery: November 11, 2026

Central backup staleness is a real controller failure. Its last recorded success is 18:21:21
UTC, or 10:21 Pacific. The 19:21 Job publishes and verifies its private archive, but container
runtime cleanup does not finish. The Job exceeds its 15-minute deadline. A terminating Pod
keeps the Job nonterminal, and `Forbid` skips the 20:21 and 21:21 schedules.

## Evidence and cause

The Pod runs on `gp-argo.usd.edu`. Repeated `FailedKillPod` events report container and sandbox
kill timeouts. Public metrics report node Ready, while the main kubelet scrape fails. A
23-second process probe times out. Tenant permissions deny direct node access. These results
identify the blocked runtime path. They do not identify the underlying node fault or confirm
process shutdown.

The final application log reports a private 304,572-byte encrypted archive. A separate native
Job uses the same immutable image and confirms its source matches the maintained file. Full
exact-version reads verify the archive and receipt. Both objects have owner-only access and
reject anonymous requests with HTTP 403. In that source, the final log follows all database,
publication, readback and retention operations. Application side effects have completed.

## Scoped repair

The new `audit-backup-central` profile excludes only this node from Central backups. Its review
is due November 18. The guarded live patch changes only Central hostname affinity. The existing
node-review ConfigMap receives the same profile and node record in `nrp-thingsboard`. All
previous registry decisions remain intact.

The first lookup uses the wrong namespace and stops before production changes. The corrected
attempt installs placement and releases the expired Job's CronJob owner. Tenant permissions
then deny the active-status patch. That failed attempt remains retained. No administrator
identity or status workaround is used.

The revised recovery keeps the stale active reference while one controller-owned replacement
uses the corrected template. The unchanged `Forbid` policy blocks natural starts during that
run. Release requires native completion, actual controller-recorded success and independent
private replacement readback. Only then can guarded orphan deletion remove the expired Job API
record. Its complete latest manifest and status remain saved. Its original Pod stays retained.
The controller must clear the missing Job's active reference and recover the alert.

Keep the schedule, region, immutable image, credentials, resources, deadline, retention and
notification policy unchanged. No Pod is force-deleted. No success timestamp or terminal status
is written by hand. Native restore and decryption remain separate qualifications.

## Observed recovery

The replacement completes at 22:04:36 UTC, or 14:04:36 Pacific. Independent exact-version
readback verifies its private 304,981-byte archive and receipt. The controller records the
actual completion time. No restore or decryption test runs.

Guarded orphan deletion removes the expired Job API record. A recovery annotation enqueues
normal reconciliation because the deleted Job has already lost its CronJob owner. The
controller removes its stale active reference. The 22:10 UTC read finds an empty API active
list and no Central staleness alert. The 22:12:11 UTC check also confirms the exported active
metric is zero. Other regional specifications and all previous registry entries match their
baselines.

The initial Python deletion client rejects the cluster certificate before sending its request.
The retry uses kubectl's verified kubeconfig transport with the same UID and resource-version
preconditions. No TLS verification rule changes.

## Validation and retained work

All 55 focused tests pass. They cover backup publication and retention, real Prometheus rule
replay, registry review windows and every generated exclusion output. No executable source or
shared contract changes. This bounded placement repair uses focused validation and separate
live qualification.

The task record and live results remain under
`../../../tmp/tasks/storage/alert-audit-central-stale-2026-11-11/`. Health projections remain
under `../../../tmp/ihv-health-evidence/alert-audit-central-2026-11-11/`.

The old Pod remains retained while shutdown is unknown. Node/runtime administration belongs to
cluster support. The first natural schedule is verified below.

## First natural run after recovery

The unchanged hourly schedule starts `ihv-alert-audit-backup-central-29907261` at 22:21 UTC, or
14:21 Pacific. It completes at 22:21:22 UTC on `gpn-fiona-mizzou-3.rnet.missouri.edu`. The
container exits zero. The Job has the scheduler timestamp, original CronJob owner and exact
corrected template. No active or terminating execution remains for that Job.

Independent exact-version reads verify the private 305,110-byte archive and receipt. Both
objects have owner-only ACLs and reject anonymous access with HTTP 403. The 22:33 observation
finds matching controller and exported success times, zero active Jobs and no Central stale
alert. All CronJob policy fields match the post-repair baseline.

This qualifies the first natural run. It does not establish future continuous health,
application restore or cleanup of the original node runtime. Retain the scoped exclusion. See
the
[natural-run record](../../../tmp/tasks/storage/alert-audit-central-natural-2026-11-11/README.md).

## Tenant scope and support escalation

The user confirms that node administration is outside project scope. Remove the runtime
qualification follow-up from our queue. Keep the Central-only node exclusion and continue
project work. No node diagnostics or repair are required from the tenant team.

The 22:54 UTC tenant check confirms the exclusion, the natural 22:21:22 success, no active
backup and no Central stale alert. The only Pod found on this node in the checked `ihv-cenic`
and `nrp-thingsboard` namespaces is the retained, ownerless terminating backup Pod. It does not
block the current Central schedule. No Urgent support task is needed for this incident.

If a node fault still blocks project work after a safe workload exclusion, add a concise task
under `### Urgent` for the user to report to support. Include the affected workload, node,
observed failure and current impact. Otherwise keep the scoped exclusion and move on.
