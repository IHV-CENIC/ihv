# Mount the IHV S3 bucket as a Windows drive letter with rclone + WinFsp.
#
# Prerequisites:
#   winget install Rclone.Rclone
#   winget install WinFsp.WinFsp
#   $env:AWS_ACCESS_KEY_ID and $env:AWS_SECRET_ACCESS_KEY
#
# Example:
#   .\storage\windows\mount_s3_bucket.ps1 -DriveLetter S:

[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z]:$')]
    [string]$DriveLetter = "S:",

    [string]$Bucket = "ihv-cenic",
    [string]$EndpointUrl = $(if ($env:S3_ENDPOINT_URL) { $env:S3_ENDPOINT_URL } else { "https://s3-west.nrp-nautilus.io" }),
    [string]$AccessKeyId = $env:AWS_ACCESS_KEY_ID,
    [string]$SecretAccessKey = $env:AWS_SECRET_ACCESS_KEY,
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
Confirm-RequiredValue "AWS_ACCESS_KEY_ID" $AccessKeyId "Set `$env:AWS_ACCESS_KEY_ID before running this script."
Confirm-RequiredValue "AWS_SECRET_ACCESS_KEY" $SecretAccessKey "Set `$env:AWS_SECRET_ACCESS_KEY before running this script."

if (Test-Path "$DriveLetter\") {
    throw "Drive $DriveLetter already exists. Choose another letter or unmount it first."
}

$configDir = Join-Path $env:LOCALAPPDATA "IHV"
$configPath = Join-Path $configDir "rclone-s3-$Bucket.conf"
New-Item -ItemType Directory -Force -Path $configDir | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

@"
[ihv-s3]
type = s3
provider = Ceph
env_auth = false
access_key_id = $AccessKeyId
secret_access_key = $SecretAccessKey
endpoint = $EndpointUrl
force_path_style = true
acl = private
"@ | Set-Content -Encoding UTF8 -Path $configPath

$mountArgs = @(
    "mount",
    "ihv-s3:$Bucket",
    $DriveLetter,
    "--config", $configPath,
    "--vfs-cache-mode", "writes",
    "--dir-cache-time", "15m",
    "--attr-timeout", "1m",
    "--poll-interval", "0",
    "--log-file", (Join-Path $LogDir "ihv-s3-mount.log"),
    "--log-level", "INFO"
)

if ($ReadOnly) {
    $mountArgs += "--read-only"
}

Write-Output "Mounting s3://$Bucket at $DriveLetter"
Write-Output "Leave this PowerShell window open while the drive is mounted."
& $Rclone @mountArgs
if ($LASTEXITCODE -ne 0) {
    throw "rclone mount exited with status $LASTEXITCODE."
}
