# Storage recovery tools

These commands audit, restore, compare, and verify selected S3 objects and local files. Run the
Python commands from this checkout. Full report readback uses its package entrypoint and the
pinned recovery image. Other recovery commands retain their direct script and package imports.

## Folders

| Folder        | Contents                                                                                                                                                                                                                                                                                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `protection/` | Scheduled backups and their checks: the alert audit, CVAT backend, coordinated CVAT, and ODM state backups, the WAL archive receipt check, the data-protection Job report, and the ChirpStack backup guides. The Dockerfile and source list of the `ihv-alert-audit-backup` image are here.            |
| `walg/`       | The namespace WAL-G archiver: the `ihv-wal-g` image, its install script, and the archive check. The [runbook](walg/README.md) covers a new database, a failed check, and a restore.                                                                                                                    |
| `mirror/`     | Copies to other regions and their proofs: the shared media mirror, the regional S3 artifact copy, readback, and repair, the full report readback, and the PostgreSQL table fingerprint. The `ihv-s3-mirror` image stages the mirror and repair modules.                                                |
| root          | The S3 restore, audit, and comparison commands, the past recovery records, and the helpers that both folders use, such as `s3_exact_version`, `central_s3_redirects`, and `report_files`. Each folder imports root modules. No root module imports a folder, and the folders do not import each other. |

`data_protection_jobs` reports failed and late data-protection Jobs, and the
[storage guide](../README.md) shows its use. `create_replay_verification_key` creates the
ThingsBoard API key that the archive replay worker uses to verify stored values. The
[archive backup guide](protection/chirpstack-archive-backup.md#replay-verification-credential)
names it.

`report_readback` owns full and resumable worker orchestration. `report_readback_core` owns
region and operation guards, pinned version reads and completed-row validation.
`report_readback_checkpoint` owns retained proof validation and publication.
`report_readback_budget` owns shared cancellation, data and retention deadlines, and the
aggregate 32 MiB/s schedule. Resumable workers retain their final two-minute proof interval.
The pinned recovery image includes the full readback package. See the
[readback workflow](../regional-s3-artifacts.md#full-report-readback) for runtime
qualification.

`report_files.write_recovery_report` owns recovery journal writes. It uses the common JSON
serializer and a fixed adjacent `.tmp` file. Calls retain sorted keys, two-space indentation,
ASCII escaping, and a trailing newline. Only one writer can use a report path at a time. A
failed write or replacement can leave its temporary file for inspection. The path-comparison
command requires an existing parent directory. The three restoration commands create parents.

The [S3 write contracts](../s3-write-contracts.md) cover backup publication, exact versions,
and destination reservations. Preserve exclusive worker ownership before destructive recovery.

Object-shaped report reads use `common.io.json_helpers.load_json_object`. Recovery callers
retain their existing invalid-object messages. JSON syntax and filesystem errors still
propagate.

`restore_selected_s3_versions` owns approval, version selection, resume checks, per-object
outcomes, and journal updates. `s3_version_copy` owns S3 metadata reads, multipart requests,
abort attempts, live-head polling, and byte-sample comparison. Copy and verification still use
exact version IDs and the audited sizes and ETags. Sampling ranges can overlap.

Recovery commands share ETag normalization through `common.s3.object_metadata`. S3 fingerprint
comparisons retain case. Local-restoration manifest building additionally lowercases normalized
ETags for whole-file MD5 checks.

The exact-path and alternate-path candidate commands share `remote_candidate_scan` for CLI
inputs and SSH report transfer. Each retains its remote program and summary format. The
exact-path command creates the output directory and buffers stderr until failure. The
alternate-path command requires the directory to exist and leaves stderr attached throughout.
Both replace the report only after a zero exit code. Nonzero exits remove the temporary report;
process-launch exceptions retain it, as before.

`byte_samples` owns the 64 KiB beginning, middle, and ending windows used by S3 copy and
candidate-content verification. The standalone remote verifier embeds this pure module's source
before its CSV program, so it uses the same rule without a repository installation on the
remote host. Keep the source file available when building that program. Ranges remain
inclusive, ordered, and potentially overlapping. Zero-size multipart candidates still reach the
existing short-read error through the `(0, 0)` sentinel.

Content verification also uses the shared SSH transfer, with its prepared input and remote
report paths supplied explicitly. It retains inherited stderr and raises
`RuntimeError("remote content checks exited N")` for a nonzero remote exit. The path scanners
continue to return that exit code from their commands.

The Map history SQL files restore verified incident bundles into the current writer.
`map-dagster-history-reconcile.sql` requires one temporary `map_recovery_bundle(payload jsonb)`
row. It restores terminal history, remaps event IDs and preserves current writer records and
asset wipes. Its returned event mapping supports independent durable readback.
`map-sensor-history-reconcile.sql` requires one temporary
`map_sensor_recovery_bundle(payload jsonb)` row. It inserts exact missing archive rows and
rejects conflicting content. Both files bind the bundle to the writer's database, system
identifier and timeline. Each file owns its transaction and bounded statement and lock limits.
Use protected exports and native rehearsal before a live repair. Keep raw bundle values and
database error details out of logs. Retain original claims. See the
[November 16 qualification](../../tmp/tasks/k8s/map-replication-recovery-2026-11-16/README.md).
