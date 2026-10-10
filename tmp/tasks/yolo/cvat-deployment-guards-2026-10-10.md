# CVAT deployment deletion guards

The deployment selector previously returned bootstrap mode for a deleting legacy source. Its
source deletion check ran only after regional TLS selection. The data claim, writer Service,
and TLS Certificate had no deletion guard. An ordinary deployment could continue toward Secret
creation and Helm with those resources already deleting.

The selector now rejects a deletion timestamp on any of its four inputs before selecting
bootstrap or regional values. Existing active-writer, bound-claim, routing, reloader, and
certificate-generation checks remain. The function documents each resource input, absence as an
empty mapping, both return modes, and its refusal conditions.

## Verification

The new legacy-source regression fails against the baseline because it returns bootstrap
instead of raising. After the repair, deletion checks cover all four inputs in both modes. A
malformed deleting source also proves deletion wins before legacy-writer or TLS checks.
Existing healthy bootstrap, regional TLS, and unsafe-state tests remain passing.

Four local integration cases execute the actual deployment shell script with synthetic
Kubernetes reads. Each deleting resource stops the script before Secret or Helm writes. All six
Kubernetes calls are reads, no values mode prints, and the deletion error is preserved. No live
deployment, credential, certificate, source claim, consumer, or paused CVAT setting changes.
All 34 warning-strict focused tests pass. Scoped Ruff and Mypy pass. The repository `make lint`
target exits zero. Both Standards and Intent reviews find no blockers. The task is complete for
deployment refusal behavior. Live CVAT deployment remains paused.

## Owned scope

Owned changes are `yolo/cvat_postgres_deployment.py`, its deployment tests, this record, the
selected TODO row, and one changelog bullet. No script invocation redeploys CVAT. Unrelated
notebooks, sensor exports, migrations, and earlier closeouts remain untouched. The immutable
slice baseline and private validation logs are under
`/tmp/ihv-cvat-deployment-guards-20261010/`.

Private evidence archive:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-cvat-deployment-guards`.
