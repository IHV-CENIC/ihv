# Independent alert audit regional handoff

The audit database has one global writer and an asynchronous East copy. Both Cluster manifests
declare the two database names. This permits a controlled handoff and return through verified
TLS with the existing replication identity. East retains the West application secret at
promotion. The receiver protocol and its Service remain the same.

The 15-minute recovery target starts after positive writer shutdown and a usable copy are
proven. An unreachable writer has no bounded recovery time. A fence annotation, missing
endpoint, failed connection, or non-Ready Pod does not prove shutdown. East must remain
read-only when shutdown cannot be confirmed. Replica lag can grow throughout a partition.

## Required evidence

Use tenant permissions and one operation owner. Record each request before execution. Preserve
resource UIDs, resource versions, full specifications, Pod identities, claims, and rollback
settings. Use JSON Patch tests for the current UID, resource version, and changed state. Do not
force-delete database Pods or claims. Do not apply the normal Cluster manifests during a
handoff. Their normal West-primary state can conflict with an active East writer.

Use synthetic audit records with `deliveryStatus=prepared` and `smtpAcceptedAt=null`. Send each
record twice through the unchanged authenticated audit route. Read back exactly one matching
payload through verified TLS and the non-superuser application role. Do not send test email.

| State               | West `replica.primary` | East `replica.primary` | Receiver database   |
| ------------------- | ---------------------- | ---------------------- | ------------------- |
| Normal              | West                   | West                   | West `-rw`          |
| West demotion       | East                   | West                   | No qualified writer |
| East operation      | East                   | East                   | East `-rw`          |
| East demotion       | East                   | West                   | No qualified writer |
| Normal after return | West                   | West                   | West `-rw`          |

`West` means `ihv-alert-audit-postgres`. `East` means `ihv-alert-audit-postgres-east`. Each
Cluster keeps the other Cluster as `replica.source`.

## Qualification sequence

1. Qualify the recovery compute before shutdown. Use the existing immutable receiver image,
   application secret, public CA projection, and verified TLS. Confirm West writes and East
   read-only state. Record system identity, timeline, WAL positions, and exact audit rows.
2. Test a partition with a temporary NetworkPolicy that selects only the audit database.
   Preserve controller access and current receiver access. Stop only the existing East WAL
   sender connection. Confirm East has no receiver and remains read-only. Write a prepared
   record on West. Measure its absent replay and WAL gap. Withhold promotion without shutdown
   acknowledgment. Remove only the recorded policy with a UID precondition. Wait for the
   receiver, replay position, and exact row to recover.
3. Demote West by setting its `replica.primary` and `replica.source` to East together. Require
   a fresh `status.demotionToken` from the recorded Cluster UID. Verify its system identity,
   timeline, checkpoint time, and REDO position. Fence West through `cnpg.io/fencedInstances`.
   Require `pg_ctl status` to return 3 with `no server running`. Confirm shutdown in the
   control file and no PostgreSQL process in the recorded Pod. Confirm the fence and Pod
   identity again. Require East replay to cover the token. Start the recovery timer after these
   checks.
4. Promote East with its own name and the fresh West token in one atomic replica patch. Keep
   West fenced. Restrict West database traffic for the outage test. Move both receiver replicas
   to East compute and the East `-rw` endpoint. Require ready endpoints for both East Pods.
   Verify two writes and exact readback before ending the timer. Report the measured time,
   replay gap, and any missing interval.
5. Restore the West network path while West remains a replica of East. Lift only the audit West
   fence. Require read-only West replay of the new East record. Demote East and obtain its
   fresh token. Request a guarded East fence. Repeat the shutdown checks from step 3 on the
   recorded East Pod. Confirm its UID and fence before West promotion with the token. Restore
   the recorded receiver specification. Lift the East fence only with its replica role set to
   West. Confirm both roles, exact rows, replication, claim identities, and monitoring.

Use a fresh token for every direction. Do not omit the token or reuse a previous token. Remove
consumed promotion tokens after the correct writer and mirror roles pass. Preserve failed
receipts. Leave the copy read-only if any ownership check fails.

The installed operator at the October 7 check was CloudNativePG 1.29.2. The
[distributed topology procedure](https://cloudnative-pg.io/docs/1.29/replica_cluster/)
describes the token exchange. The
[fencing procedure](https://cloudnative-pg.io/docs/1.29/fencing/) describes the shutdown
request. Each live drill must confirm actual shutdown separately.

## Drill scope

The tenant drill withdraws the West audit database and moves the receiver to East. It does not
power off a whole region or prove recovery from an unreachable, unacknowledged writer. That
case must fail closed until an independent shutdown acknowledgment exists. Asynchronous
replication does not provide a fixed data-loss limit during a real primary failure.

The [connection manifest](alert-audit-connection.yaml) owns the writer host, port, TLS mode,
and CA path. The receiver, schema Job, and three backup CronJobs read its named keys.
Application credentials remain in their existing Secret. The normal host is the West `-rw`
Service. A controlled East handoff changes only `data.host` to the East `-rw` Service after
promotion. Use UID, resource-version, and old-value guards. Restart the receiver to load the
new settings. New backup Pods load them at creation. Running Pods keep their captured
environment.

The backup code permits only the two declared audit hosts. It still requires verified TLS, the
independent application role, and a writable source. A replica, superuser connection, or
another database fails before export and publication. Changing the host does not promote a copy
or establish writer shutdown.

The receiver and lag alarms select the mirror through its live recovery role. Missing, invalid,
or ambiguous roles fail the receiver check. Writer metrics do not need a WAL receiver. The
receiver delay stays two minutes. The lag threshold stays 60 seconds with a five-minute delay.
Both target checks, WAL reserve checks, and backup freshness checks remain in place.

Build the maintained backup image through the native workflow:

```bash
FIELD_CAPTURE_COMPONENT=alert-audit-backup TAG=20261009-audit-regional-writer-age132 \
  BUILD_CONTEXT_UPLOAD_MODE=local WAIT_TIMEOUT=60s \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

A client observation timeout does not stop the build Job. Check that same Job before another
build. Record the published digest before updating the three CronJob images. Apply the
connection manifest before any consumer references it. During East operation, do not apply its
normal West host. Preserve the recorded value for return.

The October 9 controlled handoff qualified native export and private regional readback from all
three backup destinations while East was writer. Loaded alarms followed West as mirror. West
writer operation, East streaming, the normal receiver specification, and backup schedules were
restored. One alternate Central placement passed after a bounded startup stall. Its cause
remains unknown. The next natural scheduled copies passed full private readback in all three
destinations. The same three scheduled archives pass complete isolated native restore on
October 10. Each table fingerprint matches its own snapshot receipt. Production outage and
unreachable-writer fencing remain independent gates. See the
[fresh restore record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-fresh-restore-2026-10-10.md).
See the
[scheduled backup record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-natural-2026-10-09.md).
See the
[qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-continued-2026-10-09.md).

See the [recovery record](incidents/2026-10-03-alert-audit-recovery.md) for measured results
and the retained evidence path.

## History query qualification

The maintained [audit query](README.md#alert-delivery-audit) defaults to the independent
archive and selects retained Map history separately. The October 10 guarded index repair and
original 1000-row Map query pass. The archive query also passes with 381 rows. These read-only
checks send no email and preserve all query fields and deadlines. The separate fresh native
archive restores pass as recorded above. Unreachable-writer shutdown remains open. See the
[repair record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-history-repair-2026-10-10.md).

## Backup recovery key

Alert-audit and ChirpStack backups use the same existing age identity. The ignored mode-0600
`.env` stores it as `CHIRPSTACK_BACKUP_AGE_SECRET_KEY`. The immutable Secret
`ihv-cenic/chirpstack-backup-recovery-identity` supplies the independent recovery copy under
`identity.agekey`. Backup writers mount only the public recipient. No additional key copy or
vault is required.

On October 10, a fresh Secret readback decrypts the complete retained West, Central, and East
alert-audit archives. Each ciphertext matches its qualified receipt, and all archive lists
pass. The check removes disposable keys and plaintext. It adds no new full restore or outage
proof. See the
[key retrieval procedure](../../storage/recovery/protection/chirpstack-archive-backup.md#recovery-key-copies)
and
[shared-key qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).
