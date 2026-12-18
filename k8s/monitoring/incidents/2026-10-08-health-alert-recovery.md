# October 8 health and alert recovery

## Scope and evidence

This recovery addresses the reference-ingestion failure, West audit backup timeout, East
Dagster backup deadline, database memory alerts, missing TimescaleDB memory metrics, and the
Influx standby compaction warning.

Private evidence is retained outside the checkout at
`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/health-recovery-20261009T001852Z`.
It includes observed resource identities, guarded patches, Job definitions, logs, Prometheus
results, database checks, and the original damaged checkpoint.

## Reference-ingestion checkpoint

The failed nightly run used the `ihv-index-state` claim. Its only checkpoint contained 230,617
zero bytes. The SHA-256 was `092887a7ff5d3dd68bdb4db9fb825078db07509152708ae79d255a498c360e75`.
A local copy passed byte-length and hash checks before a guarded rename preserved the original
under `/state/recovery-20261009T001852Z/reference_papers_state.json`.

The previous writer opened the live checkpoint with truncation before serializing JSON. A
regression test reproduced loss of the previous checkpoint after a partial write. The
replacement writes a temporary file beside the checkpoint, flushes and synchronizes it, then
replaces the checkpoint and synchronizes its directory. Invalid input still fails closed. This
change protects interrupted saves. It does not establish the cause of the observed zero-filled
file.

Before recovery, Qdrant reported a green `ihv_chunks` collection with 18,602 points, no
optimizer errors, and a zero-length update queue. Recovery retains that collection and rebuilds
the missing checkpoint from the paper inputs.

The corrected image is pinned to
`sha256:c38aead78664f6de988bbc619e6ad6ea5b0f145f73463334608884edac13ab7b`. An in-cluster
publication appended the atomic writer and its two common helper files to the existing
immutable base. Manifest and config comparisons verified unchanged parent layers and runtime
settings. A fresh Pod using this digest, without recovery mounts, passed imports, file-hash
checks, interrupted serialization, valid JSON readback, Unicode, and permission preservation.
The CronJob now uses this image and includes `/app` in `PYTHONPATH`.

The first owned retry exposed a missing `common.values.time_helpers` dependency before indexing
began. Its evidence is retained. The corrected rebuild uses the preserved inputs and valid
atomic checkpoints. The indexer can return zero with document errors in its checkpoint. The
nightly command now checks that persisted JSON after indexing and exits nonzero when document
errors remain. A command-level fixture accepts healthy state and rejects both failed-document
and malformed state. Document errors must still be checked separately during recovery
acceptance.

The full rebuild completed with 743 processed PDFs and one failed document. A manual retry
overlapped the existing `qdrant-restart-29858520` maintenance run. Its two attempts passed S3
sync but failed in the payload-index initializer while Qdrant had no ready endpoint. The
scheduled restart completed. Service and direct-Pod readiness checks then passed from both the
retry node and a control node. No node exclusion was added for this outage.

The qualified-image retry, `ihv-reference-ingest-recovery4-20261008`, completed with one
processed PDF, 743 skipped PDFs, and zero failures. Its checkpoint post-check accepted all 744
entries with zero document errors. A separate read-only Pod compared the complete source file
set and every indexed document's child and parent counts with Qdrant. All 734 document IDs
matched. The collection was green, and the scan read 18,587 points after the scheduled restart.

The valid checkpoint contains 229,084 bytes. A local copy passed byte-length and SHA-256
checks: `435098c06fabf396b44df7a01b524f8fee397ba17be7e8915c2a9ebd5bb59388`.

This verifies the generated chunks and checkpoint. Ten PDFs produced no text chunks, and one
other PDF logged a first-page font extraction error. These coverage limits and the 15-point
difference from the initial collection count require a separate comparison with retained
earlier evidence. Original PDFs remain intact. The private `reference-extraction-followup.json`
lists the affected inputs; TODO.md retains the parser and coverage follow-up.

## West audit backup

A fresh guarded Job, `ihv-alert-audit-backup-west-recovery-20261008`, completed at 00:37:13 UTC
on October 9, or 17:37 PDT on October 8. It verified full encrypted archive and receipt
readback, private access, and zero retention removals.

The archive contained 51,249 bytes. Its SHA-256 was
`146bdf9d3b0673f6cdec11fd6ed11f85d4199b40f92e36b4c2a50e73bb388eef`. The earlier natural 17:11
PDT run also passed. These checks verify current backup recovery. They do not prove the cause
of the earlier connection timeout or qualify an application restore.

## East Dagster checksum phase

The original scheduled Job reached its 18-hour deadline at 15:13 PDT. It retained a complete
incoming MD5 receipt for 92,433 files after finishing the copy and source hashes. The latest
successful receipt remained the October 7 snapshot.

The
[versioned rclone 1.75.0 implementation](https://github.com/rclone/rclone/blob/v1.75.0/fs/operations/check.go#L473)
hashes local files inline during checksum comparison unless `--download` is enabled. That
option uses the bounded checker pool and computes hashes from complete file reads. The
maintained CronJob now uses `--download --checkers 16` for destination verification. It retains
the fixed file list, full MD5 comparison, copy lock, free-space floor, receipt check, and
atomic success marker.

A read-only probe verified 1,000 files with zero differences in 244 seconds. The owned recovery
Job `map-dagster-artifacts-east-verify-20261008` lost its Pod after confirmed NodeNotReady and
TaintManagerEviction events on `k8s-chase-ci-07.calit2.optiputer.net`. A concurrent Map replica
join on that node also required replacement. The maintained East backup path now excludes that
node, with review due October 15.

The second recovery Job, `map-dagster-artifacts-east-verify2-20261008`, verifies all 92,433
files against the retained receipt before publishing it. Its log is stored on the backup claim
so Pod loss retains the progress evidence.

The second Job completed at 01:55:01 UTC on October 9, or 18:55 PDT on October 8. Full
verification took 68 minutes and five seconds. All 92,433 files matched, with zero differences.
A separate read-only Pod verified the published receipt, its exact file count, the removed
incoming receipt, and the success marker. The final reference readback repeated these East
checks. The claim retained 48,490,348,544 free bytes, above the 20 GiB floor. The
16,086,645-byte receipt has SHA-256
`9d06d5381591b77a7349315141ea9d7e7c57a1b1026948aa65973f64e0ef97db`.

The next natural run qualified the complete copy path. Job
`map-dagster-artifacts-east-29858653` completed October 9 at 08:32:36 UTC with 93,338 matching
files and zero differences. Fresh readback verifies the published receipt, its complete count
and SHA-256, the matching success marker, and no incoming receipt. CronJob failure, deadline,
and freshness evaluations are healthy and inactive. The 18-hour deadline remains unchanged. The
Chase07 exclusion still needs review by October 15. See the
[verification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md).

## Database memory and monitoring

Fresh cgroup checks showed cache-heavy usage with zero OOM events. The critical ThingsBoard
primary alert used the full working set, including active filesystem cache. The recovery
preserves database cache settings and all alert thresholds.

The ThingsBoard native PostgreSQL Cluster allocation increased from 12 GiB to 16 GiB per
instance through the managed CloudNativePG update path. At 00:38 UTC, all three instances were
healthy and instance 2 was the primary. A database query read all 35 devices and found two
streaming quorum replicas. Regional replicas also remained streaming. Their maintained
generator now retains their qualified 12 GiB allocations when West needs more memory.

The West Map recovery Cluster added a second instance before increasing each allocation from 4
GiB to 6 GiB. Both instances became healthy; instance 2 is the primary. The writer Service
follows the primary role. The expected-writer metrics Service also selects only that role:
adding the standby exposed that its previous Cluster-wide selector labeled both instances as
writers. The writer read-only and other regional alert replay cases still pass. The West
standby and both regional replicas remain streaming. Fresh SQL checks passed, and the system
identifier remains `7636818931317841955`. The original fenced Map Cluster and its retained
claims remain separate from the active writer.

TimescaleDB has a running restartable init sidecar, `sql-readiness`, as well as `postgres`. The
resource records counted only regular containers, while cAdvisor counted both. This mismatch
dropped the working-set record. The deployed rule now counts running init sidecars and includes
their CPU, memory, and GPU allocations. Stopped init containers remain excluded. Missing
sidecar metrics still trigger the missing-metrics alert.

Live records now show two containers, an 18 GiB memory limit, and a working-set sample. Replay
tests cover running, stopped, and missing-metric sidecar cases.

## Influx standby compaction gauge

Before recovery, shards 35 and 53 each exported one queued full compaction. Each shard had one
TSM file and no tombstones. There were no active TSM compaction workers or failed compactions
in the captured metrics and goroutine evidence. This matches the previously documented
idle-shard gauge defect.

A graceful deletion used observed UID and resource-version preconditions to restart only
`influxdb-standby-0`. The replacement retained its controller, image, resources, and data
claim. It became Ready. The natural 17:37, 19:07, and 19:37 PDT watchdogs passed all eight
checks, including replication and current values for all 105 active fields. Fresh queue metrics
were zero.

The restart is recovery. The separate engine recurrence task remains open.

## Validation

The focused warning-strict checks passed. They cover interrupted serialization, failed file
synchronization, permission and Unicode preservation, invalid input, sidecar resource records,
node exclusions, and database and CronJob configuration. Regional generation retains its
qualified memory allocation and preserves the source input. The native ThingsBoard stack
validator also passed after its managed update.

The final `make all` command passed with
`INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . make all`.
Formatting, lint, type checks, frontend builds, JavaScript tests, and shell checks passed. The
warning-strict general Python suite passed 4,678 tests with eight skips. The isolated Dagster
suite passed all 148 tests. Earlier failed gates are retained in private evidence. Final report
updates received separate formatting and Markdown checks.

Fresh Prometheus rule evaluations report healthy, inactive memory warning and critical rules,
all five audit rules, and both Influx compaction queue rules. The independent full reference
and East backup acceptance checks also passed. The initial code review found no Standards
violations or implementation defects. Its two live acceptance blockers are now closed by the
complete readbacks. The Map endpoint selects only the current primary and returns a fresh
writable sample.

All 110 original claims retained their UID and bound volume identity. Only the new Map standby
added data and WAL claims. Temporary recovery overlays and superseded owned Jobs were removed
after archiving their evidence. The qualified retry uses no recovery overlay.
