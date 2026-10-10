# Collector-token interrupted recovery

The maintained helper previously required both tokens to remain old and both schedules to be
running. An interruption after the server update left the Secret old and made a rerun fail. A
retained patch file and fixed verification Job name also blocked reuse.

The helper now reconciles fresh server and Secret states against the same frozen plan. All four
old/new combinations move forward to the planned new token. Unknown tokens stop recovery. The
original schedule state is recorded atomically before suspension. Incomplete collectors remain
suspended. A schedule already suspended before the journal began stays suspended.

## Scope

Owned changes are `rotate-collector-tokens.py`, its owner README, the new recovery tests, this
record, the selected TODO row, and one changelog bullet. No live credential rotation runs. The
historical plan and results remain untouched. Unrelated notebook, migration, and earlier
closeout changes remain outside this slice. The slice baseline is retained privately under
`/tmp/ihv-collector-resume-20261010/baseline/`.

The entry point loads the plan only when invoked. It checks both supported namespace references
and token identities before mutation. A local lock prevents overlapping invocations using the
same journal. Each invocation checks CronJob and Secret identities against the journal. Both
UID and resource-version tests guard Kubernetes patches. Secret keys retain JSON-pointer
escaping and unrelated data remains intact. Temporary patch files have private permissions and
are removed after use.

The journal preserves the plan digest and original schedule intent. Reruns update only a
remaining old server credential or old Secret token. Fresh authentication must reject the old
token and accept the new token before restoring the recorded schedule state. Unknown states,
active producer Jobs, changed identities, and failed authentication stop with suspension kept.
The helper does not poll for producer completion or restart a failed producer.

Verification Jobs use a plan-specific name. Reruns reuse the original owner and recorded UID
instead of creating duplicates. Creation remains separate from Job completion and telemetry
proof. The historical result fields remain available to `collector-proof.py`. An added
`schedule_suspended` field records preserved suspension. Journal and result writes are atomic
with mode 0600. No token value is written to either record or printed in success output.

## Local qualification

Warning-strict focused tests pass 49 cases across recovery, rotation error handling, and review
snapshot preservation. Recovery cases include interruptions before and after suspension, server
update, Secret update, authentication, Job creation, and schedule restoration. They also cover
all four token combinations, unchanged unrelated Secret bytes, private output, escaped Secret
keys, repeated completion, unknown states, active producers, replaced identities, changed
plans, overlapping invocations, stale resource versions, journal failure, result-write failure,
and sanitized transport errors. The helper runs through its maintained entry point with
synthetic Kubernetes and server state. No live service or credential is changed.

Scoped Ruff and Mypy checks pass. Repository lint completes with exit zero. The repository test
target completes with 4,926 main tests passing, 38 skipped, and 148 Dagster tests passing.
JavaScript and shell checks also pass. Both independent review axes report no blockers. The
obsolete README reuse-limit wording is corrected. The hardening task closes. Live telemetry
proof and a future live cutover remain outside this local hardening claim.
