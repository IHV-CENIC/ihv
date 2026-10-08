# October 8 CephFS WebDAV mount recovery

## Scope

This recovery preserves the Mac's CephFS mount configuration, cache, credentials, and shared
claim. It does not change the S3 mount, SMB mount, VPNs, Kubernetes deployment, or ingress. The
server still uses `ihv-data-cephfs-west-v1`. Prior CVAT backup source changes are outside this
slice. Their final aggregate rerun was blocked by this mount failure.

## Evidence and limits

Earlier PowerShell startup remained blocked in `statfs` for several minutes. The Mac's CephFS
WebDAV mount and authenticated endpoint requests timed out. The server Pod was Ready, which did
not establish application access. A graceful stop logged an unmount, but kernel waits
continued. Later the original LaunchAgent ran again, with the same mount settings. This did not
establish recovery because a fresh PowerShell command still timed out.

The October 8 recovery loop compares public requests, a direct Pod tunnel, mounted filesystems,
and PowerShell startup. Its first run times out on public and direct HEAD requests. Quota
requests return HTTP 207, and filesystem checks pass. A later run returns HTTP 200 for both
HEAD requests and HTTP 207 for both quota requests. PowerShell finishes in 5.7 seconds. The
three-second startup threshold was too short for that measured run. After the reload, another
startup exceeds ten seconds. A separate measured command completes in 13.6 seconds. Its process
sample contains no thread stacks, so it cannot explain that delay. The failed ten-second check
remains in the evidence. No production timeout or cache setting changes.

All sixteen mounted filesystems respond in the bounded checks. Three Windows mount tests pass.
The native rclone binary is arm64 with `cmount` support. The earlier architecture failure does
not explain this incident. The server's sampled CPU use is below its limit. No deployment,
server image, ingress, credential, or VPN change occurs between the failing and passing loops.
The evidence does not establish why the earlier endpoint and filesystem waits cleared.

The public endpoint currently uses the connected UniFi Teleport route. Two authenticated HEAD
requests on that route and two bound to `en0` return HTTP 200 in about 0.4 seconds. The
comparison does not reproduce the earlier failure. It changes no VPN profile or connection.

An existing 61,768-byte navigation file matches SHA-256
`01041430f4aaeb749e5f79690ca8dc5748be39e74eb3f49efc181065709d88ac` through public access, the
Pod tunnel, and the Mac mount. Source hashes before and after the reads match. One direct read
initially times out at five seconds. Its later complete read passes in 1.6 seconds. The initial
timeout remains part of the evidence.

A private disposable directory under `_cvat/` qualifies both directions. A 64-byte local write
flushes to WebDAV and returns the exact bytes. A seeded remote file returns exact bytes through
the mount. Cleanup verifies each owned payload before deletion, then checks the directory is
empty and absent. All probe directories are absent. No production file is replaced or deleted.

The first write probe expected a new remote file to appear immediately in an already cached
directory. That assertion failed. Its local writeback passed, and cleanup completed. The
corrected probe seeds the remote file before the first directory lookup. It retains the
configured five-minute directory cache. This qualifies a fresh-path read, without claiming
immediate visibility for remote changes to a cached directory.

The first diagnostic uses `fork` after HTTP requests and emits a Python warning. Its
replacement uses bounded subprocesses. Diagnostic scripts and failed evidence stay outside the
repository. No regression test simulates the unresolved physical mount or network cause.
Existing Windows tests exercise the actual PowerShell command surface.

## Runtime reconciliation

The maintained wrapper's usage comment contradicted its restart note. The comment now uses
`launchctl stop` followed by `launchctl start`. The installed wrapper matches the maintained
source. Its mode and owner remain unchanged. The source already preserves failures from
password obscuring before export; the installed copy now includes that existing repair.

All canary writes are verified and cleaned before the reload. A cache log reports no active
users, pending uploads, or uploads in progress. The graceful stop reaches PID absence before
the fresh start. The reload initially fails with `Resource busy` while macFUSE cleanup is
incomplete. A later automatic retry registers the mount and leaves the managed process running.
The check now requires the exact path to be a macFUSE mount as well as a running LaunchAgent.
Filesystem checks alone can pass on the underlying directory when a mount is absent. The
LaunchAgent configuration hash remains unchanged. The reload retains the mount path, remote,
cache mode, cache limit, writeback delay, and directory cache interval.

A post-reload complete read matches the same 61,768-byte file hash. A separate PowerShell
command finishes in 13.2 seconds within a thirty-second diagnostic bound. This establishes
completion for that run. It does not explain the variable startup time or erase the earlier
ten-second failure.

## Recovery procedure

1. Verify a fresh cache log has no active users or uploads.
2. Stop the CephFS mount agent:

   ```bash
   launchctl stop com.ihv.cephfs-mount
   ```

3. Verify the old process is absent and the path has no macFUSE mount.
4. Start the CephFS mount agent:

   ```bash
   launchctl start com.ihv.cephfs-mount
   ```

5. Verify the exact path is a macFUSE mount before a complete file read.
6. Qualify writeback with a disposable owned file.

Keep the cache and existing configuration. Preserve other mounts and VPNs. Do not treat a
running process, registered mount, or Ready server Pod as successful file access.

## Acceptance

The actual managed macFUSE mount, post-reload complete file hash, and disposable write checks
pass. All 110 original claim identities and specifications match. The final `make all` exits
zero with 4,665 warning-strict main tests, eight existing skips, and 148 Dagster tests. Its
format, lint, type, and build checks pass. Both independent final reviews report no
implementation blockers. The transient endpoint and filesystem cause remains a separate
investigation. Evidence is in
`../../../ihv-health-evidence/2026-10-08-webdav-recovery-20261008T162227Z/`.
