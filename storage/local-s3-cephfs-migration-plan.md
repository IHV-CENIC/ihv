# Migration Plan: local → S3 → CephFS (completed cutover)

**Date:** 2026-04-20 **Status:** Completed on 2026-05-26 **Goal:** Replace
`local → Nextcloud → S3` with `local → S3 → CephFS`, where the backup machine syncs
`/Volumes/ihv-cenic-nvme/IHV-UPLOAD` to `s3://ihv-cenic/IHV_UPLOAD/` and the cluster mirrors
that prefix into CephFS.

---

## Revised Architecture

```text
Field device
  → macOS backup machine  (/Volumes/ihv-cenic-nvme/IHV-UPLOAD)
    → S3: s3://ihv-cenic/IHV_UPLOAD/  (nightly LaunchAgent: com.ihv.nightly-upload)
      → CephFS PVC  (/data/IHV_UPLOAD via ihv-s3-to-cephfs-nightly)
        → Sorter job processes uploaded data  (unchanged)
```

**Benefits over old flow:**

- S3 remains the authoritative existing bucket and first backup target.
- CephFS is refreshed from S3 for in-cluster access and operator WebDAV access.
- The old Nextcloud mirror has been retired from both the cluster and the repo.

---

## Components Implemented

### 1. CephFS PVC

**File:** `storage/k8s/ihv-data-cephfs-pvc.yaml`

- 5 TiB PVC, `rook-cephfs-pacific` StorageClass, `ReadWriteMany` — shared between WebDAV pod
  and nightly S3 mirror CronJob.

Apply:

```sh
kubectl -n ihv-cenic apply -f storage/k8s/ihv-data-cephfs-pvc.yaml
```

### 2. rclone WebDAV server (K8s)

**Files:** `storage/k8s/cephfs-webdav.yaml`,
`storage/k8s/cephfs-webdav-credentials.yaml.example`

- Deployment: `rclone/rclone:1.75.0`, 1 replica, mounts PVC at `/data`. Command:
  `rclone serve webdav /data --addr :8080 --user $WEBDAV_USER --pass $WEBDAV_PASS`.
- Service: ClusterIP on port 8080.
- Ingress: `haproxy`, TLS, host `cephfs-ihv-cenic.nrp-nautilus.io`.
- Credentials from `cephfs-webdav-credentials` secret (see `.example` scaffold).

Apply:

```sh
# 1. Fill in credentials:
cp storage/k8s/cephfs-webdav-credentials.yaml.example storage/k8s/cephfs-webdav-credentials.yaml
# Edit: set WEBDAV_USER and WEBDAV_PASS (base64-encoded)
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav-credentials.yaml

# 2. Deploy WebDAV server:
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav.yaml
```

### 3. Local backup machine → S3

**Files:** `storage/scripts/upload_ihv_data.sh`,
`storage/macos/com.ihv.nightly-upload.plist.tpl`, `storage/macos/run-nightly-upload.sh`

- `upload_ihv_data.sh` backs up `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` to
  `s3://ihv-cenic/IHV_UPLOAD/` by default.
- On macOS, the script verifies `EXPECTED_VOLUME_NAME=ihv-cenic-nvme` with `diskutil` unless
  `SKIP_VOLUME_CHECK=1`; `EXPECTED_VOLUME_DEVICE` remains optional.
- The LaunchAgent `com.ihv.nightly-upload` runs the backup at 02:00 local time.
- The nightly wrapper sets `DELETE_REMOVED=1`; the uploader refuses delete-enabled sync unless
  live bucket versioning is enabled and uses hash-based rename tracking for server-side moves.
  S3-owned `_dagster_artifacts/` and `_watch/` keys are excluded from local mirror deletion.

Manual trigger:

```sh
S3_BUCKET=ihv-cenic ./storage/scripts/upload_ihv_data.sh
```

### 4. Nightly S3 → CephFS CronJob

**File:** `storage/k8s/s3-to-cephfs-cronjob.yaml`

- CronJob `ihv-s3-to-cephfs-nightly` — daily at 02:00 UTC.
- Mounts `ihv-data-cephfs` at `/data` and runs `rclone sync s3src:ihv-cenic/IHV_UPLOAD/`
  `/data/IHV_UPLOAD/`.
- Owns its ServiceAccount and Lease-lock RBAC (`ihv-s3-to-cephfs-sync` and lease
  `ihv-s3-to-cephfs-lock`).
- S3 credentials from `s3-credentials` secret.

Apply:

```sh
kubectl -n ihv-cenic apply -f storage/k8s/s3-to-cephfs-cronjob.yaml
```

Manual trigger:

```sh
storage/scripts/trigger_s3_to_cephfs_now.sh
```

### 5. macOS CephFS mount LaunchAgent

**Files:** `storage/macos/com.ihv.cephfs-mount.plist.tpl`, `storage/macos/run-cephfs-mount.sh`,
`storage/macos/install.sh`

- Mounts the WebDAV endpoint at `~/mnt/ihv-cephfs` on login via `rclone mount :webdav:`.
- Credentials sourced from `~/.config/ihv/upload.env` (`WEBDAV_URL`, `WEBDAV_USER`,
  `WEBDAV_PASS`).
- Password obscured at runtime for rclone on-the-fly remote syntax.
- Installed by `storage/macos/install.sh --only-cephfs-mount --install-rclone` when only the
  CephFS WebDAV mount is needed, or by `storage/macos/install.sh` when the Mac should also run
  the S3 mount and nightly local-volume upload agent.

Install:

```sh
cd /path/to/ihv-repo
storage/macos/install.sh --only-cephfs-mount --install-rclone
# Then edit ~/.config/ihv/upload.env: fill WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS
launchctl kickstart -k gui/$(id -u)/com.ihv.cephfs-mount
```

---

## Cutover Outcome

The direct local → S3 upload path is now live on the backup Mac, the legacy
`ihv-nextcloud-mirror-nightly` CronJob has been deleted from the cluster along with its
`ihv-nextcloud-mirror` ServiceAccount/lease RBAC, and the repo no longer carries the old manual
trigger or K8s manifests for that path.

---

## Cutover Steps

1. **Apply PVC**: `kubectl -n ihv-cenic apply -f storage/k8s/ihv-data-cephfs-pvc.yaml`
2. **Create WebDAV credentials secret** (from `.example` scaffold).
3. **Deploy WebDAV server**: `kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav.yaml`
4. **Fill credentials in** `~/.config/ihv/upload.env` on the backup machine:
   `LOCAL_DIR=/Volumes/ihv-cenic-nvme/IHV-UPLOAD`, `EXPECTED_VOLUME_NAME=ihv-cenic-nvme`, S3
   credentials, and optional WebDAV credentials.
5. **Install / reload LaunchAgents**: use `storage/macos/install.sh` on the backup Mac that
   should run the S3 mount, CephFS mount, and nightly upload agent. Use
   `--only-s3-mount --install-rclone` or `--only-cephfs-mount --install-rclone` on machines
   that should not install `com.ihv.nightly-upload`.
6. **Verify local upload on the backup Mac**: when `com.ihv.nightly-upload` is installed, run
   `DRY_RUN=1 storage/scripts/upload_ihv_data.sh`, then trigger `com.ihv.nightly-upload` and
   verify objects in `s3://ihv-cenic/`.
7. **Deploy S3→CephFS CronJob**:
   `kubectl -n ihv-cenic apply -f storage/k8s/s3-to-cephfs-cronjob.yaml`
8. **Test S3→CephFS sync**: trigger `storage/scripts/trigger_s3_to_cephfs_now.sh`; verify data
   in CephFS via pod mount or WebDAV. The earlier manual validation run
   `ihv-s3-to-cephfs-nightly-manual-lowmem2` completed successfully on 2026-05-26.
9. **Retire legacy path after cutover**: delete the live `ihv-nextcloud-mirror-nightly` CronJob
   plus its `ihv-nextcloud-mirror` ServiceAccount/lease RBAC after the new path is stable.
10. **Update docs**: README.md, mcp/README.md, splat/README.md.

---

## Files Summary

- `storage/k8s/ihv-data-cephfs-pvc.yaml` — created
- `storage/k8s/cephfs-webdav-credentials.yaml.example` — created
- `storage/k8s/cephfs-webdav.yaml` — created
- `storage/k8s/s3-to-cephfs-cronjob.yaml` — created and owns its RBAC
- `storage/scripts/trigger_s3_to_cephfs_now.sh` — created
- `storage/macos/run-cephfs-mount.sh` — created
- `storage/macos/com.ihv.cephfs-mount.plist.tpl` — created
- `storage/macos/install.sh` — updated for the local S3 backup and mount-only install modes
- `mcp/k8s/nextcloud-mirror-cronjob.yaml` — deleted after cutover
- `mcp/k8s/nextcloud-mirror-rbac.yaml` — deleted after cutover
- `storage/scripts/trigger_nextcloud_mirror_now.sh` — deleted after cutover
- `storage/macos/com.ihv.nightly-upload.plist.tpl` — retained during cutover
- `storage/macos/run-nightly-upload.sh` — retained during cutover
