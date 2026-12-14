# How the originals of the Nextcloud chunks were lost (December 14)

On December 14 we read the Nextcloud client logs, sync journals, and settings on the Mac
Studio, and the S3 object versions. We moved and deleted nothing. The raw lines are in
[nextcloud-originals-1214.log](nextcloud-originals-1214.log). The September 24
[recovery audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/MARCH25_VIDEO_RECOVERY_AUDIT.md)
records the earlier searches.

## Result

Both March originals were on the Mac Studio, and its Nextcloud client uploaded each one. Two
different events then removed them. S3 never held a complete copy, so bucket versioning cannot
restore either video.

| Video                                  | Bytes         | What happened                                                                                                                         |
| -------------------------------------- | ------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `DJI_20260325124259_0001_D_point0.MP4` | 3,759,664,217 | The upload ended with HTTP 201. The local file then disappeared, and the client deleted the server copy.                              |
| `DJI_20260325125705_0001_D_point0.MP4` | 3,760,161,160 | The upload ended with HTTP 201. The server then listed chunk-named pieces in place of the file, so the client removed its local copy. |
| Three June 26 F videos                 | Not known     | No sync log covers June 26. The journal shows the second pattern: one 1 GiB chunk beside complete sibling videos.                     |

## First March video: a local delete reached the server

- At 19:46:49 UTC on March 25, the client uploaded the file. The server answered 201 and gave
  it fileId `19524213`.
- The sync run from 20:42:40 UTC did one action. It removed the file on the server (direction
  up, HTTP 204). The run before it ended at 20:38:59 UTC, so the local file disappeared in
  those 3 minutes 41 seconds. The log does not show what removed it.
- The delete went to the Nextcloud server over WebDAV. The share owner's trash is the one
  server-side place that the September 24 audit could not read (HTTP 403).

## Second March video: the server kept pieces

- At 19:49:27 UTC the client uploaded the file. The server answered 201 and gave it fileId
  `19524379`.
- The next run, from 19:49:44 UTC, removed the local file (direction down). The server listing
  no longer held the file.
- At 19:49:45 UTC the client downloaded chunks 4-0, 4-1, and 4-2 (1,073,741,824 bytes each).
  Chunk 4-2 has fileId `19524379` and the same ETag as the complete upload. Chunk 4-3 never
  appears.
- The setting `moveToTrash=true` was on, and the sync folder was `/Users/ihv/Nextcloud/`. So
  the client moved the local file to `~/.Trash`. That Trash is empty now, and it last changed
  at 17:54 UTC on August 6.

The same sequence hit `LRV_20260723_092316_01_001.lrv` (1,915,408,700 bytes) on July 24. The
upload at 21:24:35 UTC ended with 201. A local remove followed, and at 21:25:53 UTC the client
downloaded chunk 2-0 with the same fileId `21235576` and ETag. Five such July chunks now sit in
`IHV-UPLOAD/_quarantine/I360/`.

The config backups show client 4.0.8 from March 25 to July 28. The server was 33.0.0.16 in
March and 33.0.5.1 in July. It runs 35.0.2.2 now, with client 35.0.3.

## S3

The first S3 write to either March folder was at 02:05:57 UTC on March 26. That is 5 hours 23
minutes after the server delete of the first video. The two folders hold 153 and 155 versions
and no delete marker. No version has either full size. Bucket versioning keeps overwritten and
deleted objects, but these videos never reached the bucket.

## June videos

No client sync log covers the time from 21:51 UTC on June 24 to 23:49 UTC on July 9. The sync
folder was `/Volumes/ihv-cenic-nvme/IHV-UPLOAD/`, and `moveToTrash` was on. The Trash of our
user on that volume is empty, and it last changed at 22:24 UTC on August 6.

## Glasses video, August 20

The chunk `_unsorted/glasses/video-6388_singular_display.mov-chunking-1343836188-2-0` (part 1
of 2) appeared on the NVMe at 17:47 UTC on August 20. The client was 34.0.2. No sync log covers
that day. Neither Trash changed after August 6, so the client did not move a local original to
the Trash that day. The original `.mov` is on no Mac Studio volume and in no S3 version. S3
holds only the `.xmp` sidecar, which the sorter moved to `_unsorted/NO_GPS/2026-08-18/glasses/`
on September 13. The chunk is only on the NVMe, so the audit does not see it.

## Monitoring gap

The watchdog audit scans `/Volumes/ihv-studio-ext/IHV-UPLOAD/_unsorted`. The client syncs
`/Volumes/ihv-cenic-nvme/IHV-UPLOAD/`, and bisync excludes `*-chunking-*-*-*` in
`storage/macos/run-ihv-upload-bisync.sh`. So a new chunk never reaches the scanned tree. The
NVMe journal lists 12 chunk files: the 6 that the audit reports, 5 Insta360 preview chunks in
`_quarantine/I360/`, and the August glasses chunk.

When the client removes a local original after a server change, `moveToTrash=true` keeps the
file in the Trash of that volume until someone empties it. An alert on a new chunk gives us
that time to copy the original back.
