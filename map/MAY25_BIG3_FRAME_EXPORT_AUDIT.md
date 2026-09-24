# May 25 Big 3 video-frame export audit

Read-only S3 and media review on September 24, 2026. Evidence is in
`tmp/may25-frame-audit-20260924/`. The source now resides at
`IHV/SORTED/UGCS/Big-3/2026-05-25/m3m/DJI_202605251334_004/`. The old unsorted path has no
current objects. This audit made no changes to files, the queue, or the catalog.

## Inventory and timing

The live folder has 12,647 objects and 87,097,443,602 bytes. It holds six MP4 videos, six SRT
files, 12,632 TIFFs, and three support files. All TIFFs sit under
`DJI_20260525133707_0001_F_point0_frames/`. Their indices run from 0 through 12,631 without
gaps. The TIFF count equals the first F video's frame count and its SRT count. A fresh video
decode differs from the first TIFF by at most three 8 bit channel levels. The mean channel
difference is 0.354. These checks support the video export link, though the decoded frame is
not an exact pixel copy.

| Video pair    | D frames | F frames | SRT time span     | F video duration |
| ------------- | -------: | -------: | ----------------- | ---------------: |
| `133707_0001` |   12,618 |   12,632 | 13:37:07–13:44:08 |        421.488 s |
| `134408_0002` |   12,612 |   12,625 | 13:44:08–13:51:09 |        421.254 s |
| `135109_0003` |    5,829 |    5,836 | 13:51:09–13:54:24 |        194.728 s |

All six main video streams use H.264, 1,920 × 1,080 pixels, and 30,000/1,001 frames per second.
Each MP4 also has data streams and a smaller MJPEG stream. Every SRT row has GPS, time, and
gimbal pose. Its `FrameCnt` sequence has no gaps and matches the main video frame count. SRT
times never go back or jump over one second. The median step is 33 ms. The three F parts meet
within tens of milliseconds. D and F frame counts differ. Pair each video with its own SRT by
filename and count.

## Sensor layout and sampling decision

Five sampled TIFFs include the first, middle, and last. Each has 1,920 × 1,080 pixels and three
channels labeled red, green, and blue. The software tag is `Lavc62.28.101`. The files have no
map reference, ground transform, or GPS tags. All sampled values are multiples of 257. This
fits 8 bit video values expanded to 16 bit TIFF storage. The contact sheet shows false color
crops and land outside the crop. These are video frames. They lack native M3M spectral bands
and calibration. Their SRT pose data stays in separate files.

The SRT positions move about 9.93 m per 30 frames at the median. At full rate, adjacent frames
are about 0.33 m apart along the flight. All frames would add much repeated imagery. They may
also include blur or views outside the crop. One frame per second would be about 10 m apart.
The video and SRT do not prove ground footprint, overlap, or sharpness at that step. This audit
approves no ODM sample. A later video trial must check all three F parts, measure overlap from
valid camera geometry, choose sharp crop views, link each frame to its SRT pose, and compare a
small reconstruction. Keep these TIFFs out of the native multispectral still-photo path.

No catalog dataset or review-queue row matches this capture ID. No current Job for this capture
was found. Keep the source files in place until a video processing decision is made.
