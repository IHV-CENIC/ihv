# Scheduled alert-audit archive restore qualification

## Result

The October 9 scheduled West, Central, and East archives pass isolated native restore. Each
complete table fingerprint matches its saved source snapshot. This closes the fresh archive
restore gate for the writer-aware backup image. It preserves the separate outage,
unreachable-writer fencing, key escrow, retention pruning, and service activation gates.

The source image digest is
`sha256:a951b984550e23192f3a87b5cf5a547afe2a525cc235a0d45e7f466e8cf682a5`. The
[scheduled backup record](alert-audit-natural-2026-10-09.md) retains the native scheduler Job
identities and private object checks. This check reads those exact archive and receipt
versions. It does not run another backup or write a source object.

| Region  | Events | Uplinks | Full event fingerprint             |
| ------- | -----: | ------: | ---------------------------------- |
| West    |    372 |       0 | `5ea266f69448eb6c188c2dc5e7bd67dc` |
| Central |    373 |       0 | `16840a59aa418056d8b175da948a73f6` |
| East    |    374 |       0 | `e8b7cb6921e8193a67bf9764924bf508` |

The different event counts reflect three separate scheduled snapshots. Each restored database
matches its own receipt. The empty uplink fingerprint is `d41d8cd98f00b204e9800998ecf8427e`.

## Restore checks

A token-free reader Job uses only existing S3 credential references. It reads the saved object
versions through the expected regional HTTPS endpoints. Complete ciphertext lengths and SHA-256
values match the receipts. The reader transfers encrypted bytes and receipts locally. It
receives no database credentials, recovery identity, PVC mount, or SMTP settings.

Native PostgreSQL 18.6 runs inside a new private directory with a Unix socket and no TCP
listener. Each archive decrypts directly into `pg_restore --exit-on-error --no-owner --no-acl`
for its own empty database. Both processes exit zero for all three archives. No plaintext dump
file is created. Restored database files exist only in the private disposable directory.

The verifier uses the maintained backup fingerprint function in a read-only UTC session. It
compares both complete table records and exact rendered restore queries with each receipt. The
local mode-600 recovery identity stays on this machine. This does not qualify independent key
escrow or restore production roles, grants, routing, or applications.

## Failures and cleanup

The first runtime lookup selected Homebrew libpq, which has client tools but no server binary.
The installed PostgreSQL 18.6 server provides the isolated runtime. No package install
occurred.

The first West fingerprint check failed because the local server used Pacific time. The source
backup explicitly uses UTC. On the same restored database, changing only session timezone to
UTC changes the fingerprint from a mismatch to an exact match. The failed receipt is retained.
The corrected full restore then passes for all three regions. Source backup code is unchanged.

Reader Job UID `ae8a25d4-184b-412e-a0cf-80b9db006285` completes once with no retries. Its logs
and terminal Job and Pod records are retained before normal guarded deletion. Both the Job and
its Pod are absent. The local server stops normally. Its restored data and socket directory are
removed. The encrypted archives and verification receipts remain.

## Evidence and remaining work

Private evidence is under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-audit-fresh-restore`. The
evidence manifest hashes every retained file. Full native restore receipts include exact object
versions, source counts, fingerprints, exit codes, and runtime identity.

The retained Map history query passes after the completed
[received-time index repair](alert-audit-history-repair-2026-10-10.md). The original October 3
47-event restore results remain in the
[recovery record](../../../../k8s/monitoring/incidents/2026-10-03-alert-audit-recovery.md).
They are separate snapshots. No test email or new synthetic audit row is created.
