# IHV Storage Cutover Runbook - local → S3 → CephFS

**Date:** 2026-05-22  
**Goal:** Switch the active backup flow from `local → Nextcloud → S3` to
`local → S3 → CephFS`  
**Status:** Completed on 2026-05-26

This runbook is the operator guide for cutover day.  
Read the full design context in
[storage/local-s3-cephfs-migration-plan.md](local-s3-cephfs-migration-plan.md).

---

## At a glance: what changes

| Component                | Old (retire)                                            | New (enable)                                     |
| ------------------------ | ------------------------------------------------------- | ------------------------------------------------ |
| **macOS backup trigger** | manual Nextcloud sync or external tool                  | `com.ihv.nightly-upload` LaunchAgent             |
| **Backup destination**   | Nextcloud share                                         | `s3://ihv-cenic/IHV_UPLOAD/` directly            |
| **Cluster mirror**       | `ihv-nextcloud-mirror-nightly` CronJob (Nextcloud → S3) | `ihv-s3-to-cephfs-nightly` CronJob (S3 → CephFS) |
| **In-cluster storage**   | S3 only                                                 | CephFS PVC `ihv-data-cephfs`                     |
| **Operator mount**       | none                                                    | `~/mnt/ihv-cephfs` via WebDAV LaunchAgent        |

---

## Phase 1 - Verify new K8s components are live

Run these from any machine with `kubectl` access to the `ihv-cenic` namespace.

### 1a. CephFS PVC

```bash
kubectl -n ihv-cenic get pvc ihv-data-cephfs
```

Expected: `STATUS=Bound`, `CAPACITY=5Ti`, `ACCESS MODES=RWX`.  
If missing:

```bash
kubectl -n ihv-cenic apply -f storage/k8s/ihv-data-cephfs-pvc.yaml
```

### 1b. WebDAV credentials secret

```bash
kubectl -n ihv-cenic get secret cephfs-webdav-credentials
```

If missing:

```bash
cp storage/k8s/cephfs-webdav-credentials.yaml.example \
   storage/k8s/cephfs-webdav-credentials.yaml
# Edit: set base64-encoded WEBDAV_USER and WEBDAV_PASS
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav-credentials.yaml
```

### 1c. WebDAV server Deployment

```bash
kubectl -n ihv-cenic get deploy cephfs-webdav
```

Expected: `READY=1/1`.  
If missing or not ready:

```bash
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav.yaml
kubectl -n ihv-cenic rollout status deploy/cephfs-webdav
```

### 1d. S3 → CephFS CronJob

```bash
kubectl -n ihv-cenic get cronjob ihv-s3-to-cephfs-nightly
```

Expected: `SUSPEND=False`.  
If missing:

```bash
kubectl -n ihv-cenic apply -f storage/k8s/s3-to-cephfs-cronjob.yaml
```

---

## Phase 2 - Verify macOS LaunchAgents on macOS

Run the full install **on the backup Mac** (the machine with
`/Volumes/ihv-studio-ext/IHV-UPLOAD`). Run the mount-only installers on any operator Mac that
needs local S3 and/or CephFS access without automated uploads.

### 2a. Install or re-install LaunchAgents

Choose the installer that matches what this Mac should run.

For local mounts only, without automated uploads:

```bash
cd /path/to/ihv-repo
storage/macos/install.sh --only-s3-mount --install-rclone
storage/macos/install.sh --only-cephfs-mount --install-rclone
```

For the backup Mac that should also run the nightly local-volume S3 upload:

```bash
cd /path/to/ihv-repo
storage/macos/install.sh
```

These installers are idempotent and safe to re-run. After they complete, confirm:

```bash
launchctl list | grep com.ihv
# Expected lines after mount-only install:
#   com.ihv.s3-mount
#   com.ihv.cephfs-mount
#
# Expected extra line after full backup-machine install:
#   com.ihv.nightly-upload

sudo launchctl print system/com.ihv.s3-mountpoint
# Expected after S3 mount install: service details for the root mountpoint keeper
```

### 2b. Fill in credentials

Edit `~/.config/ihv/upload.env` (created by the installer if absent):

```bash
# Required for S3 mount and S3 upload
LOCAL_DIR=/Volumes/ihv-studio-ext/IHV-UPLOAD
S3_BUCKET=ihv-cenic
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io
AWS_ACCESS_KEY_ID=<your-key>
AWS_SECRET_ACCESS_KEY=<your-secret>

# Optional - CephFS WebDAV mount
WEBDAV_URL=https://cephfs-ihv-cenic.nrp-nautilus.io
WEBDAV_USER=<user>
WEBDAV_PASS=<pass>
```

The installers preserve an existing env file. If you install the S3 mount first and add the
CephFS mount later, manually add the `WEBDAV_*` keys above; if you install CephFS first and add
S3 later, manually add the S3 keys above.

Lock down permissions:

```bash
chmod 600 ~/.config/ihv/upload.env
```

### 2c. Harden the local S3 volume across restart, sleep, and network changes

`storage/macos/install.sh --only-s3-mount --install-rclone` installs two jobs for the local S3
volume:

- `com.ihv.s3-mountpoint`, a root LaunchDaemon that recreates `/Volumes/ihv-s3` after macOS
  removes stale `/Volumes` entries.
- `com.ihv.s3-mount`, a user LaunchAgent that runs `rclone mount` and retries after failed
  exits or network-return events.

If `/Volumes/ihv-s3` is missing after reboot or sleep, rerun:

```bash
storage/macos/install.sh --only-s3-mount --install-rclone
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
```

### 2d. Verify volume is recognised

Only required on the backup Mac when `com.ihv.nightly-upload` is installed.

```bash
diskutil info /Volumes/ihv-studio-ext
# Expected: Volume Name: ihv-studio-ext
```

---

## Phase 3 - Test local → S3 upload (dry run first)

Run **on the backup Mac** only when `com.ihv.nightly-upload` is installed:

```bash
# Export the upload env file so the manual shell run matches the LaunchAgent.
set -a && source ~/.config/ihv/upload.env && set +a

# Dry run - verifies versioning and prints the move-aware rclone commands without executing them.
DRY_RUN=1 storage/scripts/upload_ihv_data.sh
```

Review the printed command, then do a real run:

```bash
storage/scripts/upload_ihv_data.sh
```

Verify a sample of objects appeared in S3:

```bash
aws s3 ls s3://ihv-cenic/IHV_UPLOAD/ \
  --endpoint-url https://s3-west.nrp-nautilus.io \
  --recursive --human-readable --summarize | tail -5
```

---

## Phase 4 - Test S3 → CephFS sync (manual trigger)

Run from a machine with `kubectl` access:

```bash
storage/scripts/trigger_s3_to_cephfs_now.sh
# Prints: Job 'ihv-s3-to-cephfs-nightly-manual-<stamp>' created
# Follow logs:
kubectl -n ihv-cenic logs -f job/ihv-s3-to-cephfs-nightly-manual-<stamp> -c sync
```

Wait for the sync to finish (up to ~60 min for a full bucket), then spot-check CephFS:

```bash
# Via a helper pod:
kubectl -n ihv-cenic run cephfs-check --rm -it --restart=Never \
  --image=alpine \
  --overrides='{"spec":{"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"ihv-data-cephfs"}}],"containers":[{"name":"c","image":"alpine","command":["ls","-lh","/data"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}]}}'
```

Or browse via the WebDAV mount on the backup Mac:

```bash
ls ~/mnt/ihv-cephfs/
```

---

## Phase 5 - Completed legacy mirror retirement

After verifying the direct local → S3 uploads and a successful manual S3 → CephFS validation
run (`ihv-s3-to-cephfs-nightly-manual-lowmem2`), the old `ihv-nextcloud-mirror-nightly` CronJob
was deleted from the `ihv-cenic` namespace together with its `ihv-nextcloud-mirror`
ServiceAccount, Role, and RoleBinding.

The repo-side cleanup that matches the live cluster state is now complete as well:

1. Deleted `mcp/k8s/nextcloud-mirror-cronjob.yaml`.
2. Deleted `mcp/k8s/nextcloud-mirror-rbac.yaml`.
3. Deleted `storage/scripts/trigger_nextcloud_mirror_now.sh`.
4. Removed transitional overlap instructions from the storage docs and marked the cutover TODO
   items complete.

---

## Quick-reference: what each LaunchAgent does

- `com.ihv.nightly-upload` (02:00 daily): `run-nightly-upload.sh` → `upload_ihv_data.sh` →
  additive `rclone copy` from `/Volumes/ihv-studio-ext/IHV-UPLOAD` to
  `s3://ihv-cenic/IHV_UPLOAD/`, with the canonical sorted tree copied separately
- `com.ihv.s3-mount` (login): `run-s3-mount.sh` → rclone mounts `s3://ihv-cenic` at
  `/Volumes/ihv-s3`
- `com.ihv.cephfs-mount` (login): `run-cephfs-mount.sh` → rclone mounts WebDAV at
  `~/mnt/ihv-cephfs`

Manual kickstart:

```bash
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
launchctl kickstart -k gui/$(id -u)/com.ihv.cephfs-mount
# Only when the full backup-machine installer was used:
launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
```

Check last exit code:

```bash
launchctl print gui/$(id -u)/com.ihv.s3-mount | grep -E "state|last exit"
launchctl print gui/$(id -u)/com.ihv.cephfs-mount | grep -E "state|last exit"
launchctl print gui/$(id -u)/com.ihv.nightly-upload | grep -E "state|last exit"
```

Tail the log:

```bash
tail -f ~/Library/Logs/ihv/ihv-s3-mount.log
tail -f ~/Library/Logs/ihv/ihv-cephfs-mount.log
tail -f ~/Library/Logs/ihv/ihv-nightly-upload.log  # full backup-machine install only
```
