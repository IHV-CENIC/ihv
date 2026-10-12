# Bounded Flux duplicate-row reproduction attempt

Date: 2026-10-12. Parent: prevent native Flux duplicate rows during bulk history writes.

## Result

The isolated qualification cannot start. Two native Job server-admission checks time out at 15
and 30 seconds. One changed-method standalone Pod check times out at 15 seconds. All fail
before any persistent resource creation. No reader Job, Pod, ConfigMap, or NetworkPolicy exists
in final readback. The duplicate-row reproduction does not run. No engine fix or prevention
result qualifies. The existing task stays open without a new investigation or retry timer.

Both production databases retain the pinned 2.9.1-ihv.1 engine image. Their controller UIDs and
complete specifications remain unchanged. Their Pod UIDs, specifications, and restart counts
remain unchanged. All original namespace claim UIDs and specifications remain unchanged. All
Services retain their UIDs and specifications. No production write, restart, image build,
deployment, backup run, source-claim mount, credential change, or status-poll loop occurs.

## Intended isolated check

The prior local scratch path is absent. The earlier recovery record places the exact
reproduction and its 25-file evidence set on the retained West backup claim:
`/backup/field-repair-audit-20261004-v2/snapshot-query-diagnosis/`. That record retains the
native duplicate, annotations, shard-53 snapshot log, cache metrics, settled full-week export,
and probe definitions. The target workload replays 19,615 missing rows. Its settled comparison
contains 1,904,409 valid field records. These are earlier retained results, not new
observations from this attempt.

The prepared reader mounts only `influx-backup` read-only on the current primary node. It uses
the pinned existing Python runtime, no service-account token, no production credential, and a
separate immutable ConfigMap. A fixture-only NetworkPolicy denies all ingress and egress. The
reader has one CPU, one GiB memory, a 180-second runtime deadline, and zero retries. It streams
file hashes and limits exported small controls to 300,000 bytes each. The standalone Pod
preserves these controls. No prepared resource is created after admission fails.

The first and second Job checks return `context deadline exceeded` before receiving response
headers. The changed Pod check returns `net/http: request canceled` before receiving response
headers. ConfigMap and NetworkPolicy dry runs pass, but those responses qualify no runtime. The
first final-readback request also fails. A bounded read then verifies resource absence and
complete production preservation. API discovery reports an `EOF` warning during that read. The
retained object comparisons pass, but the warning remains unresolved. These results do not
establish the admission fault's cause. No platform or node diagnosis follows.

## Resume and completion

Resume only when isolated runtime admission works or another authorized native runtime is
available. Do not repeat the unchanged requests. Retrieve and verify the original workload and
evidence before adapting it. Run the saved bulk replay and exact duplicate-identity check
against the pinned deployed candidate during real cache snapshots. Retain the runtime version,
trigger evidence, native result, and full-row parity. A settled query after cache drain is
mitigation evidence, not snapshot-time prevention proof.

If the candidate passes the bug-specific qualification, close the existing task with that
bounded evidence. If it reproduces the duplicate, keep the exact failing capture and qualify an
engine correction in isolation. Preserve production data and the cache-drain mitigation. The
queue-gauge repair and earlier production upgrade remain separate completed results.

## Repository scope and verification

The owned slice contains TODO, changelog, engine guidance, and this record. An unrelated
working-tree deletion of the Qdrant task is preserved outside the slice and its staged patch.
No new executable source or runtime configuration enters the repository. Documentation format,
Markdown, local links, and prose checks must pass. Repository lint and both immutable review
axes must pass before commit.

Private baselines, prepared manifests, admission outcomes, absence readbacks, and production
preservation comparisons remain under:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-12-flux-reproduction-admission/`.

Prior evidence:

- [Native duplicate and recovery](../../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md).
- [Candidate limits](engine-candidate-2026-10-11.md).
- [Completed production upgrade](production-upgrade-2026-10-11.md).
