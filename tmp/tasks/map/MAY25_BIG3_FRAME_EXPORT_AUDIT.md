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

## September 27 D-camera RGB preflight

A new read-only review checked all six source SRT files. Their frame sequences have no gaps,
and their timestamps do not go backward or jump over one second. All 62,152 SRT rows report a
gimbal pitch between −90.0° and −89.9°. The three D streams contain 31,059 RGB frames. The
three F streams contain 31,093 false-color frames. Each local SRT copy matched the current S3
object by size and SHA-256. The first D video has 3,761,302,926 bytes on both the Mac Studio
and S3; its full bytes were not compared in this review.

Samples at 30-second intervals across the three D videos show vineyard rows mixed with trees,
pond, roads, and work areas. Aircraft centers lie inside the Big 3 UgCS route boundary for
94.75% to 98.84% of each D stream. That route boundary includes non-crop views, so the count
does not measure vineyard coverage or viewed-ground footprint. The sampled D frames support an
RGB candidate, not native multispectral bands or a complete mosaic.

A 12-second window at 240–252 seconds in the first D video supplied 36 RGB frames at 3 fps.
SIFT matching at 960 × 540 pixels found at least 1,882 inliers in each of 35 adjacent pairs and
at least 745 in each of 33 one-second pairs. The minimum homography overlap was 83.65% for
adjacent pairs and 63.07% for one-second pairs. After the source-PTS correction below, all 36
frames link to the nearest D SRT aircraft sample within 0.008 seconds. The SRT clock's UTC
offset is unverified. These results support local overlap in one pass; they do not prove
cross-pass point identity, camera calibration, ground position, or full Big 3 coverage.

The
[RGB preflight evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may25-big3-rgb-preflight-20260927/evidence.tgz)
contains the six SRT files, extraction and review scripts, sample frames, contact sheets, pair
measurements, and nominal-time SRT links superseded below. It has 52,027,407 bytes and SHA-256
`275467ad01e7b33b65595fc0abc7640ca086768d89e5371fa4e86e84da6fb314`. S3 readback matched. Keep
the video processing hold. Use the D stream for RGB and keep the F TIFF export out of the
native multispectral path. The next section records a second-pass trial.

## September 27 two-pass sparse trial

A second 12-second D-camera window at 318–330 seconds revisits the road and vineyard edge about
22–23 m from the first window's last camera positions. It supplied 36 more RGB frames at 3 fps.
After the source-PTS correction below, each frame links to its nearest D SRT sample within
0.014 seconds. A 72-frame COLMAP trial at 960 × 540 pixels registered all 36 frames from each
pass in one sparse model. It used 390 nearby within-pass pairs and 144 cross-pass pairs sampled
at 1 fps. The trial fixed a `SIMPLE_RADIAL` camera at 640 px focal length; that calibration has
not been independently verified.

The model has 67,716 sparse points, 2,892 of which have observations in both passes. It has 104
verified cross-pass image pairs with at least 15 matches and 80 with at least 50. The mean
reprojection error is 0.306 px. This is evidence of a connected local reconstruction, though
repeated vineyard rows may produce misleading matches. A similarity fit of all 72 camera
centers to corrected SRT positions has 0.54 m horizontal RMS residual. Fitting only the first
pass predicts the second with 1.64 m horizontal RMS residual. Fitting only the second predicts
the first with 0.89 m. The reconstructed pass lengths are 94.40 m and 93.02 m at the combined
fit scale. The SRT pass lengths are 92.49 m and 91.08 m. These checks use the SRT path that
selected the windows. They do not measure ground-position accuracy.

Keep the raster trial on hold until camera calibration and full-route geometry are checked.
Then choose sharp crop-only D frames and run an isolated multi-pass RGB trial. Inspect its
native valid pixels, row geometry, and optical crop coverage before considering publication.
The F TIFFs remain video exports, not native multispectral source images.

The
[two-pass evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may25-big3-two-pass-20260927/evidence.tgz)
contains the sparse model, match database, 72 trial images, second-pass source frames, D SRT,
frame links, review scripts, and measured reports. Its original SRT links used nominal output
times; the correction archive below supersedes them. The first-pass source frames are in the
RGB preflight archive above. The two-pass archive has 172,489,170 bytes and SHA-256
`3f6ed408eeb67bbc26f2b2f456ac89a6e262db4c83710b0e92565907fadd7c87`; mounted S3 readback
matched.

## September 27 camera-parameter sensitivity check

COLMAP bundle adjustment refined the same 72-frame sparse model with focal length and radial
distortion free. Its focal length moved from the fixed 640 px trial value to 567.22 px at 960 ×
540 resolution. Its radial term became −0.0101. Mean reprojection error changed from 0.306 px
to 0.305 px. With corrected SRT links, the combined fit improves from 0.54 m to 0.47 m
horizontal RMS. The first-pass fit predicts the second with 1.25 m horizontal RMS error, down
from 1.64 m. The adjustment does not independently calibrate the video lens. The source video's
field of view and distortion correction remain unverified, and the sampled windows cover only a
small part of Big 3.

The
[camera sensitivity evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may25-big3-focal-review-20260927/evidence.tgz)
contains the refined model, camera values, COLMAP logs, and the original nominal-time path
comparisons. The corrected path comparisons are in the archive below. It has 25,258,120 bytes
and SHA-256 `f05b969684e8ef314cba72c9cbc338768c0deec7279ee042f0ce143e67e932e5`. Mounted S3
readback matched. Keep independent camera and full-route checks open before a raster trial.

## September 27 selected-frame timing correction and wider route check

The earlier SRT links used the FFmpeg output frame grid. A new FFmpeg `showinfo` pass matched
each output frame's checksum to its input frame and recovered the source presentation time. The
two 3 fps windows selected frames 0.140–0.163 seconds later than their nominal times. The new 1
fps windows selected frames 0.472–0.494 seconds later. Re-linking the original 72 frames to SRT
changed the fixed-camera first-to-second pass residual from 5.02 m to 1.64 m. The
refined-camera residual changed from 4.48 m to 1.25 m. The earlier residuals in the archives
above are superseded; their source frames and sparse models remain usable.

A one-second SRT screen across all three D videos ranked 65 time-separated, opposite-yaw window
pairs whose aircraft centers came within 25 m. Aircraft-center proximity is not a
ground-overlap measure. Two pairs, early in the first D video and near the pond in the second,
showed shared road, tree, and vine features. Their single-frame screens found 541 and 407
homography inliers. Each separate 1 fps COLMAP trial registered all 24 frames in one model. The
early pair had 10,843 sparse points observed from both passes and 0.68 m first-to-second SRT
residual. The pond pair had 6,571 such points and 0.72 m residual. Selected source frames
linked to their nearest SRT samples within 0.015 seconds. These three local pairs support
cross-pass image geometry at sampled route locations. They do not verify the third D video's
crop coverage, the whole route, an independent camera calibration, or ground accuracy.

See the
[timing and wider-route evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may25-big3-pts-wide-route-20260927/evidence.tgz).
It contains the FFmpeg source-PTS logs, corrected and nominal SRT links, and full SRT revisit
screen. It also has 48 new source frames, match previews, both sparse models, scripts, and path
comparisons. The archive has 128,568,080 bytes and SHA-256
`745b41e6cbcc9321c33f29084b23312f85cbac9c7092018c6fdb48441462b163`. Mounted S3 readback
matched. Keep the RGB raster trial held pending independent video intrinsics, a
third-video/full-route screen, and crop-only input selection.

## September 27 same-day camera metadata check

Two D JPGs from the May 25 Big 2 set report an M3M camera, 12.3 mm focal length, 24 mm
full-frame equivalent, no digital zoom, and 1,920 × 1,080 pixels. All 31,059 rows in the three
Big 3 D SRT files report a 24.00 focal value and 1.00 digital zoom. The Big 3 D video is also
1,920 × 1,080 pixels. If its horizontal view matches the JPGs, the 24 mm equivalent gives
`960 × 24 / 36 = 640` px at the trial width. This supports the fixed trial setting as a
conditional estimate.

The checked video tags give no focal length or digital zoom, and do not specify its crop or
distortion correction. A Big 2 JPG and a nearby Big 2 video frame show the same area from
changing camera poses, so they do not prove equal fields of view. The 567 px COLMAP
self-calibration is also not an independent lens measurement. Keep the intrinsics task open
until the video crop and distortion are verified against a suitable calibration source or
independent control.

The
[camera metadata evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may25-big3-camera-metadata-20260927/evidence.tgz)
contains the parsed tags, D SRT files, two comparison frames, and the calculation. It has
2,679,452 bytes and SHA-256 `8c87dd5cb1a3be9d5fe933613ed0560cee250a7027e3b9f9751a487f6111f2a9`.
Mounted S3 readback matched.

## September 27 third D video and file-boundary trial

A five-second sample from the third D video yielded 39 source frames across 2.47–192.49
seconds. FFmpeg input and output checksums identified each selected source frame. Each frame
links to its nearest D SRT row within 0.016 seconds. The contact sheet shows vineyard rows
mixed with dirt road, trees, open ground, buildings, and pond. The late views contain much
non-crop ground. This screen does not select sharp crop-only frames or establish full-route
crop coverage.

The full SRT revisit screen found a pair across the second and third D files: 360–372 seconds
in the second video and 0–12 seconds in the third. Their aircraft centers are about 22–25 m
apart with opposite yaw. A one-second sample supplied 12 frames from each file. All 24 frames
registered in one fixed-camera sparse model at 960 × 540 pixels. The model has 18,535 points;
9,610 have observations from both files. It has 122 verified cross-file image pairs, including
114 with at least 50 matches. The selected source frames link to D SRT rows within 0.014
seconds. A similarity fit using the second-file pass predicts the third-file SRT centers at
1.00 m horizontal RMS; the reverse fit gives 0.92 m. A midpoint image pair had 105 homography
inliers. Its plotted matches cluster mainly on repetitive vine rows, so that pair alone cannot
rule out false row correspondences. The model and SRT path support a local file-boundary link.
They do not verify lens calibration, independent ground accuracy, or a complete crop-only
route.

The
[third-video evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may25-big3-third-d-20260927/evidence.tgz)
contains the 39-frame contact and source-PTS links, both file-boundary source-frame windows,
the sparse model and match database, review scripts, and route revisit screen. It has
96,691,288 bytes and SHA-256
`925cfe0750055cf5fd5f4fdc17681e2a373a088e50df007c2769c4515979b6b6`. Mounted S3 readback
matched. Keep independent video intrinsics, full-route geometry, sharp crop-only selection, and
the raster trial open.
