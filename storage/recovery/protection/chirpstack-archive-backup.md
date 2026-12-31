# ChirpStack raw archive backup

The Mac Studio runs `com.ihv.chirpstack-archive-backup` at 01:00 local time. It runs the shared
[`run-chirpstack-database-backup.sh`](../../macos/run-chirpstack-database-backup.sh) wrapper
with the `archive` label. The wrapper makes one consistent `chirpstack_integration` PostgreSQL
dump per UTC day. It encrypts the dump before writing to
`~/Library/Application Support/IHV/archive-backups/chirpstack_integration/` on the Studio. It
keeps completed local files when S3 is unavailable and retries their upload on the next run.
After all five encrypted backups have successful current UTC-day receipts, the final
service-state wrapper removes local files older than seven full days. It never copies the live
PostgreSQL data directory. The first, separately made encrypted copy also resides on the
external `ihv-studio-ext` volume. macOS denies the backup LaunchAgent access to that removable
volume, so scheduled dumps use the internal staging path.

The final daily service-state wrapper also runs the
[`West S3 retention`](../../macos/prune-chirpstack-west-s3.py) check. It requires a complete
current UTC-day local set, a matching current West S3 set, and enabled bucket versioning. It
lists the three dedicated backup prefixes and deletes specific expired object versions and
delete markers only when their timestamp is older than 90 full days. An unexpected key or more
than 50 deletion candidates stops the run. This bounds both visible objects and older versions
within those prefixes. The September 29 live no-op run found zero eligible versions. The
matching [`Mac retention`](../../macos/prune-chirpstack-local-backups.py) no-op run found zero
eligible files. At that checkpoint, no aged production file had exercised either delete path.

The wrapper writes its success and failure receipts through the adjacent
[`write-chirpstack-backup-state.py`](../../macos/write-chirpstack-backup-state.py) helper. Copy
the helper with the wrapper into `~/Library/Scripts/ihv` on the Studio. Without the helper,
each archive or core run fails and writes no receipt. The watchdog then reports only the stale
receipt after 36 hours.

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

A separate scheduled email-bridge Job was evicted at 07:08 UTC on September 29 because
`cph-blade15.humboldt.edu` reported `DiskPressure`. At 12:52 UTC, live node metrics reported
`Ready=True`, `DiskPressure=False`, and no taint for that node. A later scheduled bridge Job
completed on another node and reconciled 10 firing IHV alert series. The transient eviction
does not justify a node exclusion or prove receipt of a backup alert. The failed and recovered
Job records and node metric response are in
`/tmp/ihv-sections-1-2-20260929/email-bridge-eviction/`.

The public recipient is
[`chirpstack-archive-backup-recipient.txt`](chirpstack-archive-backup-recipient.txt). The
private identity is at `~/.config/ihv/archive-backup/identity.agekey` on both the recovery
workstation and Mac Studio. On September 29, a restricted SSH transfer put the 189-byte
identity on the Studio with mode 0600; SHA-256 matched the workstation original. The Studio
directory has mode 0700. The October 10 recovery-key copy uses the established ignored `.env`
and runtime-only namespace Secret convention. 1Password is optional and is not a recovery gate.
Do not print the identity or upload it to S3.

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

## Replay verification credential

The archive replay worker reads `ARCHIVE_THINGSBOARD_API_KEY` from the Studio's owner-only
`.env.local-archive`. The current service key has no expiry and keeps its existing tenant-admin
owner. It is not a restricted read-only credential. The maintained
[key creator](create_replay_verification_key.py) uses the same service-key convention.

The September replacement expired on October 10 and caused HTTP 401 during stored-value
verification. The October 11 replacement restores authenticated reads and successful replay.
Both the exposed key and the expired key are disabled. Device tokens and other environment
values remain unchanged. Do not restore disabled or expired verifier keys from old bundles. Use
the existing credential path to replace the key. Restart only replay. Verify the actual source
values. Preserve raw capture and all delivery attempts during replacement.

The
[delivery closeout](../../../tmp/tasks/sensors/chirpstack/thingsboard-verifier-deliveries-2026-10-11.md)
qualifies five exact metadata deliveries. It does not qualify the full replay backlog, complete
ingestion health, or regional promotion.

## Recovery-key copies

The ignored repository-root `.env` stores the existing key as
`CHIRPSTACK_BACKUP_AGE_SECRET_KEY`. Its mode is 0600. The immutable runtime-only Secret
`ihv-cenic/chirpstack-backup-recovery-identity` stores the key as `identity.agekey`. No backup
writer mounts this Secret. Writers retain the public recipient. Namespace operators can
retrieve the key for recovery without either original machine's identity file.

On October 10, a fresh Secret readback matched the existing public recipient and decrypted the
complete retained core dump. The ciphertext matched its qualified byte length and SHA-256.
`pg_restore --list` passed with 148 entries. The check removed the temporary key and decrypted
dump. The
[qualification record](../../../tmp/tasks/storage/recovery/chirpstack-key-convention-2026-10-10.md)
closes the independent key-copy requirement. It does not qualify a full database restore or
application failover.

Retrieve the key into a private disposable directory for a restore:

```bash
umask 077
recovery_dir="$(mktemp -d)"
kubectl --request-timeout=20s -n ihv-cenic get secret \
  chirpstack-backup-recovery-identity -o json | \
  python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["data"]["identity.agekey"]))' \
  > "$recovery_dir/identity.agekey"
age --decrypt --identity "$recovery_dir/identity.agekey" \
  --output "$recovery_dir/backup.dump" path/to/backup.dump.age
```

We must check each command's exit status before using the output. We must remove the recovered
key and plaintext after the restore. We must preserve the existing public recipient and key
when we maintain these copies. A key rotation needs a separate backup recovery plan.

## East regional copy

The `ihv-cenic/chirpstack-archive-backup-east` PVC uses the `rook-cephfs-east` storage class
and requests 100 GiB. The original 50 GiB claim reached its 10 GiB safety floor in November.
The retained 30-day West window then totals about 42.1 GiB, with about 4.9 GiB missing from
East. The larger claim preserves the existing files, allows the missing sets to copy and leaves
room above the unchanged safety floor. The claim UID and bound volume stay unchanged.

The original September sizing figures below describe the smaller daily backup set at that time.
Use current source and destination inventories before another capacity change.

The [`chirpstack-archive-backup-east` CronJob](../../k8s/chirpstack-archive-backup-east.yaml)
runs at minute 30 each hour. It reads ciphertext from private West S3, copies new files to East
CephFS, and compares full SHA-256 values before it publishes each file. It retains completed
East files if West deletes an object. The copy never needs the Studio or the recovery identity.
The first transfer ran on September 28 and copied both available encrypted dumps. The hourly
Job fails if the East claim has less than 10 GiB free before or after a transfer. The existing
Job-failure and three-hour stale-copy alerts then report the condition. A September 28
read-only probe measured the 50 GiB quota, 562,036,736 bytes used, and 53,125,054,464 bytes
free. The floor gives time to expand the claim or investigate retention before the claim fills.

At the September 29 raw dump size of 286,196,678 bytes, the 40 GiB above the free-space floor
holds 150 raw copies if they are stored alone. The core dump and three service-state files also
use this claim. One daily set at the recorded file sizes totals 806,310,859 bytes, or 0.751
GiB. Thirty daily sets would use 22.53 GiB; 90 would use 67.58 GiB and exceed the space above
the 10 GiB floor. These are sizing estimates. Database growth, duplicate dumps, and other claim
use reduce the available time. The East Job keeps files for at least 30 full days. It skips
older West objects during copy and removes older East ciphertext and checksum sidecars only
after a recent, complete matching-day set passes readback. A stale set or unexpected name stops
pruning. An isolated fixture removed five expired files and preserved five boundary-day files.
A live Job from the deployed CronJob verified all five September 29 files and removed zero,
because none has expired.

The new CephFS claim mounted as UID 0, GID 0, with mode 0755. A nonroot transfer could not
create its backup directory. The tenant admission policy rejected the `CHOWN` capability. The
transfer now runs as UID 0 with every Linux capability dropped and no Kubernetes API token.

The separate [`readback Job`](../../k8s/chirpstack-archive-backup-east-readback.job.yaml)
mounts the East claim read-only. It has no West S3 Secret or Kubernetes API token. It read and
hashed both files on September 28. Their byte counts and SHA-256 values matched the West
objects and the off-host restore record. This proves East ciphertext readback without a West
credential. The first natural hourly CronJob run passed at 20:30 UTC on an `us-east` compute
node and rechecked the newest file. A separate East-only Pod then streamed the first ciphertext
to an isolated workstation. Its full SHA-256 matched, and PostgreSQL restored it with the same
raw table counts and fingerprints as the earlier off-host restore. The Pod and temporary
restore were removed. An actual West outage remains untested. Capacity monitoring remains
active.

The copy Job also requires the newest raw archive dump, core database dump, Redis file, and
both broker files to have the same UTC backup day. A mixed-day set fails the Job so the
existing Job-failure alert reports an incomplete recovery set. Completed East files remain in
place for readback and recovery. A shared day does not make the sequential snapshots atomic or
prove that the source backups are fresh; the Mac backup heartbeat checks their age separately.
The deployed generation 8 CronJob's manual `chirpstack-east-set-check-20260929` Job completed
at 15:40:25 UTC on September 29. Its log verified the latest raw, core, and all three state
files from September 29, with zero new files copied. A local shell test also passed the
matching-day case and rejected a mixed-day case; the live Job exercised the matching-day path
only.

The 08:30 UTC natural copy on September 29 added that day's encrypted dump. A separate
read-only Job, without West credentials, hashed all three East files. The new file had
286,196,678 bytes and SHA-256
`45eab97bedd59c1c3d8493dfabe4bbb1f3aa79694f3bb13f67e258d3a2365394`, matching the Mac receipt. A
temporary Job restricted to `us-east` compute then read the same file from the East claim and
matched its full hash and byte count. It ran on `k8s-3090-01.clemson.edu` and was removed after
its log and Pod state were saved locally. The container logged the known NVIDIA module
fallback, but the hash command completed. The September 28 ciphertext passed an East-only
restore.

On September 29, a new Pod on `usra-sti-02.uah.edu` in `us-east` mounted only the East claim
read-only. It had no West S3 Secret or Kubernetes API token. It checked the latest file against
its East checksum record. A direct stream stopped early, so the off-host transfer resumed in
small checked chunks. The complete 286,196,678-byte file matched the Mac receipt SHA-256
`45eab97bedd59c1c3d8493dfabe4bbb1f3aa79694f3bb13f67e258d3a2365394` before decryption. An
isolated PostgreSQL 18 instance restored the daily dump without error. It held 299,740
application events, 338,922 gateway frames, 899,259 deliveries, 1,015,418 delivery attempts,
and 299,753 native `event_up` rows.

At the restored maximum application capture time and gateway frame ID, the live source had
299,740 application events and 338,922 gateway frames. Full ordered row fingerprints also
matched for those two raw tables: application events
`fc2a28d56a84d0956a2e715cca518247c21925b07faa80c0f8a41b129d7f932c` and gateway frames
`72a56d902fb08836ba60972531c04c4abe154476215d5b35ef53cb87cb8bf87d`. The fingerprint rows
include source identity, timestamps, MQTT metadata, stored payload SHA-256, and a fresh payload
MD5. The temporary Pod, local PostgreSQL instance, and ciphertext were removed after the check.
Evidence is under `/tmp/ihv-sections-1-2-20260929/east-latest-restore/`. This verifies the
first natural daily dump from the East copy against its source snapshot. It does not test a
West outage or restore the core ChirpStack database and broker state.

## Bounded East archive readback

The [readback runner](../../scripts/chirpstack_readback/readback_chirpstack_east.py) freezes
the complete East ciphertext inventory before hashing. It assigns every ciphertext to one batch
of at most 2 GiB by default. Each batch reads its ciphertext once and compares full SHA-256
values with the frozen checksum sidecars. File identities, sizes and modification times must
stay unchanged.

Every database directory must have at least one complete ciphertext/checksum pair.

The inventory includes every ciphertext and sidecar in the three database directories. It
records empty `.incoming` staging directories. Unfinished staging data, unexpected entries,
missing pairs and symbolic links stop qualification. A fresh final inventory must match the
starting inventory. Missing, duplicate or mixed batch receipts cannot qualify full readback.

The runner creates at most two batch Jobs at once. Each Job retains the original 900-second
deadline. The Jobs mount the East claim read-only. Batch Jobs also mount the immutable plan.
The pinned image includes the reader. Each Job checks its reader checksum before it reads the
claim. They have no West credentials, recovery key, notification credentials or Kubernetes API
token. The runner checks native success, image digests, commands and mount isolation before
accepting a receipt. It also checks that the claim UID and specification stay unchanged.

Full qualification proves ciphertext consistency with the frozen East sidecars. It does not
prove decryption, database restore, application recovery or a West outage. Total run time grows
with archive size. A file larger than the batch limit stops planning. A slow batch still fails
at the original deadline.

Run the readback from the repository root with the existing Kubernetes context:

```bash
.venv/bin/python -m storage.scripts.chirpstack_readback.readback_chirpstack_east \
  --context nautilus \
  --output "tmp/chirpstack-east-readback-$(date -u +%Y%m%dT%H%M%SZ)"
```

If a native Job fails, the runner starts no replacement Jobs. Already running Jobs keep their
original deadlines. Their data mounts remain read-only. The failed attempt cannot qualify.

Use `--eligible-nodes` with a comma-separated hostname list to select a known reader pool.
Normal scheduler placement and registry exclusions still apply. This option does not release
node exclusions or change production copy placement.

Use a new output directory for each attempt. The runner preserves existing evidence
directories. Read `qualified.json` only after the command returns zero. Keep failed receipts
and native Jobs while diagnosis needs them. The Jobs retain their existing one-day cleanup
period. The content-bound ConfigMaps remain available for diagnosis.

The [Job manifest](../../k8s/chirpstack-archive-backup-east-readback.job.yaml) is a one-batch
rendering template. The runner sets its immutable input reference and batch index. A single
successful template Job does not prove full archive readback. Preserve all receipts from the
same plan and require the final full qualification.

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
[September 28 restore evidence](../../../tmp/tasks/storage/recovery/chirpstack-archive-restore-2026-09-28.md).

The first stored copy passed an off-host restore and a full S3 byte readback. A manual
LaunchAgent kickstart then completed a new encrypted dump on internal storage. It uploaded
`chirpstack_integration-20260928T184632Z.dump.age` to S3 and passed full byte readback. The
file has 282,050,126 bytes and SHA-256
`effb61aced299209660654773e4186374bb76a5ec746a642a70febbd08de955f`. The agent exited 0 and
recorded success at `2026-09-28T18:51:25Z`. The first natural 01:00 local run on September 29
then created `chirpstack_integration-20260929T080005Z.dump.age`. The agent exited 0 after a
full West S3 byte readback and an anonymous HTTP 403 check. Its success receipt at
`2026-09-29T08:05:05Z` records 286,196,678 bytes and SHA-256
`45eab97bedd59c1c3d8493dfabe4bbb1f3aa79694f3bb13f67e258d3a2365394`. The 08:22 UTC dedicated
deadman Job saw a healthy Mac heartbeat with no failed backup checks. After two pre-start
failures on Patternlab, both archive deadman schedules gained a narrow hostname exclusion.
Their first natural 08:33 UTC Jobs completed on another node; the backup deadman again read a
healthy heartbeat. See the
[Patternlab incident](../../../k8s/monitoring/incidents/2026-09-28-patternlab-start-errors.md).
An independent key copy, alert delivery, and broker recovery remained open at the September 29
checkpoint. The October 10 checks close the key and alert gates through the existing `.env` and
namespace Secret convention. See the
[shared qualification](../../../tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).
The core PostgreSQL database now has a separate encrypted backup and East-origin restore; see
the [core backup record](chirpstack-core-backup.md). The East CephFS copy is separate from West
S3. These checks do not establish full regional failover.

## October 9 backup and retention qualification

Natural core and service-state runs pass complete ciphertext readback from West and East. Fresh
local checks confirm logged aged-file deletions and seven daily sets retained. The installed
local and West pruners now match maintained full-duration timestamp cutoffs. Both live dry runs
passed without deletion.

At the October 9 checkpoint, the next natural pruner run, independent key copy, aged regional
deletion, alerts, original client continuity, and West-outage recovery remained open. See the
[qualification record](../../../tmp/tasks/storage/recovery/chirpstack-natural-backups-2026-10-09.md).
