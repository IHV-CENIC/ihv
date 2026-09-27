# March 25 video counterpart recovery audit

Read-only checks on September 24, 2026. The Mac Studio was reached through UniFi Teleport.
Evidence is in `tmp/sorting-older10b-20260919/review.json`,
`tmp/march25-recovery-search-20260924.txt`, and `tmp/march25-nextcloud-receipts-20260924.txt`.
No source folder or chunk was moved or deleted.

## Current copies

| Capture                | Missing D video                        | Complete size in Nextcloud log | Current Mac Studio and S3 state                           |
| ---------------------- | -------------------------------------- | -----------------------------: | --------------------------------------------------------- |
| `DJI_202603251241_001` | `DJI_20260325124259_0001_D_point0.MP4` |            3,759,664,217 bytes | SRT exists. Complete MP4 absent                           |
| `DJI_202603251254_002` | `DJI_20260325125705_0001_D_point0.MP4` |            3,760,161,160 bytes | SRT and chunks 0–2 exist. Complete MP4 and chunk 3 absent |

The external `IHV-UPLOAD` folder and NVMe mirror have the same gaps. A filename scan of `IHV`
on the Mac Studio, `IHV-UPLOAD`, quarantine, backup quarantine, bisync bootstrap, and
i360studio trees found no complete MP4. It found only the three chunks of the second video in
each working copy. A search of Downloads on the Mac Studio, Movies, Pictures, Desktop, and
Trash found no complete file. There is no Time Machine backup listed for that host. The S3
unsorted paths have no current complete MP4, no earlier object version for either exact key,
and only chunks 0–2 for the second video. Each current chunk is 1,073,741,824 bytes. Based on
the complete file size in the sync log, the fourth chunk would be 538,935,688 bytes.

## Transfer history and decision

The March 25 Nextcloud sync log records status 201 entries for the two complete videos at
19:46:49 and 19:49:27 UTC. It records later status 200 entries for chunks 0–2 of the second
video and a status 204 entry for the first complete video at 20:42:43 UTC. These are sync
receipts, not proof that the server still holds either file. The current sync journal lists the
three chunks but neither complete MP4.

On September 24, authenticated Nextcloud WebDAV returned 200 for each live capture folder, but
404 for both exact complete MP4 paths and the fourth chunk of the second video. The current
account has a deleted-file DAV listing with 84,392 entries besides its root. It contained
neither exact video name, neither capture folder name, nor an `_unsorted` folder. Its one
deleted `m3m` folder held only two October 2025 captures. The live `IHV-UPLOAD` share is owned
by `jjgraham`. The same account received 403 when it requested the deleted files of that owner.
The owner-side trash therefore remains unverified. The Nextcloud browser trash view could not
finish loading the large listing, so it gave no other file evidence.

Keep both source folders on their integrity holds. Keep all three chunks in S3 and on the Mac
Studio. Do not join them into a video: the final chunk is absent. Do not move or process either
capture as a complete video set. Recovery requires a current complete copy from the drone card,
another backup, or deleted files held by the share owner. Verify its full size and content
before removing the holds or moving either folder.

## September 27 follow-up

The mounted S3 source folders still lack both exact complete MP4s. The second folder still has
only transport chunks 0–2. No drone card is mounted on this workstation. The share owner's
deleted files remain unverified because the current Nextcloud account cannot read that owner's
trash. The source holds and surviving chunks remain in place while an owner-side check or
original backup is requested.
