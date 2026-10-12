# Dagster report mirroring retired

The user removed old Dagster report mirrors from the recovery scope on October 11. The
report-copy TODO and its working marker are removed. No further backfill, historical report
body scan, multipart qualification, or report mirror schedule is required. Active database and
required service-state recovery remain in scope. Existing objects, versions, files, claims, and
historical evidence are preserved. This is a scope retirement, not proof of complete Central
migration.

## Owned worker stopped

The active Job is `regional-s3-report-central-single-put-bulk-20261011`. Its UID is
`33fcc8e1-d145-4e3a-9276-f2d130f58aa7`. Its Pod UID is `47fb2391-28b6-49f9-8f03-e5ede05c375c`.
The private archive receives native status, logs, scripts, manifests, and validation receipts
before cleanup. Independent local readback verifies their byte lengths and SHA-256 hashes.
Normal foreground deletion uses fresh UID and resourceVersion preconditions. Fresh checks
confirm the Job, Pod, and owned ConfigMap are absent. No forced deletion or replacement worker
follows. All 56 original namespace claims retain their original identities and specifications.
No S3 object, version, or backend multipart upload is deleted.

Two bulk objects finish full source and destination hash reads before cancellation:

| Report                       |       Bytes | Central version                   |
| ---------------------------- | ----------: | --------------------------------- |
| Diagnostic georeferenced LAZ | 241,255,894 | `S6gWB55r8h0Y.cAnni2h6QbzZmhLw2O` |
| Sorted media metadata        | 672,988,345 | `2kZIoAegG4YIsb9cpgIFjzh4CAZ09og` |

Both use one private, conditional single PUT and preserve all existing versions. The next
object's source hash finishes, but its destination completion is unproven. No further probe is
needed for this retired scope.

## Earlier evidence retained

The frozen East report readback already qualifies all 70,221 current versions and all 14
captured older versions. Its complete proof and original failure records remain retained.
Central metadata listing captures 70,212 current objects, nine missing objects, and no size
differences. Metadata equality does not qualify body parity. A separate 212,055,098-byte
evidence archive passes a conditional private single PUT, independent exact-version hash
readback, and anonymous access denial. Its Central version is
`bgHQieP9UUNf57SERyKYrDL6avftvv9`. The earlier three terminal qualification Jobs, Pods, and
ConfigMaps are absent after guarded cleanup. Original failures remain recorded.

The first multipart qualification fails in a payload guard before UploadPart HTTP traffic. Its
owned upload is aborted. The corrected qualification receives HTTP 302 during creation without
a returned upload ID. That outcome remains uncertain, and backend uploads remain preserved. No
outage investigation or new multipart task follows this retirement.

## Shared read repair and validation

The retained source change adds `ListObjectVersions` to the existing bounded Central same-URL
GET/HEAD policy. It keeps the exact pagination markers and three-request limit. It does not
extend retries to writes or other endpoints. Installed-SDK regression tests reproduce the
original failure and pass after the change. The focused cloud and report suites pass 148 tests.
The aggregate `make all` exits zero with 5,183 main tests passed, 38 documented skips, and 148
Dagster tests passed. No runtime source changes follow that aggregate pass. Both independent
method review axes clear the bounded read repair and prior transfer controls. Final records
receive separate Standards and Intent review.

The private archive remains under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-central-report-single-put/`. Its
`user-stop/` companion contains the verified pre-stop inventory and cleanup gate. The original
evidence inventory remains unchanged.

Related records:

- [East completion](regional-s3-report-east-complete-readback-2026-10-11.md).
- [Central historical state inventory](central-dagster-history-2026-10-10.md).
