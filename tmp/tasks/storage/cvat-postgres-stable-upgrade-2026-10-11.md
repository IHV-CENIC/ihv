# CVAT stable PostgreSQL upgrade

Date: October 11, 2026. Parent: update CVAT patch releases and assess PostgreSQL 18.

## Source and target

Fresh native reads confirm PostgreSQL 15.2, preloaded pgAudit, glibc 2.31, and `en_US.UTF-8`.
The application database is 35,812,143 bytes. All 229 application indexes use B-tree. Only
`plpgsql` is installed. No replication slot or invalid index appears in the check. The source
system identifier remains `7657647166455345207`.

The current target is [PostgreSQL 18.6](https://www.postgresql.org/docs/release/18.6/) with
[pgAudit 18.0](https://github.com/pgaudit/pgaudit/releases/tag/18.0). The earlier 15.19 patch
candidate was not deployed. Map remains on its separate PostgreSQL 18.6 database.

The PostgreSQL source archive passes its published SHA-256:
`555610c24d53e4316da5b7d3fc25c279d96856d5e0e23ee308c328c5fa881d9f`. The audit archive uses
commit `f39f8dbb15dc5bd4cbe5f1e5abe0d930ed7593a8` and SHA-256
`bbfc57be090c82b4efd8f8ed7f613e2d8537c38c35f25bb2d1c005d5747ef2e4`.

The candidate rebuilds the PostgreSQL tools, contrib modules, and pgAudit. Its final stage
retains the source runtime base and locale bytes. Native startup remains inherited. The fixed
UID/GID 1001 account also supports CNPG. Source and replica image pins remain unchanged until
qualification passes.

## Bounded build failures

The first native build fails because the retired Bullseye security repository returns 404 for
required development packages. Preserve both original failed Pods and the terminal Job. The
original Job UID is `1b3867ef-b531-4020-9beb-6d42c8bcb01f`.

The changed build uses dated, signed Debian archive snapshots. Package installation passes.
Configuration then fails because the recipe lacks `pkg-config`. Preserve that terminal Job, UID
`b0d91cba-f2c7-4d62-ae50-845790ac07a1`, and its complete build log. Add the missing development
package. Do not retry an unchanged recipe.

The corrected 15.19 native build completed. Its local observer failed after the waiter file
changed during execution. Retain both outcomes. Do not rebuild solely for that observer result.
The 18.6 build used a fixed waiter file and completed with command exit zero. The native Job
UID is `6f7961fc-3f41-44ba-a749-13f1a9e3a15a`. All native containers exited zero. Its published
digest is `sha256:e0ac89a71678ee17470e5ff5bf1aa3073f9bb75d68e697836620807b67e6f015`. Retain its
exact uploaded context and complete source hashes.

Native 18.6 startup then failed on configuration permissions before any recovery transfer.
Retain the actual PostgreSQL exit-one log and Pod UID `38716ffa-000c-41f2-822b-be9fd64b6f84`.
Normal Job deletion uses UID and resource-version preconditions. No production claim was
mounted.

The corrected recipe replaces binary directories while preserving native configuration, log,
and temporary directories. It assigns those directories to UID/GID 1001. Build checks run as
that account and require all three directories to be writable. The next build fails that check.
Its actual uploaded context lacks the intended ownership command because the edit did not match
a continuation backslash. Preserve that failed Job, UID `7a32fa82-58db-4436-9dc5-6603bbdaa762`.
Correct the source with an asserted match. Verify the ownership command in the actual uploaded
context before another native build. The changed build has a 1,200-second deadline and zero
retries. Its original native Job completes with every container exit zero. The corrected
published image digest is
`sha256:a5e79f8a455d7a0d3124a03fb50f7061a5e5e33bfa9352e0ad5c3f4399f2df92`. The actual uploaded
context contains the ownership correction and matches the maintained recipe.

The first failure-log upload selects an internal endpoint unavailable from this workstation.
Preserve its complete local bundle. The changed build uses the existing public West endpoint
and uploads its failure bundle successfully. Credentials remain unchanged. No endpoint outage
investigation runs.

## Terminal Job waiter

The canonical waiter watches success only. A native failed Job therefore leaves its CLI waiting
for the configured twenty minutes. Retain the actual terminal Job proof before stopping only
that obsolete local success watcher.

The correction watches success and failure concurrently within the existing timeout. A verified
`Failed` condition cancels the success wait. An observer error does not establish Job failure.
Both paths stop and reap owned watchers before diagnostics. Cleanup checks the active child
list before sending a signal, because a completed observer PID can be reused during a long
build. Failure persistence and successful log output retain their existing contracts.

The regression fails against the old waiter at three seconds. The corrected focused suite
passes failure, success, timeout, observer error, child cleanup, and S3 persistence checks.
Against the actual failed build, the corrected waiter exits one in 2.25 seconds with a
1,200-second wait configured.

## Candidate recovery and remaining gates

The corrected candidate starts through native Bitnami startup as UID 1001. It listens only on
loopback and preloads pgAudit 18.0. The complete logical restore retains every dump command.
All 69 logical table hashes, sequences, role definitions, and backend metadata match. The 25
backend files retain their bytes, ownership, modes, and times. Audit DDL and write logs pass.
The audit probe rolls back every added object. Source glibc and locale bytes match exactly.
Stored and actual database collation versions are both 2.31.

The original role-text comparison stops on one grant representation difference. PostgreSQL 18
prints explicit inheritance and grantor options for the existing monitor grant. Fresh source
and target catalog checks confirm the same grantor, admin, inheritance, and role-switch
options. Compare every other complete role statement unchanged. Normalize only that single
verified grant representation. Continue on the same Job without repeating database or backend
restore.

The current production CVAT image passes its PostgreSQL 18 migration-state check. It reads all
10 database tasks, 415 image rows, and three cloud-storage rows. Its ORM write, readback, and
rollback pass. These totals include the task outside the nine-task organization. This check
does not qualify HTTP authentication, frame rendering, workers, or dataset exports.

The native proof passes complete byte and SHA-256 readback on the host before release. The
original restore Job UID is `e63387b5-f979-4d29-b888-3eefb935e7d2`. Its Pod UID is
`48b4d010-fc3b-4cfc-b7b7-f257f4b94568`. The Job completes and all three containers exit zero.
No production image pin has changed.

All 217 exact East cloud versions pass fresh body checks and local readback. Their total is
755,365,180 bytes. Their inventory matches the prior qualified application fixture exactly. No
West read is used to stage them for the next HTTP drill.

The existing exact encrypted coordinated recovery point passes fresh ciphertext byte and
SHA-256 checks. The existing private age identity decrypts it. Plaintext stays in private
scratch. Complete member, role, database, backend, and application checks remain required for
each candidate. A successful image build alone does not qualify production recovery.

Keep complete application compatibility, logical recovery, TLS, regional reseeding, and writer
ownership gates. A major-version image cannot start on a PostgreSQL 15 data directory. Preserve
the old directory as a fenced rollback copy. No production major-version migration is claimed.

## Validation and evidence

The focused waiter and CVAT build-context checks pass six tests. Earlier mixed focused checks
pass 47 tests. The full repository gate passes 5,148 main tests and 148 Dagster tests. Eight
skips follow repository policy. Hadolint and the final build-context test pass after the small
ownership correction. The corrected immutable native image passes the complete restore and ORM
checks. Independent reviews remain required before commit.

The immutable before-state excludes unrelated notebook work and pre-existing closed-row
removals. Keep the parent in progress. No new top-level task is added.

Private evidence is retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-cvat-postgres-stable-upgrade/`.
It includes source hashes, native identities and logs, failed attempts, exact input readback,
validation results, reviews, and byte/SHA-256 inventories.

## Application, TLS, and physical recovery qualification

The first application fixture restores the same verified East recovery point on the immutable
18.6 candidate. All 69 logical table hashes, sequences, roles, and 25 backend files match. All
217 cloud bodies pass complete native hash and readback checks. Nine tasks match their metadata
and annotations. All 414 original HTTP frame bodies match their exact version, length, and
SHA-256. Each image fully decodes. Anonymous and invalid bearer requests are rejected.

The fixture reaches its fixed 1,800-second deadline before the final write/export check.
Kubernetes rejects an attempted deadline increase. This terminal outcome is retained as a
failed fixture. It does not invalidate the published read checks or qualify a complete drill.
All nine terminal container logs are retained. Normal deletion with UID and resource-version
preconditions removes the Pod and policy. Independent reads confirm their absence.

A second fixture restores the identical recovery archive on the same candidate image. It
completes the remaining annotation write/readback and dataset export for disposable task 11.
The ZIP passes its integrity check. Its XML contains the written rectangle. Its single image
fully decodes and matches the exact original frame hash. Production receives no annotation
write. The earlier complete frame checks and this write/export use the same recovery point and
image.

Native PostgreSQL accepts authenticated SQL with hostname and CA verification over TLS 1.3.
Wrong hostname, authority, and password are rejected. Existing source HBA rules parse without
errors. The current CVAT image also connects to PostgreSQL 18.6 over TLS 1.3.

A fresh physical basebackup starts an 18.6 standby in the second fixture. After its replay
barrier, complete source and standby states match all 69 tables, sequences, and catalog hashes.
Complete role definitions match. Replication uses mutually authenticated, verified TLS. The
standby rejects an actual INSERT. This same-Pod check does not qualify regional deployment. The
standby and controlled primary stop normally before fixture deletion.

The retained production claim has more than 19 GiB free. Its separate `data18` directory is
absent. The native chart renders the candidate image and new PGDATA path. A source-only update
passes server dry-run validation with the original claim template and writer selector intact.
The existing TLS reloader remains unchanged. No production update is applied.

Production cutover still requires a writer fence, a fresh durable recovery point, restoration
into the separate 18.6 directory, application acceptance, and fresh regional physical replicas.
The coordinated backup currently pins the old source system identifier. Update that guard to
the verified new writer identity before the recurring capture resumes. Central cloud recovery
and the first scheduled East capture remain open.

The complete read evidence is private under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-cvat-postgres-stable-upgrade/application-read-qualification/`.
Its 103 files pass full byte readback. The inventory SHA-256 is
`3029ad865a9ba2de3739cdd179be8396e73420c3b63845bafe9dac456f21fea6`. The plaintext recovery
archive is removed after publication. Final fixture evidence follows.

Final write/export, TLS, standby, shutdown, and cleanup receipts are private under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-cvat-postgres-stable-upgrade/application-write-and-standby-qualification/`.
Their 83 files pass full byte readback. The inventory SHA-256 is
`f8dbe414a7deda31c980a75bf80e38c98c1f22fa5700368cd90ef6cbe9bcfffc`. Both fixture resources are
absent. The original source remains PostgreSQL 15.2 with its unchanged system identifier and
StatefulSet specification. All 52 claim identities and specifications match. Unrelated notebook
work remains outside this slice.

## Fresh production-directory preparation

A bounded writer fence captures a fresh coordinated East recovery point. Independent reads
verify the exact private encrypted bundle and both receipts. Decryption verifies all seven
archive members. Original writer counts and five schedules are then restored on the unchanged
15.2 source.

The restarted server moves from San Diego to Korea. Its live API responds in 1.714 seconds, but
the unchanged one-second readiness check fails. A guarded server-only update requires West
placement through the pinned chart's existing affinity setting. The replacement becomes ready.
The public HTTPS API returns 200. Worker settings, images, credentials, routing, and resources
remain unchanged.

The separate `data18` directory now contains the complete fresh recovery point. Preparation
pins UID/GID 1001 and omits recursive volume ownership changes. All 69 logical tables,
sequences, complete normalized roles, object owners, grants, and 25 backend files match. Locale
and audit rollback checks pass. PostgreSQL 18.6 stops normally with exit zero and a verified
shutdown log. Normal guarded deletion removes the preparation Pod and its policy. All 52 claim
identities and specifications remain unchanged. Production still uses 15.2.

The first ownership check stops on one database ACL representation difference. The source
stores explicit default grants, while the restored database stores a null ACL. PostgreSQL's
[ACL documentation](https://www.postgresql.org/docs/18/functions-info.html#FUNCTIONS-INFO-ACL-TABLE)
defines null as the default access privileges. Expand only that database default through
`acldefault` and compare every resulting grant. The corrected check passes on the same restored
database without changing grants or repeating restoration. Preserve the original failed check.

A subsequent source read still matches the prepared point's complete table, sequence, schema,
role, ownership, and grant state. This observation does not cover future writes. Before
activation, fence writers and verify current database, backend, and cloud parity again. Keep
production cutover, application acceptance, regional reseeding, and the new backup identity
guard open. Central copy verification and the first scheduled capture also remain open.

The final preparation evidence contains 46 files with complete byte readback. It is private
under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-cvat-postgres-stable-upgrade/production-directory-preparation/`.
Its inventory SHA-256 is `5d8d304d98e0eca87a4cad3baed37a0d4ce0a3138ba58ce60c7c5b1a81df789f`.
The owned host plaintext archive is removed after publication. Both final preparation reviews
and both placement reviews pass.

The first repository aggregate stops on the waiter's three-second timeout case after 4,982
passing tests. A bounded replay finds an extra one-second read of an empty result pipe after
its completion observer exits. Check pipe readiness before draining that result. The same
no-output replay falls from 2.136 seconds to 1.115 seconds with the same failure exit. All
seven focused waiter cases pass, including cancellation and observer cleanup. The original
aggregate failure remains recorded. Rerun the full gate after this correction.

## Production upgrade complete: October 11, 2026

The production source and fresh East/Pacific physical copies now run PostgreSQL 18.6 with
pgAudit 18.0. The immutable image digest is
`sha256:a5e79f8a455d7a0d3124a03fb50f7061a5e5e33bfa9352e0ad5c3f4399f2df92`. The new source
system identifier is `7695472543473676305`. Existing namespace Secrets, passwords, and the CA
are reused. No new escrow item is required.

Fence all eight application writers and pause five schedules before final input parity. Verify
the original PostgreSQL 15 process exits zero with its native shutdown message. Its control
file confirms clean shutdown and the original system identifier. Activate the separate
`/bitnami/postgresql/data18` directory on the same source claim and StatefulSet. All 1,735
retained PostgreSQL 15 files match original hashes, metadata, and inodes after activation.
Native PostgreSQL 18 checks verify 69 tables, schema, roles, ownership, grants, locale, TLS,
and WAL retention. A real application-role INSERT/read/ROLLBACK succeeds over verified TLS. The
first new-write boundary is retained. Continue recovery on PostgreSQL 18 after that point.

Restore all original worker counts and five schedule flags. The original server remains on its
West node. Authenticated public API reads match annotations and metadata for all nine tasks.
One original frame per task passes full-byte hash and decode checks with workers restored. This
production check covers nine frames. The earlier isolated application drill covers all 414
original frames plus annotation write and export; do not conflate those scopes.

Create `cvat-postgres18-east` and `cvat-postgres18-pacific` on independent regional storage.
Complete native fingerprints match all 69 tables, all 64 sequences, catalog definitions, roles,
owners, and grants. Both copies reach the replay barrier, accept existing application passwords
over verified TLS, and reject an actual INSERT. The source reports both streaming receivers
with client certificate authentication. Existing regional certificates retain their identities
and old names while adding the new cluster names. Actual leaf SAN checks pass.

Hibernate the two PostgreSQL 15 regional clusters and verify their Pods disappear normally.
Retain their claims. All 52 original claim identities and specifications remain unchanged;
exactly four new regional data/WAL claims are Bound. Existing metrics Services retain their
identities and settings except cluster selectors. Fresh Prometheus scrapes reach both new Pods
with zero exporter errors and lag, active receivers, and recovery mode. Existing monitoring and
alerts remain in place. Sustained outage, WAL-loss reseeding, and coordinated promotion remain
separate recovery gates.

The backup collector previously omitted identity sequences: its discovery query returned zero
on this database. Discover public sequences through `pg_class` instead. Native before/after
proof now includes all 64 original values without changing data. Compare values independently
of the name-versus-text collation order. Preserve the existing sequence record format and
read-only behavior. All 40 focused migration, deployment, and backup tests pass.

Pause only the original daily coordinated capture during code handoff. Publish and read back an
immutable seven-module ConfigMap, update only its scripts-volume reference, and verify all live
module bytes. The code guards the new production system identifier and includes identity
sequences. Resume the original schedule and verify all 13 writer/schedule settings. Keep older
immutable ConfigMaps for older recovery points. The next scheduled capture needs qualification;
Central cloud verification remains held. Neither blocks this database upgrade.

Bounded failed checks remain in evidence. The original read-only verifier held the source RWO
claim on a different node and caused Multi-Attach. Remove that verifier normally; the same new
source Pod then becomes Ready without another restart. A replacement verifier shares its node.
Initial readiness deadlines and an early API 503 remain recorded. Metadata checks pass before
worker restoration; nine production frame checks then pass. The first complete replica query
exposed the missing identity sequences. Correct discovery and compare all 64 values. The first
code handoff selected the wrong volume name; select the actual scripts reference and verify the
guarded patch changes only that reference. No node or CSI administration is used.

Both temporary verifier and ingress fence are removed through UID/resource-version guarded
normal deletion, with independent absence checks. Production resources and retained claims
remain intact. The upgrade task can close while the separate recovery tasks remain open.

The first final aggregate stops on three type errors in the committed sensor cache code. Add
type casts for the restored datetime index and saved path, plus a grouped-day annotation. These
annotations preserve runtime behavior. The focused sensor suite and final aggregate check the
bounded correction. Preserve the first aggregate failure.

Production cutover evidence is private under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-cvat-postgres-stable-upgrade/production-cutover-and-regional18/`.
Its 167 files pass independent full-byte readback. The inventory SHA-256 is
`b48f4ea99e5be456a06223a933d3cc714a44c1d87d5658f8b31243dc171e2496`. Publish final aggregate and
review receipts separately after completion.

The final repository aggregate exits zero. Full lint and build pass. It passes 5,129 main tests
and 148 Dagster tests, with 38 retained skips. Both final review axes are clear. Publish the
terminal gate, final file hashes, and review receipts as the closeout evidence addendum.
