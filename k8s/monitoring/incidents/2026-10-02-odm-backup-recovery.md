# East ODM backup during the October 2 outage

The Pacific backup still cannot run. A fresh Pacific claim failed provisioning with a timeout
and an existing-operation error. A fresh read of the original `ihv-data-cephfs` claim also
failed to mount on East. This rules out West placement as the only cause. The underlying
storage or network cause remains unproven.

## Independent East copy

The fresh 10 GiB `direct-odm-backup-east-v1` claim bound on East storage. The unchanged backup
script ran on `55m-ps.sox.net`. It read the original West source without changing it. The
completed Job captured 142 files containing 35,898,244 bytes. Its archive hash is
`e7538909d9231d0c763934e76997d2fed130b4cb53547e8a1f6cb7cd22f004b0`.

A separate Pod mounted only the East backup claim read-only. It checked the selected archive
hash, restored all 142 files, and verified every file hash. It held no source mount. The check
used verified TLS and read-only SQL against the East Map standby.

## Catalog check remains blocked

The required catalog check failed. The diagnostic read found 14 differences among 45 approval
candidates. Eight completed candidates have no derived record. Five completed candidates have
multiple derived records. One failed candidate has a published derived record. The other 31
completed candidates match the check. The standby last replayed a transaction at 10:49:13
Pacific on October 2.

These differences do not prove archive damage or lost database commits. Preserve source state,
the new archive, and all old claims. Reconcile catalog identities and approval history after
safe writer recovery. Do not activate restored approvals or bypass the catalog check.

## October 7 catalog reconciliation

The
[October 7 reconciliation](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md)
reproduces the same 14 differences against the recovered West writer. Current audit rows
explain the six renamed aliases, two retired G views, five sources with alternate products, and
separately registered H4 product. The live source matches all 142 retained file hashes. The
historical approval, catalog, and restore verifier remain unchanged. Recovery activation still
requires a qualified current manifest and resolution of H4's validity hold.

## Schedule and alerts

The new East destination uses its own daily 04:31 UTC schedule. It retains the unchanged backup
script, immutable image, source mount, resource requests, hash checks, and retention limit.
Pacific and S3 schedules remain unchanged. Each destination has one scheduled writer. The new
schedule prefers East compute for the independent regional copy.

Failure, 30-hour freshness, and deadline rules include the East schedule. Existing alert
thresholds remain unchanged. The accepted live rules passed the East lifecycle replay. The
Prometheus rule loader includes East. Both changed alert rules evaluated with healthy status.

The enabled CronJob caught the missed 04:31 UTC schedule within its one-hour deadline. The
controller created `direct-odm-state-backup-east-29850031` with the scheduled timestamp and no
manual-run annotation. It started on the ready East node `sl-um-es3.slateci.io` and completed
at 05:17:52 UTC on October 3. It captured the same 142 files, byte count, and archive hash.

## Validation

The focused backup, node-registry, and monitoring checks passed all 52 tests. The final
`make all` passed 4,433 main tests and 148 Dagster tests, with 38 skips. It also passed lint,
type checks, frontend validation, builds, and shell checks. The earlier registry check exposed
a missing managed-file registration; the corrected registry passed the complete rerun.

Catalog activation remains blocked. These results qualify the independent archive and its
scheduled backup path. They do not qualify restored approval state or repair Pacific storage.

Evidence: `/tmp/ihv-storage-recovery-20261003/` contains the immutable baseline, live claim and
Job identities, failed mount and provisioning events, completed backup, independent restore,
and the candidate-level catalog differences. The source and all original claims remain intact.
