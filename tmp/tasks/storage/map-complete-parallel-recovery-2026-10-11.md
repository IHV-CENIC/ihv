# Map table backup and bounded restore progress

Full source table verification and private backup retention now pass. Complete destination
recovery remains open. No fourth full restore starts in this slice.

## Completed checks

The changed verifier reads archived events through four disjoint physical block ranges. All
readers import one read-only snapshot and preserve the maintained fingerprint format. A native
715-row comparison matches the serial method. The complete probe verifies all 107 stored
tables, including 24 PgSTAC tables, in 512.84 seconds. The 17 focused tests pass.

The original capture Job completes. Its snapshot includes the full directory dump, globals,
source catalog, settings, large-object evidence, `template_postgis`, and unfiltered data for 37
extension tables. The archive contains 125 manifest artifacts. The identifier map preserves
captured role and database names. Existing namespace Secrets and the recovery identity protect
it. No 1Password action is required.

East retains exact private version `MGCq0.aPCdyt48JCYIhANeiwyGgahwY` in bucket `ihv-cenic`. Its
key is
`_backups/map-complete-logical/v1/20261011/parallel-1/aefa89ec-591a-48e3-98e0-8c30e4daf07a/complete-map-logical.tar.age`.
Full readback verifies 987,920,040 encrypted bytes with SHA-256
`71d8d26310f096e79c198b7c18bcc5f97b178faa6bf39b24c69df979067d9eb3`. Independent restore readers
decrypt that version and verify every manifest artifact.

## Restore result

All fixtures use PostgreSQL 18.6, PostGIS 3.6.4, and PgSTAC 0.10.0. They have a fresh database
identity, disposable storage, and loopback access only. No production route or writer changes.
The exact source image emits its known Alpine locale-enumeration warning during initialization.
The explicit source locale remains `en_US.utf8`. This exemption covers that warning only.

The first restore fails on the original bootstrap grantor identity. A native negative control
reproduces the rejected grant. Restoring the source bootstrap identity fixes the same grant.
The second restore fails on a stored Boolean setting: `FROM CURRENT` changes `true` to `on`. A
native negative control reproduces it. Captured literal replay preserves the exact value. Both
corrections pass separate reviews.

The third restore completes SQL replay and unfiltered extension data replay. Its catalog
matches all 399 relations, 1,360 functions, owners, grants, types, columns, and captured
settings. It then fails during sequence verification. Complete table parity, globals
comparison, and native application checks do not run. Full recovery is unqualified.

All three failed fixtures stop cleanly. Their private encrypted evidence passes independent
decryption and inventory readback. All seven owned temporary Jobs, ConfigMaps, and Pods are
absent after guarded normal cleanup. All 56 namespace claims and both source Services remain
unchanged. The original source remains Ready and writable with no owned capture sessions.

## Remaining gate

Capture every source sequence value explicitly, including extension-owned sequences. Verify
that coverage before another full replay. Preserve the full table, role, large-object, and
consumer checks. Do not weaken parity checks to obtain a pass. Regional promotion and writer
fencing remain in their existing task.

Private evidence is retained outside the repository at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-map-complete-parallel-recovery`.
The third failure inventory is
`4701bd0ca5bce21744f97c897f483adf510ee4ea869c9515ac3173c10cd5839a`. The
[earlier streaming record](map-complete-streaming-verification-2026-10-11.md) retains its
failed attempt. Its unlaunched-capture status is superseded by this completed capture.
