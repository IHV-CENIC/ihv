# CVAT isolated application restore - October 9, 2026

The resumed drill passes authenticated task access, annotation parity, complete sampled frame
reads, annotation write/readback, and dataset export. It uses disposable storage and the saved
October 9 database and backend recovery point. Production routing and storage stay intact.

## Recovery inputs and isolation

The logical database restore matches all 69 saved table hashes. The backend restore matches all
26 files and 118 inventory entries, including numeric ownership, modes, and timestamps. These
checks run before the restored application starts.

The nine organization tasks reference 414 frames in 217 distinct cloud objects. The fixture
captures each object's exact West version onto disposable storage. All 217 local files pass
complete byte and SHA-256 checks. They total 755,365,180 bytes. All 17 boundary frame objects
also match the earlier saved source captures.

The final Pod has a private 2 GiB West RBD claim. Its PostgreSQL, Redis, Kvrocks, OPA, server,
nginx, export worker, and chunk worker use isolated local dependencies. It has no Service,
ingress, or Kubernetes token. A loopback gateway serves only the staged cloud files. It rejects
writes and supports complete and range reads. The final carrier has no S3 credential reference.

The final NetworkPolicy has no ingress or egress rules. Fresh TCP probes to all three
previously allowed object-service addresses time out. The accepted application checks use the
staged files with external object access blocked. All nine final containers run without
restarts.

## Application checks

Restored authentication passes. All nine organization tasks match their saved task metadata,
frame metadata, and annotation state. Annotation arrays are compared by persistent ID. Task 19
retains its saved shape state.

Each task's first and last frames are read through the restored API. Task 11 has one frame. All
17 complete responses match the saved byte counts and SHA-256 hashes. Each image decodes
completely. This checks boundary frames, not every one of the 414 API frame responses.

An annotation write on disposable Task 11 passes readback. Its dataset export completes. The
3,729,364-byte ZIP passes integrity checks and contains the expected rectangle in its XML. Its
original image matches the saved frame hash and decodes to 1536 by 1536 pixels. The export ZIP
SHA-256 is `bb616527393a627b1a74fa9aea65933b67e13ae7a1c27e097dd32b2d3c3e204a`.

## Failures and remaining gates

The initial fixture's endpoint policy uses a workstation DNS answer. Fixture DNS returns
another address. A three-second TLS probe times out before the guarded policy repair. It passes
certificate verification in 0.27 seconds after adding only the fixture address. The carrier
then pins that verified address. This diagnoses the resumed fixture's policy mismatch, not the
cause of every earlier network timeout.

East returns HTTP 404 for all 217 required cloud object keys. West supplies the captured files.
The drill proves application recovery from the saved database, backend files, and staged cloud
versions. It does not prove an existing independent regional cloud copy or a production
regional failover. Add verified regional cloud copies and qualify their coordinated recovery.

The shared Pod's worker proxies initially compete for one listener port. Distinct fixture ports
remove that conflict. The first offline Kvrocks process is OOM-killed at 512 MiB during Task 16
chunk publication. A fresh fixture with 2 GiB Kvrocks memory passes the same request and the
complete acceptance run. Production cache settings stay unchanged.

Early startup probes and a local API tunnel fail before acceptance. The retained traces include
a lost tunnel and a port conflict. A fresh tunnel after internal API readiness carries the
successful frame and export checks. These failures do not establish a cluster transport cause.

The final server also logs an ASGI response-length error during conditional authentication-rule
reads. Its trace ends with `Response content shorter than Content-Length` near an
`/api/auth/rules` HTTP 304 response. The authenticated task and export checks pass. A separate
maintenance task retains this error for reproduction and repair in the pinned backend image.

## Cleanup and validation

UID and resource-version guards remove the fixture Pod, claim, NetworkPolicy, and Secret. Fresh
reads confirm all four are absent. All 113 original claims keep their identities and
specifications. Original Deployments, StatefulSets, CronJobs, Services, and ingresses also
match across both namespaces. No production task receives an annotation write.

The focused backup and storage tests pass: 35 warning-strict tests. The repository lint run
passes after formatting the new TODO marker. The final record check repeats `make lint`. The
existing CropMind prose task remains separate. Its two documents still score 3.67 and 3.82, but
no longer contain em dashes.

Evidence is in
`../../../../../ihv-health-evidence/2026-10-09-cvat-restore-resume-20261010T045757Z/`. The
directory contains the immutable record baseline, input and transfer hashes, cloud version
inventory, API proofs, export ZIP, failed traces, cleanup journal, and preservation checks.
Private database and archive files remain outside Git.

## October 10 investigation disposition

The
[October 10 investigation closeout](../../k8s/monitoring/cvat-investigations-closeout-2026-10-10.md)
archives further speculative reproduction after the accepted restore checks. It retains both
traces and their unknown cause. Reopen for associated request failures or current production
impact. This is investigation closure, not a backend repair or proof of conditional-response
correctness.
