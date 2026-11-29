<!-- working-on: Rerun P July 24 end to end at two frames per second without a clip cap -->

# TODO - Gaussian Splatting on Nautilus (COLMAP → 3DGS)

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*NEVER USE WAIT/SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

## Priority Tasks

- [/] Build a full-video splat for B North July 13 i360 clip 001. The CPU job reads 26.7 GB
  once per attempt and exports 2,261 requested captures at 2 fps. The resumed extraction passed
  ten batch checkpoints. The first batch passed mask and rig preparation and started CPU
  feature extraction. Reuse the first match database for the short-window test. Qualify the
  seams between extraction batches and the full camera path before training. Use the compact
  foliage experiment to check the full-video result on shared views. See the
  [full-video run](../tmp/tasks/splat/ground-matching-20261120/full-bnorth-video/README.md).

- [/] Qualify a combined P July 24 drone and i360 patch at the lane crossing. GPU matching and
  i360 registration passed. A CPU reader recovered the saved poses after the mapper's optional
  pose report failed. The pipe fit failed independent post validation with a minimum candidate
  residual of 0.42 m. Reuse the matches for three shorter windows. Verify independent landmarks
  before composition. See the
  [joint landmark check](../tmp/tasks/splat/ground-matching-20261120/joint-p-headland-landmarks/README.md).
- [/] Rerun P July 24 end to end at two frames per second without a clip cap. Preserve reviewed
  source intervals and the published 1,366-frame reference. Extract 1,670 frames from the
  source videos. Compare fresh reconstruction support, coverage, matched renders and seams. See
  the [uncapped comparison](../tmp/tasks/splat/p-uncapped-2fps-20261119/). The GPU match
  checkpoint passes after sequential and 8,363 additional GPS-guided pairs. The CPU mapper hits
  its eight-hour deadline without a periodic model snapshot. Resume the comparison from the
  saved matches with bounded registration and persistent snapshots. The first bounded batch
  saves 1,332 poses. The continuation saves 1,625 poses and passes per-clip coverage and
  horizontal GPS agreement. The hash-bound raw OPENCV model is ready for measured GPU global
  adjustment. The CUDA job acquires a 24 GiB device after the worker image is prewarmed on a
  host with CPU, memory and GPU headroom. See the recovery record in the uncapped comparison
  directory. The first restored model failed geometry validation on one two-view track behind a
  camera. Remove that track in a separate revision. The repaired model retains all 1,625 poses,
  passes the GPS diagnostic at 4.17 m RMS and lowers reprojection RMS from 3.32 to 1.38 px.
  Clip 0008 agrees with the published reference to 0.52–0.68 m RMS on spatial holdouts. Start
  the matched patch comparison there. The x004-y018 patch passes CPU preparation with 64
  training views, four exact shared evaluation views and 77,305 points. All four evaluation
  images match the published reference bytes. The pinned trainer stages the packet on local
  scratch in 39 seconds during CPU preflight. The first GPU run reaches the trainer, then fails
  before step one because the native cache records the CPU preparation path. The exact trainer
  loads both cache splits at its scratch path during CPU preflight. The GPU retry completes all
  4,000 steps and exports a 37.26 MB splat. The two shared held-out renders show more edge
  smearing in the uncapped patch and no clear overall improvement. Their native ground-truth
  pixel grids differ. The
  [patch experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedmatch4k) is
  live in the standalone viewer. The same-frame camera analysis still shows 4–5 m held-out
  residuals on clips 0006 and 0007 when fitted separately. Qualify those trajectories before
  extending the uncapped comparison. See the
  [render comparison](../tmp/tasks/splat/ground-matching-20261120/p-uncapped-match4k/heldout-comparison.png)
  and [checkpoint receipts](../tmp/tasks/splat/p-uncapped-2fps-20261119/cuda3-outlier-audit/).

- [/] Generate matching i360 splats for P July 24 and B North July 13. Verify native objects
  and same-day track overlap. Retain both B North clips and their 115.5-second recording break.
  Start with 30-second, 4 fps pilots over the overlapping rows. Reuse the stabilized panorama
  owner, person masks, physical-capture splits, calibrated rig, and split COLMAP workers. Both
  B North pilots register all 120 physical captures and 480 views per clip. Start native seed
  and mask admission with distinct physical captures. Current B North cohorts fall below the
  split coverage floor with the original points. Fixed-pose retriangulation after adding
  cross-face matches qualifies clip 001 with 108 training and 11 evaluation positions. The
  [2,000-step i360 preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi3602k)
  fails visual review with pervasive blobs. Its camera centers miss timed GPS held-outs by 13.8
  m RMS and have large jumps between adjacent captures. Add trajectory and continuity checks to
  i360 geometry admission before spending GPU time on training. Compare independent single-face
  maps using the saved features and matched pairs. The continuous 46-capture side view passes a
  local GPS and fixed-pose track comparison. Keep it as the short-window control. The anchored
  58-capture continuation still fails the walking trajectory check. Compare two calibrated
  views aimed away from the operator against the same physical captures and retain masking when
  the crop includes the operator. The unmasked 140-degree comparison registers all 120 captures
  but collapses the walking trajectory and qualifies one of 24 held-out views. Hold its
  checkpoint from training. Reuse its calibrated matches in five overlapping 36-capture
  windows. A native merge recovers all 120 capture positions with 0.49 m held-out GPS RMS. The
  99-capture candidate passes the held-out image screen at 17 of 18 views. The full merge
  qualifies 20 of 24 and needs stronger tracks in the early side view. Native retriangulation
  aborts while updating point errors. Keep the validated 99-capture merge for training
  preparation. A longer 48-capture opening solve now lifts the full stitch to 22 of 24 held-out
  views and restores 120 native frame records. Keep the 99-capture variant for the requested
  preview comparison. Its
  [2,000-step experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360stitched2k)
  is live for visual review. The newer
  [120-capture experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360full2k)
  is also live at 2,000 steps. About 29 percent of admitted seed tracks in each preview have
  triangulation angles below five degrees. Use the 99-capture preview as the visual reference.
  In the shared along-walk interval, the 120-capture preview has 21,560 Gaussians versus
  80,890, and its median Gaussian width is 38 percent larger in the common COLMAP frame. The
  [matched-cadence experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360refine2k)
  reuses the 120-capture cache, 2,000 steps and culling threshold. It restores 80,262 Gaussians
  in the common interval and raises same-view PSNR from 10.97 to 11.70 dB. The
  [4,000-step density experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360dense4k)
  continues that checkpoint and exports 133,137 Gaussians. The common stretch gains 22 percent
  by count and same-view PSNR rises to 17.51 dB. Review depth and foliage against both the
  2,000-step and 99-capture references. Compare wider coverage at walking height, above the
  vines, and in a drone pullback. The 4,000-step reference has these views and an optional
  direction-aligned sky backdrop. The texture preserves the captured upper sky and uses a
  smooth color toward the horizon. It keeps below-horizon coverage gaps visible. The
  [wider left-side 4k experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360wide4k)
  reuses the accepted camera centers. The full side bank qualified zero right and five left
  held-out views. The experiment adds 80 left training and five left evaluation views. It has
  189 versus 122 occupied cells in the measured left band. Both 4k experiments expose the same
  three physical viewpoints and sky image. The fresh four-direction solve recovers all 63
  positions on a 17.6 m patch. Held-out GPS RMS drops from 4.19 to 0.29 m on the same interval.
  Six left and three right views pass the independent check. Seed validation keeps all 63
  positions in both variants, with 37 extra right training views. Both 640 px caches pass. The
  [compact preview with both sides](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactboth2k)
  completes 2,000 steps and is live in the viewer. Visual review favors this patch. Sky and
  below-ground Gaussians remain visible. The terrain check finds one supported seed and 917
  visible Gaussian centers more than 0.5 m below both height fits. The matched 640 px sky cache
  qualifies with the same poses, seeds, and evaluation masks. The sky masks remove 13 percent
  of valid training pixels at source resolution. The
  [2,000-step sky-mask run](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactsky2k)
  is live in the same camera frame. On 19 held-out views, foreground PSNR shifts from 18.74 to
  18.83 dB. Foreground near the skyline drops from 15.53 to 15.01 dB. See the
  [foreground comparison](../tmp/tasks/splat/ground-matching-20261120/stitch-compactsky2k/foreground-comparison.json).
  Visible sky remains in the sky-mask preview. Check Gaussian centers against the source sky
  masks from at least eight camera positions. The
  [sky geometry cull](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskycull2k)
  removes 1,826 Gaussians and keeps 9,183 with both sky and foreground support. See the
  [multi-view sky audit](../tmp/tasks/splat/ground-matching-20261120/compact-sky-geometry/sky-geometry-proof.json).
  Visual review finds less blue and substantial residual sky. The foreground depth test
  verifies enough occlusion to remove one more Gaussian. Compare a 2,000-step trial with a 0.05
  opacity loss on verified sky pixels. The CPU preflight checks all 207 training views, with
  zero foreground gradient from the new loss. The
  [2,000-step sky opacity trial](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskyalpha2k)
  is live as an experiment. On 19 held-out views, the fraction of blue-tinted pixels in
  verified sky rises from 83.2 to 97.6 percent. Foreground PSNR near the skyline falls from
  15.01 to 10.55 dB. See the
  [matched comparison](../tmp/tasks/splat/ground-matching-20261120/stitch-compactskyalpha2k/foreground-comparison.json).
  Viewer feedback finds substantially less visible blue in the opacity trial, with some
  residual blue. The held-out metric counts sky pixels above a blue tint threshold. Reapply the
  same multi-view test to the opacity export. The sky-supported count falls from 11,009 to 559.
  Only 56 Gaussians qualify for removal, including eight at opacity 0.1 or higher. See the
  [opacity export geometry check](../tmp/tasks/splat/ground-matching-20261120/compact-sky-geometry/sky-alpha-geometry-proof.json).
  A matched 19-view footprint audit finds the blue-gray evaluation backdrop alone can cross the
  original tint threshold at 93.2 percent of tested sky pixels. With a neutral backdrop, the
  sky-mask and opacity exports cross the threshold at 45.7 and 2.06 percent respectively.
  Reduce opacity to 25 percent for 1,077 Gaussians with visible sky contributions on
  independent training captures. The selected edit reduces blue sky pixels to 1.52 percent,
  with foreground RGB change of 1.33/255 RMS relative to the opacity export. Stronger opacity
  and scale edits exceed the foreground change limit. The
  [targeted sky cleanup](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskyfoot2k)
  is live as a matched-camera experiment. Blue remains on some vegetation in the opposite
  pullback. See the
  [footprint comparison](../tmp/tasks/splat/ground-matching-20261120/sky-footprint/README.md).
  Visual review found the change small. An overhead color trial edits four blue coefficients
  for 12,400 Gaussians and preserves point positions, sizes, and opacity. In four synthetic
  overhead evaluation views, excess blue falls 76–94 percent. Foreground PSNR against the 19
  held-out 640 px camera images stays at 18.25 dB. The
  [overhead color cleanup](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskycolor2k)
  is live. See the
  [overhead comparison](../tmp/tasks/splat/ground-matching-20261120/sky-footprint/color-evidence/README.md).
  User review rejected the color edit as a geometry fix. Keep it as a diagnostic. A matched
  silhouette retrain reduces mean opacity just inside verified sky from 11.73 to 7.78 percent
  on 19 held-out views. Protected skyline coverage improves, while full skyline PSNR falls from
  9.94 to 8.92 dB and more skyline pixels lose coverage near the boundary. User review accepts
  some loss at thin vine edges when it clears the sky. With a neutral backdrop, blue-tinted
  verified sky pixels fall from 1.52 to 0.50 percent. Some residual blue remains at the
  skyline. The
  [skyline geometry experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskysil2k)
  is live for comparison. See the
  [silhouette trial](../tmp/tasks/splat/ground-matching-20261120/sky-silhouette/README.md).
  User review finds blue persists around leaves. Isolate source-confirmed blue gaps near the
  sky-mask boundary on 105 training views from 29 captures. The strong footprint attenuation
  cuts blue-tinted pixels from 6.97 to 0.05 percent of the targeted region on 19 held-out
  views. Protected foreground below half opacity rises from 2.59 to 2.94 percent. The
  [leaf-fringe sky removal experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360leafsky2k)
  is live in the same camera frame. See the
  [leaf-fringe comparison](../tmp/tasks/splat/ground-matching-20261120/sky-leaf-fringe/README.md).
  User review favors the leaf-fringe pass and finds isolated blue inside the vines. Test
  source-blue gaps near leaves beyond the original fringe. Opacity reduction on 1,964 Gaussians
  reduces blue-tinted pixels in likely gaps from 543 to 54 across 19 held-out views. Blue
  pixels over source-green leaves fall from 543 to 136. The fraction of source-green pixels
  below half opacity rises from 3.94 to 4.04 percent. The
  [canopy sky gaps experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360canopysky2k)
  is live in the compact camera frame. See the
  [canopy gap comparison](../tmp/tasks/splat/ground-matching-20261120/sky-canopy-gaps/README.md).
  User review favors the canopy-gap result and requests more foreground at the same amount of
  residual blue. Restore smaller Gaussians with repeated source leaf support, and fit their
  appearance to those RGB observations. Mean opacity in thinned source-green areas rises from
  68.35 to 69.74 percent. Blue sky-gap pixels fall from 54 to 52. The release retry clears
  Nautilus admission and verifies the PLY in the live viewer. See the
  [foliage retention experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360foliage2k)
  and the
  [foliage retention comparison](../tmp/tasks/splat/ground-matching-20261120/sky-foreground-restore/README.md).
  See the
  [depth audit](../tmp/tasks/splat/ground-matching-20261120/compact-sky-geometry/sky-occlusion-proof.json)
  and the
  [CPU preflight](../tmp/tasks/splat/ground-matching-20261120/compact-sky-geometry/sky-alpha-preflight.json).
  The
  [left-side control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactleft2k)
  finishes 2,000 steps and is live in the viewer. Compare the previews before extending
  coverage. The
  [depth-only comparison](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactdepthcull2k)
  is live with the compact baseline's camera frame. Remove 696 visible Gaussians that remain
  below both terrain fits with horizontal shifts of up to 1 m per axis. The filter also checks
  each Gaussian's vertical extent. The cull exposes more holes during visual review. The
  [ground-lift comparison](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactgroundlift2k)
  moves those same 696 centers to the fitted terrain at their original horizontal positions.
  The median lift is 0.64 m. Visual feedback on the ground lift is positive. The user
  identifies tall hemlock in the source frames as a possible source of some above-ground
  clusters. See the
  [lift verification](../tmp/tasks/splat/ground-matching-20261120/compact-quality/ground-lift-proof.json).
  See the
  [terrain audit](../tmp/tasks/splat/ground-matching-20261120/compact-quality/terrain-audit.json)
  and the
  [export proof](../tmp/tasks/splat/ground-matching-20261120/compact-quality/depth-cull-proof.json).
  See the
  [short patch qualification](../tmp/tasks/splat/ground-matching-20261120/half-width/v1/qualification-v2.json).
  The adjacent walk at 798–834 seconds registers 144 positions. Its reconstruction collapses
  the recorded 45.35 m displacement to 5.95 m and fails the trajectory check. All six extracted
  sections of that solve also fail. Fresh 36-capture solves reuse the calibrated match
  checkpoint. Each registers all 36 captures, with 0.17–0.55 m held-out GPS RMS. All five seams
  pass held-out camera checks. The native stitch recovers 45.64 m against 45.35 m recorded,
  with 0.78 m held-out GPS RMS over 16 fixes and all 144 positions. The four-direction
  cross-row test evaluates 560 image pairs and verifies zero of 57 independent landmarks. The
  standalone 2k preview admits 496 training and 52 evaluation views. Its CPU cache is ready.
  GPU placement waits for a host with the exact trainer image and sufficient headroom. The 640
  px cache passes with a 3.38 GB training budget and the same footprint. Use a 5 GiB host
  request for this preview. Extend the original walk with the same clip at 344.0–381.75
  seconds. The 151-panorama extraction completes. The combined input verifies 46 exact shared
  frames and appends 102 unique positions while keeping the original 120 positions and their
  evaluation split. CPU preparation admits 444 projected views and masks. The CUDA feature job
  exceeded its placement deadline. The six-thread CPU retry extracts all 444 views in 5.7
  minutes and publishes the feature checkpoint. GPU matching completes and publishes the
  combined database. Eight of nine reconstruction windows pass their trajectory checks. One
  window registers all 36 captures but fails its GPS, displacement and speed checks. A
  48-capture replacement passes both overlaps. The native merge still fails the whole-walk GPS
  check at 13.10 m RMS. Holding the accepted first 120 poses fixed brings the pose diagnostic
  to 2.37 m RMS and the peak speed to 1.87 m/s. Fixed-pose triangulation retains all 222
  captures and reproduces the approved poses. Native trajectory and seam checks pass. The
  scoped model retains 22,965 seeds, 398 training views and 45 evaluation views across all
  physical captures. CPU cache qualification passes with a measured 7.44 GiB host-memory
  budget. The
  [2,000-step preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360rowunion2k)
  fails repeat visual review with a sparse row and blurred floaters. In the same 35 m corridor,
  it retains 9,974 visible Gaussian centers compared with 76,674 in the wider 8k model. Step
  1,600 prunes 111,031 of 139,245 Gaussians. The
  [2,000-step retry](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360rowcadence2k)
  uses the same data and reduces the densification holdoff from 598 to 379 steps. It exports
  112,647 Gaussians and has mixed held-out scores. Compare the same held-out views and the
  shared corridor. Keep the promising wider 8k preview for visual comparison. See the
  [support audit](../tmp/tasks/splat/ground-matching-20261120/close-inspection-20261124/common-row-support.json)
  and the
  [native trajectory receipt](../tmp/tasks/splat/ground-matching-20261120/row-extension/anchor-stitch-v1/trajectory-result.json).
  The
  [wider 8k experiment](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360wide8k)
  continues the accepted 4k checkpoint with the same 296 training views, 27 evaluation views
  and 2,800-step growth cutoff. Held-out PSNR rises from 17.13 to 17.86 dB, SSIM from 0.410 to
  0.420, and LPIPS falls from 0.847 to 0.816. The first drone comparison uses the closer
  fixed-calibration trailing window. The expanded test uses 311 pairs and still has zero
  independent inliers. Require independent landmarks and one ground surface for joint
  rendering. Clip 002 remains below evaluation coverage after retriangulating from its original
  pairs. Measure packed cache transfer after clip 001 spends 415 seconds staging 2.58 GB on its
  GPU worker. P's checkpointed mapping passes standalone geometry admission. Two SIFT
  comparisons against the published drone model find zero independent inliers. Try the
  dirt-lane crossing near 310.7 seconds with shared trellis row ends. Require independent
  alignment checks before joint training. Extend accepted settings to whole recordings and
  evaluate drone-ground overlap before joint publication. See the
  [ground pilot](../tmp/tasks/splat/ground-matching-20261120/). Run a matched sky-loss
  experiment from the wider 4k input and Splatfacto settings. Apply the sky exclusion to
  training loss after loading the verified native cache. Keep the same poses, seeds, capture
  split and viewer presets. CPU preparation and a native shard check pass. Sky masking removes
  12.7 percent of previously valid training pixels across 293 of 296 views. The first 4k
  scheduler attempt expires after 95 minutes without placement. Retain the mask and cache
  receipts for a retry when an exact-image host has compatible CPU and GPU capacity. Compare
  the same 27 held-out foreground views before publishing. The July 13 orthomosaic improves
  vegetation contrast in both held-out sections of each B North walk. The sections prefer
  different horizontal offsets or yaw. Reserve distinctive landmarks to resolve which rows
  correspond before applying an alignment. The 1 m USGS ground surface agrees with held-out
  soil-like cells to 0.05–0.13 m median absolute residual across the four fits, compared with
  0.24–0.43 m for a flat surface. The GPS-only horizontal placement gives similar terrain
  residuals. The current drone patch is about 77 m north of the nearer i360 camera path. See
  the
  [orthomosaic and terrain comparison](../tmp/tasks/splat/ground-matching-20261120/ortho-fit/README.md).
  At P, the July 24 orthomosaic warps the rows at the two repaired cores. The July 27 ortho and
  published drone splat both show continuous rows there. Use the July 27 reference for that
  detail. Verify independent landmarks before transferring any fitted transform to a published
  model.

- [/] Move Splat worker code from ConfigMaps into versioned, digest-pinned images. Stop
  creating code-bearing ConfigMaps for new runs. Reuse the existing cluster image builders and
  ingestion owners. Keep run settings small and separate from code. Audit namespace references,
  preserve recovery evidence and remove obsolete Splat ConfigMaps. Qualify each affected worker
  from its exact image before continuing the repeatable capture workflow. The verified archive
  preserves 347 obsolete ConfigMaps. Keep nine live ConfigMaps for 23 suspended Jobs. The
  trainer runtime image is published. Its added layer matches nine Git source files, and a
  CPU-only Job verified the package. A retained Job used that exact image with one V100 and
  completed 4,000 steps on 81 training views. A separate read-only Job verified the checkpoint,
  four evaluation renders and exported PLY hash. The native run used a retained precompiled
  gsplat extension. CPU worker migration and Dagster execution remain open. Keep per-run
  settings separate from worker code. See the
  [native training readback](../tmp/tasks/dev/splat-image-native-20261125-HxbTvd/README.md) and
  the
  [worker provenance check](../tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-worker-provenance).

- [/] Diagnose and repair the central distorted rows in the accepted full stitched capture.
  Trace the screenshot to source patches and compare source frames, retained seeds, training
  and composition. Preserve the accepted full artifact. Test a local repair through existing
  native owners and review the same camera before replacing any source. See the
  [central artifact diagnosis](../tmp/tasks/splat/central-artifact-20261119/). View selection
  removes valid seed support despite continuous footage. The targeted 71-view repair restores
  1,395 diagnostic seeds from 243 and clears the central tangle in its native 4k source
  preview. Review the replacement in the full composition and repair the neighboring context as
  needed. Qualify the general coverage-aware selector separately before adoption.

- [/] Validate the same workflow end to end on a second capture. Run B North July 13 alongside
  P. The first B North CPU job extracts 527 expected frames at the uncapped 2 fps setting. Use
  the same versioned workflow and training profile. Change capture settings and measured
  resources. Build B North poses and geometry from its own frames. Run discovery, extraction,
  reconstruction, coverage-aware patch selection, training, stitching, verified publication and
  viewer review. Record any manual intervention as a pipeline defect. Fix it in the existing
  owner and repeat the affected qualification. Preserve phase receipts and checkpoints. A
  successful native repair of P alone does not satisfy this gate. See the
  [cross-capture validation plan](../tmp/tasks/splat/cross-capture-validation-20261119/). The
  first mapping retains 325 of 527 frames in its largest component. Its GPS check passes for
  those frames. Retain the full-capture hold while testing new links on the same inputs. See
  the
  [registration recovery](../tmp/tasks/splat/cross-capture-validation-20261119/recovery-20261119/).
  The 51-frame 2 fps and 101-frame 4 fps trials register all local views and pass the GPS
  trajectory screen. Extend the faster 2 fps variant with two 51-frame windows, each sharing 21
  original views with the center. The free-calibration fits disagree by 6.60 m and 5.23 m RMS
  on shared evaluation positions. Fixed-calibration mapping reuses the saved matches, registers
  every view and reduces residuals to 0.012 m and 0.036 m. The single fixed solve registers all
  111 frames and passes the GPS trajectory check at 2.33 m RMS. Select a bounded candidate from
  the supported outer patches, verify training seeds and masks, and qualify the native cache
  and trainer against its original splits. The first B North 4k patch completes native
  training, four held-out renders and a verified PLY export. It is available for visual review
  in the [public viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthfixed4k).
  See the [overlap pilot](../tmp/tasks/splat/phase-retry-20261120/overlap-windows/).

- [x] Continue the accepted corrected-geometry 0.80 model from 4k to 8k total steps. Keep
      source geometry, images, loss masks, camera poses and schedule unchanged. CPU preflight
      verifies the saved step and optimizer state. Reuse the native continuation owner and
      preserved checkpoints. Expand placement through CPU-only image prefetch and shared node
      health rules. Deliver the verified result in the existing viewer. See the
      [corrected-patch record](../tmp/tasks/splat/corrected-patch-20261118/). The user accepts
      both versions and sees little difference. Keep 4k as the efficient default.

- [x] Generate and deliver the corrected 0.80 full-resolution 4k candidate. The user accepts
      its appearance. Rebuild the cohort without forced diagnostic cameras. Use repaired
      matching geometry, scoped XY context, three independent training views per seed,
      two-degree triangulation and native loss masks. Apply no height filter. The 134,326
      Gaussian export and actual scoped seed reference load in the existing browser tab.

- [x] Finish and deliver the corrected 0.75 4k comparison with the same supported views and
      native recipe. The replacement GPU run succeeds and its verified export is available as
      `corrected0754k` in the existing viewer. Visual review remains open. Preserve the earlier
      allocation failure and its scoped shared-node exclusion.

- [/] Integrate accepted patch training and verified stitching into the existing Dagster
  pipeline. The native full-capture qualification completes all 100 planned trainable cells.
  Promote the qualified adapters and durable phase receipts into existing ingestion owners.
  Record training completion before evaluation, resume only the failed phase, retry transient
  API reads and preserve earlier attempts. Use immutable product images for production. The
  opt-in Dagster handoff for prepared captures now preserves feature, match, and raw model
  checkpoints and records stage attempts. Qualify GPU matching and adoption with the deployed
  Dagster image. Connect incoming frame preparation and the remaining geometry and training
  gates before enabling automatic execution. Automatic execution for incoming captures remains
  open. Preserve the accepted references, shared poses, checkpoints, local scratch, placement,
  source hashes and coverage holds. See the
  [full-set record](../tmp/tasks/splat/full-set-20261118/) and
  [integration record](../tmp/tasks/splat/dagster-stitched-replay-20261118/).

- [x] Take the complete reviewed P drone flight through native patch training and composition.
      All 100 trainable cells complete at 4k, including the two reused references. Recover
      evaluation and export from complete checkpoints after two device-availability failures.
      Deliver the contiguous 33-patch preview and the full 3,067,960-Gaussian artifact in the
      existing tab. Preserve explicit coverage holds and all original sources. Full-set visual
      acceptance remains open. See the
      [full-set record](../tmp/tasks/splat/full-set-20261118/).

- [/] Improve perimeter depth in the first B North July 13 drone patch. The 1:30–1:50 interval
  spans a turnaround between parallel legs. It produces no verified links to the original
  window. Select additional views by footprint and verify links and registration coverage
  before training a matched comparison. Trace the doubled ground to the two straight legs. No
  retained seed tracks link them. Independent terrain supports a 2.33 m relative correction.
  The median gap falls from 2.36 m to 0.17 m in 77 held-out cells. Train the separate controls
  and verify aligned geometry and appearance before replacing the experiment. See the
  [perimeter experiment](../tmp/tasks/splat/bnorth-perimeter-20261120/).

- [ ] Diagnose the outer wisps visible in the 33-patch and full-set previews. Trace affected
      output rows back to their source tile, checkpoint and retained seed support. Compare
      depth, camera bearings and Gaussian scales before choosing a new constraint. Preserve the
      current references and the no-height-filter policy.

- [ ] Extend measured planner and compositor resource qualification to larger captures. The
      100-patch composition completes with a measured memory peak near 8.0 GB. Replace dense
      tile-by-image scoring and full-row audit allocations if larger inputs require it. Retain
      explicit coverage holds and distinguish source footprint from whole-block coverage. See
      the
      [pilot resource follow-up](../tmp/tasks/splat/stitch-pilot-20261118/standards-review-v2.md).

- [ ] Use measured batch costs to refine resource sizing and input reuse. The full CPU
      compositor peaks near 8.0 GB while processing 2.86 GB of source splats. Profile shared
      per-frame RGB caches across overlapping patches and check retained core support before
      GPU admission. Keep CPU tool parallelism, actual cgroup budgets and GPU idle spans in
      each stage receipt.

- [/] Count distinct physical captures when applying training-seed admission to i360 cube
  faces. The native subset owner has focused coverage for the three-capture rule and split
  isolation. Qualify the pinned worker against both first B North pilot maps.

<!-- working-on: Extend standard batch monitoring to Jobs rejected before Pod creation. -->

- [/] Extend standard batch monitoring to Jobs rejected before Pod creation. Include
  `FailedCreate`, quota admission and bounded no-Pod waits. Distinguish intentional suspension.
  Preserve failed admission evidence with the existing archive owner. The candidate rule
  detects started Jobs without an observed Pod. The shared archive reads events by Job and Pod
  UID and excludes logs from same-name replacements. Failure and disappearance alerts without a
  valid UID keep only the alert and an unknown outcome. See the
  [archive identity checks](../tmp/tasks/dev/batch-archive-uid-1557-20261126-jP970h/README.md)
  and
  [name-only alert checks](../tmp/tasks/dev/batch-name-only-1612-20261126-jUXBsv/README.md).
  The local submitter saves command evidence for a rejected apply and returns its original exit
  code. The delegated scene runner can stage the pinned archive package and preserve child
  apply rejections. The live bridge queues brief `FailedCreate` events from the native Event
  API. The live no-Pod warning matches the maintained rule on both monitoring replicas. Two
  isolated Kubernetes Jobs passed capture and delegated runner checks on the pinned images. The
  original runner plan passed server dry run. Verify archival readback on a naturally rejected
  Splat Job and a real delegated run. See the
  [live rule and native checks](../tmp/tasks/dev/splat-admission-live-20261129-RaJMiyEu/README.md),
  [rule and archive checks](../tmp/tasks/dev/splat-admission-monitor-1405-20261126-Y3V6RP/README.md)
  and the
  [local submitter checks](../tmp/tasks/dev/splat-submit-admission-1420-20261126-AjbCip/README.md)
  and the
  [delegated runner checks](../tmp/tasks/dev/splat-delegated-admission-1434-20261126-XK7ZYX/README.md)
  and the
  [controller event checks](../tmp/tasks/dev/splat-controller-events-1450-20261126-HydUiJ/README.md).

- [x] Replace the splat buttons with a sortable table and make the floater resizable. Keep
      active model notes and publish the standalone viewer on the Map origin after its exports
      pass anonymous read checks. The public route verifies all 32 assets. See the
      [viewer guide](review/README.md).

- [ ] Connect approved splat promotion to the existing ingestion workflow. Use the existing
      approved splat publisher and list new splats after it verifies the public receipt. Keep
      experiments under `IHV/EXPERIMENTS/SPLATS/PUBLIC/`.

- [ ] Add published splat visualization to the Map web app after the standalone viewer is
      established. Reuse the published catalog and immutable object references.

- [x] Preserve the reviewer camera when switching splats. Add **reset pos.** and collapse the
      entire floater to a `>` button. Native checks in the existing tab confirm exact camera
      preservation, reset to the selected overview and saved panel state. See the
      [reviewer controls](review/README.md#camera-and-panel-state).

- [x] Complete the first nested scope-scaling test through existing native owners. Double the
      selection area and training views while retaining the original cohort and four held-out
      views. Preserve expected training visits per image. The 4k trial completes in 339
      seconds, peaks at 1,076 MiB and keeps matched central image scores close to the accepted
      fixed control. Export and viewer checks pass. The user accepts this local preview.
      Full-flight adoption remains open. See the
      [scaling trial](../tmp/tasks/splat/scope-scaling-20261118/).

- [x] Complete two fixed-area quality trials on the accepted 68-view patch. Train native
      full-resolution RGB for 4,000 steps, then continue the saved model and optimizer to 8,000
      total steps. Both runs pass full and matched half-resolution evaluation, export and
      verified delivery. The 8k result improves matched SSIM and LPIPS. Preserve both outputs
      and checkpoints. Reuse the maintained quality profile and native phase owners. See the
      [quality record](../tmp/tasks/splat/quality-fixed-area-20261118/).

- [x] Record the user's visual acceptance of both full-resolution quality outputs. Keep 4k as
      the faster review output and the continued 8k model as the local quality reference.
      Preserve the half-resolution control, both new exports and checkpoints. Acceptance covers
      this 68-view patch. Full-flight and production adoption remain separate.

- [/] Use the accepted small training extent while completing the stitched-capture pipeline.
  The user now requests overlapping patches and a complete-set stitched output. Validate seams
  as separate layers before Gaussian fusion. Keep the existing ingestion, placement, checkpoint
  and monitoring owners.

- [x] Keep the flight-path overlay out of the default Trained splat view. Maintain the existing
      overlay modules under `splat/review/` and link them into the generated reviewer. Start
      the path hidden and clear its checkbox when selecting Trained splat. Native checks pass
      in the existing Chrome tab, including the transition from a combined reference view. No
      new browser or tab is opened. See the
      [review record](../tmp/tasks/splat/review-feedback-20261118/USER-REVIEW.md).

- [x] Complete four fast patch comparisons through the existing native phase owners. All cases
      train for 2,000 steps at half resolution on the same 36 views. They retain known suspect
      seeds and use local scratch. Every case passes held-out evaluation and verified viewer
      delivery. GPU workers take 271 to 311 seconds and peak below 0.9 GiB. Fixed cameras give
      the best PSNR and SSIM. Regularization has no clear overall benefit. Visual acceptance
      remains open. See the [fast-test record](../tmp/tasks/splat/fast-iteration-20261118/).

- [/] Compare repaired geometry with the inherited geometry on the same fast patch. Both full
  point audits pass, and the two 36-view subsets and CPU caches are prepared. Verify matching
  pixels and camera normalization before GPU admission. Use fixed cameras without scale
  regularization, since the user sees little difference among the four first fast trials. Keep
  held-out views and the 2k profile fixed. Review free-view blobs before increasing quality.
  Separate this geometry comparison from a later test of patch size and view mix.

- [/] Isolate why the fast patch looks better than the large captures. A nested twice-area
  trial preserves common pixels and expected training visits per view, with similar central
  scores. Review its free view and vary view mix separately. Record seed support and parser
  normalization as part of scope. The first four fast trials changed several inputs relative to
  the large runs, so they do not identify one cause.

- [/] Diagnose the unchanged central blobs before baseline adoption. User review finds the same
  artifact in both completed direction splats. They inherit the original suspect SfM geometry.
  Finish the existing guided-matching 0.80/0.75 comparison using unchanged features, raw
  matches, pairs and cameras. All four shards now have complete receipts and verified geometry
  bytes. Both point rebuilds pass full native audits, retain all solved cameras and reject the
  eight traced bad tracks. Broader stray geometry and appearance remain unaccepted. Check the
  artifact region before adopting a repair. Hold further equal-iteration reruns of the
  inherited geometry. Preserve all source files and trained references. See the
  [next-test research](../tmp/tasks/splat/floater-cause-2026-11-15/next-options-primary-sources-20261118.md).

- [x] Repair native Gaussian checkpoint restoration without losing optimizer bindings. The
      pinned trainer replaced parameter objects after optimizer construction. Native CPU
      controls reproduce six stale groups and a growth failure. The repair keeps object
      identity, restores momentum and passes Gaussian growth plus another optimizer step. Both
      image owners apply the same maintained repair. The actual GPU continuation passes the
      previously failing growth operation; its later VRAM failure remains a separate resource
      constraint. Both reviews and the complete local checks pass. See the
      [checkpoint evidence](../tmp/tasks/splat/shared-pose-direction-20261118/).

- [x] Keep resumed native training within its configured total iteration target. The pinned
      loop added the target to its restored start step. The maintained checkpoint owner now
      preserves the total bound and unchanged scheduler settings. Exact-target retries finalize
      the saved step without another optimizer step. Over-target retries fail explicitly.
      Native CPU controls and both reviews pass. The overrun parallel checkpoint remains
      available as a 23k diagnostic, with its intended 20k target explicit. See the
      [resume qualification](../tmp/tasks/splat/shared-pose-direction-20261118/).

- [x] Support named NVIDIA GPU resources in the shared Job resource owner. Keep the default
      resource name and CPU behavior. Apply process-specific exclusions to positive NVIDIA
      requests and limits in main and init containers. Product-resource controls, both reviews
      and all local checks pass: 6,892 main tests and 171 Dagster tests, with nine existing
      skips. Automatic capacity selection remains a separate qualification task.

- [/] Promote qualified GPU resource selection through existing placement and ingestion owners.
  Named resources and process exclusions now work through the shared Job helpers. Completed
  training is qualified on the 48 GB RTX 8000. Separate inference succeeds on an 11 GB card.
  Keep effective init requests, native compatibility checks and current fault exclusions.
  Preserve saved checkpoints and do not add reservation tolerations without authorization.
  Automatic selection and efficient phase profiles remain open.

- [ ] Record Splat node exclusions with the failure reason, phase, runtime and memory needs.
      Keep capability limits distinct from transient faults. An 11 GB card fails training
      growth but completes inference, so one phase's capacity limit must not exclude another
      supported phase. Preserve existing policy until finer records are qualified.

- [x] Accelerate exact raw feature binding through the existing ingestion owner. The maintained
      bulk checker validates 24.85 million rows in 3.1 seconds versus 21.4 seconds for the
      original checker on the same single-core Pod. Complete proof hashes match. Existing
      recovery workers package the maintained helper. Preserve independent geometry and
      trajectory checks. See the
      [validation benchmark](../tmp/tasks/splat/validation-performance-20261118/).

- [x] Reuse accepted input-validation receipts without repeating unchanged audits. Bind every
      check's model inputs, normalized database where used, validator, runtime and policy by
      hash. Native qualification passes: combined input checks take 9.11 seconds with receipts
      versus 76.57 seconds forced fresh. Changed outputs still force full checks. Mutation,
      corruption and replaced-library controls pass. Both reviews, native qualification, 53
      focused controls and the full moved-layout gate pass. See the
      [qualification](../tmp/tasks/splat/validation-cache-geometry-20261118/).

- [x] Profile and accelerate full geometry audits. Keep local scratch and preserve every track,
      projection, depth check and proof hash. Native profiling and the compiled CPU projection
      path pass exact full-model comparison. The controlled fresh-audit trial improves from
      66.8 to 58.2 seconds. Use the qualified binary digest and a verified local copy. Both
      reviews and the full moved-layout gate pass. See the
      [qualification](../tmp/tasks/splat/validation-cache-geometry-20261118/).

- [ ] Profile remaining Python track processing, hashing and sorting before a larger native
      rewrite. Preserve complete independent validation. Amortize redundant fingerprint reads
      only through verified immutable staging receipts. Include hashing cost in performance
      results. Bake the qualified projection helper into the next runner image through existing
      build owners.

- [x] Align GPU worker timeouts with the 300-second soft and 900-second hard idle policy.
      Replace stale one-minute staging and idle guards. Keep one idle clock across every phase,
      including metadata and publication. Fail closed if monitoring fails, preserve failure
      evidence and keep resource quantities separate from native thread counts. Unit and
      accelerated runner controls pass. Both reviews and the corrected native worker pass. The
      native run takes 225 seconds with integer thread controls. This qualifies the worker
      guard, not a fractional-CPU performance default. See the
      [GPU guard repair](../tmp/tasks/splat/gpu-time-budget-20261117/).

- [ ] Reduce GPU startup I/O through the existing native cache owner. The perpendicular
      continuation spends more than five minutes loading verified tensors from the PVC before
      training starts. Profile parser work, shard hashing, reads and pinning separately. Stage
      verified inputs on local scratch with measured headroom. Qualify exact parser-output
      reuse and concurrent reads before adoption. Preserve pixels, poses, source hashes and the
      300-second soft and 900-second hard idle limits. See the
      [startup evidence](../tmp/tasks/splat/shared-pose-direction-20261118/).

- [ ] Profile checkpoint writes and native evaluation before changing phase boundaries.
      Perpendicular averages 49.3% GPU use across startup, training, evaluation and export. The
      CPU-limited parallel evaluation averages 1.1%. Measure durable checkpoint I/O, parsing,
      metrics and PNG encoding separately. Use local scratch and existing publication owners
      for qualified changes. Preserve optimizer state, checkpoint recovery and quality. Promote
      complete PLY payload checks through required export owners. See the
      [completed GPU profiles](../tmp/tasks/splat/shared-pose-direction-20261118/completed-gpu-profiles.json).

- [ ] Enforce GPU idle limits before the container starts through existing monitoring and
      ingestion owners. The worker clock cannot observe image pulls or volume mounts before
      Python starts. Keep the 300-second soft and 900-second hard policy across the whole GPU
      allocation. Record the storage mount delay and preserve checkpoints when releasing
      stalled allocations.

- [/] Recover all four comparisons independently. Both perpendicular checkpoints pass full
  geometry audits and the GPS check. The earlier 902-camera Adaptive parallel checkpoint now
  passes both checks. Its later checkpoints fail the GPS bound. The ODM parallel retry
  completes at 1,309 cameras and passes the GPS check. CPU preparation for its next GPU
  refinement is submitted. Validation takes 560 of 798 seconds. Improve its speed without
  removing checks. The earlier shared-workspace write error remains unexplained despite 3.6 TiB
  reported free. Preserve accepted checkpoints and all source databases. See the
  [recovery evidence](../tmp/tasks/splat/comparison-resume-20261117/).

- [/] Qualify faster reconstruction and realistic phase deadlines without reducing quality.
  Verify the exact build, command, thread controls, accelerator support and measured use for
  every worker phase. Recheck after tool, command, resource or data-scale changes. Keep GPU
  work separate from CPU preparation and preserve durable checkpoints. Compare native thread
  settings before changing allocations. Adopt the shared nested timeout budget in the recovery
  launcher, then promote qualified behavior through existing ingestion owners. The CPU budget
  probe and nested timeout guards pass. The faster eight-thread candidates fail the unchanged
  GPS bound and remain held. Keep the default local multithreading threshold. Qualify
  image-count or distance-based adjustment cadence and faster validation without dropping
  checks. Audit thread control in any CPU global-adjustment fallback before adopting a build.
  See the [performance qualification](../tmp/tasks/splat/execution-performance-20261117/).

- [x] Monitor independent Splat and canonical scene Jobs through the standard alert bridge.
      Cover terminal failures, missing outcomes and deadlines. Retain queued captures across
      collector failure and alert expiry. Both reviews, native S3 readback and the full gate
      pass. A real recovery failure triggers delivery and automatic archive after transient
      timeouts. Preserve source checkpoints and keep reconstruction recovery separate from
      monitoring completion. See the
      [recovery work](../tmp/tasks/splat/recovery-monitoring-20261117/).

- [/] Resume one parallel comparison through training, export and the existing preview.
  Integrate proven stages into the existing `ingestion/` assets and shared worker owners. Keep
  the parameter contract and experiment decisions in the [baseline record](BASELINE.md).
  Parameterize overlap selection through the existing ingestion request identity. Its current
  two-FPS, 500-frame policy does not match the uncapped comparison workers. Do not create a
  second orchestrator or configuration loader. Reuse published extraction, features, matches
  and model checkpoints. Preserve the other three comparison cohorts. Record each fix's actual
  worker adoption before reporting it as integrated. The recovered ODM parallel cycle reaches
  1,270 cameras after GPU refinement and CPU restoration, passing unchanged pixel and GPS
  checks. Qualify repeated bounded cycles and complete cohort coverage before training. Keep
  the rejected Adaptive checkpoint held. Continue without restarting passed stages or weakening
  geometry gates. Keep the guided-ratio diagnosis separate from the four requested outputs. See
  the [recovery state](../tmp/tasks/splat/distance-frame-sampling-2026-11-14/run-recovery.md).
  GPU idle limits are 300 seconds soft and 900 seconds hard. Shorter staging goals must not
  block an otherwise qualified run.

- [/] Run the smallest same-day video 3DGS candidate end to end, then generate all three
  comparison candidates. Start with P on July 24 (32.22 GB). Then run B North on July 13 and
  July 24. Reuse existing Dagster, stitching, COLMAP, trainer and storage elements. Keep
  dataset choices and processing controls parameterized. Verify source identity, complete
  reconstructions, renders, output readback and comparison artifacts. Group P recordings
  0006–0008 as one continuous cross-grid flight. Use RGB only and exclude concurrent
  multispectral recordings. Preserve distinct mission variants. See the
  [active run record](../tmp/tasks/splat/video-e2e-2026-11-13/README.md). The repaired P drone
  model passes the unchanged camera-coverage gate. Its first complete 20,000-step splat fails
  image quality: held-out PSNR is 10.1 dB, and renders lack detail. Diagnose camera/point
  conversion and training behavior before expanding cohorts or activating Dagster workers. Use
  verified GPU acceleration and the shared node exclusions with configurable pools. Keep
  CPU-only preparation off GPU hosts. Match CPU and memory requests to measured work. Keep hot
  I/O on local scratch and durable handoffs on the selected PVC. See the
  [Kubernetes performance record](../tmp/tasks/splat/kubernetes-performance-2026-11-14/README.md).
  See the [quality diagnosis](../tmp/tasks/splat/training-quality-2026-11-14/) and
  [runtime repairs](../tmp/tasks/splat/runtime-compat-2026-11-14/README.md). Compare
  independent splats for the parallel and perpendicular portions of P's flight. Split inside
  clip 0006 at the verified direction change, retain 0007–0008 as perpendicular continuations,
  and preserve the full cross-grid baseline. Reuse cached features and matches, reconstruct
  each subset independently, and use identical training settings and comparison views. See the
  [direction experiment](../tmp/tasks/splat/drone-direction-split-2026-11-14/). Replace
  fixed-time frame sampling with an existing adaptive selector. Start with approximately 90%
  estimated visual overlap and validate the estimate on native footage. Compare native ODM
  selection with the existing tracked-point extractor by training all four selector/direction
  combinations. Use the same held-out physical captures and 20,000-step training budget. Set
  opacity culling to 0.005 for all four pending trainers, following the user's visual
  preference for the lower-culling 20k reference. Preserve the earlier full-flight variants.
  Keep source frame indices, timing and physical-capture evaluation splits. Do not force equal
  frame counts or silently thin frames to meet a cap. Run extraction on CPU before allocating
  reconstruction GPUs. See the
  [selection qualification](../tmp/tasks/splat/distance-frame-sampling-2026-11-14/). Qualify
  native Caspar GPU bundle adjustment on a separately prepared calibrated model. Keep the four
  current comparisons unchanged. Run native undistortion, compilation and final model assembly
  on CPU hosts. Verify solver activity, output geometry and exact checkpoint restoration before
  activation. See the
  [Caspar trial](../tmp/tasks/splat/caspar-qualification-2026-11-14/README.md). Independent
  projection checks pass for all 3.53 million observations in that fixed-calibration trial.
  Compact input preserves every observation and restores original feature indices exactly. The
  compact GPU worker takes 25 seconds. Its five-second staging goal is not an admission gate.
  Qualify calibration and pixel-coordinate handoffs before resuming a raw-image mapper from
  undistorted output. Compare native global and hierarchical reconstruction on a separate
  dataset copy. Keep all selected frames, camera-coverage gates and current comparison runs.
  Use local scratch, CPU-only preparation and fresh shared node policy. Verify raw lens
  distortion, complete geometry and GPU refinement before training. See the
  [phase handoff record](../tmp/tasks/splat/gpu-ba-handoff-2026-11-14/README.md). The separate
  global model retains every selected frame and passes pixel-error checks after native
  filtering and GPU refinement. Its recorded-GPS path check fails with 44 m RMS disagreement.
  Keep it held from training. The native GPS-prior refinement also fails the trajectory check,
  with 41.8 m RMS disagreement. Its CUDA solve averages 4.8% GPU use. Keep this configuration
  on CPU and use the qualified Caspar path for ordinary GPU bundle adjustment. Require
  trajectory checks before training known-GPS drone footage. Preserve all four controls.
  Validate the separate twelve-worker hierarchical trial before training. The native prior
  checkpoint now passes solver-to-restoration controls. The standard CUDA Python wheel lacks
  the required cuDSS solver build. See the
  [prior-solver findings](../tmp/tasks/splat/gpu-ba-handoff-2026-11-14/native-prior-harness-research.md).
  Run the standalone i360 reconstruction alongside the drone trials. Reuse its prepared images,
  person masks, calibrated four-camera rig and capture-level evaluation split. Prepare archives
  on CPU, run features and matching on GPU, and release the GPU before CPU mapping. Reject
  stale telemetry and sustained GPU inactivity. See the
  [ground run](../tmp/tasks/splat/ground-reconstruction-2026-11-15/README.md). Its first native
  mapping produces 27 disconnected models. The largest retains 60 of 499 physical captures;
  whole-source coverage fails. Preserve this baseline. Its frame cap produces a median 1.87 s
  sampling interval. Prepare an uncapped dense preview for overlap selection on CPU local
  scratch. A separate mapping attempt freezes known panorama intrinsics and reuses cached
  matches. The raw drone pose bridge preserves all 1,348 cameras and 3.53 million observations.
  Raw RMS improves from 1.109 to 1.106 pixels, and the GPS path diagnostic passes at 0.50 m
  RMS. Exact binding of all 27.9 million raw feature rows and native mapper continuation now
  pass. One dense ODM-parallel CPU/GPU cycle retains 1,257 of 3,285 cameras. Raw RMS improves
  to 1.034 pixels; GPS diagnostics pass at 4.193 m RMS and 9.491 m p95. Continue bounded
  registration from that checkpoint without changing the four controls. GPU input staging takes
  14.46 seconds, within the user's 300-second soft limit. The actual native training cache also
  passes an audit spanning every camera, seed transforms, split indexing and six exact pixel
  targets. The poor full-flight splat's quality cause remains unproven. The uncapped i360 CPU
  preview is stopped after retaining 385 complete panoramas. Their partial overlap trial keeps
  378 captures. One short native GPU stitch probe passes, but subsequent decoder failures
  require per-assignment capability checks before a full export. Keep partial previews and
  disconnected reconstructions held from whole-source training. A longer CPU batch adds 656
  cameras, reaching 1,913, but GPS disagreement grows to 11.217 m RMS and 25.927 m p95. Hold
  that candidate before GPU refinement or training. Preserve the earlier passed checkpoint.
  Investigate more frequent correction and same-direction keyframe reconstruction with native
  dense-image registration. Full cross-grid geometry can serve as a diagnostic reference; it
  must not seed an accepted independent direction comparison. Diagnose false point depths
  before applying a height filter. Keep the local canopy-height trial diagnostic only. All
  checked camera rays point down, which permits false depths on either side of the ground while
  keeping points below the cameras. Camera altitude changes agree with native sidecars to 0.525
  m RMS. Eight traced outlier links fail global descriptor tests but pass guided matching. A
  0.75 ratio rejects those eight links and retains 164 of 185 verified reference links in a
  frozen-geometry replay. Qualify native matching and independent reconstruction before
  changing defaults or training. Check additional outliers, track support and camera coverage.
  Preserve all source clouds, feature bytes and trained references. See the
  [cause investigation](../tmp/tasks/splat/floater-cause-2026-11-15/README.md) and
  [height diagnostic](../tmp/tasks/splat/seed-height-filter-2026-11-15/README.md).

- [x] Keep calibrated panorama intrinsics fixed during incremental reconstruction. Reuse the
      shared mapper owner, retain non-rig native defaults, and expose an explicit override.
      Both CLI families and invalid-value admission pass focused checks. Publish and verify a
      helper-only image layer with the original native solver unchanged. Both reviews pass. The
      build, 6,579 main tests and 157 Dagster tests pass. The native fixed-calibration remap
      remains a quality experiment. See the
      [qualification](../tmp/tasks/splat/ground-reconstruction-2026-11-15/calibration-fix.md).

- [ ] Make hierarchical reconstruction resumable across Kubernetes Jobs. Reuse native scene
      clustering, retain image identities and overlap, checkpoint completed leaf models, and
      merge verified leaves. Parameterize workers, leaf size, overlap, limits and deadlines.
      Reuse shared node health and local scratch. The current native command retains leaf
      models in memory until all workers finish. Avoid losing those results to a job deadline.

- [ ] Qualify native Dagster video 3DGS workers and activate the scaffold. Build and verify the
      code-location image. Measure planning memory before enabling the sensors. Select one
      same-day sensor area. Qualify source readback, Insta360 stitching, frame preparation,
      exact GPU images, baseline and joint outputs, alignment, export readback and
      cancellation. Preserve source videos and splats. Keep publication withheld until the
      required evidence passes.

- [ ] Qualify frame selection for partial-field drone routes before 3DGS training. GPS points
      inside a field can be transit footage. Select clip intervals and camera views that
      actually cover the sensor rows. Keep the full source lineage and compare recording
      breaks.

- [ ] Compare InfiniSplat v3, Horizon-GS and SkySplat with the qualified 3DGS baseline. Verify
      each input contract, runtime, weights and export quality. Record InfiniSplat project
      registration before organizational activation. Keep larger capture-date differences
      disabled until same-day visual trials pass. See the
      [backend notes](DAGSTER_VIDEO_WORKFLOW.md).

The process and capability scope enhancement belongs to the
[shared node-policy queue](../TODO.md#priority).

- [ ] Qualify trainer publication and promote the qualified Splat images.
  - Build the thin trainer layer through `build_images_in_k8s.sh` against an explicitly
    selected base image. Use an explicit Git ref or a separately approved trainer archive. Use
    unique image tags and Job prefixes. Preserve current workloads and storage.
  - Check the published digest and run the trainer CLI from that exact image. Verify the
    current runtime scripts and configured work/scratch paths. Retain logs and image IDs.
  - Local regression tests confirm that invalid Git refs and failed base builds stop their
    dependent stages. Native failure controls remain unqualified.
  - After both images pass, update `COLMAP_IMAGE` and `TRAIN_IMAGE` together in `scene.yaml`
    and the three real scene profiles. They still reference the previous images. Render the
    scene Jobs before starting the separate dataset trial below.
  - Remove only qualification-owned Jobs after recording their UIDs. See the
    [native record](../tmp/tasks/splat/native-qualification-2026-10-19/README.md).

- [x] Qualify native COLMAP image build, publication, and runtime.
  - The user approved the exact archive and S3 destination on October 19. The canonical
    uploader succeeded. S3 readback matches all 21,081 bytes and SHA-256
    `285a8fb9ffb0c6463d25fb3cbb5a68d2239e16b31ccf3097cd61d7693ec1ce24`.
  - Build Job `qual-splat-colmap-20261019-20261019-000608` completed through the canonical
    builder using the approved S3 context. Image tag `parameterization-20261019` resolves to
    `sha256:9db7cff03da9f1dc9bf227bb2e76dffdc39b251bd8711d3b36e9b4a2e2084458`.
  - The digest-pinned runtime Job extracted one JPEG from a generated video. It reported COLMAP
    4.0.4 and AWS CLI 2.36.25. The runner shell check passed. No scene trial ran.
  - Both qualification Jobs and their Pods were removed with UID preconditions. Fresh tenant
    queries confirm that none remain. Existing workloads and claims were preserved.
  - The [native record](../tmp/tasks/splat/native-qualification-2026-10-19/README.md) retains
    the archive location, image reference, Job identities, logs, and cleanup evidence.

- [/] run splat job. Verify it completes successfully and outputs to s3. Verify logs for COLMAP
  version, matching type, GPU usage, etc.
  - Root cause found: retry runs were reusing a polluted staged image directory, so COLMAP
    scanned stale TIF/MP4/SRT files alongside the intended JPGs. `s3_sync_down` now clears the
    staging directory before each sync, and a regression test covers the cleanup behavior.
  - Fresh replay launched with RUN_ID `20260403-230752`.
  - On April 7, the namespace retained no `scene-runner`, `colmap-sfm`, or `train-3dgs` Jobs
    for this run. The replay was inactive. Pod `train-rerun-fast-chase-230752` ran
    `sleep infinity` and produced no training logs. Pod `train-manual-230752` failed with
    `DeadlineExceeded` and exit code `137`. Kubernetes killed it at the deadline after about
    six hours. October 9 namespace inventories retain none of these named replay Jobs or Pods.
    Recheck the retained dataset and output before selecting a new trial.
  - Investigation on 2026-04-07 found a false validation failure in the current replay.
    `ns-process-data` completed with 974 source images and 193 COLMAP-matched frames, and the
    generated Nerfstudio cache matches `transforms.json`. The failure occurs because
    `validation_output="$(validate_nerfstudio_dataset ... 2>&1)"` captures shell xtrace output.
    The validator treats non-empty trace text as an error even when validation succeeds.
  - Patched `splat/images/splat-trainer/run_train.sh` to disable xtrace around the validation
    capture. Relaunched the live pod, which now advances into training again.
  - Rebuilt the Nerfstudio cache in-pod from the cleaned source images. `images_2`, `images_4`,
    and `images_8` now each contain 193 frames, and `validate_nerfstudio_dataset` passes.
  - The trainer now prints a failure summary plus recent log tails from
    `${WORK_DIR:-/work}/logs` when `ns-process-data`, `ns-train`, or `TRAIN_CMD` fails, so the
    next replay should surface the blocker directly.
  - Fresh train-only rerun submitted for `20260403-230752`. The pod got through the scratch
    copy and then failed inside `ns-train` while loading the cached 4x images, with
    `FileNotFoundError: /work/train/20260403-230752/nerfstudio/images_4/frame_00006.JPG`.

  - October 18 separates implementation closeout from native qualification. Local and server
    submission now use the same child templates and run paths. Local regressions cover archive
    imports, stage ordering, configured resource values, read-only rendering, and scoped
    cleanup. The tenant inventory contains no retained Splat replay Jobs or `splat-work` claim.
    Select an explicit dataset, isolated run paths, qualified images, and approved workspace
    storage before a new trial. Shared scene defaults still select `rook-cephfs-pacific`.
    Qualify an explicit West workspace profile under the regional storage policy. Preserve
    existing claims and inputs during replacement qualification. Verify preprocessing, complete
    image caches, training, exports, S3 readback, GPU logs, and cancellation on that trial.
    Keep the original missing-frame failure open until the same dataset reaches training with
    every referenced cached image.
