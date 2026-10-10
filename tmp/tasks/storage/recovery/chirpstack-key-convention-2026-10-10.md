# ChirpStack recovery-key convention qualification

The independent recovery-key requirement is complete through the established ignored `.env` and
runtime-only namespace Secret convention. The user asked about the existing convention. The
earlier record described a proposed 1Password item. No 1Password write occurred. Recovery no
longer requires 1Password.

## Stored copies and preservation

The existing age identity remains unchanged at `~/.config/ihv/archive-backup/identity.agekey`.
Its mode is 0600. The ignored repository-root `.env` now contains
`CHIRPSTACK_BACKUP_AGE_SECRET_KEY`. Atomic replacement preserves every prior byte as the
original prefix and keeps mode 0600. All prior credentials remain unchanged.

The new immutable runtime-only Secret is `ihv-cenic/chirpstack-backup-recovery-identity`. Its
UID is `65907863-26a9-4030-8933-0291b63f2f6c`. Its data key is `identity.agekey`. Server
admission passes before creation. A fresh readback verifies the created UID and complete data.
The recovered private file has mode 0600 and matches the existing public recipient. No backup
writer, consumer, workload, schedule, permission grant, or public recipient changes. No key
rotation runs. Existing Studio and workstation key files remain available.

## Real backup qualification

A read-only West S3 request retrieves the complete retained
`_backups/chirpstack/chirpstack-20261009T081005Z.dump.age` object. Its version is
`nY2smq-46iAc3B3uxmHmz0lIf88SYNz`. All 4,241,503 ciphertext bytes match the qualified receipt's
SHA-256 `9a8ec09b1adb3f5febaebb75701ed9b96af1d1075b4a7927d21dd827d99a38c5`. The request has
finite connect/read deadlines and no retry.

The decryption uses only the private key recovered from the fresh namespace Secret response. It
does not use the original workstation identity file. Native age decryption exits zero.
`pg_restore --list` exits zero and lists 148 archive entries for the ChirpStack database. The
check removes the recovered private key and plaintext dump after verification. Success output
contains only nonsecret qualification fields. Task records, review packets, and evidence
archives contain no private value.

This qualifies key recovery and full ciphertext decryption. It does not qualify another full
database restore, original MQTT client continuity, backup-alert delivery, or application
recovery during a West outage. Those requirements remain in the existing regional recovery
task. The recovery task has no 1Password follow-up.

## Validation and evidence

Both independent operation and final review axes report no blockers. Syntax and added-link
checks pass. The live key-storage and real-backup receipts pass. The new procedure's heading
level is corrected after a Markdown check finds it. Scoped Markdown and repository lint then
pass. The independent key requirement closes. The operation scripts and nonsecret receipts are
under `/tmp/ihv-chirpstack-key-convention-20261010/`. Retained evidence omits raw key content
and the `.env` file.

Verified private evidence archive:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-chirpstack-key-convention/`. It
retains the qualified ciphertext, nonsecret receipts, original documentation baseline, review
packets, review results, operation source, and final records. Every published byte length and
SHA-256 is independently read back. Raw key and plaintext data are excluded.
