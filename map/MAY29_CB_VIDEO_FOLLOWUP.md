# May 29 Cb video follow-up

Reviewed September 25, 2026. Source:
`IHV/SORTED/BLOCKS/Cb/2026-05-29/m3m/DJI_202605291411_006/`. This folder is separate from the
earlier May 29 `DJI_202605291338_005` Cb and H4 video survey.

## Decision

September 28 decision: Do not use oblique or mixed-view video frames from this source to make
an orthomosaic. The sampled raster windows have about −30.4° gimbal pitch, and the first D
video spans roughly −90° to +3°. Retain the sparse trials below as diagnostic evidence only;
do not continue them as a route to a Cb raster. Keep the source video as context. The existing
frame-extraction hold is not an approval to process video frames for an orthomosaic.

Keep the Cb link and its earlier 14.32% track estimate. The same-day Cb group estimate is
97.973%. Native still photos supply most of that estimate. This folder has three D/F video
pairs and six SRT files. It has no native survey photos. Use it as context video. Keep its
frame-extraction hold. The track and frames do not measure optical area or approve ODM input.

Do not add an H4 coverage link. We sampled 1,026 D camera positions, one per second. None lay
inside H4 or within 20 m. The closest was 28 m away. Later wide views may show ground beyond
the camera position. These samples cannot rule out H4 in every frame. The earlier `1338_005`
source still has a distinct H4 pass. Keep that link open.

## Source and optical evidence

The current S3 prefix lists 12 files. The three D MP4s and SRT files on the Studio match the
current S3 MD5 hashes and sizes. `ffprobe` reads the D videos at 421.154, 420.921, and 186.820
seconds. The track samples use the D SRT files. Each paired F file records the same flight.
Count each flight path once.

| D video | One-second samples | Cb-position intervals | Closest H4 distance | Sampled views                                                           |
| ------- | -----------------: | --------------------- | ------------------: | ----------------------------------------------------------------------- |
| `0001`  |                420 | 1–420 s               |               468 m | Vineyard rows at 30–390 s; views change from wide to close and oblique. |
| `0002`  |                420 | 1–8 s                 |                41 m | Wide vineyard at 60 and 390 s; near-ground grass at 210 s.              |
| `0003`  |                186 | 10–22 and 64–70 s     |                28 m | Wide vineyard at 60 s; grass and nearby vegetation at 150 s.            |

The D SRT files have 12,622, 12,615, and 5,580 GPS and pose rows. All sampled positions in the
first video are inside Cb. Its gimbal pitch ranges from about −90° to +3°. Yaw also changes.
The later videos change view direction too. Camera positions do not measure ground area. The
14.32% track estimate is not optical coverage.

The archive holds the read-only scripts, three D SRT files, source hash record, Cb and H4
boundaries, 12 sampled D frames, and contact sheet. It is at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-optical-review-20260925/evidence.tgz`.
The archive SHA-256 is `82327ac2700e9b6ff31769d6a153eb5f81a7b4cd41388dacf23559138bab61de`. S3
readback matched it. The local review directory is `tmp/may29-1411-review-20260925/`. No source
file or hold changed in this review.

## September 27 frame feasibility sample

The first D video is 3,763,233,607 bytes in the current S3 object. We extracted two 12-second
windows at 210 and 330 seconds at 3 frames per second. We also extracted the 210-second window
at 6 frames per second. All 144 frames are 1920×1080. The SRT places both windows on moving Cb
passes with a stable −30.4° gimbal pitch. Their paths come within 5.24 m by GPS, but the camera
views face opposite directions. The sample is a local test, not a survey-wide frame plan.

SIFT matches on 960×540 copies of the 6 fps window found 172–422 geometric inliers between each
adjacent pair. The median was 290 across 71 pairs. At a two-frame gap, the minimum was 23 and
the median was 71. At a one-second gap, many pairs had fewer than eight ratio matches. The 3
fps windows each had a continuous adjacent-pair chain, with at least 40 and 38 inliers in the
210- and 330-second windows. A test across the last six frames of each 3 fps window found at
most six inliers, including tests after rotating the second view by 180°. It did not establish
a cross-pass link. Inlier spread is feature support, not image or ground overlap.

The sample supports a bounded sparse reconstruction of one 6 fps pass. It does not verify a
georeferenced Cb mosaic, native valid pixels, cross-pass geometry, or optical coverage. Keep
the frame-extraction and raster hold. The scripts, match reports, extraction settings, and
hashes of all 144 extracted frames are at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-frame-feasibility-20260927/evidence.tgz`.
Its SHA-256 is `f9e654b60c8c70c7e10b1b8a3aa4cc2ca0aa936e6d59c7975c2be91f045a8de1`; S3 readback
matched. The local work is in `tmp/may29-1411-frame-trial-20260927/`.

## September 27 sparse pass trial

A bounded COLMAP 4.2 trial used all 72 frames from the 210–222 second, 6 fps window. It resized
the frames to 960×540 and matched nearby frames in time. The first `SIMPLE_RADIAL` model let
COLMAP refine its 1,152 px starting focal length. It registered all 72 images and 30,991 sparse
points, but refined the focal length to 418.86 px. After an unconstrained 3D similarity fit to
the timed SRT positions, its camera path had 20.95 m horizontal RMS error. Its fitted path was
44.66 m while the SRT path was 82.61 m.

A second model kept the same frame features and matches but fixed the focal length at 640 px
and radial term at zero. It registered all 72 images and 24,654 sparse points, with 0.307 px
mean reprojection error. Its fitted camera path was 82.15 m with 0.219 m horizontal RMS error
and 0.408 m maximum error against SRT. A similarity fit from the first 36 camera poses
predicted the last 36 at 0.249 m horizontal RMS. The reverse half-pass check had 0.223 m held
RMS. All sparse points lay below the median aircraft altitude after the fit. Their 5th to 95th
percentile heights were 4.24–8.47 m below it.

The 640 px focal length is a trial setting, not an independently verified camera calibration.
The half-pass check holds out SRT positions from the fit, but both halves share one COLMAP
reconstruction. These checks support local sparse camera geometry for this short pass. They do
not establish a link to the opposite pass, a ground-controlled raster, valid pixels, or Cb
optical coverage. Keep the Cb raster hold. The two model binaries, scripts, settings, logs,
camera-path reports, and frame hashes are at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-sparse-trial-20260927/evidence.tgz`.
Its SHA-256 is `ec8ae41e50e96ee2bc7812adb6fc73c7232ab774f37dc36989c0d51407a877cb`; S3 readback
matched.

## Independent moving pass

We extracted 72 frames at 6 fps from 330–342 seconds of the same D video. This pass flies in
the opposite direction from the first trial. A separate COLMAP model used the same fixed 640 px
focal setting and registered all 72 frames. It contains 28,420 sparse points and has 0.284 px
mean reprojection error. After a free 3D similarity fit, its camera path has 0.250 m horizontal
RMS error against timed SRT positions. The fitted path is 82.70 m; SRT records 83.19 m. The
model scale is 6.659 m per model unit, compared with 6.578 m in the first pass.

This independent moving pass supports the diagnostic focal setting. It does not provide native
camera intrinsics or prove that the two passes share matched ground points. Keep the raster
hold until cross-pass geometry and optical coverage pass review. The second model, reports,
settings, and frame hashes are at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-independent-pass-20260927/evidence.tgz`.
Its SHA-256 is `46366826c71bf8e0970dc1f5ebeb183fb98ada717d9055fd0b4bce68f5eb800f`; S3 readback
matched.

## Cross-pass frame screen

The two 12-second windows have a 5.09 m closest aircraft-position pair in the timed SRT. Of
5,184 possible frame pairs, 52 have camera positions within 12 m. We selected up to five
nearest pairs per first-window frame, giving 40 pairs. We tested each with the second view at
zero and 180 degrees. The 80 SIFT and homography tests found at most 14 ratio matches and six
geometric inliers. No tested pair supplies a reliable shared-point link. Aircraft proximity
does not prove that the cameras see the same ground.

This screen covers only the two sampled windows. A full-video view and GPS review may find
other overlap. Keep the Cb raster hold and test a viable cross-pass link before dense output.
The scripts, candidate list, match report, and frame hashes are at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-cross-pass-20260927/evidence.tgz`.
Its SHA-256 is `62ef48852922d12946c56426d0c8bb1756fbcee7d8138fb8db952007a2af93fe`; S3 readback
matched.

## Other revisit and joined geometry

The current first D video is 3,763,233,607 bytes in S3, version
`RLVRPprh.RdBHeEJ2kWSe68hraZexMT`. A new read-only sample took 54 frames at 3 fps from each of
195–213 and 264–282 seconds. Timed SRT positions and gimbal angles selected 140 nearby
cross-pass pairs. The strongest OpenCV homography had 35 inliers spread over 53.8% of its first
frame. Visual inspection shows the same vineyard rows. COLMAP found 158 cross-pass geometric
edges with at least 15 correspondences; the strongest had 288. These matches warrant a joint
geometry test, but repeated vineyard structure can also produce false correspondences.

A fixed 640 px focal length, 108-frame COLMAP trial reconstructed 30 first-pass and 53
second-pass frames in one model with 0.734 px mean reprojection error. After a free 3D fit to
timed SRT positions, its camera path missed by 13.401 m horizontal RMS. A fit using only the
first-pass cameras predicted the second pass at 23.610 m RMS. Separate reconstructions from the
same match database fit their own SRT paths at 0.428 m RMS for 30 first-pass frames and 0.400 m
RMS for all 54 second-pass frames. Their path lengths agree with SRT within 0.8 m and 0.4 m.
The joint failure is therefore not explained by a poor fit of either isolated path. The trial
does not identify whether repeated-row matches, calibration, or another assumption caused the
joint error.

Keep the Cb raster hold. Resolve the joint camera-path conflict and verify the camera model or
independent ground correspondences before using a cross-pass reconstruction. No dense raster,
native valid-pixel area, or public asset was made. The full match database, three sparse
models, reports, source identity, scripts, and hashes of all 108 frames are in the
[revisit evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-revisit-20260927/evidence.tgz).
Its SHA-256 is `978c90897aaaccf15dabc05a352713bc5e11650590fe0e99c9179cf3f5ee42ff`; exact S3
readback passed.

## Cross-pass match filter sensitivity

All 158 unfiltered cross-pass edges with at least 15 verified correspondences join camera
positions within 8.21 m in the timed SRT. The unfiltered graph still produced the 13.401 m
camera-path error above. A diagnostic filter kept stronger, closer cross-pass pairs while
leaving every within-pass edge unchanged. Three settings retained 60 pairs at 50 inliers and 5
m, 34 pairs at 75 inliers and 4 m, and 26 pairs at 100 inliers and 4 m.

Each filtered model registered 30 first-pass and all 54 second-pass frames. Their joined paths
fit SRT at 0.561–0.569 m horizontal RMS. A transform fitted on the first pass predicted the
second at 1.894–1.914 m RMS. The result is stable across these nearby thresholds and supports a
local shared-scene link in the sampled windows. It does not prove which excluded match or graph
interaction distorted the unfiltered model.

The filter used SRT proximity, so residuals against the same SRT are consistency evidence, not
an independent ground-accuracy check. The 640 px focal length remains a trial setting; native
video intrinsics and the rest of the intended frame path are not verified. Keep the Cb raster
hold until those checks and optical coverage pass. The three filtered models, scripts, match
lists, and reports are in the
[filter sensitivity archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-revisit-20260927/filter-sensitivity-evidence.tgz).
Its SHA-256 is `ca6221c7958c509338bf9b3eacc642dab730fcbc84c6f57e092f0b1409873f10`; exact S3
readback passed.

## Full oblique interval match screen

We sampled the first D video's 165–420 second interval at 3 fps and 960×540 pixels. The 765
frames cover six alternating passes with a stable −30.4° gimbal pitch. Timed SRT positions put
successive same-direction paths within 1.79–3.10 m at their closest aircraft positions. This is
a camera-path measure, not an optical-area measure.

SIFT and homography checks found at least 17 inliers between each of 764 neighboring frame
pairs; the median was 62. The weakest two links cross the turn at 204.67–205.33 seconds, with
17 inliers each. They need care in a sparse model. We also tested 2,865 SRT-selected revisit
pairs. Candidate selection used aircraft distance under 12 m, gimbal yaw difference under 25°,
pitch difference under 10°, and up to five closest later-pass frames per earlier-pass frame.

| Same-direction passes | Pairs tested | Best inliers | Pairs with at least 25 inliers |
| --------------------- | -----------: | -----------: | -----------------------------: |
| NE1–NE2               |          455 |           36 |                              3 |
| NE2–NE3               |          605 |           61 |                             36 |
| SW1–SW2               |          470 |          105 |                             24 |
| SW2–SW3               |          500 |           27 |                              2 |
| NE1–NE3               |          455 |            7 |                              0 |
| SW1–SW3               |          380 |           14 |                              0 |

This extends the frame screen to the full oblique interval and finds several possible
consecutive-pass links. The long-gap pairs have no tested link with 25 inliers. Inlier counts
can reflect repeated vineyard rows; they do not establish a consistent six-pass sparse model,
native camera calibration, independent location accuracy, or Cb optical coverage. Next,
reconstruct the 765-frame interval with selected revisit matches and examine the weak turn and
SW2–SW3 link. Then verify intrinsics or independent control before a held raster.

The
[full interval screen archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-full-oblique-20260927/evidence.tgz)
contains the sampled frames and hashes, source identity, SRT, scripts, and pair reports. Its
SHA-256 is `ad3ddfd32f7bf85d49828e1df881ee7faa6068cb9a4b6bd84b92f095a6c18c96`; exact S3
readback passed. Keep the Cb frame-extraction and raster hold.

## Conditional camera focal check

Three D JPGs from the separate May 29 `DJI_202605291330_004` M3M set report a 12.3 mm focal
length, a 24.0 mm full-frame equivalent, and 5280×3956 pixels. If the first D video uses the
same full horizontal view, resizing its 1920-pixel width to 960 pixels gives a nominal focal
length of `960 × 24 / 36 = 640` pixels. This supports the trial setting through same-day camera
evidence, under that view assumption.

The video's parsed container tags show 1920×1080 H.264 but no focal length or distortion value.
The JPG tags do not show whether video uses a horizontal crop, digital zoom, stabilization
crop, or different distortion correction. The 640 px setting is still a conditional estimate.
Keep the native-calibration or independent-control task open before a held raster.

The
[focal evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-full-oblique-20260927/focal-evidence.tgz)
contains the parsed metadata, three still-image S3 version IDs, and the calculation. Its
SHA-256 is `5e208ab65cd7937ef8577f5769bb2b6c49e5ece972ca70055f4e13628efc484c`; exact S3
readback passed.

## Full oblique interval sparse trial

A fixed 640 px COLMAP model used all 765 frames from the 165–420 second interval. Its match
graph held 4,569 nearby frame pairs and 61 selected revisit pairs. The largest model registered
all 765 images and 124,720 sparse points, with 0.482 px mean reprojection error. A free 3D fit
of its camera centers to timed SRT positions missed by 91.593 m horizontal RMS. Its largest
camera step was 2,227.77 model units between 205.0 and 205.33 seconds, where SRT reports 1.409
m. Complete registration and low reprojection error did not produce a credible flight path.

Removing local matches that cross this turn in a copy of the match graph did not repair the
path. That model registered 764 images and missed SRT by 82.038 m RMS. A separate filter kept
nearby frame matches and retained 44 of the 61 revisit edges with at least 75 verified COLMAP
inliers and less than 4 m SRT camera separation. It registered all 765 images with 0.373 px
mean reprojection error. The SRT path error fell to 21.891 m RMS, but the path still jumped at
204.67–205.0 and 281.67–282.0 seconds. Those model steps were 2.848 and 3.667 units, versus the
0.086-unit median adjacent step. The SRT steps were 1.173 and 1.033 m. Small turn-only and
turn-plus-revisit subsets split into separate models; they did not isolate a single bad match.

The stronger revisit selection used SRT distance, so its improved fit to that SRT is a
consistency check rather than independent accuracy evidence. The diagnostic gate requires all
765 frames, at most 5 m SRT RMS, and no adjacent model step over ten times the median. All
three full models fail. Next, isolate the local edges at both failing turns while retaining the
stronger revisit graph, and check six-pass path continuity. Also verify video intrinsics or
independent ground control and optical coverage before any Cb raster. Keep the frame-extraction
and raster holds. No published asset changed.

The full trial database, three model binaries, settings, scripts, reports, and frame hashes are
in the
[full sparse evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-full-oblique-20260927/full-sparse-evidence.tar.zst).
Its SHA-256 is `7983284c3d124728db129a2de75a4e867b17959ee1f47fb993276d39448a49f3`. The sampled
frames and SRT are in the earlier full interval screen archive. Direct S3 readback matched the
archive size and SHA-256.

## Turn-edge isolation

The stronger revisit graph has one local 121–122 edge with 194 COLMAP verified inliers across
the first large path jump. A copy of the graph with only this edge removed remained connected
through other matches, but its model omitted frame 121. It registered 764 images and 124,304
points, with 0.527 px mean reprojection error. Its horizontal SRT path error rose from 21.891
to 91.450 m RMS. Its largest path step crossed frames 120–122 at 2,523.546 model units; SRT
reports 2.582 m. Removing this edge did not repair the turn.

At the second jump, the 351–352 local edge has 597 verified inliers. Removing only this edge
from another copy of the stronger graph split the reconstruction into models with 538, 231, and
34 registered images. No model spans all 765 frames. These counts include some of the same
images across models, so they are not unique coverage. Low reprojection errors of 0.370, 0.656,
and 0.338 px in the pieces do not establish a joined path.

The frames show similar vineyard rows while the camera turns. Inlier count and connected match
edges do not prove that every match identifies the same ground point. These trials did not
identify a causal false match or validate the conditional 640 px video focal setting. Verify
turn and cross-pass match identity, including the weak SW2–SW3 link, and use native calibration
or independent ground control before another full-path acceptance test. Keep the Cb
frame-extraction and raster holds. No source or published asset changed.

The scripts, edge-filter reports, models, and camera-path checks are in the
[turn-edge diagnostic archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-full-oblique-20260927/turn-edge-evidence.tar.zst).
Its SHA-256 is `1e360e7f68f704b1e2eb3998e76449c43fcb5e6ccd3a3e9a78cd04d8c00cc62e`. Direct S3
readback matched its 151,470,519-byte size and SHA-256.

## Turn matches and SW2–SW3 revisit test

We inspected the verified match locations at both failed turns. The 121–122 pair has 194 COLMAP
correspondences and a match hull covering about 45–52% of the first frame; the 351–352 pair has
597 correspondences and about 51–54% hull coverage. Timed SRT shows roughly 22° of gimbal yaw
change across each one-third-second gap, while the aircraft moves 1.409 and 1.033 m. The
sampled match views show similar vineyard rows, but repeated vines prevent an independent
point-identity check. Broad match support alone does not explain the sparse path jumps.

The original graph contained two selected SW2–SW3 revisit edges, frames 444–756 and 447–759.
They have 191 and 217 verified COLMAP correspondences. Their camera positions are 5.239 m apart
in timed SRT, so the stronger graph's under-4 m proximity filter excluded both despite their
match counts. Homography tests retained 73.8% and 76.0% of those correspondences, with match
hulls covering 72.0% and 49.6% of the first image. The views show similar vineyard and distant
building structure. These observations support a shared scene but do not certify individual
vine matches.

We restored each revisit edge alone and then both in copies of the same stronger graph. All
models registered 765 images with the same fixed 640 px focal trial and mapper settings.

| Match graph       | Sparse points | Mean reprojection | Horizontal SRT RMS | Largest step / median |
| ----------------- | ------------: | ----------------: | -----------------: | --------------------: |
| Stronger baseline |       119,394 |          0.373 px |           21.891 m |                  42.7 |
| Plus 444–756      |       120,978 |          0.375 px |           34.550 m |                  71.2 |
| Plus 447–759      |       121,036 |          0.377 px |           20.802 m |                  37.9 |
| Plus both         |       122,359 |          0.408 px |           72.431 m |                 192.1 |

No graph meets the diagnostic limits of at most 5 m SRT RMS and a largest adjacent camera step
at most ten times the median. The combined result is not additive because each graph change
affects incremental registration and bundle adjustment. It does not prove that one edge is
false and the other true. SRT informed the earlier filter and this path fit, so agreement with
SRT would still not prove ground accuracy. Verify match identity against distinct stable
landmarks or independent control, and verify native video intrinsics before accepting any
six-pass geometry. Keep the frame-extraction and Cb raster holds. No public asset changed.

The match visuals, pair reports, graph reconstruction scripts, three model binaries, and path
reports are in the
[SW2–SW3 match diagnostic archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-full-oblique-20260927/sw23-match-evidence.tar.zst).
Its SHA-256 is `665d52b5b04efb67ad0777a6f9f9e6cb41f743600b0345ecfae5abd1115e0c4e`. Direct S3
readback matched its 233,200,568-byte size and SHA-256. The earlier full-interval archives
contain the frames and original match database.

## Selected-frame timing correction for the two 6 fps trials

The 210–222 and 330–342 second trials linked SRT rows using the nominal 6 fps output grid.
FFmpeg input and output frame checksums now identify each selected source presentation time.
The selected frames occur 0.050–0.083 seconds after the nominal grid in the first window and
0.063–0.075 seconds after it in the second. All 72 rerun frames in each window decode to the
same pixels as the original trial frames. The corrected links differ from their nearest SRT
rows by at most 0.0014 seconds.

Reusing the same sparse models, the first fixed-camera pass fits the corrected SRT path at
0.194 m horizontal RMS, compared with 0.219 m on the nominal grid. Its SRT path length changes
from 82.61 m to 81.96 m. The independent second pass changes from 0.250 m to 0.253 m RMS and
from 83.19 m to 82.47 m SRT path length. The first pass's free-focal model still fails, at
20.917 m RMS after correction. These are SRT consistency checks, not ground accuracy. The
original path numbers above remain as audit history and are superseded for these two windows.

The 108-frame revisit and 765-frame full oblique corrections appear below. This two-window
correction does not clear the Cb raster hold. The
[selected-frame timing evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-selected-pts-20260927/evidence.tgz)
contains both FFmpeg logs, decoded-frame hashes, old and corrected fit reports, scripts,
manifests, and D SRT. It has 1,532,855 bytes and SHA-256
`3564ab9aa4a695fa0ee76a24100a5c0f8ac053e24bd899b20d6593862c31193d`. Mounted S3 readback
matched.

## Selected-frame timing across the revisit and full interval

The 108-frame revisit and 765-frame full interval trials also used the nominal 3 fps output
grid for SRT links. FFmpeg input and output frame checksums recovered the selected source
times. A rerun's small previews match the original frames by index in all 873 cases. The
selected times fall 0.133–0.167 seconds after the nominal times. Every frame links to an SRT
row four or five positions later. The corrected nearest-row time gap is at most 0.0014 seconds.

On the existing 108-frame match graph, the unfiltered model still fails at 13.34 m horizontal
SRT RMS. The stronger filtered model improves from 0.561 m on nominal links to 0.295 m on
selected-frame links. Fitting its first pass predicts the second at 0.928 m RMS, versus 1.911 m
before correction. Rechecking the existing cross-pass edges against selected-frame SRT poses
admits one more edge under the same 75-inlier and 4 m rule. A fresh model with that edge
registers 30 first-pass and 54 second-pass frames. Its combined and held-out residuals remain
0.295 m and 0.928 m. These are SRT consistency checks, not independent ground accuracy.

In the 765-frame graph, the selected-frame SRT fit of the old stronger model is 22.51 m RMS,
versus 21.89 m on nominal links. The corrected 4 m rule admits six more edges among the 61
existing revisit candidates. A fresh model with those edges registers all 765 frames but has
39.56 m SRT RMS. Its largest camera step is 83.6 times the median. The jumps remain at the
205-second and 282-second turns. It fails the diagnostic limits of 5 m RMS and ten times the
median step. Complete registration and 0.372 px mean reprojection error do not clear the Cb
raster hold.

The earlier candidate-pair search used nominal SRT positions. It may have omitted pairs that
would pass a search based on selected-frame poses. The next section records a corrected
candidate screen. Keep camera calibration, independent control, and crop coverage open. The
[full timing evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-full-selected-pts-20260927/evidence.tgz)
contains source-PTS logs, per-frame links, preview checks, corrected path reports, edge
membership, scripts, and both rebuilt sparse models. It has 106,814,129 bytes and SHA-256
`e798bb050757115dfbbb60017b690f493baf42d23b3d2e1f0a3b3766c6471509`. Mounted S3 readback
matched. The prior archives hold the unchanged trial frames and match databases.

## Corrected full-interval revisit candidate screen

Repeating the six-pass candidate search with selected-frame SRT poses yielded 2,855 pairs. It
added 76 pairs and dropped 86 from the prior 2,865-pair screen. None of the dropped pairs had
25 optical homography inliers. All 50 edges in the corrected strong match graph remain among
the new candidates. The new SW2–SW3 candidate had no useful optical match.

The 2,500-feature optical screen gave three new SW1–SW2 pairs 25–27 inliers. A COLMAP match
check with its larger feature set found eight new pairs with at least 75 verified matches: four
SW1–SW2 pairs with 335–373 and four NE2–NE3 pairs with 95–146. Their corrected SRT aircraft
separations are 4.94–6.23 m. None passes the previous under-4 m filter. Sampled views share a
building or vineyard layout, but plotted inliers cluster mainly on repeated vine rows. The
distinct ground-point identities of the eight pairs remain unverified.

Review those eight pairs against stable landmarks, then test any supported edge set in a
separate full-path model. Keep the 39.56 m six-pass path failure, camera and ground-control
checks, and Cb raster hold in place. The
[corrected candidate evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-corrected-candidates-20260927/evidence.tgz)
contains the old and corrected pair lists, optical and COLMAP results, two match previews,
scripts, selected frame times, source identity, and SRT. It has 1,690,887 bytes and SHA-256
`fe838a33cc94138fbf22b72026039513a7df9d6b59b75641a9e140325255c982`. Mounted S3 readback
matched.

## Roof-anchored graph sensitivity trial

We inspected verified COLMAP correspondences on all eight new strong pairs. Four SW1–SW2 pairs
share a building roof. A manually selected roof region has 10–16 homography inliers in each
pair. The four NE2–NE3 views mainly show repeated vine rows without a distinct stable landmark
in the reviewed frames. The roof supports a bounded shared-scene trial; it does not certify
every vine-point match.

We added only the four roof-supported edges to a copy of the corrected strong graph and rebuilt
the 765-frame model with the same fixed 640 px camera setting. It registered all 765 frames and
120,141 sparse points, with 0.382 px mean reprojection error. The largest camera step fell from
83.6 to 3.75 times the median, removing the abrupt turn jumps from the diagnostic path. The
combined SRT fit improved from 39.56 m to 6.43 m horizontal RMS, but remains above the 5 m
limit. The SW3 pass contributes 13.43 m RMS in the combined fit; fitting only the first three
passes predicts SW3 at 20.15 m RMS. Its own path length agrees with SRT within about 0.4 m, so
the remaining error concerns relative placement or orientation rather than a missing stretch of
frames. The trial does not establish which assumption causes that error.

Keep the Cb raster hold. Also verify video intrinsics and independent ground control before any
raster decision. The
[roof graph evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-roof-graph-20260927/evidence.tgz)
contains all eight match previews and pair checks, the roof-region test, an exact edge delta,
the rebuilt sparse model, logs, and path reports. It has 80,663,786 bytes and SHA-256
`8a0a32654b0fd67cd19c3fd9e8970502e26918f038e68970f55d29c04c2f6295`. Mounted S3 readback
matched.

## SW2–SW3 roof-edge sensitivity trials

We then inspected the existing SW2–SW3 pairs at frames 444–756 and 447–759. The corrected
selected-frame SRT aircraft separations are 5.13 m and 4.70 m. Each pair shows the same
building roof. A manually selected roof region contains 27 verified correspondences with 24
homography inliers for 444–756, and 26 with 25 inliers for 447–759. This establishes a shared
visible roof in each pair; it does not validate every vine match or the video camera
calibration.

We copied the four-edge roof graph, added each SW2–SW3 edge alone, and rebuilt the same
765-frame interval at the fixed 640 px focal setting:

| Graph           | Registered frames | SRT horizontal RMS | Largest step / median | SW3 RMS |
| --------------- | ----------------: | -----------------: | --------------------: | ------: |
| Four roof edges |               765 |             6.43 m |                 3.75× | 13.43 m |
| Plus 444–756    |               764 |            27.74 m |                53.22× | 19.87 m |
| Plus 447–759    |               764 |            91.31 m |             2,458.50× | 94.48 m |

Both added-edge models leave frame `00121.jpg` unregistered. The 444–756 trial has its largest
camera step at frames 351–352; the 447–759 trial has its largest step across frames 120–122.
These one-edge trials worsen the path and do not clear the 5 m SRT or 10× step limits. A shared
roof alone is therefore insufficient to admit either entire COLMAP edge. The tests do not prove
whether vine correspondences, fixed intrinsics, graph conditioning, or another assumption
causes the instability. Keep both edges out of the candidate graph and retain the raster hold.
Next, test landmark-only roof matches separately from vine matches, verify video intrinsics
with independent evidence, and use independent ground control before any raster decision.

The
[SW2–SW3 edge evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-sw3-edges-20260927/evidence.tar.zst)
contains the two match previews, roof-region check and script, exact SQLite pair delta, graph
scripts, both rebuilt sparse models, logs, selected-frame path reports, and per-file hashes. It
has 148,937,348 bytes and SHA-256
`9bb6d49a426afd58dd3e468ec0c810725e7e20d3c04bb34b8a287ff9b44a4596`. Mounted S3 readback
matched.

## Roof-only SW2–SW3 sensitivity trials

We tested whether the vine matches in those two SW2–SW3 edges drive the path failure. In a copy
of the four-edge roof graph, we replaced each original edge with its matches inside the visible
roof region that also pass a 3 px homography check. This left 24 verified matches for 444–756
and 25 for 447–759. We tested each reduced edge alone at the same fixed 640 px focal setting.

| Graph             | Registered frames | SRT horizontal RMS | Largest step / median | SW3 RMS |
| ----------------- | ----------------: | -----------------: | --------------------: | ------: |
| Four roof edges   |               765 |             6.43 m |                 3.75× | 13.43 m |
| Roof-only 444–756 |               764 |            39.87 m |                84.61× | 32.75 m |
| Roof-only 447–759 |               765 |            36.74 m |               102.39× | 15.91 m |

Neither reduced edge clears the 5 m SRT or 10× step limit. The filtered records retain the
original pair's relative pose and F/E/H matrices, which were estimated from all its matches.
These trials therefore do not isolate a newly estimated roof-only camera geometry. They show
that simply removing the vine correspondences from the stored edge is insufficient. The
September 28 oblique-capture exclusion ends this source's Cb raster path. The unresolved
intrinsics, control, and pair-identity questions remain limitations of the sparse trial, not
conditions for another orthomosaic attempt.

The
[roof-only trial evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-roof-only-20260928/evidence.tar.zst)
contains the filtered SQLite edge records, script, roof previews, both sparse models and logs,
selected-frame path reports, and per-file hashes. It has 148,968,262 bytes and SHA-256
`e676b803a5a58dd9dbb31ebd0ff08b1abdc1a58fd6e2fb9c3291dd528922d80b`. Mounted S3 readback
matched.
