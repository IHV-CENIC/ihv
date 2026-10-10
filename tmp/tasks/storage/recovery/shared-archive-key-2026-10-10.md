# Shared archive key and natural backup-alert qualification

The existing recovery identity protects both ChirpStack and alert-audit backups. The ignored
`.env` and immutable namespace Secret convention now qualifies their independent key copy. No
separate vault, new private key, Secret, permission grant, or key rotation is required.

## Existing identity and actual decryption

The ChirpStack public recipient and alert-audit recipient are identical. A fresh read of
`ihv-cenic/chirpstack-backup-recovery-identity`, UID `65907863-26a9-4030-8933-0291b63f2f6c`,
returns the existing immutable Opaque Secret. Its `identity.agekey` value matches
`CHIRPSTACK_BACKUP_AGE_SECRET_KEY` in the ignored mode-0600 `.env`. A private disposable copy
derives the public recipient.

Only that Secret-derived copy decrypts the complete retained West, Central, and East
alert-audit archives. Each ciphertext length and SHA-256 matches its qualified receipt. The
archives and source receipts also match the prior verified evidence archive byte for byte.
Native age decryption and PostgreSQL archive listing exit zero for all three archives. Each
archive lists 17 entries for `ihv_alert_audit`. The check removes all disposable keys and
plaintext. The source identity and every `.env` byte remain unchanged.

| Region  | Ciphertext bytes | Saved archive version             |
| ------- | ---------------: | --------------------------------- |
| West    |           56,700 | `wFl2Kns1z1dhAIb.YhL7AWe8z1l5lvf` |
| Central |           56,808 | `lqkEdpUVxIaoixpyjv-qwqBT66gTGCq` |
| East    |           56,924 | `LbXa8FMaMrrCdu-iNvrO7sCy3JouHVi` |

This closes independent recovery-key qualification for both backup families. The earlier
[ChirpStack check](chirpstack-key-convention-2026-10-10.md) qualifies its complete core dump.
The earlier [alert-audit restore](../../k8s/monitoring/alert-audit-fresh-restore-2026-10-10.md)
qualifies complete database fingerprints. This check makes no new S3 read or database restore.
It changes no workload, source claim, schedule, recipient, or production route.

## Natural backup-alert delivery

The maintained read-only audit query returns 427 current archive rows without reaching its
1,000-row limit. Eight rows record SMTP acceptance for the dedicated
`IHVChirpStackArchiveBackupStale` alert. The latest pair shares the same recorded sender,
recipient, resource identity, and namespace. These are ordinary `prometheus-alert` transitions.
The sender's separate validation path uses `prometheus-alert-validation`.

| Transition | Delivery ID                            | SMTP acceptance UTC  |
| ---------- | -------------------------------------- | -------------------- |
| Failure    | `7cc4ae82-15a1-426d-96a0-d0c98beeb432` | October 10, 10:28:33 |
| Recovery   | `dd444be1-48c7-40ca-b985-050abc1fde0c` | October 10, 10:31:34 |

This closes backup-alert delivery through the configured SMTP relay. It does not prove mailbox
receipt or diagnose the transient trigger. No synthetic failure, test email, new audit row,
threshold change, or schedule mutation occurs. A separate retained Map-history query also
passes. Its broader matching rows remain evidence rather than part of this exact-pair claim.

## Remaining gates and record correction

Aged regional retention, original MQTT client continuity, and regional outage recovery remain
separate gates. Alert-audit pruning still requires naturally aged complete archive pairs. This
key check does not close any of those gates.

The current runbooks now distinguish completed natural backup, local retention, and key-copy
checks from the remaining work. The October 9 record retains its original proposed 1Password
step as history and adds a supersession link. No approval or unlock is needed for that old
proposal.

## Validation and evidence

Fresh key retrieval, complete decryption, archive listing, retained-source byte comparisons,
and read-only audit queries pass. Scoped Markdown, formatting, links, and prose checks pass.
The repository `make lint` target exits zero. Both Standards and Intent reviews find no
blockers. No repository runtime changes, new code tests, or live deployment are needed. The
parent recovery task remains open for its three remaining gates.

Private evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-shared-archive-key`. Raw private
values, the `.env` file, and decrypted archives are excluded.
