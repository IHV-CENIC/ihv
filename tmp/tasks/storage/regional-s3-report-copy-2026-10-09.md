# Dagster report copy progress: October 9

Two independent one-time Jobs now copy the full West report prefix to Central and East. The
migration task remains open. Neither Job has passed full byte comparison at this checkpoint.

The fresh inventory contains 70,221 objects and 194,249,053,121 bytes. Both destinations had
zero report objects before launch. All three buckets have versioning enabled. The largest
object is 36,536,401,956 bytes. The selected name list has SHA-256
`2f0470850f6b36a1ff16f6319b1a9b6e65488cd45eeda9daeb3eb4e96996b166`. The list fixes names,
rather than source versions or an atomic snapshot.

Public Ceph metrics show ample shared data-pool headroom in both destinations. Those metrics
are not a tenant quota or a reservation. Existing tenant credentials passed bounded write,
complete readback, byte-hash, privacy, and older-version checks with 64 MiB probes. East took
4.56 seconds to write and 9.78 seconds to read the probe. Central passed complete readback, but
HTTP 302 responses prevented a complete timing record. These small probes do not predict
sustained throughput for the full copy.

An initial Central PUT returned HTTP 302 after committing a version. The probe cleanup found
that exact version through its key, source hash, size, and Job time window. Guarded deletion
removed all five qualification versions across both destinations. The final probe prefix has no
retained versions. Failed responses and cleanup observations remain in the evidence.

| Destination | Job                                        | UID                                    | Bound node                  |
| ----------- | ------------------------------------------ | -------------------------------------- | --------------------------- |
| Central     | `regional-s3-report-copy-central-20261009` | `977fc59d-3e46-4117-83e0-c5fc7f50dec7` | `hcc-nrp-pki-c1703.unl.edu` |
| East        | `regional-s3-report-copy-east-20261009`    | `5692bb85-bcde-49d2-822f-5fc074733674` | `dtn-crispie.njedge.net`    |

Both Jobs use the pinned rclone image and a twelve-hour deadline. Their observed image digest
matches the manifest. Each Job saves its selected list and size record under its own Pod UID.
Each copy uses a 32 MiB/s limit and bounded retries. Full downloaded comparison must pass for
every selected object before a completion record can be written. Failed comparisons preserve
their available reports. The Jobs neither write to West nor delete destination data.

Central has reported `SignatureDoesNotMatch` upload errors. East has not reported errors in the
saved initial observation. Both were running at the last checkpoint. Their existing retries
continue without a second launch. The cause of Central's errors remains unknown.

Full parity, destination-only reads with West blocked, older-version verification for the
report set, and a sustainable update schedule remain open. Active bulk Jobs and their immutable
ConfigMap remain. Only eight completed preflight and probe Jobs received guarded cleanup.
Existing compute-log and approval copy schedules remain unchanged.

Four focused tests passed, including failed comparison evidence and missing-object rejection.
Server dry runs, shell checks, and both source-review axes passed. `make lint build test`
passed 4,753 general tests and 148 Dagster tests with 38 documented skips and no warnings. This
validates the implementation. It does not prove the live migration complete.

See the [maintained copy procedure](../../../storage/regional-s3-artifacts.md) and
[manifest](../../../storage/k8s/regional-s3-report-copy.job.yaml).

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-dagster-report-copy-progress`.

## October 10 terminal checkpoint

A bounded read-only check at 09:51 UTC finds the original Central Job failed. Its UID remains
`977fc59d-3e46-4117-83e0-c5fc7f50dec7`. The Job records `BackoffLimitExceeded` at 08:37:42 UTC.
Its original Pod, UID `87750788-316d-421b-9086-0a01f541537e`, records container exit 1 at
08:37:36 UTC. The final rclone log reports 252 errors and ends in S3 PUT HTTP 403
`SignatureDoesNotMatch`. The failure cause remains unproven. The available log tail is
retained. This is a terminal copy failure, separate from a client observation timeout.

The original East Job remains active at this checkpoint. Its UID remains
`5692bb85-bcde-49d2-822f-5fc074733674`. Active status supplies no parity or completion proof.
Neither region qualifies the report set at this checkpoint. No duplicate Job, new retry,
controller change, or source or destination deletion occurs.

A bounded Central resume decision remains next. The retained selected names define its set. The
252 errors do not identify all missing or mismatched objects. Full comparison must cover every
selected object. Regional readback, report version retention, and a sustainable schedule remain
open. The checkpoint adds no node or service diagnosis.

Keep the failed Job and its Pod. Keep the active East Job. Keep existing copies.

Repository lint passes. Both review axes are clear after one accuracy correction. The final
count states 252 errors and identifies the last observed PUT error separately. The first two
strict drafts scored 4.60 and 2.67. The final shortened preservation instructions and recovery
constraints pass manual Standards review. The two-pass limit prevented another mechanical
strict check, so no final numeric strict score is claimed. Runtime source stays unchanged.
Build and test suites are not repeated for this read-only record update. The migration task and
its working marker remain active. Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-report-copy-terminal-checkpoint/`.
