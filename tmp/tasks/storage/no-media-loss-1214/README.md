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
| bisync, NVMe and external `IHV-UPLOAD`   | Two-way. `--max-delete 10` is a percentage, about 50,000 files.                                       |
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
- A copy with `cp -p` or the Finder keeps the source's birth and modification times. A copy or
  a rename always sets a new inode change time, so the change time shows when a file arrived. A
  folder move does not change the change times of the files in the folder.
- In the 90 days to December 14, 17,343 of 17,344 new files of 1 MB or more reached the NVMe
  tree first. bisync copied them to the external tree after a median of 85 minutes.
- A metadata walk takes 8 seconds on the NVMe tree and 4 minutes on the external tree.
  [Probes](mac/tree-probe.txt)

## Phase 1

### 1. Land new media in S3 within 15 minutes

- A launchd job runs every 5 minutes. It walks the NVMe `IHV-UPLOAD` tree on each run and the
  external tree once an hour, with the nightly raw filters. New media reaches the NVMe first,
  and the hourly walk limits the delay for a file that reaches only the external tree.
- It selects a file when its path, size, and modification time are not in its landing ledger,
  and its inode change time is at least 5 minutes old, so the file is no longer being written.
  A ledger finds a folder moved in from the same volume, which a change-time window misses.
- It copies the selected files to `IHV_UPLOAD/<path>` with rclone, then records each file in
  the ledger. The ledger is on the internal disk.
- The first walk of the external tree seeds the ledger with each file whose inode change time
  is before the start of the last successful nightly run. The nightly uploads that tree, so it
  owns those files. A folder that the seed walk cannot read stops the seed.
- The NVMe tree never seeds, because the nightly does not read it. It waits for the external
  seed, and then it lands each file version that the ledger does not have.
- It holds the local media-tree lock only while it walks and selects. When the lock is busy, it
  skips the run and records the holder. It copies after it releases the lock, so a long upload
  does not block bisync or the nightly.
- It does not take the S3 inventory lock. It only adds objects and versions, like the copy-only
  nightly, and the Dagster reports hold that lock from 03:00 UTC each night.
- It writes a state file with the status, the counts, the last success, and the last complete
  walk of each tree. A settled file lands in the run that finds it, so the age of the last
  success limits how long new media waits.
- The watchdog `media-landing` check fails on one failing run, an unknown status, no successful
  run, or no complete tree walk. It also fails when the last success is more than 60 minutes
  old or the stalest tree walk is more than 3 hours old. Decision (December 14): while the
  nightly holds the lock, both limits extend to the nightly's own 36-hour deadline.

### 2. Check every Mac Studio tree

- The Nextcloud chunk audit scans the NVMe `IHV-UPLOAD`, the external `IHV-UPLOAD`, and `IHV`.
- Decisions (December 14): a tracked doc lists the known sidecar findings, and the check alerts
  only on findings that are not in it. A sidecar passes when its media is in any of the three
  trees. A pair split across folders is a finding, recorded in the same doc. New files in a
  holding folder raise one alert for each batch.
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
- December 14, 18:43 UTC: the reconciler and bisync holds run on the Mac from `46fa44ec`. A
  bisync run exited 0, and a reconciler dry run planned the same 2 moves as before.
  [Deploy](mac/holds-deploy.log)
- December 14, 19:30 UTC: the landing agent runs on the Mac from `b28f70f1`. Its first run
  seeded 507,794 external files in 7 minutes and copied none, because each NVMe file version
  matched an external one. The next run walked only the NVMe tree in 14 seconds.
  [Deploy](mac/landing-deploy.log)
- December 14, 22:55 UTC: the watchdog `media-landing` check runs on the Mac from `85f718eb`.
  Its first run passed, with the last success 319 seconds old. In the 35 landing runs since
  19:30 UTC, 28 succeeded and 7 skipped behind bisync. [Deploy](mac/watchdog-deploy.log)
- December 15, 02:08 UTC: the chunk audit scans both `IHV-UPLOAD` trees and `IHV` on the Mac
  from `e764a989`. Its preflight deferred the fresh audit behind bisync and kept the cached
  verdict of 6 orphaned chunks.
- December 15, 02:43 UTC: the `media-sidecars`, `media-trash`, and `media-holds` checks run on
  the Mac from `ea1b93dd`. The launchd runs list each Trash folder without a permission error.
  No Trash holds media, and the holding folders are empty. The sidecar check waits for the next
  fresh tree walk. [Deploy](mac/sidecars-deploy.log)
- December 15, 05:12 UTC: the Nextcloud app password is in `~/.config/ihv/nextcloud-push.env`
  on the Mac. A size check and a dry run of the push found each share equal to the Mac trees,
  apart from 4 files with a different modification time. No file is only on the server.
  [Review](mac/nextcloud-push-review.md)
- December 15, 06:49 UTC: the Nextcloud client is quit with both folders paused, and
  `com.ihv.nextcloud-push` runs every 10 minutes. The first sync held the 4 older server
  versions in `IHV-PUSH-HOLD/`. Nextcloud answered 403 when one 3.5 GiB upload finished, but a
  download check found the server copy equal to the Mac. The second sync found every file
  equal, and the `nextcloud-push` watchdog check passes.
  [Deploy](mac/nextcloud-push-deploy.log)
- December 15, 07:04 UTC: the six chunks are in `IHV-UPLOAD-HOLD/chunks/20261215T070137Z/` on
  both drives and in `_recovery/nextcloud-chunks/` in S3. [Chunks](chunks/README.md)
- December 15, 07:59 UTC: the first three-tree walk found only the 11 rows of the findings doc.
  It also found 11 more chunk files. One of them was only on the NVMe drive, and S3 holds a
  copy of it from 10:59 UTC. [Chunks](chunks/README.md#eleven-more-chunk-files)
- December 15, 10:47 UTC: a cluster Job rebuilt the first 6:00.66 minutes of the March 25 video
  from its three chunks. [Rebuild](chunks/README.md#rebuild-of-the-march-25-video)
