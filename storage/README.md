# storage/

**Storage endpoints:** [S3](https://s3-west.nrp-nautilus.io/) ·
[CephFS WebDAV](https://cephfs-ihv-cenic.nrp-nautilus.io/) ·
[Read-only access guide](../ACCESS.md#read-only-object-storage). WebDAV requires project
credentials. The access guide identifies the anonymous S3 prefixes.

All field-data storage resources for the IHV project: S3, CephFS, WebDAV, Kubernetes sync jobs,
and macOS integration. Use [ARCHITECTURE.md](ARCHITECTURE.md) for data flows, copy authority,
writer ownership, and recovery boundaries. For project-level orientation see the root
[README.md](../README.md).

## Directory layout

```text
storage/
  k8s/         - Kubernetes manifests (PVCs, WebDAV server, CronJobs, helper pods)
  scripts/     - Shell/Python helpers for S3 and CephFS operations
  s3/          - Shared S3 clients, URIs, object metadata, and verified promotion
  config/      - The saved public-read bucket policy
  recovery/    - Audited S3 recovery commands and report helpers
  macos/       - macOS LaunchAgent files and the one-time install script
  windows/     - Windows PowerShell drive-letter mount helpers
  diagnostics/ - One-off incident probes
```

## East Dagster artifact backup

See [regional recovery paths](ARCHITECTURE.md#regional-recovery-paths) for the East copy,
version retention, checksum receipts, and its source-change limits.

The manifest is [dagster-artifacts-east.yaml](k8s/dagster-artifacts-east.yaml). The Job retries
a failed Pod up to six times within the 18-hour deadline. Each attempt skips the files that
already match and deletes nothing. A daily run reads only the files that changed since the last
verified receipt, and every seventh run reads every file. For a full destination read at
another time, run the [destination-only readback](k8s/dagster-artifacts-east-readback/) with
`python3 -m k8s.dev.apply_committed apply storage/k8s/dagster-artifacts-east-readback`. Recover
an unpublished receipt only after full destination verification. Preserve any mismatched file
before copying a source file whose hash matches the receipt. Keep storage identities and backup
freshness thresholds intact.

## Regional storage direction

The [architecture guide](ARCHITECTURE.md#regional-recovery-paths) describes West-primary
storage and independent copies. The [regional policy](regional-storage-policy.md) owns
placement and recovery requirements. Use the linked database and artifact runbooks for
deployment, verification, and recovery commands.

## PostgreSQL base backups

Our WAL-G archiver archives the four CloudNativePG clusters: ThingsBoard native
(`thingsboard-native-postgres`), Map PostGIS West (`map-postgis-west-recovery-20261002`), alert
audit (`ihv-alert-audit-postgres`), and Label Studio (`label-studio-postgres`). The
[WAL-G runbook](recovery/walg/README.md) lists each archived database, its schedules, and the
restore steps.

For each cluster, a receiver Deployment streams WAL over the replication slot
`ihv_walg_archive`. A CronJob takes a base backup each week. Another CronJob checks the archive
every 15 minutes. Each month a CronJob restores one backup. Only after that restore passes does
it delete the backups and WAL older than 30 days.

On December 22, 2026 we removed the in-tree barman archive (`spec.backup.barmanObjectStore`)
from these four clusters. CloudNativePG 1.31.0 removes that archive. We also retired the four
daily barman base backups (`*-base-daily`) and the CronJob `ihv-wal-archive-receipt-check`. The
Python module of that CronJob stays in the alert-audit-backup image until the next rebuild of
that image.

The old barman objects stay under `s3://ihv-cenic/IHV/BACKUPS/cnpg-wal/` and
`s3://ihv-cenic/IHV/BACKUPS/cnpg-wal-trial/`. Nothing deletes them, and nothing adds to them. A
restore to a point before December 22, 2026 still reads them with the barman-cloud tools of the
current database images. We keep those images unchanged, because a change of image restarts the
database. Barman restores from fresh backups passed for alert audit, ThingsBoard, and Map
PostGIS in December 2026.

With no barman store, the archive command of CloudNativePG succeeds and stores nothing. So
`pg_stat_archiver` keeps moving, and it is no proof of the archive. The WAL-G check is the
archive proof now. It makes sure that a receiver holds the slot, and it runs
`wal-g wal-verify`.

## Closed legacy recovery

The legacy Map and Pacific recovery effort is closed with retained verification exceptions. The
[retention guidance](recovery/legacy-retention.md) preserves original data and guards. It
records the accepted uncertainty and requirements for any later recovery or retirement task.

## S3 write guarantees

The [S3 write contract guide](s3-write-contracts.md) identifies each maintained writer, its
content and version checks, and its limits. Keep conditional headers, client immutable flags,
and exclusive writer ownership as separate guarantees.

## Deleting data

These rules apply to each deletion, by a tool or by hand. They cover S3 objects, claims and
volumes, database resources, files in `tmp/` and in session scratchpads, and copies of the
repository. [Copies and authority](ARCHITECTURE.md#copies-and-authority) says which copy each
workflow relies on.

- Delete only the items of a list that we approved. A request to clean up is not approval. The
  list names each object, its size, and the copies that remain. It also names each deletion
  that follows, such as the claim that an operator deletes with its database resource.
- Tie the approval to the exact list. A tool writes the list to a file and prints the SHA-256
  sum of the file. Its delete step takes that sum and refuses any other list. A list that we
  make again needs a new approval.
- Check each item again just before its deletion. Run the slow checks first. Then look at the
  item one last time. Delete it only when its size, file count, newest change, or object
  version still match the list.
- Stop at the first failed check or error. Print each result when it is known, so that a
  stopped run shows what it deleted.
- Change nothing outside the list. A cleanup runs no command that acts beyond its items, such
  as `git worktree prune`, which removes the record of each missing worktree.
- Measure the age of a file from the newer of `st_mtime` and `st_ctime`. A copy with `cp -p`,
  `rsync -a`, `tar`, or `rclone` keeps the old content change time (`st_mtime`) of each file.
  The status change time (`st_ctime`) shows when the copy arrived. An rclone age filter on S3
  needs `--use-server-modtime`. Without it, rclone uses the file time that it saved in the
  object metadata at upload.
- A tool that deletes takes no option that weakens its checks, such as a fake clock or a skip
  of a check. Tests replace the clock or the check inside the test.
- Keep a verified second copy, preferably in versioned S3, before a deletion or an overwrite of
  media. No sync, cleanup, or other single action may remove the last copy of a capture. Treat
  two-way sync, a move of media, and emptying the Trash as deletions too. Two-way sync lost
  media in 2026.
- Archive a retained claim before its deletion with
  `python3 -m storage.recovery.protection.claim_archive_job`. The archive counts as a verified
  copy only with a passed receipt: the ciphertext hash, the tar hash, and the entry count of
  its readback agree.
- Delete media in S3 only with a plain delete, which leaves a noncurrent version that we can
  restore. A delete that names a version ID removes that version for good.

A standing approval of December 23 covers one class only: the claim workspaces of direct-ODM
runs. Our rule reads:

> i think we can automatically delete these for runs that are confirmed successfully generated,
> with an option to disable for a particular run, and retain for failed runs so they can be
> resumed

So the cleanup Job removes the claim workspace of an entry only after its product is complete.
It checks the upload of the folder just before it removes it, and it never touches S3
([claim workspace cleanup](../map/SCALEODM.md#claim-workspace-cleanup)). `keep_workspace: true`
keeps the folder of a run, and a failed entry keeps its folder for a resume. The approval
covers no other folder, claim, or object.

### Duplicate copies on the Mac

`~/Library/Scripts/ihv/run-duplicate-removal.sh` removes duplicate copies from the Mac Studio
drives. A duplicate is a copy that is neither the archive copy nor the NVMe mirror copy of an
`IHV-UPLOAD` file. The tool has three steps:

1. `pairs` pairs two trees with the same layout and writes each copy, its kept twin, and its S3
   key. For two trees with different layouts, we write the pair list by hand, one
   `copy<TAB>kept<TAB>S3 key` line for each file.
2. `plan` checks each pair. The copy and its twin must have the same size and SHA-256, and S3
   must hold the key with the same size and MD5. The tool asks S3 for each key by name, so a
   plan of a few files takes seconds. It refuses a copy in a mirrored `IHV-UPLOAD` tree, a copy
   that a `--report` file names, and a folder that the plan empties only in part. It writes the
   plan and prints its SHA-256 sum.
3. `apply` takes that sum and holds the media-tree lock. It checks each entry again and asks S3
   for each key again. Before it removes a copy, it appends a line to the removal ledger,
   `/Volumes/ihv-studio-ext/.ihv-removal-ledger/removals.jsonl`, and writes it to disk. At the
   end it copies the ledger to `IHV/BACKUPS/mac-removal-ledger/removals.jsonl` in S3.

The bisync hold guard reads the ledger, and the other automations that act on a file that is
missing on the Mac will read it too. `--mirror` allows a duplicate inside the mirror. The next
bisync run then holds the copy on the other drive, and the guard keeps it held because the
ledger names the path.

[GIT.md](../GIT.md#remove-a-worktree-or-a-clone) gives the checks before we delete a worktree
or a clone. [Cleanup](../dev/TEMPORARY_FILES.md#cleanup) gives the rules for `tmp/`.

## Task records

Migration plans, cutover checklists, dated drills, and verification notes live in the
[storage task records](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/README.md#storage).
The completed Nextcloud cutover remains there as historical evidence. Use this guide for the
supported `local → S3 → CephFS` flow.

---

## Canonical sorted-media backup

See [the field media flow](ARCHITECTURE.md#field-media-flow) for local upload, S3 prefixes,
CephFS mirroring, and consumer relationships.

The staged backup source is `/Volumes/ihv-studio-ext/IHV-UPLOAD` on the external
`ihv-studio-ext` volume. The `upload_ihv_data.sh` script verifies the mounted volume root on
macOS before it copies to S3. That check runs even when `LOCAL_DIR` points at a subdirectory
within the volume. The device identifier check is opt-in via `EXPECTED_VOLUME_DEVICE`. The
default guard is the mounted volume name. Set `SKIP_VOLUME_CHECK=1` to skip it.

When `S3_PREFIX` is unset or blank, the script preserves the raw-intake destination prefix and
writes into `s3://ihv-cenic/IHV_UPLOAD/`. It copies the sibling `IHV/SORTED/` tree separately
to `s3://ihv-cenic/IHV/SORTED/`. That tree retains its existing `BLOCKS/` child verbatim.
Ordinary canonical media therefore lives at `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`.
Reviewed non-block collections live in the sibling `IHV/SORTED/OFFICE/` and `IHV/SORTED/CREEK/`
directories.

The cluster-side `ihv-s3-to-cephfs-nightly` CronJob mirrors the intake `IHV_UPLOAD/` prefix
into `/data/IHV_UPLOAD/` on the West claim. It also copies canonical `IHV/SORTED/` media. It
does not walk the entire bucket.

Each night the mirror compares only sizes, with 32 checkers. Each Sunday (UTC) it also compares
modification times, with 8 checkers, which finds an object that changed at the same size. A
size check reads only the S3 listing. A time check sends one S3 `HEAD` for each object, and on
December 31 the 853,000 checks took 3 h 21 min.

The mirror uses the native `s3-mirror` image with rclone 1.75.0 and Python. Its failure wrapper
uploads diagnostic files without its temporary credential configuration. SMTP alerts use the
existing email Secret and authenticated delivery archive. The installer supplies the
image-owned failure scripts. Build this image through `k8s.images.image_push_pipeline` with
`--image s3-mirror` and the same environment as CI.

**Local upload preflight:** Keep the verified local sorted tree at `IHV/SORTED`. Confirm the
legacy sorted directory is absent. Set `SORTED_LOCAL_DIR` only if its location differs. The
uploader checks these paths before either copy. These checks prevent a partial split of raw and
canonical media.

---

## Kubernetes manifests (`storage/k8s/`)

| File                                      | Purpose                                                    |
| ----------------------------------------- | ---------------------------------------------------------- |
| `ihv-data-cephfs-pvc.yaml`                | Preserved Pacific legacy claim (`ihv-data-cephfs`)         |
| `ihv-data-cephfs-west-pvc.yaml`           | Active 10 TiB West shared-media claim                      |
| `cephfs-webdav.yaml`                      | rclone WebDAV server exposing the PVC over HTTPS           |
| `cephfs-webdav-credentials.yaml.example`  | Credential secret scaffold (copy → fill → apply)           |
| `s3-to-cephfs-cronjob.yaml`               | Nightly S3 → CephFS sync, Lease lock, and free-space alert |
| `seed-ihv-data-cephfs-from-s3/`           | One-time full-bucket S3 → CephFS seed Job                  |
| `check-s3-mirror.job.yaml`                | Small S3 read probe Job for validating the mirrored prefix |
| `regional-s3-artifacts.yaml`              | Enabled Central and East log and approval copy schedules   |
| `regional-s3-artifacts-readback.job.yaml` | Destination-only log and approval readback Jobs            |
| `notebook-cephfs-pvc.yaml`                | 100 GiB CephFS PVC for JupyterHub notebooks                |
| `notebook-cephfs-transfer-pod.yaml`       | Helper pod that mounts notebook PVC at `/pvc`              |
| `storage-copy-pod/`                       | Ephemeral pod for ad-hoc data copies between PVCs          |

The shared-media consumers now use the 10 TiB West claim `ihv-data-cephfs-west-v1`. The earlier
Pacific claim remains intact. Notebook shared-media defaults now use West. CVAT backend
recovery and YOLO/SAM3 full-profile acceptance remain open. Follow the
[migration record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-primary-file-migration.md)
before application acceptance. The nightly mirror syncs intake and then copies canonical sorted
media under the same Lease. Sorted copy is additive and preserves destination-only files.

### Daily shared-media copies

The [regional copy guide](shared-media-mirrors.md) defines daily East and Pacific copies of the
West shared-media claim. Pacific uses its existing claim and paths. Both destinations retain
replaced files and require complete checksum receipts and independent readback before use for
recovery. West keeps its existing daily refresh and remains the application source.

### Check data-protection Jobs

Run the read-only check to find failed and late data-protection Jobs. It sends no message.

```bash
python -m storage.recovery.protection.data_protection_jobs \
  --output tmp/data-protection-check/report.json --log-dir tmp/data-protection-check/logs
```

The check lists the Jobs labeled `app.kubernetes.io/part-of=ihv-data-protection`, from CronJobs
and from standalone runs. A CronJob label does not reach its Jobs, so each labeled CronJob also
puts the label on its Pod template. A test requires this. It reports each failed Job, each
active Job that used at least 80% of its deadline, and each Job that needed a retry, so that
the log of the failed Pod can be saved. The `--log-dir` option saves the last 200 log lines of
their remaining Pods. The report also retains the Pod UID, node, status, and any errors from
the Pod or log reads. This evidence remains available if Kubernetes removes the Pod after the
check. NRP removes finished Pods within hours, so run the check at least daily. The command
exits with status 1 when it finds a Job to review.

A failed Job of a CronJob gets `recoveredBy` in the report, and `recovered_by=NAME` in its
line, when a later Job of the same CronJob completed after the failure. The last line counts
these Jobs. A failure without a later pass needs the closest review.

### One-time cluster setup

```bash
# 1. Create the field-data PVC
kubectl -n ihv-cenic apply -f storage/k8s/ihv-data-cephfs-west-pvc.yaml

# 2. Create the WebDAV credentials secret
cp storage/k8s/cephfs-webdav-credentials.yaml.example storage/k8s/cephfs-webdav-credentials.yaml
#    Edit: fill in base64-encoded WEBDAV_USER and WEBDAV_PASS
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav-credentials.yaml

# 3. Deploy the WebDAV server
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav.yaml

# 4. Install both storage CronJobs
kubectl -n ihv-cenic apply -f storage/k8s/s3-to-cephfs-cronjob.yaml
```

The same manifest also installs `ihv-cephfs-free-space-health`. That hourly check mounts
`ihv-data-cephfs-west-v1` read-only. It sends the configured failure alert when available space
drops below 500 GB. The mirror also avoids `nautilus-ext-gpu01.fullerton.edu` through its
`s3-cephfs-mirror` profile after the October 15 holder loss and observed remediation
quarantine. Require normal client and native mirror qualification before removing that
exclusion. Both storage CronJobs avoid `pas.hart2.net.internet2.edu`. On that node the health
pod and unrelated workloads stayed in `ContainerCreating` until their deadline.

The free-space wrapper archives command stdout, stderr and metadata without Pod API capture.
Its existing service account cannot read its Pod. The API capture path aborts before upload
when that read returns HTTP 403. `PERSIST_COMMAND_LOGS_ONLY=1` uses the qualified command-log
mode without expanding permissions. The application exit code, 500 GB threshold, read-only
source mount, deadline, service account and notification settings stay unchanged.

The free-space check runs the wrapper from the pinned failure runtime image. Publish a new
image before changing the pin. Use the same image release process as the other failure logging
workloads.

---

## Scripts (`storage/scripts/`)

Each subfolder holds the scripts of one role:

| Folder                 | Role                                                                                                                     |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `nightly_upload/`      | The Mac nightly upload: the uploader, its metadata selection, baselines, policy, and state                               |
| `preupload/`           | The pre-upload reconcile command and its sorted and unsorted move planners                                               |
| `locks/`               | The S3 operation lock, its store adapters, and the local operation lock                                                  |
| `s3_mount/`            | The local rclone S3 mount and unmount scripts                                                                            |
| `s3_admin/`            | Bucket creation and copy, the public-read policy, access Secrets, and public-boundary checks                             |
| `regional_reports/`    | The regional S3 report copy, batch, and resume scripts that the operations image runs                                    |
| `chirpstack_readback/` | The ChirpStack East archive readback, its runner, and the verified Pod file copy                                         |
| `mac_watchdog/`        | The minute-level Mac Studio watchdog: the ChirpStack archive, storage job, disk, and Nextcloud checks, and the heartbeat |
| `landing/`             | Media landing, the Nextcloud push, and the landing ledger that the two share                                             |
| `removals/`            | The Mac duplicate removal tool and the removal ledger that the guards of the automations read                            |
| `archive_parity/`      | The weekly job that copies each S3 capture that the archive drive lacks onto the drive                                   |

The root keeps `common.sh`, the shell library that many scripts and images source. It also
keeps the single tools: `nextcloud_temp_files.py`, `publish_cog.sh`, and
`trigger_s3_to_cephfs_now.sh`. The alert-audit-backup image runs
`chirpstack_readback/archive_readback.py` by path.

### S3 local mount

Mount (or unmount) an S3 bucket as a local directory using rclone.

```bash
export S3_BUCKET=ihv-cenic
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
# Optional: export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Mount import + export prefixes
./storage/scripts/s3_mount/mount_s3_local.sh --mode import-export

# Mount entire bucket root
./storage/scripts/s3_mount/mount_s3_local.sh --mode root

# Unmount
./storage/scripts/s3_mount/unmount_s3_local.sh /Volumes/ihv-s3
```

On macOS these S3 mounts now default to `/Volumes/ihv-s3` so Finder treats them like normal
volumes. The first mount may prompt for `sudo` once so the script can provision the mountpoint
directory under `/Volumes`. Linux keeps the existing `~/mnt/<bucket>` default. Use
`open /Volumes/ihv-s3` (or the path printed by the script) to jump to the mounted bucket. The
macOS mount accepts Finder/`cp` metadata writes so normal drag-and-drop copies report success.

Those copies may create AppleDouble `._*` metadata sidecars in S3. The backup, CephFS-sync, and
map-ingestion paths filter those sidecars out. For clean script-driven uploads, use one of
these paths:

```bash
# Copy through the mounted bucket without preserving macOS resource metadata.
rsync -a /path/to/source-file /Volumes/ihv-s3/IHV_UPLOAD/
ditto --norsrc /path/to/source-file /Volumes/ihv-s3/IHV_UPLOAD/source-file

# Or bypass the FUSE mount and write directly to S3 with the same env file as the LaunchAgent.
set -a && source ~/.config/ihv/upload.env && set +a
export RCLONE_S3_PROVIDER=Ceph RCLONE_S3_ENV_AUTH=true RCLONE_S3_ENDPOINT="$S3_ENDPOINT_URL"
rclone copy /path/to/source-dir ":s3:${S3_BUCKET}/IHV_UPLOAD/source-dir"
```

`mount_s3_local.sh` is the operator-facing entrypoint. `s3_mount_paths.sh` owns the shared
default mount path used by Make, mount, unmount, installer, and LaunchAgent wrapper paths.
Credential/config generation, mount-point creation, and the canonical rclone command live in
`mount_s3_rclone_runtime.sh`. Its one command builder owns shared cache, macOS metadata,
daemon, and error-reporting flags. Root and import/export path, cache, read-only, and
volume-label policy live in `mount_s3_rclone_modes.sh`, which consumes that runtime directly.
The local CLI sources only the mode owner and uses the canonical `rclone` command on `PATH`,
matching the macOS installer and LaunchAgent. Install or upgrade rclone before running it
instead of pointing the command at a private binary path.

### S3 bucket management

Keep our identities in the ignored repository-root `.env` as
`S3_READ_{USERNAME,ACCESS_KEY,SECRET_KEY}` and `S3_READWRITE_{USERNAME,ACCESS_KEY,SECRET_KEY}`.
Synchronize them into distinct runtime-only Secrets without sourcing the dotenv file:

```bash
./storage/scripts/s3_admin/sync_s3_access_secrets.sh
```

Read consumers use `s3-readonly-credentials`. Writer workloads retain a write-capable Secret.
Neither credential belongs in a tracked manifest or end-user document.

ChirpStack and alert-audit backups share the existing recovery identity. Store it in the
ignored mode-0600 `.env` as `CHIRPSTACK_BACKUP_AGE_SECRET_KEY`. The runtime-only immutable
Secret `chirpstack-backup-recovery-identity` in `ihv-cenic` supplies its independent recovery
copy. See the
[key recovery procedure](recovery/protection/chirpstack-archive-backup.md#recovery-key-copies)
and
[qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).
Do not put the private key in a tracked manifest or S3 object.

```bash
# Create a new bucket
./storage/scripts/s3_admin/create_s3_bucket.sh <bucket-name>

# Copy between buckets (via K8s job)
./storage/scripts/s3_admin/copy_s3_bucket.sh <src> <dst>

# Set a public-read policy on the IHV/PUBLISHED/ prefix
./storage/scripts/s3_admin/set_public_read_policy.sh <bucket-name>
```

The live `ihv-cenic` policy allows anonymous list/get under `IHV/` and `IHV_UPLOAD/_unsorted/`
as of September 17, 2026. The policy is saved in
[`ihv-public-read-policy.json`](config/ihv-public-read-policy.json). See [Access](../ACCESS.md)
for client instructions.

To reapply this policy, use a bucket-owner credential:

```bash
aws --endpoint-url https://s3-west.nrp-nautilus.io s3api put-bucket-policy \
  --bucket ihv-cenic --policy file://storage/config/ihv-public-read-policy.json
```

Run this command from the repository root. It replaces the bucket policy, so review the current
policy first. Do not use the single-prefix helper below to restore the two-prefix policy.

`set_public_read_policy.sh` defaults to `IHV/PUBLISHED/` and grants anonymous list/get only for
that prefix. Override `S3_PUBLIC_READ_PREFIX` only for another explicitly published
data-product boundary. The wrapper rejects empty, absolute, and parent-traversing prefixes.
Anonymous PUT and delete remain denied.

Two commands read the live boundary. `audit_public_s3_prefix.sh` prints the live policy
statements and the top level of `IHV/PUBLISHED/`. `verify_public_s3_boundary.sh` sends unsigned
requests. It fails unless listings of the bucket root and `IHV_UPLOAD/_reference/` return 403.
Listings of the public prefixes and a GET of one published object must return 200. Anonymous
PUT and DELETE must return 403. Both commands take AWS keys from the `s3-credentials` Secret
and the endpoint from `splat/configs/storage.yaml`, unless those values are already set. If an
unsigned PUT succeeds, `verify_public_s3_boundary.sh` deletes its probe object with those keys
and exits 1.

### Publish a COG for HTTP clients

Convert a georeferenced raster to a Cloud-Optimized GeoTIFF and upload it under the scoped
`IHV/PUBLISHED/` prefix. Capture outputs follow the raw set's relative path. Existing
standalone GIS products retain `IHV/PUBLISHED/COG/GIS/`. The source may be a local raster or a
public HTTP(S) raster:

```bash
export S3_BUCKET=ihv-cenic
export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
./storage/scripts/publish_cog.sh \
  /path/to/input.tif \
  IHV/PUBLISHED/COG/GIS/input.cog.tif
```

The script opens public HTTP(S) inputs through the GDAL `/vsicurl/` reader. That reader treats
the Ceph RGW `aws-chunked` transport encoding as a range-readable raster rather than raster
data. It prints the resulting public URL. Register that URL as the dataset `public_asset_uri`
and set the STAC media type to `image/tiff; application=geotiff; profile=cloud-optimized`.

### Field data backup (local volume to S3)

```bash
set -a && source ~/.config/ihv/upload.env && set +a
./storage/scripts/nightly_upload/upload_ihv_data.sh
```

Backs up raw intake from `/Volumes/ihv-studio-ext/IHV-UPLOAD` to `s3://ihv-cenic/IHV_UPLOAD/`
and the required sibling local `IHV/SORTED` tree to `s3://ihv-cenic/IHV/SORTED/`. Set
`S3_PREFIX`, `SORTED_LOCAL_DIR`, or `SORTED_S3_PREFIX` only when intentionally changing those
destinations. The nightly wrapper forces `DELETE_REMOVED=0`. It therefore uses additive
`rclone copy` operations. A missing local path is never authority to delete an S3 object.

Nightly copies use `upload_metadata.py` to compare file size and modification time without
reading file contents. It lists current S3 object identities and checks stored timestamps with
32 parallel requests. An internal-disk cache reuses timestamps only while the remote size,
ETag, and server modification time match. Equal-size legacy files can use an approved local
size/time baseline when S3 has a missing or different stored timestamp. Create it once with
`upload_metadata.py --plan-only --establish-legacy-baseline` and the usual tree arguments.
Normal upload selection reads this baseline without adding approvals. Pre-upload reconciliation
can carry an existing approval through a verified sorting copy, as described below. Later local
size/time changes or remote identity changes select an upload. Repeating baseline creation does
not reset existing entries. Baselines live under
`~/Library/Application Support/IHV/upload-baselines/`, separate from the replaceable metadata
cache, and are scoped to endpoint, destination, and local source root. They record an accepted
starting point, not verified content. Sunday's full content audit still detects differences
that preserve file size and time. Missing timestamps without a matching baseline select an
upload. It then runs `rclone copy --no-check-dest --retries 1` for the selected files only.
Transfers retain normal integrity checks, use eight workers, and report progress each minute.
`UPLOAD_CHECKERS` and `UPLOAD_TRANSFERS` override the worker counts. `UPLOAD_PLAN_ONLY=1`
reports the proposed file count and bytes without transfers. `UPLOAD_METADATA_CACHE_DIR` sets
the cache location. The installer creates an isolated `upload-venv` with boto3 from Homebrew
Python 3.14. `IHV_MAC_PYTHON` selects another base interpreter. `UPLOAD_PYTHON` can select
another Python interpreter with boto3 installed. The external cluster monitor and the
ChirpStack archive watchdog also run in this venv, and their runners stop with exit code 2 when
it is missing.

The nightly upload runs at 02:00 and releases its inventory lock after both copies finish. The
separate `com.ihv.checksum-audit` LaunchAgent runs on Sunday at 04:00 local time. It uses
`rclone check --download --one-way` to compare complete local and S3 contents. This includes
objects without stored S3 checksums. It reports differences without repairing or deleting data.

The audit uses the same raw/sorted exclusions as uploads. It writes `raw.txt` and `sorted.txt`
under `~/Library/Logs/ihv/checksum-audit/<UTC timestamp>/`. Both trees are checked even when
the first reports differences. Its separate status file is
`~/Library/Application Support/IHV/checksum-audit-state.json`. Its log is
`~/Library/Logs/ihv/ihv-checksum-audit.log`. Audit errors do not change nightly upload status.
The Mac Studio archive watchdog reads this file as a separate `checksum-audit` alert. It alerts
when state is missing, invalid, failed, older than ten days, or reports a stopped or three-day
active run. `nightly-upload` keeps its own state and alert identity. The freshness and active
run limits can be set with `IHV_CHECKSUM_AUDIT_MAX_AGE_SECONDS` and
`IHV_CHECKSUM_AUDIT_RUN_MAX_AGE_SECONDS`.

The audit holds only its own local `checksum-audit.lock`. It does not hold the media inventory
or media-tree writer lock, so uploads and ODM publication can proceed. Concurrent changes can
produce differences during the comparison. Review or repeat those checks before any repair. The
audit still reads all included contents and can use substantial disk and network bandwidth. Its
LaunchAgent sets `LowPriorityIO`, so its reads yield to the media-landing walk and the bisync.
On December 27 its reads of the external disk made the hourly landing walk take up to 74
minutes.

For a manual audit, run `~/Library/Scripts/ihv/run-checksum-audit.sh` or kickstart its
LaunchAgent. Set `UPLOAD_AUDIT_REPORT_DIR` to choose the report directory.
`NIGHTLY_UPLOAD_FULL_AUDIT` no longer affects nightly uploads. The installer installs and loads
both independent agents.

The uploader never deletes an S3 object. `DELETE_REMOVED=1` is retired: it stops a copy with
status 2 before any transfer. Its sync deleted each S3 object that the Mac lacked, so it would
also delete the S3 copy of a file that a removal tool took off the Mac on purpose. An S3 delete
follows [Deleting data](#deleting-data) instead. The uploader leaves out the S3-owned
`_dagster_artifacts/`, `_watch/`, and `_coordination/` namespaces.

The uploader skips four kinds of file:

- transient hidden temp files that end in `.~*`
- local sync metadata files matching `.sync_*.db*`
- macOS AppleDouble sidecars matching `._*`
- exact Nextcloud desktop transfer parts matching
  `*-chunking-<transfer-id>-<chunk-count>-<chunk-index>`

Those Nextcloud parts are never uploaded as media and are not sorting-report inputs. The local
external-to-NVMe bisync applies the same exclusion. It does not copy an in-progress Nextcloud
transfer into the second working tree.

Those metadata exclusions do not retroactively delete objects already written through the
Finder-visible S3 mount. After a Finder folder move, an apparently empty legacy prefix may
remain visible. It contains only `.DS_Store` or `._*` keys. Audit the exact prefix through the
S3 API before removing it. Bucket versioning makes that targeted cleanup recoverable. The
nightly uploader will not recreate those excluded metadata keys.

The installed nightly LaunchAgent runs `reconcile_backup_before_upload.py` before invoking
`upload_ihv_data.sh`. That pre-upload step fetches the latest `sorting-copy-report.json` from
the Dagster report prefix. It uses the rclone direct `:s3:` backend, not a MacFUSE mount.

Review actions may already have moved or copied the S3 source key of a local `_unsorted` file.
The step moves that local file to the reported local `IHV/SORTED/BLOCKS/...` destination. A
move to `_unsorted/NO_GPS/` or `_misc/` goes to the same path in the local upload root, so the
next upload keeps the new path and does not restore the old one. It drains historical copies
from `/Volumes/ihv-studio-ext/IHV-UPLOAD-QUARANTINE/` into canonical storage during the same
pass. It compares each duplicate byte for byte with that canonical destination. It never
deletes a duplicate. It renames a byte-identical duplicate into
`/Volumes/ihv-studio-ext/IHV-UPLOAD-HOLD/reconcile/<UTC run stamp>/` on the same volume. The
file keeps its path below `IHV-UPLOAD` and its modification time. A historical copy keeps its
path below `IHV-UPLOAD-QUARANTINE/`. The audit row says `duplicate_held` and gives the hold
path. When the hold path exists or the rename fails, the row says `hold_failed` and the source
stays in place. A dry run only names the hold path. A timestamped quarantine sibling holds only
unsafe report rows or differing destination conflicts. A conflicting copy that is already in an
earlier quarantine folder stays there, and its row says `kept_in_quarantine`. Thus each night
does not move the same file into a new quarantine folder.

After local moves, `upload_baseline_plan.py` binds the request and validates saved receipts and
local snapshots. `upload_baseline_carry.py` verifies fresh remote identities and carries
existing legacy approvals from unsorted paths to their verified copy destinations. New sorting
receipts retain source and destination size, ETag, and server time. The source identity must
match its approved baseline. The current destination identity must match its receipt, and the
local size and time must remain unchanged.

The carry step rejects unsafe paths and conflicting target rows. Each target database gets a
SQLite backup and an insert-only transaction. Each attempt retains its plan, backups, and
result under the reconciliation report's `baseline-carry/` directory. Interrupted first writes
can be retried. Original baseline rows remain available.

Old receipts without these identities cannot authorize a carry. They are counted in the audit,
and normal upload selection remains conservative. This automation preserves an existing legacy
size/time approval; it does not verify file contents or approve new files. The nightly wrapper
prefers the installed `upload-venv` for reconciliation. An explicit `IHV_PYTHON` override must
also provide boto3 when a carry needs fresh S3 checks.

The same pre-upload step also applies the existing sorted-folder prefix alignment locally with
`rclone moveto`. It reads a sorted mismatch correction report from `SORTED_MISMATCH_REPORT_URI`
or the default stable report path. It quarantines a source whose canonical destination already
exists rather than overwriting it. The alignment takes the `IHV/SORTED/` parent as its root, so
corrections can move from `BLOCKS/` into sibling `OFFICE/` or `CREEK/` destinations.

The sorted mismatch report is optional during ordinary nightly uploads. Only an approved direct
S3 sorted-prefix correction produces one. Set `PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED=1`
when that correction path must be present. The nightly wrapper `PREUPLOAD_RECONCILE_REQUIRED=1`
requirement covers the normal sorting-copy report. Set it to `0` only for an intentional
maintenance bypass.

The `operator_sorted_mismatch_corrections_job` publishes its completed
`sorted-media-mismatch-apply-report.json` to that default stable report path after the
correction job finishes. This direct S3 fetch therefore needs no S3 or CephFS FUSE mount. The
report is a cumulative successful-prefix ledger. A later correction cannot drop an earlier
local quarantine instruction or allow that rejected prefix to return.

Each run fetches the two reports into its own folder
`/Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports/<UTC run stamp>/`. A fetched report
with the same bytes as the copy of the last run becomes a hard link to that copy. The audit
names it under `shared_reports`. Each run folder keeps all its paths, and an unchanged report
uses its space once. Before December 25 each run kept a full copy, and an unchanged 142 MiB
sorting-copy report took 13 GiB in 92 nights. To compact the folders of earlier runs, plan the
links, read the plan, and apply it with the SHA-256 sum that the plan step printed:

```bash
cd ~/Library/Scripts/ihv
PYTHONPATH=. upload-venv/bin/python3 -m storage.scripts.preupload.preupload_report_history \
    plan --reports-root /Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports --out PLAN
PYTHONPATH=. upload-venv/bin/python3 -m storage.scripts.preupload.preupload_report_history \
    apply --reports-root /Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports \
    --plan PLAN --approve SHA256
```

Apply checks each copy again just before its link: the size, modification time, and inode of
the plan, and the same bytes as the kept copy. It stops at the first copy that fails a check.

Explicit delete-enabled sorted-tree maintenance excludes the Dagster-owned `_COMBINED SET` and
`_SPLIT SET` lineage markers. The uploader therefore cannot erase a reviewed relationship
written directly to S3.

For Ceph RGW endpoints, the direct rclone owner disables the rclone AWS-specific
response-integrity protection by default. Ceph does not return a checksum the AWS SDK can
validate. This prevents successful report reads from emitting a warning. Set
`RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS=true` only when the configured endpoint supports that
AWS response-checksum behavior.

The wrapper holds a macOS `caffeinate -m` assertion for its complete lifetime. The external
backup disk therefore does not enter idle sleep during reconciliation or upload. It logs UTC
start and completion timestamps for the reconcile and upload stages. The reconcile CLI also
timestamps report-directory creation, report fetches, unsorted processing, sorted alignment,
and audit writes. Each wrapper transition is atomically published with owner-only permissions
to `~/Library/Application Support/IHV/nightly-upload-state.json` on the internal disk.

The existing minute-level Mac archive watchdog reads that state through the `nightly-upload`
alert identity. An active reconcile older than 15 minutes sends a transition-aware email. An
explicitly failed stage sends the same email. Recovery sends the matching recovery email.

Other active upload stages retain a 36-hour ceiling. Checksum-first processing of large
field-media trees can run for hours. The watchdog reports overdue work but does not kill a
process blocked in kernel disk I/O. That avoids an orphaned writer that could overlap a later
LaunchAgent run.

Before reconciliation, the wrapper joins the token-specific lease queue below
`s3://ihv-cenic/IHV_UPLOAD/_coordination/media-inventory.lock.d/`. The sorted and unsorted
Dagster report jobs join the same queue before listing media. They release their own candidate
after final artifact publication. The earliest live candidate by the S3 server timestamp owns
the operation. Unique keys avoid relying on conditional writes that Ceph RGW does not enforce.
This makes either side wait while the other is active instead of reporting a partially
synchronized S3 inventory.

Candidate release binds the exact observed object-version identifier to the AWS CLI option.
That binding includes Ceph identifiers that start with a hyphen. A completed owner therefore
cannot leave its lease behind through option misparsing. Candidate ordering and expiry both use
the repository strict timezone-aware RFC 3339 parser. A timezone-less lease timestamp never
becomes a local time.

The AWS CLI fallback shares endpoint-aware command construction and captured text execution
with `common.s3.cli`. The boto3 and CLI stores also share candidate-key filtering,
current-payload reads, missing-object filtering, and server-timestamp enrichment. Pagination,
token/version handling, command failures, and operation-specific errors remain with their
backend owners.

If AWS CLI crashes on a null Ceph error message during a candidate read, the CLI store checks
that exact key with HEAD. Only an explicit HEAD 404 counts as absent. A present candidate,
denied access, or server error still stops acquisition.

The generic lock CLI has a six-hour queue wait and a 36-hour finite lease. The nightly wrapper
uses a 14-hour queue wait and `--hold-until-release`. Its ticket does not expire. Queue checks
pause for 15 seconds between requests.

The upload runs in its own process group. A failed attempt that leaves no process in that group
runs again after 20 minutes, and then after 60 minutes, while the run keeps its ticket
(`NIGHTLY_UPLOAD_ATTEMPTS`, `NIGHTLY_UPLOAD_RETRY_WAIT_SECONDS`). The state shows the stage
`upload-retry-wait` meanwhile, and only the last failure writes the failing state that the Mac
watchdog reports. After each ordinary end, failed or not, the wrapper releases its ticket. It
keeps the ticket when a signal stopped the run, or when a process of the upload group outlived
the upload, because a writer may still run. The failing state then names the kept ticket and
its reason. A missed heartbeat cannot authorize takeover.

The next nightly run on the same host reclaims a kept ticket of an earlier run when two checks
pass. The upload process group that the earlier run recorded in
`~/Library/Application Support/IHV/nightly-upload-writer-group` is gone, and so is the owner
process that the ticket names. After a power loss or a crash of the wrapper, the queue then
stays blocked only until the next night. On January 1, 2027 one S3 list timeout kept the
ticket, and each report and upload would have waited behind it until we released it by hand.

To release a ticket by hand, verify that the wrapper and all child writers have stopped on the
Mac Studio. Then use `storage.scripts.locks.s3_operation_lock release` with that exact token.
Do not release an upload ticket merely because its timestamp is old. The finite lease argument
does not limit tickets acquired with `--hold-until-release`. Older deployed readers also honor
these tickets through a far-future expiry timestamp.

Production Dagster reports wait for inventory admission in `QUEUED` for up to 24 hours. No
report pod exists during this wait. The admission sensor checks the shared queue every 15
seconds when requests finish normally. It uses one immutable ticket per run, including after a
daemon restart. Admission allows Dagster to launch the report. The run then has its full
12-hour Job deadline, and each processing pod retains its four-hour deadline. The initial lock
step validates admission without waiting again. Normal Dagster concurrency limits can still
delay launch after admission. A ticket with insufficient processing time fails before
extraction. Local report execution retains the generic synchronous lock path.

Report tickets cover the 24-hour queue budget plus a 13-hour processing lease. Normal final
publication releases the ticket. The sensor also recovers a finished report's ticket after all
its Kubernetes Jobs and pods are terminal. A canceled run that never passed admission can
release immediately. If the sensor is unavailable, finite report tickets expire within 37 hours
of run creation. The uploader can time out before that fallback expiry and report failure. It
must not bypass the ticket.

The nightly wrapper and the 15-minute external-to-NVMe bisync wrapper also enter the same
internal-disk advisory lock before touching `IHV-UPLOAD`. The lock descriptor survives the
wrapper `exec`. The kernel releases it when the process exits or when something kills it.
Either operation therefore waits instead of reading and rewriting the external tree
concurrently. Configure its path and timing only through `IHV_LOCAL_MEDIA_OPERATION_LOCK_FILE`,
`IHV_LOCAL_MEDIA_OPERATION_LOCK_WAIT_SECONDS`, and
`IHV_LOCAL_MEDIA_OPERATION_LOCK_POLL_SECONDS`. The bisync wrapper waits up to 12 hours by
default because nightly uploads can exceed eight hours. The nightly wrapper keeps its six-hour
local wait. An explicit wait setting overrides both defaults. A timeout leaves the other
operation's lock intact.

Nextcloud temporary-file health is intentionally separate from sorting. The LaunchAgent
`com.ihv.nextcloud-temp-audit` runs the audit every five minutes, outside the minute watchdog,
because a full scan can take minutes and the watchdog must send its heartbeat each minute. The
agent keeps a private `nextcloud-temp-audit.json` state file and writes each verdict to
`nextcloud-temp-audit-result.json`. The watchdog only reads that result, and its check fails
when the result is missing, unreadable, or older than one hour. The agent logs one line per run
to `~/Library/Logs/ihv/nextcloud-temp-audit.log`. It scans the three trees that Nextcloud syncs
at most every six hours: the NVMe and external `IHV-UPLOAD` trees and the external `IHV` tree.
`IHV_NEXTCLOUD_ROOTS` lists them, separated by colons. An exact temporary chunk older than 24
hours is first an aged candidate. The independent `nextcloud-temp-files` check reports it as
orphaned only after its path, byte size, and nanosecond mtime remain unchanged. The two scans
must be at least six hours apart. A resumed or growing Nextcloud transfer therefore resets
confirmation.

Both agents log through `run-mac-watchdog.sh`, and each log starts again each month (UTC).
Before the agent module runs, `storage.scripts.mac_watchdog.log_rotation` moves a log that
began in an earlier month to `~/Library/Logs/ihv/archive/`, named with its first and last day,
such as `chirpstack-archive-watchdog.2026-11-01_to_2026-12-01.log`. launchd then creates a new
log at the next start. A later run compresses the moved log to `.log.gz`, because the agent
that was running still writes into it. No archived month is deleted. `LOG.started` holds the
first day of the current log. A failed rotation writes one error line and does not stop the
check.

The audit records intended-file groups, bytes, age, and whether a complete canonical
counterpart exists. It never opens files for write, moves, or deletes. A full audit scan is
also deferred while the nightly uploader or the separate external-to-NVMe bisync wrapper is
active, and the check then repeats the verdict of the last audit. A folder that the audit
cannot list fails the audit. A stale `running` record from a forcibly stopped uploader does not
defer the audit forever. The watchdog verifies the recorded wrapper PID and reports the
interrupted run separately.

The same walk feeds the `media-sidecars` check. It finds each DJI `.SRT` track, Insta360 `.lrv`
preview, or `.xmp` file that has no media in its own folder. A sidecar whose media is in
another folder of any tree is a `split` finding, and one with no media in any tree is a
`missing` finding. [media-sidecar-findings.md](recovery/media-sidecar-findings.md) lists the
findings that we know about. The check fails only on a finding that the doc does not list, so
we add a row to acknowledge one.

Two more checks list small folders on every watchdog run. `media-trash` fails while a media
file sits in our user's Trash: `~/.Trash` and `.Trashes/<uid>` on each volume.
`IHV_MEDIA_TRASH_ROOTS` overrides that list. `media-holds` fails for six hours after a file
first appears in an `IHV-UPLOAD-HOLD` folder, so each new batch raises one alert. The held
files stay until we decide what to do with them. A hold folder that a run cannot list fails the
check, and its files keep their first-seen times. So the next run does not report them as a new
batch. A listing that stops with an interrupted system call is tried one more time.
`IHV_MEDIA_HOLD_ROOTS` and `IHV_MEDIA_HOLD_ALERT_SECONDS` set the folders and the window.

The processed-unsorted path keeps report interpretation separate from local mutation. The
`preupload_reconcile_unsorted_report.py` module filters completed operations and validates
source and destination paths into typed plans. The `preupload_reconcile_unsorted_candidates.py`
module inventories current and historical local copies and holds only byte-identical historical
duplicates. The `preupload_reconcile_unsorted_execution.py` module applies typed plans through
move, duplicate hold, quarantine, and empty-directory cleanup policy. The backup coordinator
composes those direct owners.

Generic local entry identity, byte comparison, conflict-path allocation, and empty-tree pruning
live in `local_files.py`. The standalone sorted-alignment workflow shares them. Audited local
moves and duplicate holds remain in `preupload_reconcile_local.py`. Ephemeral rclone
environment, URI, S3-prefix, and subprocess policy remain in `preupload_reconcile_rclone.py`.
All three are installed with the nightly `storage.scripts` payload.

The workflow-specific modules do not forward the shared filesystem APIs. The alignment-report
and rclone adapters reuse `common.s3.uri` for S3 scheme, bucket, and key normalization. They
apply their own root validation or rclone syntax after that. No aggregate reconcile module sits
between them.

### Copy new NVMe content onto the external archive drive

The external spinning drive (`ihv-studio-ext`) is the physical archive of every capture. The
cloud mirrors are the other copies. The NVMe (`ihv-cenic-nvme`) is smaller and holds only the
recent captures, so the cloud sync can read them from a fast drive. An archive file that is not
on the NVMe is expected, and no tool removes it.

The operator script copies new and changed NVMe files onto the archive. By default it only
prints its plan. It copies when we set `APPLY=1`:

```bash
storage/macos/mirror_backup_volume.sh
APPLY=1 storage/macos/mirror_backup_volume.sh
```

It reads `/Volumes/ihv-cenic-nvme/` and writes `/Volumes/ihv-studio-ext/`, including the `IHV`,
`IHV-UPLOAD`, `i360studio`, and local pre-upload-reconcile trees. It excludes only macOS volume
metadata and transient Finder metadata. The volume metadata is `.Spotlight-V100`, `.fseventsd`,
`.Trashes`, `.TemporaryItems`, and `.DocumentRevisions-V100`. The Finder metadata is
`.DS_Store` and `._*`. Each volume therefore keeps its own system state.

The script never deletes a file on the archive. When an NVMe file replaces a different archive
file, the archive copy first moves to `IHV-ARCHIVE-HOLD/mirror/<UTC stamp>/` on the archive
drive. Before December 24, 2026, an apply also deleted every archive file that was not on the
NVMe. That run would have removed about 4.3 TiB of archived captures. It did not run after the
NVMe became a subset.

Useful reconcile overrides:

```bash
PREUPLOAD_RECONCILE=0                     # skip pre-upload reconcile
PREUPLOAD_RECONCILE_DRY_RUN=1             # audit without moving local files
PREUPLOAD_RECONCILE_REQUIRED=1            # fail if sorting-copy-report.json is unavailable
PREUPLOAD_RECONCILE_QUARANTINE_ROOT=...   # change historical/conflict quarantine location
PREUPLOAD_RECONCILE_HOLD_ROOT=...         # change the duplicate holding folder (same volume)
SORTING_COPY_REPORT_URI=...               # override the copy/move report source
SORTED_MISMATCH_REPORT_URI=...            # override the sorted-prefix correction report source
PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED=1  # also require sorted alignment report
NIGHTLY_UPLOAD_STATE_FILE=...             # internal watchdog-state override
IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS=... # maximum wait for a report/upload owner
IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS=... # stale-owner lease boundary
```

The archive-watchdog deployment accepts `IHV_NIGHTLY_UPLOAD_RECONCILE_MAX_AGE_SECONDS` (default
`900`) and `IHV_NIGHTLY_UPLOAD_MAX_AGE_SECONDS` (default `129600`) when site-specific runtime
evidence requires different alert thresholds. Its independent Nextcloud audit accepts
`IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS` (default `21600`),
`IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS` (default `86400`), and
`IHV_NEXTCLOUD_TEMP_AUDIT_RESULT_MAX_AGE_SECONDS` (default `3600`), the oldest audit agent
verdict that the watchdog accepts.

After a long or externally interrupted run, wait for the wrapper and rclone to release the
volume. Then request APFS verification:

```bash
pgrep -af 'com.ihv.nightly-upload|upload_ihv_data|rclone.*ihv-cenic/IHV_UPLOAD'
diskutil verifyVolume /Volumes/ihv-studio-ext
```

Do not run `verifyVolume` concurrently with the nightly upload. Although `diskutil` invokes a
live APFS check with no-repair flags, macOS can still apply a deferred live repair and report
`A repair action has been taken on your disk`. Treat verification as potentially mutating and
retain its complete output. Do not issue an explicit repair command without a separate
maintenance window with the upload and bisync agents stopped.

### Copy S3 captures that the archive drive lacks

Each Wednesday at 05:00 the `com.ihv.archive-parity` agent runs
`storage.scripts.archive_parity.archive_parity`. The job lists the S3 prefixes `IHV_UPLOAD/`
and `IHV/SORTED/` and the matching archive trees `IHV-UPLOAD` and `IHV/SORTED`. An S3 object is
missing when no file is at its path and no file with the same name and size is in the searched
archive folders. The name rule covers a sort in flight. The job copies only captures: media and
their capture sidecars. It reports each other missing object and each size difference, and
copies neither. It skips each path that the removal ledger names and the S3-only Dagster
prefixes.

The copy never replaces a file. `rclone copy --immutable` stages each missing capture in
`/Volumes/ihv-studio-ext/.ihv-archive-parity/`, outside the synced trees, and
`rclone check --one-way` compares the staged files with S3. Then the job takes the media-tree
lock and links each staged file to its path. It lists the archive again first only when a
pre-upload reconcile ran since the first listing, because that job moves archive files. A full
listing takes about 20 minutes, and media landing skips its runs while the lock is held. It
stops before a copy when the drive is not mounted, when it cannot read a folder or a tree is
absent, when a run would copy more than 2,000 files or 500 GiB, or when the drive would keep
less than 50 GiB free. A staged file that fails its check or finds a file at its path stays in
the stage folder for us to read.

To see the result without a copy, we run
`~/Library/Scripts/ihv/run-archive-parity.sh --dry-run` on the Mac Studio. The state file
`~/Library/Application Support/IHV/archive-parity-state.json` feeds the watchdog check
`archive-parity`. The check fails when a run stopped, when a staged file stayed, when a dry run
found a missing capture, when no run finished in 8 days (`IHV_ARCHIVE_PARITY_MAX_AGE_SECONDS`),
and for 24 hours after a copy (`IHV_ARCHIVE_PARITY_COPY_ALERT_SECONDS`). A copy means that the
archive had lost a capture, so we find the cause.

### Align local sorted folders before upload

A direct S3 reorganization of `SORTED` needs a matching local alignment, so old local paths do
not upload again as duplicates. After a sorted-prefix correction, the nightly pre-upload step
does this alignment. It reads the correction report and moves the local files before the
upload, as [Field data backup](#field-data-backup-local-volume-to-s3) describes.

A review-action run also writes a move script for the machine that owns the local files. Copy
the script to that machine. Run it from inside the local `IHV/SORTED/` folder of that machine:

```bash
cd /path/to/IHV/SORTED
bash /path/to/align_local_sorted_to_s3_moves-20260624T153000Z-001.sh
```

The shell script is a dry run by default. Apply the moves with:

```bash
DRY_RUN=0 bash /path/to/align_local_sorted_to_s3_moves-20260624T153000Z-001.sh
```

The script moves each source that matches its destination byte for byte into
`IHV-UPLOAD-HOLD/align/<run stamp>/` next to the `IHV-UPLOAD` tree, and it deletes no media. On
the Mac Studio, the `media-holds` watchdog check reports each held file once. The script logs
conflicts to `local-sorted-move-conflicts.txt` and exits nonzero if any conflicts remain.
Review-action runs write matched plan and script artifacts with UTC timestamps and numeric
collision guards, for example `align_local_sorted_to_s3_plan-20260624T153000Z-001.json` and
`align_local_sorted_to_s3_moves-20260624T153000Z-001.sh`.

The pre-upload reconciler plans sorted-prefix moves in `preupload_reconcile_sorted_plan.py`. It
reads the applied prefix moves from the correction report and lists the local files. Then it
plans one move for each file under a moved prefix and writes the CSV and count audit output.
`preupload_reconcile_sorted.py` runs the plan with `rclone`. The plan and moves file names
above keep their `align_local_sorted_to_s3_` start, because review actions write those files.

### Manual S3 → CephFS trigger

```bash
./storage/scripts/trigger_s3_to_cephfs_now.sh
```

Creates an ad-hoc Kubernetes Job from the CronJob spec and prints the follow-logs command.
Nightly and manual sync Jobs inherit a 24-hour active deadline and a 25-hour Lease term. The
release container deletes its own Lease when the sync ends. If the sync leaves no status file,
the release container reads its exit code from the Pod status. The Job waits for a terminating
Pod to stop before it starts a replacement. A new Pod can take over a Lease when the prior
holder has ended or is absent from the API. Each new Pod checks the holder even after the Lease
term expires. Let Kubernetes stop the holder normally. A force deletion can remove the Pod
while its process still runs.

If the Lease still blocks recovery:

1. Save the failed Job and the `ihv-s3-to-cephfs-lock` Lease before changing either resource.
2. Confirm that the owner Job is terminal and the holder Pod is absent. Confirm that no mirror
   Job or `app=ihv-s3-to-cephfs-mirror` Pod is active.
3. Use JSON Patch tests for the captured Lease UID, resource version, and holder. Clear only
   `spec.holderIdentity` after all three tests pass. Stop if any identity or writer check
   fails.
4. Start one retry from the current native CronJob template. Retain its CronJob owner reference
   so success can update the CronJob status.
5. Require Job success and normal Lease release before declaring recovery. Verify the fresh
   CronJob success time and the current failure alert.

A recovery backup directory must sit outside both mirrored prefixes. Use separate
subdirectories for each Pod attempt and transfer phase. Retain replaced files there until the
recovery evidence supports their cleanup. If uploads continue, capture a finite source key list
before each verification phase. Require the complete matched key set to equal that list. Keep
later arrivals outside that receipt. Fail on source omissions or I/O errors. One-way size
checks prove source presence and sizes, not bytewise equality. The
[October 15 recovery](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/s3-mirror-recovery-2026-10-15/README.md)
records these guards and the native execution evidence.

## macOS LaunchAgents (`storage/macos/`)

The LaunchAgents of the Mac Studio: the S3 and CephFS mounts, the nightly upload, media
landing, the Nextcloud push, the bisync, the checksum audit, the archive parity job, the
ChirpStack backups, the watchdog, and the Nextcloud temporary-file audit. A test keeps this
table equal to the files in the folder.

| File                                                | Purpose                                                                                                                                         |
| --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `install.sh`                                        | Canonical CLI for all agent modes. Selects agents, loads settings, and invokes installation owners                                              |
| `install_env_scaffolds.sh`                          | Sourced by `install.sh` to create the mode-specific credential/configuration scaffold                                                           |
| `install_macos_support.sh`                          | Direct owner for prerequisite checks, copied payloads, launchd rendering, filesystem setup, and agent loading                                   |
| `install_macos_summary.sh`                          | Direct owner for the mode-specific post-install operator guidance                                                                               |
| `com.ihv.s3-mountpoint.plist.tpl`                   | Root LaunchDaemon that restores and health-checks `/Volumes/ihv-s3` after reboot, sleep, or `/Volumes` cleanup                                  |
| `com.ihv.s3-mount.plist.tpl`                        | Mounts `s3://ihv-cenic` at `/Volumes/ihv-s3` on login                                                                                           |
| `com.ihv.cephfs-mount.plist.tpl`                    | Mounts CephFS WebDAV at `~/mnt/ihv-cephfs` on login                                                                                             |
| `com.ihv.nightly-upload.plist.tpl`                  | Backs up `/Volumes/ihv-studio-ext/IHV-UPLOAD` to `s3://ihv-cenic/IHV_UPLOAD/` nightly                                                           |
| `com.ihv.media-landing.plist.tpl`                   | Copies each new `IHV-UPLOAD` file to `s3://ihv-cenic/IHV_UPLOAD/` every 5 minutes                                                               |
| `com.ihv.nextcloud-push.plist.tpl`                  | Pushes the trees one way to the Nextcloud shares every 10 minutes, and holds what the Mac removes                                               |
| `com.ihv.ihv-upload-bisync.plist.tpl`               | Runs the `IHV-UPLOAD` bisync wrapper every 15 minutes                                                                                           |
| `com.ihv.checksum-audit.plist.tpl`                  | Runs the read-only checksum audit on Sunday at 04:00 local time                                                                                 |
| `com.ihv.archive-parity.plist.tpl`                  | Runs the archive parity job on Wednesday at 05:00 local time                                                                                    |
| `com.ihv.chirpstack-archive-backup.plist.tpl`       | Backs up the ChirpStack archive database daily at 01:00 local time                                                                              |
| `com.ihv.chirpstack-core-backup.plist.tpl`          | Backs up the ChirpStack core database daily at 01:10 local time                                                                                 |
| `com.ihv.chirpstack-service-state-backup.plist.tpl` | Backs up the ChirpStack Redis and MQTT state daily at 01:20 local time                                                                          |
| `com.ihv.chirpstack-archive-watchdog.plist`         | Runs the Mac Studio watchdog every minute. `deploy_mac_watchdog.sh` installs it, not `install.sh`                                               |
| `com.ihv.nextcloud-temp-audit.plist`                | Runs the Nextcloud temporary-file audit every 5 minutes. `deploy_mac_watchdog.sh` installs it with `run-mac-watchdog.sh` as its runner          |
| `ensure-s3-mountpoint.sh`                           | Creates the mountpoint and restarts the user agent when the mount is absent or unhealthy                                                        |
| `s3_mount_health.sh`                                | Bounded local `df` probe for stale, zero-capacity, or `Device not configured` FUSE mounts                                                       |
| `run-s3-mount.sh`                                   | Called by the s3-mount LaunchAgent                                                                                                              |
| `run-cephfs-mount.sh`                               | Called by the cephfs-mount LaunchAgent                                                                                                          |
| `run-nightly-upload.sh`                             | Called by the nightly-upload LaunchAgent. Runs pre-upload reconcile, then `upload_ihv_data.sh`                                                  |
| `run-ihv-upload-bisync.sh`                          | Backup-Mac-only two-way `IHV-UPLOAD` sync between the external staging volume and NVMe                                                          |
| `run-media-landing.sh`                              | Called by the media-landing LaunchAgent. Runs `storage.scripts.landing.media_landing`                                                           |
| `run-nextcloud-push.sh`                             | Called by the nextcloud-push LaunchAgent. Runs `storage.scripts.landing.nextcloud_push`                                                         |
| `run-checksum-audit.sh`                             | Called by the checksum-audit LaunchAgent. Runs `upload_ihv_data.sh` in audit mode and writes its state file                                     |
| `run-duplicate-removal.sh`                          | Removes the copies of an approved duplicate plan from the Mac drives and writes the removal ledger. We run it by hand                           |
| `run-archive-parity.sh`                             | Called by the archive-parity LaunchAgent. Runs `storage.scripts.archive_parity.archive_parity`                                                  |
| `run-chirpstack-database-backup.sh`                 | Dumps one ChirpStack database, `archive` or `core`, to encrypted local and West copies                                                          |
| `run-chirpstack-service-state-backup.sh`            | Copies Redis and both MQTT persistence files to encrypted backups without stopping the services                                                 |
| `run-mac-watchdog.sh`                               | Called by the watchdog and Nextcloud audit LaunchAgents. Starts a new agent log each month, then runs the agent module from the deployed bundle |
| `deploy_mac_watchdog.sh`                            | Deploys the watchdog over SSH: the bundle, the runner, the environment file, and the LaunchAgent                                                |
| `write-chirpstack-backup-state.py`                  | Writes the state receipt of one ChirpStack backup run. The watchdog and local retention read it                                                 |
| `prune-chirpstack-local-backups.py`                 | Keeps seven UTC days of encrypted Mac backups after a complete daily set                                                                        |
| `prune-chirpstack-west-s3.py`                       | Keeps 90 UTC days of ChirpStack ciphertext and every S3 object version in West                                                                  |
| `mirror_backup_volume.sh`                           | Copies new NVMe content onto the archive drive and never deletes                                                                                |
| `mirror.sh`                                         | Copies one folder into another with rsync. It never deletes, and keeps each overwritten file in `~/.rsync-backups`                              |
| `volume_guards.sh`                                  | Shared `diskutil` identity check both destructive volume workflows source before touching a disk                                                |
| `payloads/<agent>.list`                             | Repository files that one agent payload imports from its installed copy. The installer copies each list                                         |

The `run-*.sh` wrappers document their `launchctl` entrypoints, env-file contract, and failure
modes inline. We can therefore debug LaunchAgent issues from the script headers without chasing
the installed plist templates first.

The Mac Studio clone `/Users/ihv/ihv` stays on `main`, and we run `install.sh` from it. After
each push to `main` we fast-forward it with
`ssh ihv-mac-studio 'cd ~/ihv && git fetch -q origin && git merge --ff-only origin/main'`. The
agents run from their installed copies, so this update changes no running code.

The nightly uploader, the `IHV-UPLOAD` bisync agent, and the media-landing agent share one
installed `storage.scripts.locks.local_operation_lock` runtime. The nightly and bisync wrappers
expose the installed payload root through `PYTHONPATH` and invoke that package owner directly.
The landing job holds the same lock in its own process with `hold_lock`. The lists of these
three agents in `payloads/` name the lock and its `common.values.time_helpers` dependency, so
lock metadata keeps explicit `+00:00` timestamps even when only the bisync agent is installed.
`macos_install_source_list` copies a list with each file at its repository path and fails when
a file does not arrive. `tests/storage/macos/test_payload_source_lists.py` keeps each list
closed under imports, so a new import must also go into the list.

### Keep the external and NVMe `IHV-UPLOAD` folders synchronized

On the backup Mac only, install the dedicated bidirectional agent after we confirm the external
staging tree:

```bash
storage/macos/install.sh --only-upload-bisync
INITIALIZE=1 ~/Library/Scripts/ihv/run-ihv-upload-bisync.sh
```

Initialization makes the NVMe `IHV-UPLOAD` tree match the external staging tree and retains any
displaced NVMe-only or changed files under
`/Volumes/ihv-studio-ext/IHV-UPLOAD-BISYNC-QUARANTINE/`. After that one-time baseline, the
LaunchAgent runs every 15 minutes. One-sided creates, edits, and deletions propagate in either
direction. Normal runs track content-identical moves. The other volume then renames the
corresponding path instead of deleting and recopying the file. If the same non-identical file
changes on both volumes between runs, the external version wins. The external quarantine keeps
the NVMe version.

bisync does not destroy a file. A delete or a replacement on one volume moves the old copy on
the other volume into a hold on that volume. The holds are
`/Volumes/ihv-studio-ext/IHV-UPLOAD-HOLD/bisync/<run_stamp>/` and
`/Volumes/ihv-cenic-nvme/IHV-UPLOAD-HOLD/bisync/<run_stamp>/`. `<run_stamp>` is the UTC start
time of the run. Each held file keeps its path relative to `IHV-UPLOAD`. The holds sit beside
`IHV-UPLOAD`, outside both synced trees, so bisync never lists them. The wrapper uses rclone
`--backup-dir1` and `--backup-dir2`. rclone makes a dated folder only when a run holds a file.

A file that is missing on one volume is not by itself a reason to hide the other copy. After
each normal run, `storage.scripts.removals.bisync_hold_guard` reads the two holds of the run.
It keeps a held file in three cases. The tree of its volume still has the path, so the file was
replaced. The removal ledger names the path. Or a pre-upload reconcile report of the last three
days moved the archive copy, and its destination has a file of the same size. The guard moves
each other held file back to its path in the tree, and the next run copies it to the other
volume again. It never writes over a file, and it decides every held file before it moves one.
It reads and moves through rclone, because launchd gives the removable-volume grant to rclone
only. It writes `~/Library/Application Support/IHV/upload-bisync-state.json`. The watchdog
check `upload-bisync` reads that file. It fails after a failed bisync run, such as a stop at
the delete limit, and when the guard could not finish. It also fails when no run finished for a
day, and for six hours after the guard puts a file back.

The bisync wrapper preserves symbolic links on both local volumes with rclone `--links`. This
includes app-bundle links, directory links, and links with missing targets. Conflict scans and
quarantine moves use the same option. The wrapper does not follow link targets.

An existing bisync baseline can adopt link tracking during a normal run. Do not use
`INITIALIZE=1` to apply this update. The next normal run copies links that earlier runs
skipped. The 30-minute file age rule also applies to links.

The agent stops a run that would delete more than 1 percent of the files of either tree
(`IHV_UPLOAD_BISYNC_MAX_DELETE=1` by default). rclone bisync reads `--max-delete` as a percent,
not as a count. With about 508,000 files, 1 percent is about 5,000 deletes, and 10 percent was
about 50,000. A test with rclone v1.76.0 let 15 of 200 deletes through at 10 and stopped 25
of 200. Since September 21 a nightly reconcile has moved at most 14 files out of the tree. The
agent uses rclone recovery state under `/Volumes/ihv-studio-ext/.ihv-upload-bisync-state/`.
Rclone evaluates the deletion threshold before it matches renames. A move affecting more than
the configured percentage therefore still stops for operator review.

The optional final history-list comparison stays off. It takes hours at this tree scale, while
a direct comparison takes seconds. Set `IHV_UPLOAD_BISYNC_CHECK_SYNC=true` for an explicitly
supervised run. Pre-transfer listing, volume, empty-tree, max-delete, locking,
resilient-recovery, and conflict safeguards remain in force.

A later run handles files modified within the last 30 minutes. An active camera copy is
therefore never stable input. Set `IHV_UPLOAD_BISYNC_MIN_AGE` to another rclone duration only
when the intake process has a different proven settling interval.

macOS removable-volume approval is executable-scoped for this background job. Confirm the
installed rclone binary is readable and executable, normally mode `0755`. Then enable
removable-volume access for that exact binary under **Privacy & Security**. The scheduled
wrapper deliberately creates and inspects its external support paths. It inventories conflicts
and moves quarantine files through rclone as well. A denied or failed operation exits nonzero
instead of printing a false completion.

The wrappers are installed-only runtime payloads. Rerun the canonical installer after we change
them. It then refreshes their adjacent helpers and package files under `~/Library/Scripts/ihv`.
They do not fall back to a repository checkout. For a manual S3 mount or upload from a
checkout, use `storage/scripts/s3_mount/mount_s3_local.sh` or
`storage/scripts/nightly_upload/upload_ihv_data.sh` directly.

### Land new media in S3 within minutes

The nightly upload copies `IHV-UPLOAD` once a day. On the backup Mac, a separate agent copies
each new file to the same S3 key within minutes. A new capture then never depends on a two-way
sync folder for a day. Install the nightly payload first, because the agent uses its venv and
credentials:

```bash
storage/macos/install.sh --only-nightly
storage/macos/install.sh --only-media-landing
```

`com.ihv.media-landing` runs `storage.scripts.landing.media_landing` every 5 minutes. New media
reaches the NVMe `IHV-UPLOAD` tree first, and bisync copies it to the external tree later. The
job walks the NVMe tree on each run and the external tree once an hour. It applies the nightly
raw filters, and a test keeps the two filter lists equal.

A file lands when two conditions are true. Its path, size, and modification time are not in the
ledger at `~/Library/Application Support/IHV/media-landing.sqlite`. Its inode change time is at
least 5 minutes old. A card copy keeps the camera's modification and birth times, so only the
change time shows when a file arrived. The ledger also finds a folder moved in from the same
volume, because its files keep their old change times.

The first walk of the external tree seeds the ledger. The nightly uploads that tree, so the
walk records, without a copy, each file whose change time is before the start of the last
successful nightly run. That walk fails when the nightly state is not `ok` or a folder cannot
be read. The NVMe tree never seeds, because the nightly does not read it. It waits for the
external seed, and then it lands each file version that the ledger does not have. A copy that
bisync made to the other tree has the same path, size, and modification time, so it lands only
once.

The job copies with `rclone copy --files-from-raw --no-traverse` and the nightly's S3 settings.
The nightly then finds each landed object current and does not send it again. The job never
moves or deletes a file or an S3 object. It holds the local media-tree lock only while it walks
and selects, so a long upload does not block bisync or the nightly. When one of them holds the
lock for more than 60 seconds, the run skips and records the holder. It does not take the S3
inventory lock, because it only adds objects and versions.

Each run writes `~/Library/Application Support/IHV/media-landing-state.json`. The file has the
status (`ok`, `skipped`, or `failing`), the reason, the counts, the start of the last
successful run, and the time of the last complete walk of each tree. A settled file lands in
the run that finds it, so the age of the last success limits how long new media waits. A
missing volume or an unreadable folder fails the run, and the files that the job could read
still land.

`storage/scripts/landing/run_state.py` builds the status, the reason, and the run times of this
file and of the Nextcloud push state file below. It writes each file with owner-only access.

The Mac Studio archive watchdog reads this file as the `media-landing` check. One failing run,
an unknown status, no successful run, or no complete tree walk fails the check. It also fails
when the last success is more than 60 minutes old or the stalest tree walk is more than 3 hours
old. While the nightly upload holds the lock, both limits extend to the nightly's own 36-hour
deadline, and the `nightly-upload` check covers a nightly that runs longer. While the weekly
checksum audit runs with a live process inside its own run deadline, both limits get 2 more
hours, because its reads slow the walk of the external disk. The `checksum-audit` check covers
an audit that stalls. `IHV_MEDIA_LANDING_MAX_AGE_SECONDS`,
`IHV_MEDIA_LANDING_WALK_MAX_AGE_SECONDS`, and `IHV_MEDIA_LANDING_AUDIT_GRACE_SECONDS` set the
limits and the grace.

### Push the trees one way to Nextcloud

The Nextcloud desktop client synced the external `IHV` tree and the NVMe `IHV-UPLOAD` tree in
two directions. So a change on the server could delete or replace a Mac Studio file. The push
agent replaces the client. It only reads the local trees, so no server change can reach a Mac
Studio file. It needs the nightly payload and a Nextcloud app password:

```bash
# ~/.config/ihv/nextcloud-push.env, mode 600:
#   NEXTCLOUD_URL=https://nextcloud.nrp-nautilus.io/remote.php/dav/files/<user>
#   NEXTCLOUD_USER=<user>
#   NEXTCLOUD_APP_PASSWORD=<app password>
storage/macos/install.sh --only-nextcloud-push
```

`com.ihv.nextcloud-push` runs `storage.scripts.landing.nextcloud_push` every 10 minutes. Each
run copies the file versions that media landing put in S3 since the last push to the
`IHV-UPLOAD` share. The push reads them from the landing ledger, so new media reaches Nextcloud
a few minutes after it reaches S3. `storage/scripts/landing/landing_ledger.py` owns the ledger
tables, so landing writes and the push reads one record format. The push opens the ledger
read-only. A server file that the push replaces goes to the holding folder below. The first run
only sets the push mark, because the first sync of the share covers the files that landed
before it. A missing or unmounted tree keeps its landed files for a later run.

Once a day, the job runs `rclone sync` for each share. The `IHV-UPLOAD` share gets a read-only
union of the NVMe and external `IHV-UPLOAD` trees, so a file in either tree reaches the server.
The `IHV` share gets the external `IHV` tree. The sync uses the bisync excludes. It moves each
server file that the Mac no longer has, and the old version of each file that it replaces, into
`IHV-PUSH-HOLD/<share>/<run stamp>/` on the server. It never deletes a server file. A missing
or unmounted tree stops its share before rclone runs. A sync stops after it holds
`NEXTCLOUD_PUSH_MAX_MOVES` files (default 2,000), and then its share waits until we run
`run-nextcloud-push.sh --sync-now` by hand. So a lost or replaced drive cannot empty a share. A
file that the Mac moved keeps its name, size, and time, and `--track-renames` renames it on the
server. A rename uploads and holds nothing and does not count toward the cap, so a move of any
size finishes in one sync. The state counts renames as `renamed`. A failed sync tries again one
hour later. Each further failure doubles the wait, up to one day, and the state stays `failing`
until a sync passes.

`--track-renames` works only inside one share, because each share syncs alone. So before the
syncs, the job moves each file that the Mac moved from one share to another, such as a sort
from `IHV-UPLOAD` to `IHV`. It does this move on the server. It walks the local trees, which
takes about 8 minutes. Then it compares them with the files that each share had at its last
sync. A move needs the same name, size, and time. It also needs one candidate on each side.

For each pair of folders, one `rclone move --ignore-existing` command moves the files on the
server. So a move never replaces a server file. A file that does not move stays for the syncs.
They upload it and hold its old copy. The state's `share_moves` gives the planned count, the
moved count, and the first error of the last pass. A failed pass fails no run. On December 24,
2026, a sort moved 188 GB of video from `IHV-UPLOAD` to `IHV` before this pass existed. The
upload ran for 15 hours.

Nextcloud joins the chunks of a large upload after the last chunk arrives. rclone waits for
that request. For a file of 10 GB or more, the join takes more than 5 minutes, the rclone
default. rclone then sent the join again and got `423 Locked`, because the server still worked.
Then it uploaded the whole file again. So each rclone command of the job has a 3-hour timeout.

The landed-file copy and the server moves read a list of files. rclone refuses a filter flag
next to `--files-from-raw`, so these commands leave the excluded names out of the list, and
only the syncs take `--exclude`. A test runs both commands with the real rclone. From 01:08 UTC
on December 25, 2026, each run failed, because both commands also had `--exclude`.

rclone writes the log of each command at debug level, because only that level shows low-level
retries. The job keeps the compressed log of a failed command in
`~/Library/Logs/ihv/nextcloud-push-rclone/` and names it in the error. The folder keeps the
newest 20 logs. The error lines of the log also go to `nextcloud-push.log`.

A held file that no earlier sync or push saw on the Mac is a server-only file. The job records
the paths that the Mac has after each sync in
`~/Library/Application Support/IHV/nextcloud-push.sqlite`. The state file
`~/Library/Application Support/IHV/nextcloud-push-state.json` lists the server-only files of
the last sync of each share. After a failed sync, the next sync adds to that list, because the
failed one may have held files that later syncs cannot see. A path counts once, because a sync
with IO errors holds nothing, and its retry lists the same files again.

The database also keeps the size and the modification time of each path, as the last sync or
landing push saw it on the Mac. After a sync that replaced server files, the job lists the held
old versions with `rclone lsjson`. A held version with another size, or a time more than one
second away, is a server version that the Mac never had. The state lists these paths as
`server_replaced`. When the listing fails, every replaced path counts.

The job refuses to run while the Nextcloud client runs, and it checks again before each sync.
The client would see each held file as a server delete and remove its local copy. An error from
the check counts as a running client. To review a sync without a change, run the wrapper with
`--dry-run --sync-now --report-dir DIR`. A dry run ignores the client, changes nothing, writes
no state or database, and keeps the rclone `--combined` report of each share in `DIR`.

The Mac Studio archive watchdog reads the state file as the `nextcloud-push` check. A failing
run, an unknown status, or no successful run fails the check. So a running client fails it
within 10 minutes. It also fails when the last success is more than 60 minutes old, or when a
share has no sync, has not synced for 36 hours, or waits at the move cap. A sync that held
server-only files, or replaced versions that the Mac never had, keeps the check failing until
the next sync of that share. So each batch gives one alert.

A daily sync that uploads much new media can run for hours. The job writes no new success until
the run ends. So while a run works, the state names its process, start, and phase in `running`.
The end of the run removes it. A live process and a run younger than 12 hours stand in for a
recent success. Then the check passes and gives the run's age and phase. A run older than 12
hours fails the check, so an upload that loops still alerts.

A `running` record whose process ended counts for nothing. Three variables set the limits:
`IHV_NEXTCLOUD_PUSH_MAX_AGE_SECONDS`, `IHV_NEXTCLOUD_PUSH_SYNC_MAX_AGE_SECONDS`, and
`IHV_NEXTCLOUD_PUSH_RUN_MAX_AGE_SECONDS`.

### Install only the local S3 mount

```bash
cd /path/to/ihv-repo
storage/macos/install.sh --only-s3-mount --install-rclone
# Edit ~/.config/ihv/upload.env with S3 credentials
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
```

`storage/macos/install.sh --only-s3-mount --install-rclone` is the canonical field-machine
entrypoint when the Mac only needs the Finder-visible S3 mount. It provisions `/Volumes/ihv-s3`
for the LaunchAgent. It installs the root `com.ihv.s3-mountpoint` LaunchDaemon to recreate that
mountpoint after restarts or sleep. It may ask for `sudo` once to install that daemon under
`/Library`. It installs `rclone` with the official upstream installer when `rclone` is absent.

The mounted bucket defaults to rclone `--vfs-cache-mode full` with a 20G cache. Finder, `cp`,
and cloud-file-provider sources can therefore complete read/write flows before rclone uploads
objects to S3. Override `RCLONE_VFS_CACHE_MODE` or `RCLONE_VFS_CACHE_MAX_SIZE` in
`~/.config/ihv/upload.env` only when the field machine needs a different cache policy.

The S3 mount uses two launchd jobs:

- `com.ihv.s3-mountpoint` runs as root at boot and every minute to keep `/Volumes/ihv-s3`
  present and owned by the logged-in user. It starts `com.ihv.s3-mount` whenever the filesystem
  is absent. A bounded `df -kP` probe can report `Device not configured`, zero capacity,
  invalid capacity, or a timeout while `mount` still lists the path. The daemon then stops
  `com.ihv.s3-mount`, force-unmounts the stale FUSE path, and starts the user agent again.
- `com.ihv.s3-mount` runs as the user and owns the `rclone mount` process. It starts at login
  and restarts after non-zero exits. launchd keeps it alive when macOS reports network
  availability. The root health probe handles mounts whose rclone process remains alive after a
  network failure.

If the volume disappears, rerun the S3 installer once and then restart the user agent:

```bash
storage/macos/install.sh --only-s3-mount --install-rclone
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
```

The installer preserves an existing `~/.config/ihv/upload.env`. If we later add the CephFS
mount with `storage/macos/install.sh --only-cephfs-mount --install-rclone`, we must add the
`WEBDAV_URL`, `WEBDAV_USER`, and `WEBDAV_PASS` keys to the existing env file by hand. When the
env file already exists, the installer reports that it retained the configuration and omits the
fresh-setup `Next steps` block. It only prints those credential-edit instructions after
creating a new scaffold.

### Install only the local CephFS mount

```bash
cd /path/to/ihv-repo
storage/macos/install.sh --only-cephfs-mount --install-rclone
# Edit ~/.config/ihv/upload.env with WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS
launchctl kickstart -k gui/$(id -u)/com.ihv.cephfs-mount
```

`storage/macos/install.sh --only-cephfs-mount --install-rclone` is the canonical entrypoint
when the Mac only needs the CephFS WebDAV mount. It provisions `~/mnt/ihv-cephfs` by default,
installs only `com.ihv.cephfs-mount`, and does not install the S3 mount or nightly upload
agents.

The installer preserves an existing `~/.config/ihv/upload.env`. If we later add the S3 mount
with `storage/macos/install.sh --only-s3-mount --install-rclone`, we must add the S3 keys to
the existing env file by hand.

### Install all three macOS agents

```bash
cd /path/to/ihv-repo
storage/macos/install.sh
# Edit ~/.config/ihv/upload.env with WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS, S3 credentials
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
launchctl kickstart -k gui/$(id -u)/com.ihv.cephfs-mount
launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
```

Use the full installer when the same Mac also needs the CephFS WebDAV mount and nightly
local-volume backup agent.

### Install only the nightly upload agent

Use this path on backup Macs that do not have macFUSE and should not install Finder-visible S3
or CephFS mounts:

```bash
cd /path/to/ihv-repo
storage/macos/install.sh --only-nightly --install-rclone
```

This installs only `com.ihv.nightly-upload`, `run-nightly-upload.sh`, `upload_ihv_data.sh`, the
required `storage.scripts` package modules, and the shared `common.s3.cli`, `common.s3.uri`,
`common.s3.object_metadata`, `common.io.json_helpers`, and `common.values.time_helpers` owners.
The launcher invokes the package reconcile and nightly-state entrypoints directly. Report
retrieval, processed-unsorted reconciliation, sorted-prefix alignment, and watchdog state
therefore keep their explicit module dependencies. It creates `~/.config/ihv/upload.env` if
missing, but does not overwrite an existing env file. The same mode also loads the
`com.ihv.checksum-audit` and `com.ihv.archive-parity` agents.

Prerequisites:

- `rclone` (auto-installed when using `--install-rclone`. Otherwise see
  <https://rclone.org/downloads/>)
- `awscli` (`brew install awscli`)
- `python3` (`brew install python`)
- `macFUSE` for the S3/CephFS mount agents only (`brew install --cask macfuse`. May require
  reboot)
- CephFS WebDAV server deployed for the CephFS mount agent (`storage/k8s/cephfs-webdav.yaml`)

---

## Windows drive-letter mounts (`storage/windows/`)

Windows machines can mount the same storage targets as drive letters with PowerShell, `rclone`,
and WinFsp. See [windows/README.md](windows/README.md) for the full setup.

```powershell
winget install Rclone.Rclone
winget install WinFsp.WinFsp

$env:AWS_ACCESS_KEY_ID = "..."
$env:AWS_SECRET_ACCESS_KEY = "..."
$env:S3_ENDPOINT_URL = "https://s3-west.nrp-nautilus.io"
.\storage\windows\mount_s3_bucket.ps1 -DriveLetter S:

$env:WEBDAV_URL = "https://cephfs-ihv-cenic.nrp-nautilus.io"
$env:WEBDAV_USER = "..."
$env:WEBDAV_PASS = "..."
.\storage\windows\mount_cephfs_pvc.ps1 -DriveLetter Z:
```

`mount_s3_bucket.ps1` defaults to mounting `s3://ihv-cenic` at `S:`. The CephFS script mounts
the WebDAV endpoint for the `ihv-data-cephfs-west-v1` PVC at `Z:` and labels the drive
`ihv-cephfs`. Both scripts run foreground `rclone mount` processes. Keep the PowerShell window
open until we unmount the drive.

## Shared S3 helpers

`common.s3.cli`, `common.s3.uri`, and `common.s3.object_metadata` own the shared S3 boundary.
That boundary covers canonical AWS CLI command/JSON/paginated raw-listing transport, S3 URI
classification/construction/parsing, ETag normalization, and Finder/repository-placeholder
filtering. Map ingestion, GIS, the sorter, and storage reconciliation share it. Raw listing
does not hide placeholders. Each workflow applies the shared metadata predicate at its own
inventory boundary. Callers with bounded AWS runtime policy can pass global CLI options without
restoring local pagination or URI rendering.

### Manual NO_GPS backlog

Sets without usable GPS can wait for manual sorting under
`IHV_UPLOAD/_unsorted/NO_GPS/YYYY-MM-DD/source/`. Each set keeps its media and sidecars
together. Automatic intake excludes this backlog. Verified move reports retain the original
source identity. Before nightly upload, backup reconciliation uses those reports to move local
files into the same NO_GPS paths. Deferred sets remain unsorted when measuring completion.
