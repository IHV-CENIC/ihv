# storage/

All field-data storage resources for the IHV project: S3, CephFS, WebDAV, Kubernetes sync jobs,
and macOS integration. For project-level orientation see the root [README.md](../README.md).

## Directory layout

```text
storage/
  k8s/        — Kubernetes manifests (PVCs, WebDAV server, CronJobs, helper pods)
  scripts/    — Shell/Python helpers for S3 and CephFS operations
  macos/      — macOS LaunchAgent files and the one-time install script
  windows/    — Windows PowerShell drive-letter mount helpers
```

## Historical migration docs

- [local-s3-cephfs-migration-plan.md](local-s3-cephfs-migration-plan.md) records the completed
  retirement of the old Nextcloud-backed mirror flow in favor of the current direct
  `local → S3 → CephFS` path.
- [local-s3-cephfs-cutover-runbook.md](local-s3-cephfs-cutover-runbook.md) keeps the operator
  checklist that was used to validate the live cutover and retire the legacy cluster assets.

---

## Canonical sorted-media backup

```text
Field machine (macOS)
  └── /Volumes/ihv-studio-ext/
        ├── IHV-UPLOAD/ ── nightly rclone copy ──> s3://ihv-cenic/IHV_UPLOAD/
        │     └── _unsorted/
        └── IHV/SORTED/ ── nightly rclone copy ──> s3://ihv-cenic/IHV/SORTED/
                                                    ↓ nightly rclone sync of IHV_UPLOAD/ (02:00 UTC)
  CephFS PVC (ihv-data-cephfs, 5 TiB, RWX)
        ↓  JupyterHub shared read-only mount
  /home/shared/ihv-data/IHV_UPLOAD
```

The staged backup source is `/Volumes/ihv-studio-ext/IHV-UPLOAD` on the external
`ihv-studio-ext` volume. `upload_ihv_data.sh` verifies the mounted volume root on macOS before
copying to S3 even when `LOCAL_DIR` points at a subdirectory within that volume. The device
identifier check is opt-in via `EXPECTED_VOLUME_DEVICE`; the default guard is the mounted
volume name unless `SKIP_VOLUME_CHECK=1` is set. When `S3_PREFIX` is unset or blank, the script
preserves the raw-intake destination prefix and writes into `s3://ihv-cenic/IHV_UPLOAD/`. It
copies the sibling `IHV/SORTED/` tree separately to `s3://ihv-cenic/IHV/SORTED/`. That tree
retains its existing `BLOCKS/` child verbatim, so ordinary canonical media is read from
`IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`. Reviewed non-block collections live in the
sibling `IHV/SORTED/OFFICE/` and `IHV/SORTED/CREEK/` directories. The cluster-side
`ihv-s3-to-cephfs-nightly` CronJob mirrors the intake `IHV_UPLOAD/` prefix into
`/home/shared/ihv-data/IHV_UPLOAD/` on CephFS instead of walking the entire bucket.

> **Rollout gate:** This is a prepared, not-yet-deployed migration. Before deploying the backup
> payload, rename or move the verified local sorted tree to `IHV/SORTED`, ensure the legacy
> sorted directory is absent, and set `SORTED_LOCAL_DIR` only if that location differs. The
> uploader fails before either sync if those conditions are not met, preventing a partial split
> of raw and canonical media.

---

## Kubernetes manifests (`storage/k8s/`)

| File                                     | Purpose                                                    |
| ---------------------------------------- | ---------------------------------------------------------- |
| `ihv-data-cephfs-pvc.yaml`               | 10 TiB RWX CephFS PVC (`ihv-data-cephfs`)                  |
| `cephfs-webdav.yaml`                     | rclone WebDAV server exposing the PVC over HTTPS           |
| `cephfs-webdav-credentials.yaml.example` | Credential secret scaffold (copy → fill → apply)           |
| `s3-to-cephfs-cronjob.yaml`              | Nightly S3 → CephFS sync, Lease lock, and free-space alert |
| `seed-ihv-data-cephfs-from-s3.job.yaml`  | One-time full-bucket S3 → CephFS seed Job                  |
| `check-s3-mirror.job.yaml`               | Small S3 read probe Job for validating the mirrored prefix |
| `notebook-cephfs-pvc.yaml`               | 100 GiB CephFS PVC for JupyterHub notebooks                |
| `notebook-cephfs-transfer-pod.yaml`      | Helper pod that mounts notebook PVC at `/pvc`              |
| `storage-copy-pod.yaml`                  | Ephemeral pod for ad-hoc data copies between PVCs          |

### One-time cluster setup

```bash
# 1. Create the field-data PVC
kubectl -n ihv-cenic apply -f storage/k8s/ihv-data-cephfs-pvc.yaml

# 2. Create the WebDAV credentials secret
cp storage/k8s/cephfs-webdav-credentials.yaml.example storage/k8s/cephfs-webdav-credentials.yaml
#    Edit: fill in base64-encoded WEBDAV_USER and WEBDAV_PASS
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav-credentials.yaml

# 3. Deploy the WebDAV server
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav.yaml

# 4. Deploy the nightly sync CronJob
kubectl -n ihv-cenic apply -f storage/k8s/s3-to-cephfs-cronjob.yaml
```

The same manifest also installs `ihv-cephfs-free-space-health`, an hourly check that mounts
`ihv-data-cephfs` read-only and sends the configured failure alert when available space drops
below 500 GB. Both storage CronJobs avoid `pas.hart2.net.internet2.edu`, where the health pod
and unrelated workloads were observed remaining in `ContainerCreating` until their deadline.

---

## Scripts (`storage/scripts/`)

### S3 local mount

Mount (or unmount) an S3 bucket as a local directory using rclone.

```bash
export S3_BUCKET=ihv-cenic
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
# Optional: export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Mount import + export prefixes
./storage/scripts/mount_s3_local.sh --mode import-export

# Mount entire bucket root
./storage/scripts/mount_s3_local.sh --mode root

# Unmount
./storage/scripts/unmount_s3_local.sh /Volumes/ihv-s3
```

On macOS these S3 mounts now default to `/Volumes/ihv-s3` so Finder treats them like normal
volumes. The first mount may prompt for `sudo` once so the script can provision the mountpoint
directory under `/Volumes`; Linux keeps the existing `~/mnt/<bucket>` default. Use
`open /Volumes/ihv-s3` (or the path printed by the script) to jump to the mounted bucket. The
macOS mount accepts Finder/`cp` metadata writes so normal drag-and-drop copies report success.
Those copies may create AppleDouble `._*` metadata sidecars in S3; the backup, CephFS-sync, and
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
`mount_s3_rclone_runtime.sh`; its one command builder owns shared cache, macOS metadata,
daemon, and error-reporting flags. Root and import/export path, cache, read-only, and
volume-label policy live in `mount_s3_rclone_modes.sh`, which consumes that runtime directly.
The local CLI sources only the mode owner and uses the canonical `rclone` command on `PATH`,
matching the macOS installer and LaunchAgent; install or upgrade rclone before running it
instead of pointing the command at a private binary path.

### S3 bucket management

Keep the operator identities in the ignored repository-root `.env` as
`S3_READ_{USERNAME,ACCESS_KEY,SECRET_KEY}` and `S3_READWRITE_{USERNAME,ACCESS_KEY,SECRET_KEY}`.
Synchronize them into distinct runtime-only Secrets without sourcing the dotenv file:

```bash
./storage/scripts/sync_s3_access_secrets.sh
```

Read consumers use `s3-readonly-credentials`; writer workloads retain a write-capable Secret.
Neither credential belongs in a tracked manifest or end-user document.

```bash
# Create a new bucket
./storage/scripts/create_s3_bucket.sh <bucket-name>

# Copy between buckets (via K8s job)
./storage/scripts/copy_s3_bucket.sh <src> <dst>

# Set a public-read policy on the IHV/PUBLISHED/ prefix
./storage/scripts/set_public_read_policy.sh <bucket-name>
```

`set_public_read_policy.sh` defaults to `IHV/PUBLISHED/` and grants anonymous list/get only for
that prefix. Override `S3_PUBLIC_READ_PREFIX` only for another explicitly published
data-product boundary; the wrapper rejects empty, absolute, and parent-traversing prefixes.
Anonymous PUT and delete remain denied.

### Publish a COG for HTTP clients

Convert a georeferenced raster to a Cloud-Optimized GeoTIFF and upload it under the scoped
`IHV/PUBLISHED/COG/` prefix. The source may be a local raster or a public HTTP(S) raster:

```bash
export S3_BUCKET=ihv-cenic
export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
./storage/scripts/publish_cog.sh \
  /path/to/input.tif \
  IHV/PUBLISHED/COG/GIS/input.cog.tif
```

The script opens public HTTP(S) inputs through GDAL's `/vsicurl/` reader, so Ceph RGW's
`aws-chunked` transport encoding is handled as a range-readable raster rather than raster data.
It prints the resulting public URL. Register that URL as the dataset's `public_asset_uri` and
set the STAC media type to `image/tiff; application=geotiff; profile=cloud-optimized`.

### Field data backup (local volume to S3)

```bash
set -a && source ~/.config/ihv/upload.env && set +a
./storage/scripts/upload_ihv_data.sh
```

Backs up raw intake from `/Volumes/ihv-studio-ext/IHV-UPLOAD` to `s3://ihv-cenic/IHV_UPLOAD/`
and the required sibling local `IHV/SORTED` tree to `s3://ihv-cenic/IHV/SORTED/`. Set
`S3_PREFIX`, `SORTED_LOCAL_DIR`, or `SORTED_S3_PREFIX` only when intentionally changing those
destinations. The nightly wrapper forces `DELETE_REMOVED=0`, so it uses additive `rclone copy`
operations and never treats a missing local path as authority to delete an S3 object. The
shared uploader retains an explicit `DELETE_REMOVED=1` maintenance mode for supervised
reconciliation; that mode requires live bucket versioning, uses hash-based rename tracking, and
excludes the S3-owned `_dagster_artifacts/`, `_watch/`, and `_coordination/` namespaces from
comparison and deletion. The uploader skips transient hidden temp files that end in `.~*`,
local sync metadata files matching `.sync_*.db*`, macOS AppleDouble sidecars matching `._*`,
and exact Nextcloud desktop transfer parts matching
`*-chunking-<transfer-id>-<chunk-count>-<chunk-index>`. Those Nextcloud parts are never
uploaded as media and are not sorting-report inputs. The local external-to-NVMe bisync applies
the same exclusion, so it does not copy an in-progress Nextcloud transfer into the second
working tree.

Those metadata exclusions do not retroactively delete objects already written through the
Finder-visible S3 mount. After moving a folder in Finder, an apparently empty legacy prefix may
therefore remain visible because it contains only `.DS_Store` or `._*` keys. Audit the exact
prefix through the S3 API before removing it; bucket versioning makes that targeted cleanup
recoverable. The nightly uploader will not recreate those excluded metadata keys.

The installed nightly LaunchAgent runs `reconcile_backup_before_upload.py` before invoking
`upload_ihv_data.sh`. That pre-upload step uses rclone's direct `:s3:` backend, not a MacFUSE
mount, to fetch the latest `sorting-copy-report.json` from the Dagster report prefix. Any local
`_unsorted` file whose S3 source key was already moved or copied by review actions is moved to
the reported local `IHV/SORTED/BLOCKS/...` destination. Historical copies already in
`/Volumes/ihv-studio-ext/IHV-UPLOAD-QUARANTINE/` are drained into canonical storage during the
same pass, and byte-identical duplicates are removed only after comparison with that canonical
destination. A timestamped quarantine sibling is used only for unsafe report rows or differing
destination conflicts. If a sorted mismatch correction report is available at
`SORTED_MISMATCH_REPORT_URI` or the default stable report path, the same pre-upload step also
applies the existing sorted-folder prefix alignment locally with `rclone moveto`; sources whose
canonical destination already exists are quarantined instead of overwritten. This alignment is
rooted at the `IHV/SORTED/` parent, so corrections can move from `BLOCKS/` into sibling
`OFFICE/` or `CREEK/` destinations. The sorted mismatch report is optional during ordinary
nightly uploads because it is only produced when an approved direct S3 sorted-prefix correction
has been applied. Set `PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED=1` when that correction
path must be present; the nightly wrapper's `PREUPLOAD_RECONCILE_REQUIRED=1` requirement covers
the normal sorting-copy report. Set it to `0` only for an intentional maintenance bypass. The
`operator_sorted_mismatch_corrections_job` publishes its completed
`sorted-media-mismatch-apply-report.json` to that default stable report path after the
correction job finishes, allowing this direct S3 fetch without an S3 or CephFS FUSE mount. The
report is a cumulative successful-prefix ledger, so a later correction cannot drop an earlier
local quarantine instruction and allow that rejected prefix to return. Dagster-owned
`_COMBINED SET` and `_SPLIT SET` lineage markers are excluded from explicit delete-enabled
sorted-tree maintenance; the uploader therefore cannot erase a reviewed relationship written
directly to S3. For Ceph RGW endpoints, the direct rclone owner disables rclone's AWS-specific
response-integrity protection by default because Ceph does not return a checksum the AWS SDK
can validate; this prevents successful report reads from emitting a warning. Set
`RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS=true` only when the configured endpoint supports that
AWS response-checksum behavior.

The wrapper holds a macOS `caffeinate -m` assertion for its complete lifetime so the external
backup disk does not enter idle sleep during reconciliation or upload. It logs UTC start and
completion timestamps for the reconcile and upload stages; the reconcile CLI also timestamps
report-directory creation, report fetches, unsorted processing, sorted alignment, and audit
writes. Each wrapper transition is atomically published with owner-only permissions to
`~/Library/Application Support/IHV/nightly-upload-state.json` on the internal disk. The
existing minute-level Mac archive watchdog reads that state through the `nightly-upload` alert
identity: an active reconcile older than 15 minutes or an explicitly failed stage sends a
transition-aware email, and recovery sends the matching recovery email. Other active upload
stages retain a 36-hour ceiling because checksum-first processing of large field-media trees is
expected to run for hours. The watchdog reports overdue work but does not kill a process
blocked in kernel disk I/O, avoiding an orphaned writer that could overlap a later LaunchAgent
run.

Before reconciliation, the wrapper joins the token-specific lease queue below
`s3://ihv-cenic/IHV_UPLOAD/_coordination/media-inventory.lock.d/`. The sorted and unsorted
Dagster report jobs join the same queue before listing media and release their own candidate
after final artifact publication. The earliest live candidate by S3's server timestamp owns the
operation; unique keys avoid relying on conditional writes that Ceph RGW does not enforce. This
makes either side wait while the other is active instead of reporting a partially synchronized
S3 inventory. Candidate release binds the exact observed object-version identifier to the AWS
CLI option, including Ceph identifiers that begin with a hyphen, so a completed owner cannot
leave its lease behind through option misparsing. Candidate ordering and expiry both use the
repository's strict timezone-aware RFC 3339 parser, so timezone-less lease timestamps are never
interpreted as local time. The AWS CLI fallback shares endpoint-aware command construction and
captured text execution with `scripts.s3_cli`. The boto3 and CLI stores also share
candidate-key filtering, current-payload reads, missing-object filtering, and server-timestamp
enrichment; pagination, token/version handling, command failures, and operation-specific errors
remain with their backend owners. The default wait is six hours and the stale lease boundary is
36 hours. Queue settings, ordering, expiry, acquire/release, and the installed command remain
in `storage.scripts.s3_operation_lock`; reusable boto3/AWS CLI adapters and candidate metadata
live in `storage.scripts.s3_operation_lock_stores`, which both the Dagster image and installed
macOS payload include directly. Override the timing bounds together with
`IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS`, `IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS`, and
`IHV_MEDIA_OPERATION_LOCK_POLL_SECONDS` only for a measured runtime change. The production
Dagster launcher overrides only the lease to 13 hours, one hour beyond its 12-hour Job
deadline, so a hard-killed report cannot strand the Mac uploader behind the general 36-hour
boundary.

The nightly wrapper and the 15-minute external-to-NVMe bisync wrapper also enter the same
internal-disk advisory lock before touching `IHV-UPLOAD`. The lock descriptor survives the
wrapper's `exec` and is released by the kernel if the process exits or is killed, so either
operation waits instead of reading and rewriting the external tree concurrently. Configure its
path and timing only through `IHV_LOCAL_MEDIA_OPERATION_LOCK_FILE`,
`IHV_LOCAL_MEDIA_OPERATION_LOCK_WAIT_SECONDS`, and
`IHV_LOCAL_MEDIA_OPERATION_LOCK_POLL_SECONDS`.

Nextcloud temporary-file health is intentionally separate from sorting. The Mac archive
watchdog keeps a private `nextcloud-temp-audit.json` state file and performs a full local
`IHV-UPLOAD/_unsorted` scan at most every six hours. An exact temporary chunk older than 24
hours is first an aged candidate; it is reported as orphaned under the independent
`nextcloud-temp-files` check only after its path, byte size, and nanosecond mtime remain
unchanged across two scans at least six hours apart. A resumed or growing Nextcloud transfer
therefore resets confirmation. The audit records intended-file groups, bytes, age, and whether
a complete canonical counterpart exists; it never opens files for write, moves, or deletes. A
full audit scan is also deferred while the nightly uploader or the separate external-to-NVMe
bisync wrapper is active. A forcibly stopped uploader's stale `running` record does not defer
the audit forever: the watchdog verifies the recorded wrapper PID and reports the interrupted
run separately.

The processed-unsorted path keeps report interpretation separate from local mutation:
`preupload_reconcile_unsorted_report.py` filters completed operations and validates source and
destination paths into typed plans; `preupload_reconcile_unsorted_candidates.py` inventories
current and historical local copies and removes only byte-identical historical duplicates; and
`preupload_reconcile_unsorted_execution.py` applies typed plans through move, deduplication,
quarantine, and empty-directory cleanup policy. The backup coordinator composes those direct
owners. Generic local entry identity, byte comparison, conflict-path allocation, and empty-tree
pruning live in `local_files.py` and are shared with the standalone sorted-alignment workflow.
Audited local moves and duplicate removals remain in `preupload_reconcile_local.py`; ephemeral
rclone environment, URI, S3-prefix, and subprocess policy remain in
`preupload_reconcile_rclone.py`. All three are installed with the nightly `storage.scripts`
payload. The workflow-specific modules do not forward the shared filesystem APIs, and the
alignment-report and rclone adapters reuse `scripts.s3_uri` for S3 scheme, bucket, and key
normalization before applying their own root validation or rclone syntax. The retired mixed
`preupload_reconcile_unsorted.py` and `preupload_reconcile_runtime.py` modules are not
compatibility surfaces.

### Mirror the source volume onto the external backup drive

When replacing or refreshing the external backup, mirror the entire source volume first. The
operator script is a no-write checksum plan by default; it requires `APPLY=1` before it copies
or removes data on the external drive:

```bash
storage/macos/mirror_backup_volume.sh
APPLY=1 storage/macos/mirror_backup_volume.sh
```

It mirrors `/Volumes/ihv-cenic-nvme/` to `/Volumes/ihv-studio-ext/`, including the `IHV`,
`IHV-UPLOAD`, `i360studio`, and local pre-upload-reconcile trees. It deliberately excludes only
macOS volume metadata (`.Spotlight-V100`, `.fseventsd`, `.Trashes`, `.TemporaryItems`, and
`.DocumentRevisions-V100`) plus transient Finder metadata (`.DS_Store` and `._*`) so each
volume retains its own system state. The source is authoritative: an apply removes
external-only user data after copying changed files, and does not write deleted-file backups to
the internal system disk.

Useful reconcile overrides:

```bash
PREUPLOAD_RECONCILE=0                     # skip pre-upload reconcile
PREUPLOAD_RECONCILE_DRY_RUN=1             # audit without moving local files
PREUPLOAD_RECONCILE_REQUIRED=1            # fail if sorting-copy-report.json is unavailable
PREUPLOAD_RECONCILE_QUARANTINE_ROOT=...   # change historical/conflict quarantine location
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
`IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS` (default `21600`) and
`IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS` (default `86400`).

After a long or externally interrupted run, wait until neither the wrapper nor rclone is using
the volume before requesting APFS verification:

```bash
pgrep -af 'com.ihv.nightly-upload|upload_ihv_data|rclone.*ihv-cenic/IHV_UPLOAD'
diskutil verifyVolume /Volumes/ihv-studio-ext
```

Do not run `verifyVolume` concurrently with the nightly upload. Although `diskutil` invokes a
live APFS check with no-repair flags, macOS can still apply a deferred live repair and report
`A repair action has been taken on your disk`; treat verification as potentially mutating and
retain its complete output. Do not issue an explicit repair command without a separate
maintenance window with the upload and bisync agents stopped.

### Align local sorted folders before upload

If `SORTED` was reorganized directly in S3, align the local machine's copy before the nightly
upload so old local paths are not uploaded again as duplicates. Copy the generated move script
to the machine that owns the local files, then run it from inside that machine's local
`IHV/SORTED/` folder:

```bash
cd /path/to/IHV/SORTED
bash /path/to/align_local_sorted_to_s3_moves-20260624T153000Z-001.sh
```

The shell script is a dry run by default. Apply the moves with:

```bash
DRY_RUN=0 bash /path/to/align_local_sorted_to_s3_moves-20260624T153000Z-001.sh
```

The generated script contains one concrete `move_path` call per file from
`folder_structure.txt` that still lived under a sorted prefix moved by the successful S3
correction report. It removes byte-identical duplicate sources, logs conflicts to
`local-sorted-move-conflicts.txt`, and exits nonzero if any conflicts remain. Review-action
runs write matched plan/script artifacts with UTC timestamps and numeric collision guards, for
example `align_local_sorted_to_s3_plan-20260624T153000Z-001.json` and
`align_local_sorted_to_s3_moves-20260624T153000Z-001.sh`.

To regenerate the shell script after a new `folder_structure.txt` snapshot or a new sorted
correction report:

```bash
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
python3 -m storage.scripts.align_local_sorted_to_s3 \
  --local-root /path/to/IHV/SORTED \
  --folder-structure folder_structure.txt \
  --sync-report /Users/josephording/mnt/map-dagster-reports/sorted-media-mismatch-apply-report-20260623T032046Z.json \
  --emit-shell-script "storage/scripts/align_local_sorted_to_s3_moves-${stamp}.sh" \
  --plan-csv storage/scripts/align_local_sorted_to_s3_moves.csv
```

Run the Python planner from the repository root so its package imports stay explicit; pass
`--local-root /path/to/IHV/SORTED` when generating a plan from the current S3 inventory.
Passing the legacy `.../SORTED/BLOCKS` path is accepted and resolves to its `SORTED` parent so
sibling `OFFICE` and `CREEK` destinations remain inside the guarded root. For another machine,
copy the complete `storage/` and `scripts/` package hierarchies without flattening them, then
run `PYTHONPATH=/path/to/ihv python3 -m storage.scripts.align_local_sorted_to_s3 ...`. Direct
execution or copying of loose sibling Python files is not a supported runtime.

The alignment package keeps its immutable `MovePlan` in the contracts module. Planning owns
only S3/local target selection, while repository-wide `scripts.s3_cli` owns AWS command
construction, checked JSON decoding, and paginated raw-object listing. The inventory module
adapts those raw objects into sorted-root entries. The report module owns correction-report
policy plus CSV/count audit output while repository-wide `scripts.json_helpers` owns its
object-shaped file boundary. Execution owns local filesystem identity and mutation, and the
shell module owns standalone script rendering. The CLI and pre-upload reconciler compose those
direct owners, with the composed audit persisted through the repository JSON artifact writer.

### Manual S3 → CephFS trigger

```bash
./storage/scripts/trigger_s3_to_cephfs_now.sh
```

Creates an ad-hoc K8s Job from the CronJob spec and prints the follow-logs command. Nightly and
manual sync Jobs inherit a 24-hour active deadline. Completed sync pods delete the cross-run
Lease when they exit; the 25-hour Lease duration is only the fallback for hard pod/node
failures where the release sidecar cannot run. After a hard-killed or deadline-killed run,
confirm there is no active `app=ihv-s3-to-cephfs-mirror` pod before deleting a stale
`ihv-s3-to-cephfs-lock` Lease and triggering a manual rerun.

## macOS LaunchAgents (`storage/macos/`)

Automounts S3 and CephFS on login on the backup Mac and optionally installs the nightly
local-volume S3 backup agent.

| File                               | Purpose                                                                                                        |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `install.sh`                       | Canonical CLI for all agent modes; selects agents, loads settings, and invokes installation owners             |
| `install_env_scaffolds.sh`         | Sourced by `install.sh` to create the mode-specific credential/configuration scaffold                          |
| `install_macos_support.sh`         | Direct owner for prerequisite checks, copied payloads, launchd rendering, filesystem setup, and agent loading  |
| `install_macos_summary.sh`         | Direct owner for the mode-specific post-install operator guidance                                              |
| `com.ihv.s3-mountpoint.plist.tpl`  | Root LaunchDaemon that restores and health-checks `/Volumes/ihv-s3` after reboot, sleep, or `/Volumes` cleanup |
| `com.ihv.s3-mount.plist.tpl`       | Mounts `s3://ihv-cenic` at `/Volumes/ihv-s3` on login                                                          |
| `com.ihv.cephfs-mount.plist.tpl`   | Mounts CephFS WebDAV at `~/mnt/ihv-cephfs` on login                                                            |
| `com.ihv.nightly-upload.plist.tpl` | Backs up `/Volumes/ihv-studio-ext/IHV-UPLOAD` to `s3://ihv-cenic/IHV_UPLOAD/` nightly                          |
| `ensure-s3-mountpoint.sh`          | Creates the mountpoint and restarts the user agent when the mount is absent or unhealthy                       |
| `s3_mount_health.sh`               | Bounded local `df` probe for stale, zero-capacity, or `Device not configured` FUSE mounts                      |
| `run-s3-mount.sh`                  | Called by the s3-mount LaunchAgent                                                                             |
| `run-cephfs-mount.sh`              | Called by the cephfs-mount LaunchAgent                                                                         |
| `run-nightly-upload.sh`            | Called by the nightly-upload LaunchAgent; runs pre-upload reconcile, then `upload_ihv_data.sh`                 |
| `run-ihv-upload-bisync.sh`         | Backup-Mac-only two-way `IHV-UPLOAD` sync between the external staging volume and NVMe                         |
| `volume_guards.sh`                 | Shared `diskutil` identity check both destructive volume workflows source before touching a disk               |

The `run-*.sh` wrappers document their `launchctl` entrypoints, env-file contract, and failure
modes inline so operators can debug LaunchAgent issues from the script headers without chasing
the installed plist templates first.

The nightly uploader and `IHV-UPLOAD` bisync agent share one installed
`storage.scripts.local_operation_lock` runtime. Both wrappers expose the installed payload root
through `PYTHONPATH` and invoke that package owner directly; the installer stages its
`scripts.time_helpers` dependency so lock metadata retains explicit `+00:00` timestamps even
when only the bisync agent is installed.

### Keep the external and NVMe `IHV-UPLOAD` folders synchronized

On the backup Mac only, install the dedicated bidirectional agent after the external staging
tree is known-good:

```bash
storage/macos/install.sh --only-upload-bisync
INITIALIZE=1 ~/Library/Scripts/ihv/run-ihv-upload-bisync.sh
```

Initialization makes the NVMe `IHV-UPLOAD` tree match the external staging tree and retains any
displaced NVMe-only or changed files under
`/Volumes/ihv-studio-ext/IHV-UPLOAD-BISYNC-QUARANTINE/`. After that one-time baseline, the
LaunchAgent runs every 15 minutes. One-sided creates, edits, and deletions propagate in either
direction. Normal runs track content-identical moves so the corresponding path on the other
volume can be renamed instead of deleting and recopying the file. If the same non-identical
file changes on both volumes between runs, the external version wins and the NVMe version is
retained in that external quarantine. The agent protects against mass deletion
(`IHV_UPLOAD_BISYNC_MAX_DELETE=10` by default) and uses rclone recovery state under
`/Volumes/ihv-studio-ext/.ihv-upload-bisync-state/`. Rclone evaluates the deletion threshold
before matching renames, so a move affecting more than the configured percentage still stops
for operator review. The optional final history-list comparison is disabled because it takes
hours at this tree's scale even though a direct comparison takes seconds; set
`IHV_UPLOAD_BISYNC_CHECK_SYNC=true` for an explicitly supervised run. Pre-transfer listing,
volume, empty-tree, max-delete, locking, resilient-recovery, and conflict safeguards remain in
force. Files modified within the last 30 minutes are deferred until a later run so active
camera copies are never treated as stable; set `IHV_UPLOAD_BISYNC_MIN_AGE` to another rclone
duration only when the intake process has a different proven settling interval.

macOS removable-volume approval is executable-scoped for this background job. Ensure the
installed rclone binary is readable and executable (normally mode `0755`), then enable
removable-volume access for that exact binary under **Privacy & Security**. The scheduled
wrapper deliberately creates and inspects its external support paths, inventories conflicts,
and performs quarantine moves through rclone as well; a denied or failed operation exits
nonzero instead of printing a false completion.

The wrappers are installed-only runtime payloads: rerun the canonical installer after changing
them so it refreshes their adjacent helpers and package files under `~/Library/Scripts/ihv`.
They do not fall back to a repository checkout. For a manual S3 mount or upload from a
checkout, use `storage/scripts/mount_s3_local.sh` or `storage/scripts/upload_ihv_data.sh`
directly.

### Install only the local S3 mount

```bash
cd /path/to/ihv-repo
storage/macos/install.sh --only-s3-mount --install-rclone
# Edit ~/.config/ihv/upload.env with S3 credentials
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
```

`storage/macos/install.sh --only-s3-mount --install-rclone` is the canonical field-machine
entrypoint when the Mac only needs the Finder-visible S3 mount. It provisions `/Volumes/ihv-s3`
for the LaunchAgent, installs the root `com.ihv.s3-mountpoint` LaunchDaemon to recreate that
mountpoint after restarts or sleep, may ask for `sudo` once to install that daemon under
`/Library`, and installs `rclone` with the official upstream installer when it is missing. The
mounted bucket defaults to rclone `--vfs-cache-mode full` with a 20G cache so Finder, `cp`, and
cloud-file-provider sources can complete read/write flows before rclone uploads objects to S3.
Override `RCLONE_VFS_CACHE_MODE` or `RCLONE_VFS_CACHE_MAX_SIZE` in `~/.config/ihv/upload.env`
only when the field machine needs a different cache policy.

The S3 mount uses two launchd jobs:

- `com.ihv.s3-mountpoint` runs as root at boot and every minute to keep `/Volumes/ihv-s3`
  present and owned by the logged-in user. It starts `com.ihv.s3-mount` whenever the filesystem
  is absent. When `mount` still lists the path but a bounded `df -kP` probe reports
  `Device not configured`, zero capacity, invalid capacity, or a timeout, it stops
  `com.ihv.s3-mount`, force-unmounts the stale FUSE path, and starts the user agent again.
- `com.ihv.s3-mount` runs as the user and owns the `rclone mount` process. It starts at login,
  restarts after non-zero exits, and is kept alive when macOS reports network availability. The
  root health probe handles mounts whose rclone process remains alive after a network failure.

If the volume disappears, rerun the S3 installer once and then restart the user agent:

```bash
storage/macos/install.sh --only-s3-mount --install-rclone
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
```

The installer preserves an existing `~/.config/ihv/upload.env`. If you later add the CephFS
mount with `storage/macos/install.sh --only-cephfs-mount --install-rclone`, add the
`WEBDAV_URL`, `WEBDAV_USER`, and `WEBDAV_PASS` keys to the existing env file yourself. When the
env file already exists, the installer reports that it retained the configuration and omits the
fresh-setup `Next steps` block; it only prints those credential-edit instructions after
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

The installer preserves an existing `~/.config/ihv/upload.env`. If you later add the S3 mount
with `storage/macos/install.sh --only-s3-mount --install-rclone`, add the S3 keys to the
existing env file yourself.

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
required `storage.scripts` package modules, and the shared `scripts.s3_cli`, `scripts.s3_uri`,
`scripts.s3_object_metadata`, `scripts.json_helpers`, and `scripts.time_helpers` owners. The
launcher invokes the package reconcile and nightly-state entrypoints directly, so report
retrieval, processed-unsorted reconciliation, sorted-prefix alignment, and watchdog state keep
their explicit module dependencies. It creates `~/.config/ihv/upload.env` if missing, but does
not overwrite an existing env file.

Prerequisites:

- `rclone` (auto-installed when using `--install-rclone`; otherwise see
  <https://rclone.org/downloads/>)
- `awscli` (`brew install awscli`)
- `python3` (`brew install python`)
- `macFUSE` for the S3/CephFS mount agents only (`brew install --cask macfuse`; may require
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
the WebDAV endpoint for the `ihv-data-cephfs` PVC at `Z:` and labels the drive `ihv-cephfs`.
Both scripts run foreground `rclone mount` processes; leave the PowerShell window open while
the drive is mounted.
