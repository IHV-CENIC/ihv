# Nextcloud chunks: hold, S3 copy, and rebuild

On December 15 we held the six orphaned Nextcloud chunks, copied them to S3, and rebuilt the
March 25 video from its three chunks in the cluster. The rebuilt video is in S3 next to its
`.SRT`, and the Mac Studio does not hold it. We also rebuilt the start of the three June 26
videos from their chunk 0.

## Hold and S3 copy

- From 07:01:37 to 07:02:22 UTC the 12 chunk files, 6 on each drive, moved into
  `IHV-UPLOAD-HOLD/chunks/20261215T070137Z/` on `/Volumes/ihv-studio-ext` and
  `/Volumes/ihv-cenic-nvme`. Inode, size, modification time, and SHA-1 stayed the same, and the
  two drives hold equal copies. [Move](move-20261215T070137Z.log)
- From 07:03:30 to 07:04:55 UTC, `rclone copy --immutable` copied the 6 chunks to
  `s3://ihv-cenic/_recovery/nextcloud-chunks/20261215T070137Z/`. `rclone check` matched all 6
  by size and MD5. [Copy](upload.log) and [check](upload-check.log)
- S3 already held the same 6 chunks under `IHV_UPLOAD/_unsorted/M3M/`, with equal sizes.
- We keep the local hold copies. The `media-holds` check reports them.

## Rebuild of the March 25 video

`DJI_20260325125705_0001_D_point0.MP4` had 3,760,161,160 bytes. Its three chunks hold the first
3 GiB, which is 85.7% of the file. The header still holds the original `mdat` size of
3,758,925,531 bytes, but the index (`moov`) at the end of the file is lost.

| Attempt | Method                      | Result                                                  |
| ------- | --------------------------- | ------------------------------------------------------- |
| 1       | `untrunc` with a reference  | 1 packet of 1.48 MB. `untrunc` does not know `djmd`.    |
| 2       | `untrunc -s`                | At 49.6% when the 3-hour Job deadline stopped it.       |
| 3       | Our parser and `ffmpeg`     | 10,809 frames, but each frame played 40 times too long. |
| 4       | Timestamp fix for attempt 3 | 10,809 frames in 360.661 seconds, with no decode error. |

- The reference is `DJI_20260325130406_0003_D_point0.MP4` from the same flight folder. Its
  index shows the data layout from byte 512. Each frame is one `djmd` record, one `dbgi`
  record, and one H.264 frame of NAL units with 4-byte lengths, in that order.
- The parser walks the lost file frame by frame. It writes an Annex-B H.264 stream with the SPS
  and PPS of the reference. `ffmpeg` then muxes the stream with `-c copy`, so nothing is
  encoded again. The rebuild drops the `djmd` and `dbgi` telemetry tracks. The `.SRT` file
  holds the same telemetry.
- Two checks ran before the lost file. The parser output for the whole reference equals the
  sample table of the reference for all 6,781 frames. The rebuilt reference decodes to the same
  pixels as the reference (decoded MD5 `df8206af…`).
- In the lost file the parser stopped 161,287 bytes before the end, at the frame that the end
  of the data cuts. The 10,809 frames are 85.69% of the 12,614 `.SRT` entries.
- Debian `ffmpeg` 5.1 used a different time base for the `setts` filter than `ffmpeg` 9.1 on
  the workstation. So attempt 3 gave each frame 40,040 ticks of 1/30000 second. Attempt 4 set
  each timestamp to N × 1001 on the same time base, and the decoded MD5 stayed `da191408…`.

The result is in `s3://ihv-cenic/_recovery/nextcloud-chunks/20261215T070137Z/rebuilt-4/`:

- `DJI_20260325125705_0001_D_point0.rebuilt.MP4`, 3,156,204,337 bytes, SHA-1
  `98da13f0d3489d73840e7e22841597f81fe3ce98`.
- H.264 High, 1920x1080, 30000/1001 frames per second, 10,809 frames, 360.661 seconds. The full
  decode reports no error.
- `.SRT` entry 10,809 ends at 00:06:00.659, which is the end of the video.
- The frames at 5%, 50%, and 95% show the vineyard with no damaged blocks.

At 17:41 UTC on December 15 we deleted the outputs of attempt 1 in `rebuilt/` (10 objects) and
of attempt 3 in `rebuilt-3/` (14 objects). The bucket keeps versions, and no lifecycle rule
removes them, so their noncurrent versions stay. [Delete](delete-failed-rebuilds.log) Attempt 2
published nothing. The Job for attempt 3 holds the parser and the reference check.
[Attempts 1 and 2](rebuild-1-2.log), [attempt 3 Job](rebuild-job-3.yaml),
[attempt 3 log](rebuild-3.log), [attempt 4 Job](rebuild-job-4.yaml), and
[attempt 4 log](rebuild-4.log)

## Placement of the rebuilt video

On December 15 we chose to put the rebuilt video next to its `.SRT`, and to keep `.rebuilt` in
the name so that no tool or person takes it for the complete original.

- At 17:11 UTC a server-side `rclone copyto --immutable` copied the file to
  `s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/DJI_202603251254_002/DJI_20260325125705_0001_D_point0.rebuilt.MP4`.
  The size and the stored MD5 `47fca8b3…` equal the source in `rebuilt-4/`.
- A full download of the new object gave SHA-1 `98da13f0d3489d73840e7e22841597f81fe3ce98`, the
  same as the rebuild. [Copy and SHA-1](place.log)
- The copy in `rebuilt-4/` stays. The Mac Studio does not get the file, because the bisync runs
  only between the two Mac drives and nothing copies S3 to the Mac.
- The nightly sorter reads its CephFS copy of `IHV_UPLOAD/_unsorted` and writes only reports to
  S3 `_test/`, so it does not change the S3 folder.

## Eleven more chunk files

The first three-tree audit at 07:59 UTC found 11 more chunk files. Each is chunk 0 of 2, and no
complete file is next to it. The audit at 13:59 UTC confirmed all 11 (11 GiB), so
`nextcloud-temp-files` fails again.

On December 15 we chose to hold the 11 files like the six. From 17:21:20 to 17:22:02 UTC they
moved into `IHV-UPLOAD-HOLD/chunks/20261215T172120Z/` on their own drives. The move waited for
a bisync run and held the media-tree lock. Inode, size, modification time, and SHA-1 stayed the
same. `IHV-UPLOAD` on both drives now holds no chunk file. [Move](move-20261215T172120Z.log)

- The audit result stays cached for 6 hours, so the check passes at the first audit after 19:59
  UTC. No audit starts during a bisync run.
- The `media-holds` check reports the 11 newly held files once.

The audit at 19:59:49 UTC found no orphaned chunk in the three trees, and
`nextcloud-temp-files` passes from 20:01 UTC. The `media-holds` check fails for 6 hours after
it first sees a held file, so it passes again at about 23:22 UTC.

| Original file                                       | Copies of the chunk                      | Complete original                                |
| --------------------------------------------------- | ---------------------------------------- | ------------------------------------------------ |
| 5 previews `_quarantine/I360/LRV_2026072[34]_*.lrv` | NVMe, external, and S3 `IHV_UPLOAD/`     | Each `.insv` original (about 42.5 GB) is in S3.  |
| `_unsorted/glasses/video-6388_singular_display.mov` | NVMe, and S3 `_recovery/` from 10:59 UTC | None. It is a lost original in the findings doc. |

- The `.insv` originals are in `IHV/SORTED/BLOCKS/` in S3. The `.lrv` previews are small copies
  of them.
- The glasses chunk was only on the NVMe drive, so we copied it to
  `s3://ihv-cenic/_recovery/nextcloud-chunks/20261215T105852Z/_unsorted/glasses/`. The file on
  the Mac did not change. [Copy](glasses-archive.log)
- The glasses chunk holds 1 GiB of the 1,095,354,401-byte `mdat`, which is 98%. The QuickTime
  index at the end is lost. A rebuild needs a reference video from the same glasses.
- [Findings doc](../../../../../storage/recovery/media-sidecar-findings.md)

## Two chunk files in IHV/SORTED

A scan of both drives on December 15 found two more chunk files on the NVMe drive, in
`IHV/SORTED/UGCS/Ca-Cc/2026-07-30/m3m/`. Each is chunk 0 of 4 of an `F` video from July 30. The
audit does not scan `IHV/SORTED`, so it does not report them.

- The complete `.MP4` and `.SRT` of each video are next to its chunk on the Mac and in S3, with
  equal sizes. Each Mac `.MP4` decodes to about 7:01, with 12,635 and 12,627 frames.
- We decided that the two chunks need no copy, because the originals are complete. They stay in
  place. Deletion needs our OK for each file. [Check](sorted-chunks.log)

## June chunks

Each of the three June chunks is chunk 0, so it starts at the file header. On December 15 the
cluster Job `ihv-chunk-rebuild-20261215-june` rebuilt the start of each June video, from 17:51
to 18:10 UTC.

- The reference is `DJI_20260626124634_0001_F_point0.MP4` from the flight folder
  `DJI_202606261243_006`. Its `avcC` holds the same SPS and PPS as the March video. Its index
  has no `ctts` box, so each frame shows in decode order, and the attempt 4 timestamps apply.
- The reference round trip passed. The parser matched the index for all 8,426 frames with no
  unwalked byte. The rebuilt reference has the same timestamps and decoded MD5 (`2c6362c9…`) as
  the original.
- Each chunk matched the SHA-1 of the hold move. Each rebuild kept its decoded MD5 through the
  timestamp fix and decodes with no error.

| Video                                | Original `mdat` bytes | Chunk share | Frames | Length (s) | Rebuilt bytes | SHA-1       |
| ------------------------------------ | --------------------- | ----------- | ------ | ---------- | ------------- | ----------- |
| `DJI_20260626104359_0003_F_point182` | 3,235,434,728         | 33.2%       | 4,191  | 139.840    | 1,049,280,997 | `3e4ea406…` |
| `DJI_20260626112237_0004_F_point533` | 1,706,436,724         | 62.9%       | 4,192  | 139.874    | 1,049,395,244 | `c98406d5…` |
| `DJI_20260626130340_0003_F_point218` | 2,981,101,064         | 36.0%       | 4,191  | 139.840    | 1,049,513,166 | `2cf98daf…` |

- The `F` videos are false-color views. The frames at 5%, 50%, and 95% show the vineyard and
  the horizon with no damaged blocks.
- The results are in `s3://ihv-cenic/_recovery/nextcloud-chunks/20261215T070137Z/rebuilt-june/`
  as `<video>.rebuilt.MP4`, with their logs and frame grabs.
- [Fetch, rebuild, and publish](rebuild-june.log) and [Job](rebuild-job-june.yaml)
- At 18:14 UTC on December 15 we copied each video into its flight folder in S3
  `IHV_UPLOAD/_unsorted/M3M/`, with `.rebuilt` in the name, as with the March video. A
  server-side `rclone copyto --immutable` made each copy. A full download of each copy matched
  the SHA-1 from the Job. The copies in `rebuilt-june/` stay. [Copies](place-june.log)
- We keep the noncurrent versions of the deleted `rebuilt/` and `rebuilt-3/` outputs.
