# No media loss on the Mac Studio (December 14)

We lost the originals of two March videos, three June videos, five July Insta360 previews, and
one August glasses video. Each one existed only in a two-way sync folder on the Mac Studio, and
S3 never held a copy.
[How the originals were lost](../../dev/pass6-followups-1213/mac/nextcloud-originals-1214.md)

Rule from December 14: no sync tool, cleanup step, or single person action can destroy the last
copy of a media file.

## Decisions (December 14)

- Implement phases 1 and 2 below.
- A change on the Nextcloud server must never delete or change a Mac Studio file.
- The Mac Studio is the only uploader to the Nextcloud shares. There is no pull from the
  server. A file that exists only on the server raises an alert.
- When the Mac Studio removes a file, the push moves the server copy into a dated holding
  folder on Nextcloud. It does not delete it.

## Loss paths today

| Step                                     | Loss path                                                                                             |
| ---------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Nextcloud client, `IHV-UPLOAD` and `IHV` | Two-way. A local delete removes the server copy, and a server change removes the local file.          |
| Trash                                    | The client moves a removed file to the Trash. A person can empty it.                                  |
| bisync, NVMe and external `IHV-UPLOAD`   | Two-way, up to 10 deletes in each run.                                                                |
| Pre-upload reconciler                    | It deletes verified local duplicates. The deletes then reach the NVMe and Nextcloud.                  |
| Nightly upload                           | Copy-only, but once a day at 10:00 UTC. New media has no S3 copy for up to 24 hours.                  |
| Checks                                   | The Nextcloud audit scans only the external `_unsorted` tree. No check finds a sidecar without video. |

The S3 bucket keeps every version (no lifecycle rule), and the East mirror only copies.

## Usage facts

- The two `IHV-UPLOAD` trees hold the same 507,795 entries, apart from the bisync filters. Only
  the external drive holds `IHV/` (the sorted tree) and the quarantine folders.
- From June to July, the client logs show 19,664 to 31,464 uploads for each log file, 13,293
  renames and 55,424 removals on the server, and 1 to 5 downloads. The downloads were the chunk
  files. The `IHV` share shows uploads only.
- Both volumes are APFS, so each file has a birth time on the volume. A copy from a card keeps
  the camera's modification time, so a selection by modification time misses new copies.

## Phase 1

### 1. Land new media in S3 within 15 minutes

- A launchd job runs every 5 minutes. It walks both `IHV-UPLOAD` trees with the nightly raw
  filters.
- It selects a file when its path, size, and modification time are not in its landing ledger,
  and its inode change time is at least 5 minutes old, so the file is no longer being written.
- It copies the selected files to `IHV_UPLOAD/<path>` with rclone, then records each file in
  the ledger. The ledger is on the internal disk.
- The first run seeds the ledger with each file born before the start of the last successful
  nightly run. The nightly owns those files.
- It holds the local media-tree lock and the S3 inventory lock while it copies. When either
  lock is busy, it skips the run and records the reason.
- It writes a state file. A watchdog check fails when the last success is more than 60 minutes
  old, or when a settled file has waited more than 60 minutes.

### 2. Check every Mac Studio tree

- The Nextcloud chunk audit scans the NVMe `IHV-UPLOAD`, the external `IHV-UPLOAD`, and `IHV`.
- A sidecar check fails on a sidecar without its media file in the same folder: DJI `.SRT`
  without `.MP4`, Insta360 `.lrv` without its `.insv`, and glasses `.xmp` without `.mov`.
- A Trash check fails on a media file in `~/.Trash` or in the Trash of our user on each volume.
- A holding check reports new files in the holding folders of steps 3 and 4.

## Phase 2

### 3. The reconciler holds duplicates

The pre-upload reconciler moves a verified duplicate into a holding folder outside the synced
trees. It no longer deletes it.

### 4. bisync holds deleted and replaced files

bisync uses `--backup-dir1` and `--backup-dir2`, so a delete or a replacement on either drive
moves the old file into a holding folder on the same volume.

### 5. One-way push to Nextcloud

- An rclone WebDAV remote with a Nextcloud app password replaces the client sync of both
  shares.
- After each landing run, the push copies the new files to the server.
- Once a day, a full `rclone sync` with `--backup-dir` moves each server file that the Mac
  Studio removed into a dated holding folder on the server.
- A server file that the Mac Studio never had raises an alert.
- Cutover: pause both client folders, run the full sync as a dry run, review it, then turn it
  on.
- Before cutover, we need a Nextcloud app password in a Mac environment file.

## Progress

- December 14: plan and decisions recorded.
