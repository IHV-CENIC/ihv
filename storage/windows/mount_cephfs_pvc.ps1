# Mount the IHV CephFS PVC WebDAV endpoint as a Windows drive letter.
#
# The cluster exposes the ihv-data-cephfs PVC through storage/k8s/cephfs-webdav.yaml.
# This script mounts that WebDAV endpoint as the local ihv-cephfs drive with rclone + WinFsp.
#
# Prerequisites:
#   winget install Rclone.Rclone
#   winget install WinFsp.WinFsp
#   $env:WEBDAV_USER and $env:WEBDAV_PASS
#
# Example:
#   .\storage\windows\mount_cephfs_pvc.ps1 -DriveLetter Z:

[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z]:$')]
    [string]$DriveLetter = "Z:",

    [string]$WebDavUrl = $(if ($env:WEBDAV_URL) { $env:WEBDAV_URL } else { "https://cephfs-ihv-cenic.nrp-nautilus.io" }),
    [string]$WebDavUser = $env:WEBDAV_USER,
    [string]$WebDavPass = $env:WEBDAV_PASS,
    [string]$Rclone = "rclone",
    [string]$LogDir = $(Join-Path $env:LOCALAPPDATA "IHV\Logs"),
    [switch]$ReadOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Confirm-RequiredValue {
    param(
        [string]$Name,
        [string]$Value,
        [string]$Hint
    )
    if ([string]::IsNullOrWhiteSpace($Value)) {
        throw "$Name is required. $Hint"
    }
}

function Confirm-RequiredCommand {
    param([string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "$Name was not found in PATH. Install rclone with: winget install Rclone.Rclone"
    }
}

Confirm-RequiredCommand $Rclone
Confirm-RequiredValue "WEBDAV_USER" $WebDavUser "Set `$env:WEBDAV_USER before running this script."
Confirm-RequiredValue "WEBDAV_PASS" $WebDavPass "Set `$env:WEBDAV_PASS before running this script."

if (Test-Path "$DriveLetter\") {
    throw "Drive $DriveLetter already exists. Choose another letter or unmount it first."
}

$configDir = Join-Path $env:LOCALAPPDATA "IHV"
$configPath = Join-Path $configDir "rclone-cephfs-webdav.conf"
New-Item -ItemType Directory -Force -Path $configDir | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$obscuredPass = (& $Rclone obscure $WebDavPass).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($obscuredPass)) {
    throw "rclone could not obscure WEBDAV_PASS."
}

@"
[ihv-cephfs]
type = webdav
url = $WebDavUrl
vendor = other
user = $WebDavUser
pass = $obscuredPass
"@ | Set-Content -Encoding UTF8 -Path $configPath

$mountArgs = @(
    "mount",
    "ihv-cephfs:",
    $DriveLetter,
    "--config", $configPath,
    "--vfs-cache-mode", "writes",
    "--dir-cache-time", "15m",
    "--attr-timeout", "1m",
    "--poll-interval", "0",
    "--log-file", (Join-Path $LogDir "ihv-cephfs-mount.log"),
    "--log-level", "INFO",
    "--volname", "ihv-cephfs"
)

if ($ReadOnly) {
    $mountArgs += "--read-only"
}

Write-Output "Mounting $WebDavUrl at $DriveLetter"
Write-Output "Leave this PowerShell window open while the drive is mounted."
& $Rclone @mountArgs
if ($LASTEXITCODE -ne 0) {
    throw "rclone mount exited with status $LASTEXITCODE."
}
