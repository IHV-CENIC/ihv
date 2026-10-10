# CVAT regional cloud recovery - October 9, 2026

East holds verified private copies of all 217 cloud objects for the saved nine-task recovery
point. They total 755,365,180 bytes. Current production dependencies match the saved database:
nine organization tasks and 414 frames. Central remains unqualified after HTTP 302 failures.

## Copy identity and retained recovery point

Each East copy records its exact West source version, complete byte count, SHA-256, destination
key, and destination version. Complete readback passes for every object and the published
receipt. A separate East-only download verifies the receipt and all 217 files before staging.
Each staged file also passes a complete hash check on the disposable claim.

The encrypted East recovery bundle contains the matching database dump, backend archive, cloud
inventory, table hashes, and saved task and annotation evidence. Fresh exact-version download,
decryption, and every member hash pass. Its private receipt records the bundle and cloud
receipt versions and hashes. The recovery identity stays on the workstation.

Private ACL and anonymous live-key and exact-version HTTP 403 checks pass for all 217 objects,
the cloud receipt, the bundle, and its receipt. East reports `NoSuchLifecycleConfiguration`.
The copy path preserves all exact versions and performs no pruning. This is retention by
preservation, not immutable object lock or protection against an authorized deletion.

## Destination-only application drill

A new Pod uses a disposable 2 GiB West RBD claim and isolated local dependencies. Its carrier
has no S3 credential reference. A NetworkPolicy blocks external ingress and egress from
creation. Fresh regional object endpoint TCP probes time out. The loopback gateway serves only
staged East files, supports complete and range reads, and rejects writes and path escapes.

All 69 restored SQL table hashes match before the fixture endpoint changes. All 26 backend
files and 118 inventory entries match, including numeric ownership, modes, and timestamps.
Authentication, task metadata, frame metadata, and annotation parity pass for all nine tasks.
All 414 complete frame responses match their staged East objects and decode. The agent stops
the first serial scan after 100 verified frames. Four workers verify the remaining 314 frames.
The retained interruption is not a passing complete scan.

A disposable Task 11 annotation write passes readback. Its 3,729,364-byte dataset ZIP passes
integrity checks. Its XML contains the expected rectangle. Its original image matches the saved
hash and decodes to 1536 by 1536 pixels. Export SHA-256 is
`c1136edafbd0db66f68cb67675c3a354aceb58f6798d85226b2cc8f90b265056`. All nine fixture containers
have zero restarts. UID and resource-version guards remove the Pod, claim, NetworkPolicy, and
Secret. Fresh reads confirm all four are absent.

## Failures and remaining gates

Three Central copy attempts fail with SDK errors. The final attempt reports `GetObjectAcl` with
code `302`. The isolated bucket probe returns HTTP 302 with a redirect to the same URL. It
reproduces with zero SDK retries and with two retries. Both series also return HTTP 200 and
enabled versioning. Canonical and default credentials match. The probes show an intermittent
self-redirect. They do not establish its service cause. Central has no verified completion
receipt. Preserve partial objects and source versions.

The first tunnel probe runs before the fixture listener starts and receives connection refused.
A fresh tunnel follows application startup. An early internal API probe also times out during
startup. Retain these traces without treating them as a diagnosed cluster transport failure.

The retained production TLS health Job `cvat-postgres-tls-health-29859780` logs a handshake
timeout. Later retained scheduled Jobs succeed. Keep its natural failure trace and investigate
recurrence separately. No production retry or TLS change occurs in this slice.

The pinned server repeats `Response content shorter than Content-Length` during acceptance. The
trace follows dataset-download HTTP 200 and precedes authentication-rule HTTP 304 log entries.
The complete export ZIP still verifies. The trace does not identify which response causes the
exception. Retain it under the existing response-length maintenance task. Supervisor also
reports missing HTTP authentication on its local Unix control socket. This record does not
claim an error-free backend log.

Scheduled dependency inventory, coordinated recurring capture, and production regional
promotion remain open. This drill qualifies one saved recovery point. It does not establish
continuous protection for later task changes or an unreachable-writer handoff.

## Validation and preservation

The focused copy, gateway, backend, and exact-version tests pass: 55 warning-strict tests.
Explicit Mypy checks pass for both new source files. `make lint build test` passes against the
slice baseline. The final run passes 4,800 main tests and 148 Dagster tests, with 38 skips.
Formatting, typing, build, and prose checks pass. The privacy guard rejects a public live key
when exact-version access is denied. Its regression fails against the immutable old source and
passes after the repair. The affected tests, explicit type checks, and live privacy checks also
pass.

Final Standards and Intent reviews find no current-slice blockers. Standards records two
optional maintenance concerns: repeated destination verification and separate exact-version
identity fields. A maintenance TODO retains both. Intent's early qualification blocker is
resolved by completed application acceptance, cleanup, and scoped preservation. Reviewers use
the immutable slice diff. They do not independently verify external live evidence. Central and
recurring capture remain open under the active task.

All original CVAT namespace controllers and routing match their saved identities and
specifications. All 113 original claims across both namespaces match. All 217 current West
cloud version identities and byte counts match. Production Task 11 annotations remain intact.
Unrelated dirty backup guidance and the earlier restore record remain byte-identical. Existing
TODO and changelog changes remain outside this slice.

The broad controller identity comparison fails for six unrelated Timescale StatefulSets. Their
specifications match, but their UIDs change during the drill. Three production instances report
one desired and one ready replica. Three retained handoff fixtures remain scaled to zero. The
actor is unknown. Preserve these concurrent replacements and reconcile them under a separate
maintenance TODO. No drill request changes a Timescale controller. The scoped CVAT comparison
passes. Do not describe the broad comparison as a pass.

The optional coverage command fails because `pytest-cov` is absent. The fallback confirms that
`coverage` is also absent. The repository has no coverage target. No coverage percentage is
claimed. The normal warning-strict tests remain the acceptance route.

Evidence is in
`../../../../../ihv-health-evidence/2026-10-09-cvat-cloud-copies-20261010T053025Z/`. It
includes the immutable slice baseline, exact-version receipts, member and transfer hashes,
Central redirect probes, API proofs, cleanup records, and production comparisons. Private
database files, credentials, and frame files remain outside Git.

## October 10 investigation disposition

The
[October 10 investigation closeout](../../k8s/monitoring/cvat-investigations-closeout-2026-10-10.md)
archives further speculative reproduction after the accepted restore checks. It retains both
traces and their unknown cause. Reopen for associated request failures or current production
impact. This is investigation closure, not a backend repair or proof of conditional-response
correctness.
