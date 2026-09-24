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

Review the full H4 video against the H4 boundary before a move or new assignment. Record the
visible area and intended use for both the H4 and Cb segments. Apply the native-header and
near-nadir rules before any joint orthomosaic approval. Keep each D/F video with its SRT file.
