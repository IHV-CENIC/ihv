# storage/

All field-data storage resources for the IHV project — S3, CephFS, and macOS integration. For
the full operational narrative see the root [README.md](../README.md).

## Directory layout

```
storage/
  k8s/        — Kubernetes manifests (PVCs, WebDAV server, CronJobs, helper pods)
  scripts/    — Shell/Python helpers for S3 and CephFS operations
  macos/      — macOS LaunchAgent files and the one-time install script
```

---

## Field data upload flow (primary path)

```
Field machine (macOS)
  └── ~/mnt/ihv-cephfs/   ← rclone WebDAV mount (com.ihv.cephfs-mount LaunchAgent)
        ↓  write captured media here
  CephFS PVC (ihv-data-cephfs, 5 TiB, RWX)
        ↓  nightly rclone sync (02:00 UTC)
  S3 bucket  s3://ihv-cenic/
```

The `com.ihv.nightly-upload` LaunchAgent (direct rclone to S3) is kept as a fallback; the K8s
CronJob is the authoritative nightly sync once cutover is confirmed.

---

## Kubernetes manifests (`storage/k8s/`)

| File                                     | Purpose                                                  |
| ---------------------------------------- | -------------------------------------------------------- |
| `ihv-data-cephfs-pvc.yaml`               | 5 TiB RWX CephFS PVC (`ihv-data-cephfs`)                 |
| `cephfs-webdav.yaml`                     | rclone WebDAV server exposing the PVC over HTTPS         |
| `cephfs-webdav-credentials.yaml.example` | Credential secret scaffold (copy → fill → apply)         |
| `cephfs-to-s3-cronjob.yaml`              | Nightly CephFS → S3 CronJob (`ihv-cephfs-to-s3-nightly`) |
| `notebook-cephfs-pvc.yaml`               | 100 GiB CephFS PVC for JupyterHub notebooks              |
| `notebook-cephfs-transfer-pod.yaml`      | Helper pod that mounts notebook PVC at `/pvc`            |
| `storage-copy-pod.yaml`                  | Ephemeral pod for ad-hoc data copies between PVCs        |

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
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-to-s3-cronjob.yaml
```

---

## Scripts (`storage/scripts/`)

### S3 local mount

Mount (or unmount) an S3 bucket as a local directory using rclone or s3fs.

```bash
export S3_BUCKET=ihv-cenic
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
# Optional: export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Mount import + export prefixes
./storage/scripts/mount_s3_local.sh --mode import-export

# Mount entire bucket root (rclone)
./storage/scripts/mount_s3_local.sh --mode root --use-rclone

# Unmount
./storage/scripts/unmount_s3_local.sh ~/mnt/ihv-cenic
```

`mount_s3_local.sh` is the operator-facing entrypoint. Backend-specific logic lives in
`mount_s3_rclone.sh` and `mount_s3_s3fs.sh`.

### S3 bucket management

```bash
# Create a new bucket
./storage/scripts/create_s3_bucket.sh <bucket-name>

# Copy between buckets (via K8s job)
./storage/scripts/copy_s3_bucket.sh <src> <dst>

# Set a public-read policy on a bucket
./storage/scripts/set_public_read_policy.sh <bucket-name>
```

### Field data upload (direct to CephFS mount)

```bash
./storage/scripts/upload_ihv_data.sh /Volumes/Field/GoPro/2026-05-01
```

Copies a local directory into `~/mnt/ihv-cephfs/`; the nightly CronJob then syncs to S3.

### Manual CephFS → S3 trigger

```bash
./storage/scripts/trigger_cephfs_to_s3_now.sh
```

Creates an ad-hoc K8s Job from the CronJob spec and tails its logs.

### Block prefix helpers

```bash
python3 storage/scripts/blocks_prefixes.py --date 2026-05-01
python3 storage/scripts/blocks_prefixes.py --mkdir --root splat/data --date 2026-05-01
```

Generates `BLOCKS/{block_id}/{yyyy-mm-dd}/images/` directory prefixes from the GIS block KMLs.

---

## macOS LaunchAgents (`storage/macos/`)

Automounts S3 and CephFS on login and runs the nightly upload on the field Mac.

| File                               | Purpose                                                                                        |
| ---------------------------------- | ---------------------------------------------------------------------------------------------- |
| `install.sh`                       | One-time installer — renders plists, installs LaunchAgents, creates `~/.config/ihv/upload.env` |
| `com.ihv.s3-mount.plist.tpl`       | Mounts `s3://ihv-cenic` at `~/mnt/ihv-s3` on login                                             |
| `com.ihv.cephfs-mount.plist.tpl`   | Mounts CephFS WebDAV at `~/mnt/ihv-cephfs` on login                                            |
| `com.ihv.nightly-upload.plist.tpl` | Runs `upload_ihv_data.sh` nightly at 02:00                                                     |
| `run-s3-mount.sh`                  | Called by the s3-mount LaunchAgent                                                             |
| `run-cephfs-mount.sh`              | Called by the cephfs-mount LaunchAgent                                                         |
| `run-nightly-upload.sh`            | Called by the nightly-upload LaunchAgent                                                       |

### Install

```bash
cd /path/to/ihv-repo
storage/macos/install.sh
# Edit ~/.config/ihv/upload.env with WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS, S3 credentials
launchctl kickstart -k gui/$(id -u)/com.ihv.s3-mount
launchctl kickstart -k gui/$(id -u)/com.ihv.cephfs-mount
launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
```

Prerequisites:

- `rclone` (official binary recommended — see <https://rclone.org/downloads/>)
- `macFUSE` (`brew install --cask macfuse`; may require reboot)
- CephFS WebDAV server deployed (`storage/k8s/cephfs-webdav.yaml`)
