# ChirpStack raw archive backup

The Mac Studio runs `com.ihv.chirpstack-archive-backup` at 01:00 local time. Its
[`run-chirpstack-archive-backup.sh`](../macos/run-chirpstack-archive-backup.sh) wrapper makes
one consistent `chirpstack_integration` PostgreSQL dump per UTC day. It encrypts the dump
before writing to `~/Library/Application Support/IHV/archive-backups/chirpstack_integration/`
on the Studio. It keeps completed local files when S3 is unavailable and retries their upload
on the next run. It never copies the live PostgreSQL data directory. The first, separately made
encrypted copy also resides on the external `ihv-studio-ext` volume. macOS denies the backup
LaunchAgent access to that removable volume, so scheduled dumps use the internal staging path.

The wrapper checks the SHA-256 of the public recipient before writing. It uploads ciphertext to
`nrp:ihv-cenic/_backups/chirpstack_integration/` with a private ACL and no overwrite, then
reads the complete S3 object back and compares SHA-256. It also requires an anonymous HEAD
request to return 403. The bucket has versioning enabled. The wrapper records the last
successful file, byte count, SHA-256, and completion time at
`~/Library/Application Support/IHV/chirpstack-archive-backup-state.json`. On failure, it
records a failing status and exit code in the same file. The minute-level archive watchdog
reports this as an `archive-backup` check. It also reports a missing receipt or a last success
older than 36 hours. The cluster deadman receives this check in the Mac heartbeat. An isolated
held-lock probe exited 75 and wrote a mode-0600 failure receipt. A missing-recipient probe did
the same with exit 1. The deployed watchdog marked the current receipt healthy, and the cluster
deadman still listed only `checksum-audit` as failed. The watchdog publishes a second
heartbeat, `chirpstack-archive-backup`, with only the backup check. The dedicated cluster
deadman and `IHVChirpStackArchiveBackupStale` rule alert on that identity. On September 28, the
sensor API returned a fresh healthy backup heartbeat. A scheduled backup deadman Job succeeded,
and Prometheus evaluated the new rule as healthy and inactive while the aggregate deadman alert
remained firing for `checksum-audit`. No test email has been sent, so end-to-end notification
delivery remains unverified. An email-bridge Job failed before its main container started at
20:29 UTC on September 28. Its init container reported `context canceled` on
`patternlab.calit2.optiputer.net`. A later scheduled bridge Job completed at 20:44 UTC and
reconciled 14 firing alert series. This recovery does not prove delivery of the new backup
alert.

The public recipient is
[`chirpstack-archive-backup-recipient.txt`](chirpstack-archive-backup-recipient.txt). The
private identity is on a separate workstation at
`~/.config/ihv/archive-backup/identity.agekey`, mode 0600. The Studio and S3 hold no private
identity. Preserve and escrow that identity before relying on these backups after loss of the
workstation. Do not print or upload it.

## East regional copy

The `ihv-cenic/chirpstack-archive-backup-east` PVC uses the `rook-cephfs-east` storage class
and has 50 GiB of requested capacity. The
[`chirpstack-archive-backup-east` CronJob](../k8s/chirpstack-archive-backup-east.yaml) runs at
minute 30 each hour. It reads ciphertext from private West S3, copies new files to East CephFS,
and compares full SHA-256 values before it publishes each file. It retains completed East files
if West deletes an object. The copy never needs the Studio or the recovery identity. The first
transfer ran on September 28 and copied both available encrypted dumps. The hourly Job fails if
the East claim has less than 10 GiB free before or after a transfer. The existing Job-failure
and three-hour stale-copy alerts then report the condition. A September 28 read-only probe
measured the 50 GiB quota, 562,036,736 bytes used, and 53,125,054,464 bytes free. The floor
gives time to expand the claim or apply an approved retention policy. It does not remove stored
copies.

At the current 282,050,126-byte dump size, the 40 GiB above the free-space floor holds 152
copies. Ninety copies would use 23.64 GiB and leave 26.36 GiB on an otherwise empty claim.
These are sizing estimates. Database growth, duplicate dumps, and other claim use reduce the
available time. No backup deletion is configured.

The new CephFS claim mounted as UID 0, GID 0, with mode 0755. A nonroot transfer could not
create its backup directory. The tenant admission policy rejected the `CHOWN` capability. The
transfer now runs as UID 0 with every Linux capability dropped and no Kubernetes API token.

The separate [`readback Job`](../k8s/chirpstack-archive-backup-east-readback.job.yaml) mounts
the East claim read-only. It has no West S3 Secret or Kubernetes API token. It read and hashed
both files on September 28. Their byte counts and SHA-256 values matched the West objects and
the off-host restore record. This proves East ciphertext readback without a West credential.
The first natural hourly CronJob run passed at 20:30 UTC on an `us-east` compute node and
rechecked the newest file. A separate East-only Pod then streamed the first ciphertext to an
isolated workstation. Its full SHA-256 matched, and PostgreSQL restored it with the same raw
table counts and fingerprints as the earlier off-host restore. The Pod and temporary restore
were removed. An actual West outage remains untested. Capacity monitoring is active; a
retention policy remains open.

To repeat the East readback, remove the earlier completed readback Job and create a new one:

```bash
kubectl -n ihv-cenic delete job chirpstack-archive-backup-east-readback --ignore-not-found
kubectl apply -f storage/k8s/chirpstack-archive-backup-east-readback.job.yaml
kubectl -n ihv-cenic wait --for=condition=complete \
  job/chirpstack-archive-backup-east-readback --timeout=300s
kubectl -n ihv-cenic logs job/chirpstack-archive-backup-east-readback
```

## Recovery check

Use an authenticated copy of an encrypted file from the external volume, S3, or East claim.
Verify its SHA-256 against the backup state or recorded receipt before decryption. Start an
isolated PostgreSQL instance on the recovery host and create an empty `chirpstack_integration`
database. PostgreSQL 18 on macOS may reject the source locale `en_US.utf8` in
`pg_restore --create`. Restore into the empty database instead:

```bash
age -d -i ~/.config/ihv/archive-backup/identity.agekey backup.dump.age |
  pg_restore --exit-on-error --no-owner --no-acl \
    -h "$SOCKET_DIR" -p "$PORT" -U postgres -d chirpstack_integration
```

Keep the restore isolated from production. Check row counts and compare source identity,
timestamp, MQTT metadata, and raw-payload fingerprints at a shared snapshot boundary before
using it for recovery. See the
[September 28 restore evidence](chirpstack-archive-restore-2026-09-28.md).

The first stored copy passed an off-host restore and a full S3 byte readback. A manual
LaunchAgent kickstart then completed a new encrypted dump on internal storage. It uploaded
`chirpstack_integration-20260928T184632Z.dump.age` to S3 and passed full byte readback. The
file has 282,050,126 bytes and SHA-256
`effb61aced299209660654773e4186374bb76a5ec746a642a70febbd08de955f`. The agent exited 0 and
recorded success at `2026-09-28T18:51:25Z`. A natural daily run and key escrow remain open.
Retention, alert delivery, and core database and broker recovery also remain open. The East
CephFS copy is separate from West S3. It does not establish full regional failover.
