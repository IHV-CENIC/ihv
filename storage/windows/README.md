# Windows Storage Mounts

Windows field machines can mount the project S3 bucket and the CephFS WebDAV endpoint as drive
letters with `rclone` and WinFsp. The mount process must keep running, so keep the PowerShell
window open until you unmount the drive.

## Prerequisites

Run PowerShell as the target Windows user:

```powershell
winget install Rclone.Rclone
winget install WinFsp.WinFsp
```

Restart PowerShell after installing so `rclone.exe` is on `PATH`.

## Mount S3

The S3 script mounts `s3://ihv-cenic` at `S:` by default.

```powershell
$env:AWS_ACCESS_KEY_ID = "..."
$env:AWS_SECRET_ACCESS_KEY = "..."
$env:S3_ENDPOINT_URL = "https://s3-west.nrp-nautilus.io"

.\storage\windows\mount_s3_bucket.ps1
```

Use a different drive letter when `S:` is already taken:

```powershell
.\storage\windows\mount_s3_bucket.ps1 -DriveLetter X:
```

## Mount CephFS

`storage/k8s/cephfs-webdav.yaml` publishes the CephFS PVC as WebDAV. The script mounts that
endpoint as `Z:` by default and labels the drive `ihv-cephfs`.

```powershell
$env:WEBDAV_URL = "https://cephfs-ihv-cenic.nrp-nautilus.io"
$env:WEBDAV_USER = "..."
$env:WEBDAV_PASS = "..."

.\storage\windows\mount_cephfs_pvc.ps1
```

Use a different drive letter when `Z:` is already taken:

```powershell
.\storage\windows\mount_cephfs_pvc.ps1 -DriveLetter Y:
```

## Unmount

Stop the foreground `rclone mount` process with `Ctrl+C`. If Windows still shows the drive
letter afterward, run:

```powershell
Get-Process rclone | Stop-Process
```

Use the process cleanup only when you have no other important `rclone` job on the machine.

## Local Config Files

The scripts write per-user rclone config files under:

```text
%LOCALAPPDATA%\IHV\
```

Those files contain mount credentials for the current Windows user. Delete them after rotating
credentials or when decommissioning a workstation.
