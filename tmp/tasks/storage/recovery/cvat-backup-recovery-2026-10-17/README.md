# CVAT backup recovery

The East coordinated backup is fresh again. Its guarded retry completes at 21:16:30 UTC on
October 17. Both custom backup alerts clear. The original scheduled failure remains recorded.
Its database connection error is not explained by the successful retry.

The scheduled Job fails at 06:47 UTC with `OperationalError`. Its last successful backup was
October 16 at 06:51:43 UTC. The original Job UID is `5c18f87c-324b-4a9d-a12f-2986395a646b`. No
original Job or Pod is deleted for this recovery.

A separate read-only probe uses the existing image, namespace, PostgreSQL credential reference,
and verified TLS configuration. It confirms the expected writer identity and read-only
transaction. The retry submits the exact current Job template after server admission and
idle-workload checks. Source mounts stay read-only. Queue-idle, source-change, encryption, byte
limits, deadlines, and zero-retry policy remain intact. No controller specification or schedule
changes.

The new matching point contains 69 tables, 25 backend files, and 217 cloud objects totaling
755,365,180 bytes. The producer verifies its source interval is unchanged. The encrypted bundle
contains 15,349,868 bytes. An independent read-only Job retrieves the encrypted bundle and both
receipts at their exact East versions. All three body hashes and private ACLs pass. The receipt
also binds the same complete cloud inventory. The bundle remains encrypted during readback.
Application restore qualification remains false.

At 21:21 UTC, both custom backup alerts are absent and no active unready Pods appear in the
health query. Retained failed Jobs and terminal-Pod waiting alerts remain. The user skipped the
waiting-alert deployment. The existing replica-memory and SQL-readiness throttling warnings
remain under their separate capacity tasks.

All 77 original controller identities and specifications still match the 15:56 UTC baseline.
The original failure, successful probe, retry, readback, and checksums remain available. Exact
private object versions and raw evidence stay in:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-17-cvat-backup-recovery-2116`. The
repository retains the sanitized qualification summary.

Add safe database error categories and SQLSTATE diagnostics before the next failed scheduled
run. Keep raw connection details private. Preserve the original failure and all source guards.
Current success establishes recovery, not the cause or repair of the earlier connection error.
