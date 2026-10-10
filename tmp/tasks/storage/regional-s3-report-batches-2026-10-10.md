# East report-copy batches

Date: 2026-10-10

## Terminal inputs and current scope

The original East Job keeps UID `5692bb85-bcde-49d2-822f-5fc074733674`. It records
`DeadlineExceeded` at 11:33:00 UTC and terminal failure at 11:33:33 UTC. Its original Pod is
absent from the current query. This slice does not delete or restart it. The removal actor
remains unknown. The original archived Pod UID is `668b288a-10f9-4ead-bfb8-a42bbb59329c`. Its
retained input prefix is the batch worker's seed. Current events contain no retained entry for
this Job.

The Central resume keeps UID `fda75739-d620-4048-9378-d2e8dafc3633`. Its original Pod
`902a4878-252b-4483-8649-7bf01822c9fb` exits 1 at 12:23:37 UTC. The Job becomes Failed at
12:23:42 UTC. Its terminal log reports nine errors and a last multipart upload HTTP 403
`SignatureDoesNotMatch`. This count is not an inventory of migration gaps. Cause remains
unknown. Hold further Central copies until a concrete correction or actionable evidence exists.

The East deadline is the reason for the new batch execution model. It does not identify a node,
endpoint, or throughput cause. Preserve both failed Jobs, all available failure evidence,
existing destination objects, and their versions. The migration task remains open.

## Worker and execution model

One standalone worker owns input guards, batch selection, transfer, downloaded comparison, and
receipt publication. Its interface uses the existing credential references, retained selection
identity, and one completion index. A read-only mode checks the same inputs. Deleting the
worker would move its selection and completion policy into each Job. Historical copy and resume
generations remain unchanged and immutable.

The retained selection contains 70,221 names and 194,249,053,121 initial metadata bytes. Its
SHA-256 remains `2f0470850f6b36a1ff16f6319b1a9b6e65488cd45eeda9daeb3eb4e96996b166`. The worker
checks both retained input files before a remote write. It also requires current East bucket
versioning. It fixes names, not source versions or an atomic snapshot.

Indexes 0 through 70 select consecutive 1,000-name slices. The final slice has 221 names. Raw
names preserve leading spaces and comment characters. Each worker keeps private S3 ACLs, the
pinned rclone image, verified TLS, bounded transport retries, streaming objects, and the
existing credential Secret. It has no API token and mounts no persistent claim. It writes only
to East and its own private receipt prefix. It makes no source write or destination deletion.

The indexed Job has 71 completions and two parallel workers. Each worker limits transfer and
comparison to 16 MiB/s. The configured two-worker target is 32 MiB/s. Duplicate index Pods can
briefly overlap. Each worker has one CPU, 2 GiB memory, 128 MiB scratch, and a three-hour Pod
deadline. The whole Job keeps the twelve-hour deadline and zero retries. A failed worker ends
the Job. Successful batch receipts survive separately, allowing later recovery to identify
verified work.

Every selected object must pass a full downloaded comparison. Completion also requires exact
filename coverage, not just an equal result count. Missing, duplicate, extra, or failed
comparison entries reject the receipt. Each private receipt binds the parent list hash, batch
index, selected count, batch list hash, and Pod UID. A batch receipt does not close the full
report migration. The full gate still needs every index and all selected names qualified.

The [Kubernetes Job reference](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
defines indexed completion and deadline behavior. The
[rclone S3 reference](https://rclone.org/s3/#versioning) defines the read-only versioning
query. Duplicate index Pods can occur. Their separate Pod-UID receipt paths preserve their
evidence.

## Validation and remaining gates

All 35 focused copy, resume, and batch tests pass. They run the worker with raw names, final
slice coverage, changed inputs, disabled versioning, copy failures, and false comparison
receipts. Preflight tests prove no remote write occurs. The first test omits synthetic
credential bindings and stops at the required-key guard. The corrected test bindings pass. Ruff
and Bash syntax pass. All three native admission checks pass. The aggregate passes 4,898 main
tests and 148 Dagster tests, with eight documented skips. Both review axes pass after this
record corrects its stale pending wording. Live preflight passes with native completion and
exit zero.

No indexed copy is launched before the read-only preflight passes. Native completion, all batch
receipts, whole selected-set coverage, destination-only reads, report version retention, and a
sustainable update schedule remain open. Keep the full Central Influx qualification separate.
No node investigation, new privilege, or production routing change belongs here.

Baseline and implementation evidence: `/tmp/ihv-report-batches-20261010/`. Terminal copy
receipts: `/tmp/ihv-report-checkpoint-20261010-1235/`. Private evidence is archived at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-backlog-reset-and-report-batches`.

Review follow-ups are disposed here. The transfer limit describes the configured two-worker
target, not a global cap during duplicate Pod overlap. Repeated metadata-copy flags stay local
to this standalone worker. Historical immutable generations remain unchanged. Reassess that
small repetition only when transfer policy changes. No new refactor task is added.

## Native preflight

Both review axes clear the worker. ConfigMap creation and independent native readback verify
its immutable worker bytes. The read-only preflight is created once and completes. Its
five-minute deadline remains. Native completion, exit zero, and the no-write marker pass at
13:16:15 UTC. The unchanged worker verifies the complete retained inputs and current East
versioning before any write. Fresh native guards find no active copy and preserve both original
failed Job UIDs. The indexed data copy launches once, with exact Job specification readback.
The existing Central restore continues under its original deadline.

| Resource                  | Native UID                             |
| ------------------------- | -------------------------------------- |
| Immutable batch ConfigMap | `e61ce969-825c-4dad-a0a7-e08793d7e882` |
| Read-only batch preflight | `f6ae9c78-249a-4890-b566-2fe01c9063de` |
| Indexed East copy         | `ca0053b4-aa58-4774-89fc-430ead0ccfb9` |

## Completed batch checkpoint

The retained Job checkpoint has eight controller-reported completions. The later Pod snapshot
has nine completed workers, indices 0 through 8. Each belongs to the original indexed Job UID
`ca0053b4-aa58-4774-89fc-430ead0ccfb9` and exits zero. Indices 9 and 10 are active in that
snapshot. No later Job poll, copy restart, or resource mutation occurs in this qualification.

An independent East read at 16:00 UTC verifies the parent list hash and all nine batch
receipts. Each stored batch list exactly matches its 1,000-name parent slice. Each receipt
binds the original Pod UID, parent identity, selected count, and batch hash. Every comparison
record is a match. Its names cover the exact selected list without missing, extra, or duplicate
entries. The immutable ConfigMap bytes match the original worker. Native Pods use its mount,
pinned image, retained inputs, and Pod-UID receipt path.

These receipts qualify 9,000 names at their downloaded-comparison checkpoints. They do not
qualify later source changes, current destination bytes, fixed source versions, or an atomic
snapshot. All 70,221 names, destination-only recovery, version retention, and the update
schedule remain required for full migration completion. Preserve the original Job and its
deadline.

The first local read-role attempt stops with a client error before receipt qualification. The
one corrected attempt uses the existing Job credential convention from the ignored `.env`. It
reads 28 objects and 11,509,251 bytes in eight seconds. No credential or Secret changes. The
client error cause remains unknown. No endpoint or node investigation follows.

The retained-byte readback, Markdown, formatting, prose, and diff checks pass. Both Standards
and Intent reviews find no blockers. This checkpoint needs no new code test or deployment.

Private checkpoint evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-batch-checkpoint`.

## Expanded batch checkpoint

A later read-only checkpoint qualifies indices 0 through 40. The controller snapshot reports 41
completions under the original Job UID. Two workers remain active in that snapshot. A fresh Pod
read verifies each selected original worker's completion and exit zero. The immutable ConfigMap
still matches its original UID and worker bytes.

Independent East reads verify all forty-one receipts and the full parent list hash. Each stored
batch list matches its exact 1,000-name parent slice. Every comparison record is a match. Names
cover each selected list without missing, extra, or duplicate entries. Receipt fields match the
original Pod UID, parent identity, batch index, region, selected count, and hash. The read
checks 124 objects and 19,769,648 bytes in 22.517 seconds. It has a fixed one-minute outer
deadline and no transport retries.

This qualifies 41,000 names at their downloaded-comparison checkpoints, including the earlier
9,000-name checkpoint. It adds 32,000 qualified names. The remaining 29,221 selected names and
all full-migration gates remain open. No current source-byte parity, fixed source versions, or
atomic snapshot is inferred. No copy restart, new worker, Secret change, or destination write
occurs. Preserve the original Job and deadline. Do not poll it again in this qualification.

Private evidence is retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-checkpoint-41`.

## Sixty-five-batch checkpoint

A later read-only checkpoint qualifies indices 0 through 64 under the original Job UID. The
controller reports 65 completions and two active workers. Each selected original Pod exits
zero. The immutable ConfigMap retains its original UID and matches the complete original worker
bytes.

Independent East reads verify all sixty-five receipts and the full parent list hash. Each
stored batch list matches its exact 1,000-name parent slice. Every comparison record is a match
and covers the exact selected names. Receipt fields bind the original Pod UID, parent identity,
index, region, selected count, and hash. The check reads 196 objects and 25,868,508 bytes in
31.669 seconds. It has a fixed one-minute outer deadline and no transport retries. An initial
local interpreter lacks boto3 and exits before a network read. The existing repository
interpreter runs the qualification without a dependency install.

This qualifies 65,000 names at their downloaded-comparison checkpoints. It adds 24,000
qualified names to the earlier checkpoint. The remaining selection has 5,221 names. Current
source-byte parity, fixed source versions, and an atomic snapshot remain unqualified.
Destination-only recovery, version retention, and a sustainable update schedule remain
full-migration gates. No copy restart, new worker, Secret change, or destination write occurs.
Preserve the original Job and deadline. No further Job poll belongs to this checkpoint.

Private evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-checkpoint-65`.

The receipt guards, scoped document checks, and both independent review axes pass. Repository
lint, build, and full tests pass with 5,011 main tests and 148 Dagster tests. Eight existing
skips remain. This checkpoint adds no runtime source or live resource change.

## Complete initial East selection

The original Job completes indices 0 through 70 at 18:06:08 UTC. All 71 original workers exit
zero. Independent East reads qualify every stored batch receipt. The final batch contains 221
names. All other batches contain 1,000 names. Their exact disjoint slices cover the full
retained 70,221-name selection. The original Job, ConfigMap, worker bytes, parent hash, and Pod
receipt bindings remain verified.

The qualification reads 214 objects and 27,182,807 bytes in 33.391 seconds. Its fixed
one-minute outer deadline and no-retry policy remain. Every comparison record is a match and
covers its exact selected names. This closes the initial East copy gate at those
downloaded-comparison checkpoints. It does not qualify current West parity, fixed source
versions, or an atomic snapshot. The separate full destination-only reader, report-version
checks, and sustainable schedule remain required. Central remains held after its terminal
failure. No copy restarts or new worker mutations occur.

Private complete-selection evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-initial-complete`.
