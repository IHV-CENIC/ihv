# ChirpStack core database backup

The Mac Studio runs `com.ihv.chirpstack-core-backup` at 01:10 local time, after the raw archive
backup. It runs the shared
[`run-chirpstack-database-backup.sh`](../../macos/run-chirpstack-database-backup.sh) wrapper
with the `core` label. The wrapper makes one consistent PostgreSQL custom-format dump of the
live `chirpstack` database per UTC day. It encrypts the dump before it writes to local staging,
then copies the ciphertext to private, versioned West S3. It compares the full S3 byte stream
with the local SHA-256 and requires anonymous HTTP 403 before it records success. The recovery
identity has restricted copies on the Studio and recovery workstation. An independent namespace
Secret copy passes October 10 readback and full-dump decryption. The
[key recovery procedure](chirpstack-archive-backup.md#recovery-key-copies) uses the existing
`.env` and Secret convention.

The wrapper keeps a local copy when S3 is unavailable and retries uploads on the next run. It
does not copy the live PostgreSQL data directory.

The hourly [`East copy`](../../k8s/chirpstack-archive-backup-east.yaml) also retains the
encrypted core dump on the `rook-cephfs-east` claim. It keeps older completed files if West
removes an object. The 10 GiB free-space floor applies to the shared East claim. East applies a
thirty-day cutoff after complete-set checks. Aged East deletion remains unqualified.

## Current recovery gates

Production now uses PostgreSQL 18.6. The October 11 cutover preserves all 25 core and 15
archive tables, roles, passwords, permissions, and sequence states. Fresh native traffic and
encrypted off-host cutover backups pass. The old PostgreSQL 14 volume remains intact. New
scheduled dumps use the PostgreSQL 18 tools in the running container. Recovery must use
PostgreSQL 18 or a later compatible version. See the
[upgrade record](../../../tmp/tasks/storage/recovery/chirpstack-postgres18-upgrade-2026-10-11.md).

The October 10 qualification closes the independent key-copy requirement through the existing
`.env` and namespace Secret convention. The same identity decrypts ChirpStack and alert-audit
backups. Natural core and service-state runs and natural use of the corrected local retention
policy also pass. Natural backup failure and recovery alerts pass SMTP acceptance. The regional
recovery task closes under our October 12 acceptance scope. West-outage drills, complete
original-client continuity proof, and natural aged East/West pruning proof are not required.
These omitted checks are not reported as passed. Existing captures, retention, alerts, recovery
keys, and verification procedures remain in use. See the
[acceptance closeout](../../../tmp/tasks/storage/recovery/regional-acceptance-closeout-2026-10-12.md)
and
[shared-key qualification](../../../tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).

## September 29 recovery check

A manual run created `chirpstack-20260929T110948Z.dump.age`, 4,239,707 bytes, SHA-256
`456e9ff432ddc1990dafa7c487402d1a5ff7b7699e74964443ac2a255d31859b`. The wrapper passed the full
private West S3 readback. An encrypted copy reached an off-host workstation through UniFi
Teleport. The transfer kept the Tailscale file move running. Its SHA-256 matched before
decryption.

An isolated PostgreSQL 16.9 container with no network restored the decrypted PostgreSQL 14 dump
without error. All 25 public table counts matched a live readback. Full-row digests matched for
23 tables. The live `device` and `gateway` tables changed while ingestion continued. Their
digests matched after excluding status fields that can change between the dump and live
readback. The restored database includes 27 devices, one gateway, 11 applications, 12 device
profiles, and 4,699 profile templates. These checks prove this dump can be read and restored.
They do not establish an exact live snapshot comparison for the two changing tables.

The LaunchAgent is loaded for its next natural daily run. The Mac watchdog now checks the core
receipt in the shared backup heartbeat; its first live check and the next cluster deadman Job
passed. At the September 29 checkpoint, the natural core run, failure alerts, and independent
key copy remained open. The October 10 checks close the key and alert gates through the
existing `.env` and namespace Secret convention. See the
[key qualification](../../../tmp/tasks/storage/recovery/chirpstack-key-convention-2026-10-10.md).
The selected 7 / 30 / 90 day retention is deployed, but no aged production file has exercised
its delete paths. The core PostgreSQL dump does not include Redis or Mosquitto volume state.
Their separate encrypted captures and isolated loads are recorded in the
[service-state runbook](chirpstack-service-state-backup.md). A complete ChirpStack service
failover still needs live client recovery checks.

The updated hourly East copy Job copied the ciphertext to the independent CephFS claim. A
separate read-only Job hashed every stored archive and core dump without West S3 credentials. A
temporary Pod on `usra-sti-01.uah.edu` in `us-east` mounted only that claim read-only. Its file
hash matched the Mac receipt.

The off-host isolated database then restored the East ciphertext without error. All 25 table
counts and full-table digests matched the earlier restore from the Mac copy. We removed the Pod
and restore container. This is an East-origin restore. An actual West outage remains untested.
The first natural hourly East Job after deployment passed at 11:30 UTC and checked both the
archive and core backup files.

The off-host working files and probe manifests are under
`/tmp/ihv-sections-1-2-20260929/core-backup/`. The bundle includes the Mac success receipt,
full West S3 readback hash, anonymous HTTP status, East Job logs and terminal states, and the
East Pod state. It also records the transferred ciphertext hash, restore exit code, and table
comparisons. A later East-only Job on `dtn-crispie.njedge.net` confirmed the same file hash.
The temporary ciphertext and restore containers are gone. These local files are evidence, not a
durable backup. Use the stored encrypted copies and the separate recovery identity for an
actual restore.

An
[isolated application check](../../../tmp/tasks/storage/recovery/chirpstack-application-recovery-2026-09-29.md)
then started the matching ChirpStack image with this East core dump and the East Redis and
broker files. Its authenticated API read returned 11 applications and matched an eight-device
database count. The check did not test a West outage or original MQTT session continuity.

## October 9 natural backup qualification

The natural 01:10 local core backup completed successfully. Independent readers matched its
complete 4,241,503-byte ciphertext and SHA-256 from private West S3 and the East-only claim.
The natural core and service-state gates are closed. Local aged-file deletion is verified. The
maintained full-duration timestamp pruners are deployed and pass live dry runs.

At the October 9 checkpoint, the independent key copy, next natural pruner run, aged regional
deletion, alert delivery, and application outage recovery remained open. See the
[qualification record](../../../tmp/tasks/storage/recovery/chirpstack-natural-backups-2026-10-09.md).

## October 10 natural retention qualification

All three scheduled backup runs completed with exit zero. The service-state run used both
maintained timestamp fixes. It removed exactly five eligible local ciphertext files, including
both October 3 database dumps. The other 30 earlier files retained their size, mode, and
modification time. All five current ciphertexts match their receipt sizes and have mode `0600`.

West pruning ran with zero eligible versions. Natural use of both fixes is qualified; aged West
and East deletion remain open. Escrow, alert delivery, and application outage recovery also
remain open. This check adds no independent regional ciphertext readback. See the
[retention record](../../../tmp/tasks/storage/recovery/chirpstack-pruner-natural-qualified-2026-10-10.md).
