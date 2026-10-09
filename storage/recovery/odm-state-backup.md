# Direct-ODM state backups

Three independent daily jobs back up the West approval, latest summary, and history directory.
The S3 job writes to `s3://ihv-cenic/IHV/BACKUPS/direct-odm-state/v1/` at 09:11 UTC. The
Pacific job writes to the dedicated `direct-odm-backup-pacific-v1` claim at 09:21 UTC. Its
storage class is `rook-cephfs-pacific`. West S3 is a separate storage surface within West, not
a regional copy. The Pacific claim supplies the independent regional copy. The East job writes
to `direct-odm-backup-east-v1` at 04:31 UTC. Its storage class is `rook-cephfs-east`. Each
regional destination has its own writer and ten-GiB claim.

All jobs mount `map-dagster-data-west-v1` read-only. None changes approval state or starts
processing. Application startup does not depend on either backup destination. A failed Pacific
job does not stop the S3 job. All backup jobs need the source for a new snapshot.

## October 2 Pacific outage

Pacific provisioning and original-claim reads failed. The fresh East claim captured 142 files
and passed an independent archive and file-hash restore. The catalog check found 14 candidate
mismatches, so approval activation remains blocked. This copy preserves source state during the
outage. It does not replace the old Pacific claim or prove database consistency. See the
[backup recovery record](../../k8s/monitoring/incidents/2026-10-02-odm-backup-recovery.md).

## October 7 catalog reconciliation

The
[October 7 catalog reconciliation](../../tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md)
explains all 14 differences through retained plans and current catalog audit rows. The source
still matches the selected 142-file snapshot. Six aliases were renamed, two G views were
retired, five sources have distinct alternate products, and H4 remains under its validity hold.
Keep the original approval and strict restore check. Historical reconciliation does not
authorize recovery activation.

## Deploy and verify

Deploy the maintained script and manifests:

```bash
./storage/recovery/deploy_odm_state_backup.sh
```

The ConfigMap contains the reviewed script. The pinned Dagster image supplies its existing
Python dependencies and shared hash helper. Each job requests and limits one CPU and 2 GiB RAM.
S3 credentials come from the existing namespace Secret. Pacific needs no S3 credentials.

The script hashes each source file before capture and checks the entire source inventory again
afterward. It rejects changed sources, missing roots, links, and nonregular files. It validates
the archive before publication. The archive contains a per-file hash manifest. Its filename is
the archive's SHA-256 digest. A full destination readback must pass both archive and file
hashes. An unchanged snapshot reuses its content address. An existing S3 object is not
overwritten.

Run a manual Job from each CronJob when validating deployment. Allow only one writer per
destination. Before a manual run, suspend that destination schedule and wait for any active Job
to finish. Restore the schedule after the manual Job finishes. `concurrencyPolicy: Forbid`
serializes scheduled Jobs only. Wait for each Job to complete before using its printed snapshot
path. Record the Job logs and selected digest. Do not infer backup completion from a running
Pod or an archive filename alone.

## Restore

Select a digest from a successful backup Job. Download that exact S3 object or mount the
Pacific claim read-only. Verify that the archive hash matches the selected digest. Restore into
a new, empty recovery directory:

```bash
python /scripts/odm_state_backup.py restore /backup/snapshots/DIGEST.tar /tmp/odm-restored \
  --verify-catalog
```

The command requires the existing `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, and
`POSTGRES_PASSWORD` settings for catalog verification. It uses encrypted, read-only SQL with a
statement timeout. Each completed candidate must match one published derived catalog record. A
failed candidate must remain failed and have no derived record. Unfinished approvals require
manual review. No command reapproves a candidate, launches work, or writes to PostGIS.

Restore rejects traversal paths, links, duplicate members, extra files, and hash mismatches. It
publishes the recovered directory only after file verification. A failed catalog check leaves
the isolated recovery directory for inspection. It does not activate recovered state. Any later
activation must reconcile current workers and writer ownership separately.

## September 17 verification

Both destinations passed independent readback for 140 files totaling 35,878,865 bytes. The
archive digest is `09c5b45c2d16a81141819c2bab843490441036d99e3c3b9645d7ef4c49b86f52`. Separate
restore Pods mounted no source claim. Both matched 44 completed candidates against published
PostGIS records and preserved the one failed candidate. This proves restoration of this
snapshot, not a production regional failover or an independent comparison of COG contents.

The first Pacific restore probe started before backup publication and failed with
`FileNotFoundError`. Its retry passed after publication. Future checks must wait for backup Job
completion first. Evidence is in `/tmp/ihv-odm-backup-20260917/`.

An isolated S3 fixture verified tenant version deletion: retention reduced 34 versions to 30
and preserved the selected current version. The fixture objects were then removed. Both
production destinations passed again with retention enabled.

## Retention and limits

Each destination retains the verified current archive and the newest 29 other archive versions.
Retention runs only after full destination readback passes. S3 pruning names exact version IDs,
including noncurrent versions. Pacific pruning touches only regular files whose names match our
SHA-256 archive format. Other files and links are untouched. These destinations and this S3
prefix are reserved for this backup owner.

A snapshot accepts at most 128 MiB of source content and 10,000 files. Its archive must fit
within 256 MiB. Thirty archive versions therefore use at most 7.5 GiB, leaving room on the 10
GiB Pacific claim for the next temporary archive. An oversized source fails before archive
creation. A failed readback does not prune old copies. An unchanged snapshot reuses its
address.

All backup jobs are registered in the CronJob failure, last-success, and near-deadline rules. A
terminal failure newer than the last success alerts after two minutes. A later success clears
that warning. Last-success age alerts after 30 hours, with a five-minute pending period. The
same grace applies from creation before the first success. Suspension suppresses freshness
alerts. Near-deadline warnings remain Prometheus diagnostics. Inspect a failed Job before
retrying. If source state exceeds its bound, review growth and provision capacity before
raising the limits. If pruning fails, preserve the verified current archive and resolve
destination permissions or availability. Do not remove the source or the other destination to
clear an alert. Per-workload lag and free-space alerts remain separate regional-policy work.

Daily scheduling permits up to one day of normal backup lag, plus any failed-run interval.
Thirty versions are not necessarily thirty days when manual backups capture extra changes.

## September 17 alert verification

Prometheus loaded the backup failure, freshness, and near-deadline expressions and reported
healthy evaluation. Exporter creation metrics were present for both jobs. Real Prometheus
replay verified seven lifecycle cases per destination, including failure and stale-state
recovery. The same replay passed against expressions read back from live Prometheus. These
checks did not create production failures or send test notifications. Scheduled execution and
notification delivery remain distinct from rule verification. Evidence is in
`/tmp/ihv-odm-alerts-20260917/`.
