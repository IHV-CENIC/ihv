# Natural regional alert-audit backups: October 9

The first natural West, Central, and East backups after the writer-aware rollout passed. Each
Job has its CronJob owner UID and scheduled-time annotation. The schedules and Job
specifications remain unchanged. The source host is
`ihv-alert-audit-postgres-rw.ihv-cenic.svc`.

| Destination | Scheduled UTC | Successful UTC | Encrypted bytes | SHA-256                                                          |
| ----------- | ------------- | -------------- | --------------- | ---------------------------------------------------------------- |
| West        | 23:11:00      | 23:11:15       | 56700           | fd527b1dfda40df3df492d6e30eec15a37357041ce3af6c5d1aa8058dfea98cd |
| Central     | 23:21:00      | 23:21:31       | 56808           | 7c423b9f8e875b6c398906a56e31b358d6557c700933d1b478eea971f9966ba6 |
| East        | 23:31:00      | 23:31:33       | 56924           | f986101c049a10365785a5aac90682be3911530bd6cc29582f3f428b34d53148 |

The native Jobs are `ihv-alert-audit-backup-west-29859791`,
`ihv-alert-audit-backup-central-29859801`, and `ihv-alert-audit-backup-east-29859811`. An
independent reader downloaded each complete encrypted archive and stored receipt from its own
regional endpoint. It verified byte length, SHA-256, and receipt fields. It also required
table-fingerprint and restore-query presence. Both objects have owner-only ACLs and reject
anonymous access with HTTP 403. A request guard prohibited access to another regional host.

Fresh Prometheus success metrics match the three controller timestamps. The
`IHVAlertAuditBackupStale` alert query returned no active series. This closes the pending
Central freshness follow-up at this checkpoint. The alarm and its thresholds remain enabled.

The first reader failed because it required identical full and compact receipts. The backup
command omits table fingerprints and restore queries from compact stdout. The corrected reader
compares every compact field and requires those additional fields in the stored receipt. All
three reads then passed. Both observations remain in the evidence.

Only the two temporary reader Jobs received normal UID and resource-version guarded deletion.
The natural Jobs, schedules, archives, receipts, and versions remain. The reader used the
qualified immutable native image. Its completed Pod ran on `nautilus-it-gpu07.fullerton.edu`.

Archive decryption, restore, key escrow, retention pruning, a production outage, and shutdown
of an unreachable writer remain separate gates. This check does not close them.

See the [continued-operation record](alert-audit-continued-2026-10-09.md) and
[maintained recovery procedure](../../../../k8s/monitoring/alert-audit-failover.md).

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-audit-natural-closeout`.
