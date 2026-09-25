# May 29 secondary H4 video review

Reviewed on 2026-09-23. Source: `IHV_UPLOAD/_unsorted/M3M/DJI_202605291338_005`. This review
records the source links and keeps the existing holds.

## Decision

Keep the proposed Cb link and its 22.346% track estimate. The same-day Cb group estimate
remains 97.973%. The May 29 native still scan supplies most of that area. Record H4 as a
**secondary, observed, unresolved** link. Keep the full 1338_005 source at its unsorted path.
Keep its execution and processing holds. Future Cb reviews must include the H4 pass. The Cb
crop does not rule out H4.

The H4 camera positions and video samples show a separate H4 pass. Its optical area and row
coverage need review. The earlier pitch-only GPS estimate of 11.837% remains a clue. The
same-day native H4 `DJI_202605291257_002` companion estimate is 90.646%. This oblique video
lacks approval as a joint ODM input. Its camera angle fails the native near-nadir image rule
for an orthomosaic.

## September 25 optical follow-up

A read-only Mac Studio review extracted 32 D-camera frames from the same source. Twenty-two
frames sample the three H4-position intervals; ten sample earlier portions of the Cb flight.
The local MP4 files were not changed.

- Video `0001` at 60, 150, and 240 seconds shows vineyard rows along the Cb track. At 330
  seconds it shows a road and trees. This supports the retained Cb video association, not a new
  native-still or orthomosaic coverage claim.
- Video `0002` at 60 and 120 seconds is largely blocked by nearby grass. Its H4-position
  interval from 209 to 317 seconds includes clear rows at 225, 270, and 285 seconds, mixed
  vegetation at 240 seconds, a wider field at 300 seconds, and a wider view near a road at 315
  seconds.
- Video `0003` at 60, 180, and 300 seconds is also largely grass-obscured. Its short
  H4-position interval at 408 to 420 seconds changes from a wide view to a parking area and
  vines. GPS position inside H4 is not proof that the camera viewed H4 vines.
- Video `0004` begins near parked cars. Frames at 50 through 190 seconds show vineyard rows
  with a pond in the background; the view changes to a wider landscape near 210 seconds. Its
  camera positions are inside or near H4 for most of this interval.

The source is a single oblique video survey with visually distinct Cb and H4-position passes.
Keep one physical folder and record both links. Treat the footage as contextual video, not as
an ODM orthomosaic input. The samples do not establish the exact ground footprint of the H4
frames: gimbal yaw changes, the lens is oblique, and nearby H5, H2, roads, and vegetation can
enter the view. The 11.837% pitch-only H4 estimate is not measured optical coverage. Keep the
H4 quantitative scope and processing hold open. A calibrated video-footprint review or a
clearly bounded manual ground-feature match is needed before assigning an H4 coverage ratio.

## Evidence

The live source still has 16 objects and 25,395,266,532 bytes. Names, sizes, and ETags match
the September 19 list. The set holds four pairs of D/F videos and eight SRT files. We moved and
deleted no files. The SRT reads matched all eight saved SHA-256 values. The D MP4 frame reads
used the listed ETags. D and F record the same flight. Count each flight path once.

- `0002_D_point57` starts at 13:52:30. The track crosses H4 and its 20 m buffer from 209 to 317
  seconds. Of 109 one-second samples, 97 lie inside H4. At 230 seconds, the video shows vines
  near a parking area. At 265 seconds, it shows rows. At 300 seconds, it shows a wider, slanted
  view of the vineyard.
- `0003_D_point40` starts at 13:59:31. The track reaches H4 from 408 to 420 seconds. Eight of
  13 samples lie inside H4. This is a short shift into the next video.
- `0004_D_point4` starts at 14:06:32. The track stays near H4 from 1 to 211 seconds. Of 211
  samples, 208 lie inside H4. Frames at 30 and 100 seconds show vineyard rows. The frame at 180
  seconds shows parked cars. GPS inside H4 can still face away from vines.

The first D/F video has no one-second samples in H4 or its 20 m buffer. The second and fourth
videos carry the main H4 pass. Pitch varies from about 0° to −20°. Yaw also changes. The track
envelope gives no firm view of the ground area. Keep the H4 link unresolved and keep the
processing hold.

The read-only analysis and frames are in `tmp/sorting-older10c-20260919/`: `review_h4.py`,
`h4-review.json`, `sample_h4_frames.py`, and `h4-frames-contact.jpg`. The prior `review.json`
retains the Cb proposal and H4 candidate. It also records both holds. Its
`coverage-pitch-measurements.json` holds the Cb and H4 area estimates.

## Release condition

Resolve the H4 video ground footprint against the H4 boundary before a move or quantitative
assignment. The reviewed Cb and H4-position segments are contextual video. Apply the
native-header and near-nadir rules before any joint orthomosaic approval. Keep each D/F video
with its SRT file.

The September 25 contact sheets and all 32 sample frames are archived at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-h4-optical-review-20260925/evidence.tgz`.
The archive's SHA-256 is `183016c14cde63786c441d985f170c5b2553b52a59f80de3b5f4478302d97141`; an
S3 readback matched it. Its manifest lists each frame time and SHA-256. Local copies are under
`tmp/may29-h4-optical-review-20260925/`.
