# Field Capture media worker recovery: October 2, 2026

The media worker repeatedly exited zero after one second with no logs. At 17:46 Pacific, the
Pod had 278 restarts and was in CrashLoopBackOff. The Deployment requested one replica. Its
command was `python -m map.field_capture.worker`. The source defined `main()` but did not call
it when Python executed the module. Importing the module only defined its classes and
functions, then returned successfully.

## Reproduction and fix

The private reproduction Pod used the exact deployed digest,
`sha256:05667563955580775932f4a0f7e07717929bdb47e8b76ddc9a51a154c8d43e07`. It had no runtime
credentials or production database settings. The module still exited zero in one second instead
of rejecting missing startup settings. This reproduced the deployed entrypoint failure without
touching jobs or source media.

A runtime dispatch probe also returned without calling the settings loader. The regression
failed with `DID NOT RAISE ValueError`. Adding the standard `__main__` guard calls the existing
`main()` function. The same probe now reaches startup. A second regression runs the real module
through three empty-queue polls, then checks repository cleanup after an interrupt. The focused
worker, upload, configuration, and deployment suite passed all 31 tests.

The fix changes only module startup. It keeps job leasing, stale-job recovery, media handling,
configuration validation, and the Dagster-owned scale policy. It adds no database migration.
The native in-cluster API image builder completed an immutable worker image. The API, public
Scout fallback, STAC, and GPU STT image remain outside this rollout.

## Queue and recovery limits

A read-only query of the East standby found one queued media job. This is retained demand
through the 10:49:13 Pacific replay point. It does not prove later queue state or an empty
production queue. Preserve the job and its source media. The old Map writer remains unreachable
with an unacknowledged stop request. The corrected worker still requires a writable database to
lease jobs. Verify actual queue processing after safe writer recovery.

The new digest is `sha256:363ae879ecea8b4593194c8c06aad503fd1a98b03d9fbf4b6df2283fa7d1a537`.
Two private Jobs qualified this image against separate disposable PostGIS databases. Both
completed successfully on West. One passed three real empty-queue polls. The other processed
one synthetic photo in one attempt, then passed three empty-queue polls. The image source
checksum matches the fixed module. No production credentials, jobs, or source media were used.

The final `direnv exec . make all` passed formatting, lint, types, the frontend build, 4,432
main tests, and 148 Dagster tests. The main suite retained 38 documented skips. The guarded
production patch installed only the worker image. It tested the Deployment UID, resource
version, old image, command, replica count, and rollout strategy. A temporary
`maxUnavailable: 1` let the already unavailable old replica retire through normal termination.
Its ReplicaSet remains in rollback history at zero replicas. The exact original rollout
strategy is restored. The final Deployment specification differs only in the worker image.

The new Pod, `map-field-capture-media-worker-77686f74d9-ctn9k`, started on `gpn-fiona.usd.edu`.
Its actual image ID matches the qualified digest. The process now enters `main()` and reaches
`psycopg2.connect`. It reports `OperationalError: Connection refused` for the unavailable
canonical Map database and exits one. The Deployment remains unavailable. This proves corrected
startup, not healthy production processing or a completed healthy rollout. The old silent-exit
Pod is absent. Desired replicas remain one, under the existing daemon policy.

The two completed canary Jobs and original-image reproduction Pod were removed through normal
deletion with UID preconditions. Their terminal states and results remain in the evidence
folder. No production jobs, media, credentials, routes, STT scale, or database claims changed.

The media recovery task remains in progress. Verify current production queue demand, sustained
idle behavior, and queued-job completion after safe Map writer recovery. Keep the original West
stop request until exclusive writer ownership is proven.

Evidence: `/tmp/ihv-media-worker-recovery-20261002/` contains the immutable baseline, deployed
Pod and Deployment state, private reproduction, retained queue query, regression results, and
image build log.
