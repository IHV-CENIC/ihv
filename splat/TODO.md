# TODO - Gaussian Splatting on Nautilus (COLMAP → 3DGS)

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*NEVER USE WAIT/SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

## Priority Tasks

- [x] Rebuild the splat trainer image with the checkpoint-flag fix, and move the `TRAIN_IMAGE`
      pins in `splat/configs/scene.yaml` and the scene configs to it. On December 14 a run
      logged that it found no checkpoint flag in the `ns-train --help` text. The crane runtime
      build at `96fb50f7` made `splat-trainer@sha256:fa7c0c8a…` on the pinned runtime base. The
      base-owned trainer files did not change after `e4e41674`, the source of the old pin. On
      its real 52 KB help text the fixed probe chose `--steps-per-save 5000`, and the old pipe
      probe missed the flag in 20 of 20 tries. The four scene pins moved on December 20.
      [Record](../tmp/tasks/splat/trainer-checkpoint-fix-1220/README.md)

- [SKIP] Compare DA3 and PaGeR on the 190-position stitched i360 section. Source image,
  panorama, and calibration checks qualify reuse of 548 score maps per model. Run the pinned
  inference images on the remaining 173 views across 46 new positions. Both DA3 masks now cover
  all 721 views. Two PaGeR CPU shards reuse the pinned model and four previously GPU-scored
  views per shard to check mask agreement. The first shard finishes 87 new views, with at most
  0.11% disagreement on the checks. The second originally had no evaluation images and failed
  the native split check. Its retry uses an evaluation panorama for the cross-device test. Both
  shards pass, and the PaGeR 0.50 and 0.95 masks cover all 721 views. PaGeR 0.95 and DA3 0.90
  train, export, and appear in the viewer. Their matched 71-render comparison gives 20.46%
  sky-edge opacity for DA3 and 33.82% for PaGeR. Protected skyline below half opacity is 64.38%
  for DA3 and 41.46% for PaGeR. The first DA3 0.90 worker reaches a node that no longer has its
  pinned image. The replacement uses fresh image probes. DA3 0.50 starts after 89 minutes in
  the GPU queue. Its deadline now gives the worker 25 minutes from startup. It completes and
  publishes 266,086 Gaussians. Its 71 matched renders give 12.54% sky-edge opacity and 81.51%
  protected skyline below half opacity. Raw PaGeR 0.50 also finishes 2,000 steps and renders
  289,812 Gaussians in the public viewer. Its matched renders give 19.56% sky-edge opacity and
  68.74% protected skyline below half opacity. Visual review finds stippling at both DA3 and
  both PaGeR cutoffs. PaGeR 0.95 leaves more visible blue. Verify the DA3 0.90 checkpoint with
  288,361 Gaussians, then queue a 4k continuation with more growth. Keep the 640 px images,
  camera poses, masks, and 71 evaluation views fixed for the comparison. The DA3 4k
  continuation exports 621,578 Gaussians and completes the 71 evaluation renders. Whole-image
  PSNR rises from 10.91 to 11.22 dB. Review the visual texture before selecting a density
  schedule. The PaGeR boundary trial completes and publishes 305,121 Gaussians. Across the same
  71 renders, PaGeR gives 31.76% sky-edge opacity and 43.92% protected skyline below half
  opacity. Prepare a matched 1280 px DA3 0.90 trial. Reuse the camera poses, seeds, masks,
  2,000 steps and 71 evaluation views. Preserve the silhouette bands in source image
  coordinates. The CPU worker prepares and validates 721 native images. The first preflight
  binds all 650 training masks and exceeds its 12 GiB budget. The cache and mask estimate is
  14.51 GiB. The retry passes with 18 GiB reserved and 12.03 GiB peak process memory. Queue the
  trainer on 17 qualified, prewarmed hosts. The 640 px control retains 17.5% of source texture
  at the median across 71 held-out foreground regions. Use the same poses and texture measure
  for the 1280 px output. Monitor the assigned worker for loss of the pinned image before its
  container starts. The assigned V100 starts the pinned container. Copying the 5.2 GiB cache to
  local scratch takes 758 seconds and crosses the five-minute idle warning. The V100 passes the
  forward and backward check before the 15-minute stop. The container then reaches its 18 GiB
  RAM limit while loading the training data. The retry keeps the same input cache and settings
  and reserves 28 GiB. It finishes 2,000 steps and 71 evaluation renders with no cgroup OOM
  events. Staging takes 375 seconds. The 78.4 MB PLY is public. Median foreground texture
  retention falls from 17.5% at 640 px to 16.1% at 1280 px on the same evaluation views. PaGeR
  0.50 also finishes 2,000 steps with 32 GiB reserved and no cgroup OOM events. Its 1280 px
  output retains 15.4% of fine texture, down from 16.5% at 640 px on the same 71 views.
  [PaGeR 1280 px viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360densepagernative2k)
  [DA3 1280 px viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda3native2k)
  [Native trainer failure](../tmp/tasks/splat/four-viewable-20261204/evidence/video-splat-bn-dense-da3-native-res-train-v1-terminal.json)
  [Paired texture baseline](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-da3-90-sky-metrics.json)
  [Native resolution preflight](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-native-res-preflight.json)
  [DA3 0.90 · 4k viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda390detail4k)
  [PaGeR boundary trial](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360densepgboundary2k)
  The SegFormer reference finishes 2,000 steps and is published in the viewer. Its 71 matched
  renders give 38.82% sky-edge opacity and 28.53% protected skyline below half opacity. A CPU
  sweep on the 650 training views selects 0.50 inside the SegFormer reference sky and 0.95
  outside it for both models. Both masks cover more than 99.8% of the reference sky on these
  views. The paired 2k trainers are queued with the same seeds, poses, and 71 held-out views.
  GPU capacity remains unavailable to both Pods after 58 minutes. Extend their Job deadlines
  from 95 to 180 minutes while they are unassigned. Keep the same Pods, training settings, and
  300-second soft and 900-second hard worker idle limits. Reattach both export monitors to the
  original Jobs. The DA3 boundary trainer starts after about 79 minutes in the queue. It
  completes 2,000 steps, exports 290,542 Gaussians, and renders all 71 held-out views. The
  public viewer serves the 72,056,009-byte PLY. The matched renders give 22.26% sky-edge
  opacity and 59.88% protected skyline below half opacity. Both measures fall between the
  results for DA3 0.90 and the SegFormer control.
  [DA3 boundary trial](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda3boundary2k)
  [Wider comparison results](SKY_MASK_TRIALS.md#190-position-stitched-walk)
  [Score reuse audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-union-sky-score-reuse.json)
  All trials are published. On December 15 we chose the DA3 0.50 sky masks for i360 splats and
  stopped the B North i360 work, so this comparison ends here. Blocker: our December 15 choice
  to expand the P lane-crossing splat in place of the B North i360 sections.

<!-- working-on: Move the i360 ground-patch steps into parameterized repo stages -->

- [WAIT] Move the i360 ground-patch steps into parameterized repo stages, so that the automated
  pipeline can run them on other capture sets. Each stage takes the parameters of one patch
  spec, gets its counts from its inputs, and writes a status file for the next stage. A `tmp/`
  Job only qualifies a stage on one set.
  [Stage plan](../tmp/tasks/splat/ground-patch-stages-1214/README.md) Wait: our review of the
  sky arms in its WAIT subtasks, and the Dagster qualification.
  - [x] Held-out audit and directional gate in `ingestion/workflows/splat_holdout_audit.py`. On
        the persisted B North guided model it gives the same gate and held-out rows as the
        December 14 screen.
  - [x] Pose-guided matching for faces with few verified pairs in
        `ingestion/workflows/splat_guided_matching.py`, and the fixed-pose check in
        `splat_fixed_pose.py`. On the persisted B North database the matching stage adds the
        same 128 pairs and 39,748 matches as the December 14 run, with identical rows.
  - [x] NumPy 2.5.5 and Pillow 13.0.0 in `colmap-runner`, with the guided matching, fixed-pose,
        held-out audit, admission, binding and phase runner modules in the image. The image
        build runs each stage CLI. Pipeline 97906 built
        `colmap-runner@sha256:6ae300a0bde26bb86a4396563bbf295af173e93abe63a9f67be0d9b845c3b829`.
  - [x] A runner for the `guided`, `triangulate`, `admit` and `screen` phases in
        `ingestion/workflows/splat_ground_phases.py`. Each phase publishes a folder with a
        status file, and a rerun returns it. A hold or a failure keeps its work and reason in a
        `<phase>-held-<time>` or `<phase>-failed-<time>` folder.
  - [x] Qualify the phase runner on B North with the new `colmap-runner` image, from the
        persisted mapping model and database. Done December 17. Each phase gives the December
        14 result: 128 guided pairs and 39,748 matches with equal geometry rows, unchanged
        poses and point tracks, 251 admitted views with the same names and 24,073 points, and
        the same 12 held-out rows with a passing gate. The check found two admission gaps, and
        the repo now fixes both. The `admit` phase deletes the failing held-out views first,
        and the deletion runs on the model without its rig. The next `colmap-runner` build
        carries the fixes.
        [Qualification](../tmp/tasks/splat/ground-phase-runner-qualify-1217/README.md)
  - [x] Add the four phases to the Dagster COLMAP phase chain when the plan has a patch spec.
        Dispatch them from `run_colmap_phase.sh`. Pass the held-out rule of the patch spec to
        the projection, so the screen reads each split and capture from the image name. Done
        December 20. A plan with a `ground_patch` spec runs the four phases on CPU under a
        patch identity. The runner exits with status 3 on a hold, and Dagster ends the chain
        with a `held` receipt and no failure. Dagster does not run the i360 preparation yet, so
        the `guided` phase fails at once when the prepared names hold out no capture in a
        held-out direction. [Usage](README.md#run-a-prepared-colmap-capture-with-dagster)
        [Decisions](../tmp/tasks/dev/decisions-1220/README.md)
  - [ ] Run the i360 preparation as a Dagster stage before the COLMAP phases, so the prepared
        names hold out captures in each held-out direction. On December 28 we chose this stage
        over a one-off preparation Job.
        [Decision](../tmp/tasks/dev/decisions-1228b/README.md#decisions)
  - [WAIT] Qualify the Dagster ground-patch chain on P July 24 i360 in one
    `map_splat_workflow_job` run, which we approved on December 28, from a prepared plan with a
    `ground_patch` spec and the new `colmap-runner` digest. Wait: the i360 preparation stage
    above, and the next coordinated Dagster image rollout.
  - [x] A yaw and pitch for each face in `splat_video_projection`, with a matching rig, and
        `--yaws` and `--pitches` in the i360 preparation CLI. A plan with the default faces
        keeps its binding, so earlier batches still resume.
  - [x] Role names in the i360 projection. With `--eval-every` and `--eval-offset`, each view
        is named like `view-01/eval_capture_010378.jpg`, and each frame row carries its split.
        B North holds out every tenth capture from the fourth. The batch plan holds the global
        held-out list, and a plan without the rule keeps its binding.

  - [x] Compare the 45 degree right face with the 90 degree face under the native
        `balanced_video` preset before changing the default faces. On a GPU the 45 degree face
        keeps 162 of the 182 tried pairs within five steps as calibrated pairs, against 117 for
        the production face, with median inliers of 641.5 against 327. The native ranking
        agrees with the December 14 test.
        [Record](../tmp/tasks/splat/face-yaw-native-1217/README.md#result-of-v8)
  - [x] Use six faces for new i360 batches, at yaws `0, 45, 90, 180, -90, -45`. The change
        applies to every new i360 batch and to the split recipe. On December 20 we chose six
        faces over a move of the side faces, so the side coverage stays. Done December 20:
        `DEFAULT_PANORAMA_YAWS` in `ingestion/workflows/splat_video_projection.py` holds the
        six faces, and a new plan records them. A plan that records no faces keeps the four
        earlier faces. The trainer checks the image cache against `TRAIN_HOST_MEMORY_BYTES` (6
        GiB in the split recipe) before training, so a six-face scene that does not fit stops
        there. [Decisions](../tmp/tasks/dev/decisions-1220/README.md)
  - [x] Native admission from `prepare_ground_geometry.py` in
        `ingestion/workflows/splat_ground_admission.py`. It screens the candidate, prunes
        unsupported views with COLMAP's image deleter until the subset passes, and holds when a
        split falls below the screen's capture fraction. It checks every kept pose and the
        cameras, and writes the expected rows, the split lists and a status file.
  - [x] Bind the RGB images and the loss masks (person mask times support mask) of the admitted
        views, with Pillow. `bind_training_inputs` checks each view and person mask against
        `masks.json` and writes the scene `manifest.json` that the trainer runtime reads.
  - [x] Training cache and sky masks, with the mask model and threshold as parameters.
        `sky_mask_prepare.py` in the trainer runtime writes a binary DA3 sky mask per view in
        the sky worker image `b4258939`, with the threshold and input size as parameters.
        `bind_training_inputs` takes its output, drops the sky from each loss mask and writes
        the `sky_losses` overlay for the new manifest. Done December 18. On the 144 views of
        `pi360crossinggroundda3502k` the stage gives a training sky fraction of 0.19035 against
        0.19034, and 99.88% of the pixels of the accepted DA3 0.50 masks. The rest lie at the
        sky edge. [Record](../tmp/tasks/splat/sky-mask-stage-1218/README.md)
  - [x] The silhouette sky loss as a trainer option in the repo image, in place of the custom
        image `splat-trainer@ff0270d0`. The runtime module `sky_losses.py` adds the verified
        sky term and the two silhouette terms to `ns-train` when `SPLAT_SKY_LOSS_JSON` names
        the mask overlay. Each weight and band width is a parameter, and the defaults are the
        skyline control values. The runtime image `splat-trainer@sha256:1ed793e1…` passes the
        CPU check: the sky alpha loss is 0.025, sky gradients are positive and foreground
        gradients are negative. The control also used a 379-step pause of densification after
        each opacity reset, so the runtime module `reset_holdoff.py` reads that pause from
        `SPLAT_RESET_HOLDOFF`. Done December 15. The repeat of `bnorthi360compactskysil2k` on
        `splat-trainer@sha256:c317896f…` matches the custom image: PSNR 10.61 against 10.59,
        LPIPS 0.791 against 0.792, held-out sky opacity 1.78% against 1.65%, and skyline RGB
        PSNR 8.91 against 8.92.
        [Runtime record](../tmp/tasks/splat/sky-loss-runtime-1215/README.md)
  - [WAIT] A training profile under `splat/configs`, with the scene slug from the capture
    identity and the variant. Give its trainer Job a scheduling wait apart from the run
    deadline. Set the sky loss `image_root` to the folder that `ns-train` reads, such as
    `input/images_2` at downscale factor 2. Point the sky loss `overlay` at `input/sky`, which
    the binding stage writes from the sky mask stage. The accepted i360 recipe used the
    `SPLAT_SKY_ALPHA_*` masks of the flagged image `splat-trainer@35c23e76…`. That image cut
    the sky target to the accepted area (option A). The raw sky (option B) adds the sky above
    the support line, about 5 times the pixels, and at the same weight gives each horizon pixel
    about one fifth of the pull.
    [Target comparison](../tmp/tasks/splat/sky-target-compare-1218/README.md). On December 18
    the held-out sweep chose option B at weight 0.05 (`b005`). Over three seeds each, against
    A, its sky opacity is 0.034 against 0.041, its sky outside the loss mask 0.022 against
    0.037, and its protected skyline below half opacity 10.1% against 13.8%. The sky inside the
    loss mask keeps more opacity, 0.100 against 0.064. B at 0.10 and higher cut the skyline.
    [Weight sweep](../tmp/tasks/splat/sky-weight-sweep-1218/README.md#results) The viewer lists
    `a005` and `b005`. A trainer Job builder that reads the profile's `job` section and makes
    the scene slug from the capture identity and the variant belongs to the parked Dagster
    wiring above. On December 28 our viewer review found `a005` slightly better, although the
    held-out numbers favor `b005`, so the profile takes option A at weight 0.05.
    [Review](../tmp/tasks/dev/decisions-1228b/README.md#visual-reviews-december-28) Wait: the
    parked Dagster wiring above.

- [WAIT] Promote verified drone and Insta360 settings into the shared ingestion workflow.
  Preserve source identity, effective parameters, artifact metadata, and checkpoint recovery.
  Qualify automatic execution on an independent capture for each source.
  [Reproduction recipes](RECIPES.md) Wait: the capture items below, our viewer reviews, and our
  approval of one public viewer variant.

- [WAIT] Expand the P July 24 lane-crossing i360 splat `pi360crossinggroundda3502k`, the best
  i360 splat so far and the best at sky removal. It trains 2,000 steps at 640 px on 36
  positions from 608 to 624 seconds of clip 001, with DA3 0.50 sky masks. First train two
  longer schedules on the same views: 12,000 steps with splitting until step 2,000, and 12,000
  steps with splitting until step 6,000. Review both in the viewer next to the 2,000-step
  splat. Then run the same recipe on the neighboring spans of the same walk, 592 to 608 seconds
  and 624 to 640 seconds at 4 fps, and join the sections. With splitting until step 2,000,
  12,000 steps keep 231,121 Gaussians and lower held-out LPIPS from 0.656 to 0.542,
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossinggroundda35012k)
  for review. With splitting until step 6,000, the splat has 627,563 Gaussians and LPIPS 0.489,
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossinggroundda350split6k12k)
  for review. PSNR moves by less than 0.1. One extraction of 592 to 640 seconds gives 192
  captures and 768 views, and its mask, feature, match and mapping steps run in a chain. In
  that solve the walk breaks at the end of the flagged section, so the longest clean run is the
  96 positions from 616 to 640 seconds after it. With the flagged recipe, that section trains
  591,579 Gaussians with held-out LPIPS 0.736 on its own views. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossing592v1da350)
  for review. Its arm with splitting until step 6,000 has 1,115,581 Gaussians and LPIPS 0.605
  on the same held-out views. Its vine rows are continuous, but it has needle-shaped Gaussians
  near the path. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossing592v1da350split6k12k)
  for review. [Release](../tmp/tasks/splat/viewer-release-1216-crossing592split/README.md) A
  1280 px arm waited for our review, because the sky module of the flagged trainer image reads
  only `input/images_2`. On December 17 our review chose the split arm as the recipe for i360
  videos: DA3 0.50 sky masks, 640 px, 12,000 steps with splitting until step 6,000, and no 1280
  px arm. `run_all.sh` now runs one section from extraction to that arm, and the next section,
  632 to 680 seconds, runs as `crossing632v1`. Only 42 positions from 664.2 to 676.0 seconds
  pass the timed GPS check in that solve. Its split arm has 746,860 Gaussians and held-out
  LPIPS 0.499. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossing632v1da350split6k12k),
  and our December 17 review found it good. The two sections do not touch. From 640 to 668
  seconds COLMAP registers every capture, but its camera jumps across the repeated vine rows,
  as on B North. An OpenSfM run with a 1 m GPS prior poses 592 to 680 seconds as one walk
  without jumps, and both sections fit it. But its path bends up to 3 m sideways where the GPS
  stays straight. A run with a 0.3 m prior bends the same way, within 0.2 m. In its frame one
  cubic GPS offset, as in `merge_windows.py --gps`, joins the sections. Their GPS error falls
  from 1.60 to 0.64 m and from 1.57 to 0.26 m RMS. The joined splat has 1,843,610 Gaussians and
  a 32.6 m gap along the walk. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossingjoineddop03r8)
  for review. The drone model of the same day now links to the GPS with 0.50 m RMS. Its ground
  rises 4.8 m over the first section, but that join rises only 2.2 m. OpenSfM puts every GPS
  prior at 2.0 m when it ignores the altitude. A run with the drone ground altitude in each
  prior halves the held-out GPS error, from 1.98 to 0.93 m. Then one tilt of about 5 degrees on
  each section keeps its camera within 6 cm of one height above the ground. That join is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossingjoinedaltgroundr8).
  Wait: our review of the leveled join against the first join.
  [Height record](../tmp/tasks/splat/p-crossing-heights-1217/README.md)
  [OpenSfM record](../tmp/tasks/splat/p-crossing-sfm-1217/README.md#result-of-the-merge)
  [Release](../tmp/tasks/splat/viewer-release-1218-joinedground/README.md)
  [Record](../tmp/tasks/splat/p-crossing-expand-1215/README.md#result-of-crossing632v1)

- [SKIP] Build a full-video splat for B North July 13 i360 clip 001. All 19 extraction batches
  produced 2,260 of 2,261 requested captures at 2 fps and 9,040 views. MediaSDK skipped the
  terminal frame. All batches have masks and feature checkpoints. The first 480-view batch has
  a saved match database. Its fully registered 48-capture window failed the GPS path check with
  8.92 m held-out RMS error. Two shorter windows registered 24 of 24 captures but also failed
  the path check. The calibrated match filter reduced coverage. The single-facing control and
  GPS-prior test each registered two images. At 4 fps, all four opening windows registered 48
  of 48 captures each. All failed the GPS and walking speed checks. The first cross-batch
  window has saved features. The inventory gives 71 windows with at least 16 shared captures.
  The fixed-anchor extension reaches five more captures with 0.32 m held-out GPS RMS. The
  strict run registers 29 of 56 captures. The looser run registers 50 but fails GPS and walking
  speed checks. A new 4 fps extraction adds 48 captures from 834 to 846 seconds. Both free
  48-position solves fail path checks. Freezing accepted overlap poses gives 0.26 m held-out
  GPS RMS with all eight independent overlap positions recovered. The last two new poses jump.
  The preceding 46 new positions pass the path check. Align the models on the shared poses and
  retain separate observation indices. The 190-position stitch keeps all 144 original poses
  unchanged and gives 0.94 m held-out GPS RMS. Native geometry admits 170 training and 20
  evaluation positions. Train the extended section and map the neighboring full-video batches.
  Batch 14 GPU matching resumed from saved features. Batch 13 native CPU matching ran out of
  memory, including in 80-pair shards. Bounded mutual SIFT matching on the saved descriptors,
  followed by native COLMAP geometric verification, retains 1,232 pairs across all 120
  captures. Free mapping registers only five captures per surviving component. Decoded-pixel
  and rig checks identify ten shared positions. A retry freezes seven positions and reserves
  three, but registers only the anchors. Batch 14 GPU matching completed. Its 48-position
  window registers all captures but gives 3.41 m held-out GPS RMS and a 13.84 m/s peak. A
  16-position component has 0.34 m GPS RMS and insufficient coverage. The denser batch 13 seed
  fixes 74 time-interpolated poses and seven exact poses. It still registers none of the 36
  earlier captures or the three withheld shared captures. Extract the preceding 786–798 s
  interval at 4 fps and reuse the first 24 accepted captures as overlap. The 48 new panoramas
  produce 192 views. The combined 288 views have prepared masks and a native feature
  checkpoint. Bind the feature input to the new prepared hash after the first reuse attempt
  checks an earlier cohort hash. Keep the matching checkpoints. GPU matching completes against
  the verified feature checkpoint. The fixed-pose worker places all 72 captures and recovers
  all eight withheld overlaps. A pose at 790.86 s jumps far from the path, and even the suffix
  exceeds the walking speed limit. Keep the stitch at 190 positions. Reuse the saved match
  database for a CPU registration trial based on the triangulated structure and fixed overlap.
  The direct resection returns 12 of 48 new positions and keeps the 24 overlaps. All 12 new
  poses and eight withheld overlaps fail the native unit-quaternion check. On a copy of the
  pose data, normalization recovers the eight overlap controls at 0.03 m RMS and 1.33 degrees
  maximum rotation error. The 12 new poses still include a 2.30 s gap and a 10.49 m/s speed
  estimate. Keep this candidate held. The first earlier-side anchor-track retry finds an
  ambiguous keypoint slot. Dropping slots that bind to different points leaves too few exact
  tracks. Use the same verified source image bytes and admit unambiguous keypoint pairs within
  0.75 px. The mapper starts with 5,792 anchor tracks and recovers 47 new poses. Drop three
  poses that cause speed jumps. The remaining 44 pass the unchanged speed and gap limits. Five
  independent fixes give 2.20 m RMS in the accepted frame. The native stitch preserves all 190
  existing camera positions and contains 234 positions total. The merged trajectory gives 1.34
  m RMS across 26 fixes. Native geometry admits 212 positions with enough seed support for a
  training cache. This includes 191 training positions and 21 evaluation positions. The preview
  finishes 2,000 steps, renders 76 evaluation views and is public. It covers part of Clip 001.
  [Expanded 212-position preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360earliermotion2342k)
  Bind the next 48 earlier positions to 24 accepted overlap positions. Reuse the saved
  panoramas and person masks, and check their exact frame IDs against the extraction manifest.
  All 72 positions have verified feature matches. The fixed-anchor mapper registers none of the
  new or withheld positions. Reverse optical flow gives two rig fits for frame 23556 that agree
  within 0.8 mm. It is 3.9 cm from the closest accepted camera. The flow checks recover no
  independent withheld camera poses. Keep this frame out of the stitch. Queue a 12 fps
  extraction from 783 to 789 seconds on a CPU worker to shorten the gaps between optical-flow
  inputs. Keep the same independent controls.
  [Earlier seam check](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-older-bridge-agreement.json)
  [Expanded native geometry](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-earlier-motion-union-training-geometry.json)
  [Normalized pose diagnostic](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-earlier-normalized-resection-audit.json)
  [Earlier motion check](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-earlier-carried-anchor-tracks-v3/motion-qualified-path.json)
  [234-position native stitch](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-earlier-motion-track-union-v1/trajectory-result.json)
  Run a second CPU mapper using only verified near-time edges from a copy of the saved match
  database. Limit same-face edges to 12 capture intervals and adjacent-face edges to six.
  Discard opposing-face edges. Verify the extension against the stable stitch. The filter
  retains 2,627 of 3,559 verified edges. The mapper recovers all 48 new poses and lowers their
  local leave-one-out GPS RMS from 2.77 m to 0.53 m. The short trajectory still implies 36 m/s.
  A path check anchored to the stable stitch retains 42 positions with a 5.71 m/s peak, but
  misses five independent GPS fixes by 3.75 m RMS. Keep the extension held. The 846–858 s
  MediaSDK extraction completes at 4 fps. Prepare masks and features with the last 24 accepted
  poses as overlap, then apply the same 16-anchor and eight-holdout registration check. Broad
  matching and near-time filtering alone both admit implausible camera jumps. Disable COLMAP's
  structure-less fallback on the same near-time pairs. It registers 45 of 48 new positions and
  all eight withheld overlap poses. Local held-out GPS RMS is 0.35 m, with a 1.57 m/s peak
  speed. The same extension misses five independent GPS fixes by 3.35 m RMS in the accepted
  reference frame. Hold the join. The equivalent earlier trial registers only 13 of 48 new
  positions.

  The six 4 fps batches across 750–786 s and 858–894 s have masks and native features. CPU
  matching reuses the 2 fps features in batches 6 and 12 and verifies 1,145 and 1,368 pairs.
  Incremental mapping reaches only two or three positions per component. The native global
  mapper registers all 48 positions in each of eight windows on the same matches. Every window
  fails timed GPS. The best RMS is 6.11 m in batch 6 and 4.98 m in batch 12. Gravity from the
  stabilized views leaves batch 12 held at 4.37 m best RMS. A new run reserves five fixes and
  refines the best window with six timed GPS priors. COLMAP cannot fit its output to the
  priors. A two-worker CPU queue fills the remaining 14 match checkpoints so mapper trials can
  reuse them. The first two workers stall on cold image pulls before processing starts. Suspend
  them and retry on CPU nodes that have both exact worker images. Batches 10, 11, 15, and 16
  finish and save their match checkpoints. A separate test adds 279 same-direction image pairs
  in batch 12 using forward and backward optical flow on the existing SIFT keypoints. Native
  COLMAP verifies all 279 pairs and maps all 48 positions. A CPU readback from the saved model
  checks the trajectory after the full binary pose log loses its header. GPS RMS falls from
  5.39 to 4.99 m on the same window. Estimated peak walking speed rises from 15.68 to 32.47
  m/s. Keep this model out of training. Start global mapping in batches 11 and 15 from their
  saved match databases. The first retry corrects the runtime to include the existing window
  planner and pose reporter. Batches 11 and 15 map all 48 positions in seven windows. Each
  window fails the independent trajectory checks. The best GPS RMS is 6.25 m in batch 11 and
  4.59 m in batch 15. Keep them out of the stitch. A two-worker CPU queue tests the remaining
  full-video match checkpoints with the same global mapper and trajectory gates. All 14 match
  workers finish. The 14-batch scan returns 51 windows, with zero passing the trajectory
  checks.

  Drone legs 3 and 4 cover the later extension. Rectifying their images and the i360 images
  onto independent 3DEP terrain gives candidate shifts that differ by 3.25–9.54 m across the
  held-out comparisons. No shift passes. Keep the 846–858 s join held. The 858–870 s
  provisional bridge binds the last 24 poses to 48 new positions using the saved masks. Bind
  the exact prepared frame indices after the timestamp-derived list fails validation. Feature
  extraction saves a 288-view checkpoint. CUDA matching is queued from that checkpoint. While
  the GPU matcher waits for capacity, run the qualified bounded CPU match on the same feature
  database. It saves 829 verified pairs covering all 72 positions. The strict structure-backed
  mapper retains 676 pairs, finds 113 points, and registers only the 16 fixed positions. Rebind
  7,682 existing tracks through exact keypoint coordinates at the fixed anchors. The mapper
  retains 7,361 points at 0.72 px mean reprojection error and still registers no additional
  positions. A new match pass adds 3,388 candidate pairs across the join. Cross-seam
  observations rise from 1,936 to 35,401 and reach 12 instead of eight positions. Carrying the
  verified anchor structure into this wider graph still registers only the 16 fixed positions.
  Keep this join out of the stitch. A direct 2D–3D registration audit finds at most five
  unambiguous links to anchored points per image in the 12 new positions. Withheld anchor views
  reach 42 inliers at 3 px. The new verified image matches provide too little connection to
  existing 3D structure. Track existing 3D points through the video with forward and backward
  optical flow. Three saved frames fill the 0.8 s gap at the join. They raise the largest
  number of new observations per view from 14 to 40. No new view passes the held-out
  reprojection check. Using the denser provisional model as a source raises the maximum to 47
  observations. The best new pose has eight held-out inliers at 2.68 px median error. Those
  points cover only 0.074% of its image, below the 0.5% minimum. Keep this join out of the
  stitch. Fit all four calibrated panorama directions with one shared camera pose. The first
  new position has 214 links, with 53 reserved. Median error on the two tested directions is
  16.18 and 4.53 px. One withheld overlap passes, while no new position passes. The CPU
  extraction at 12 fps for 856.5–859.5 s produces 36 panoramas and 144 masked views. The first
  new position reaches 572 links and 59 fit inliers. No new position passes the same held-out
  checks. Fixing orientation and fitting translation by consensus raises the first position to
  106 fit and 32 held-out inliers. No new position passes the spatial and reprojection checks.
  Allowing up to two degrees of rotation raises the first fit to 111 inliers, with no new
  position passing. The source trailer contains 1,132,528 IMU samples near 1 kHz and 33,877
  exposure times. Across 47 verified FlowState pose intervals, a calibrated raw-gyro fit ranges
  from 5.5% worse to 3.1% better than zero rotation on held-out RMS. The raw angular velocity
  lacks a reliable mapping to the stabilized camera orientations. Timed GPS identifies three
  separate passes near the accepted walk. The strongest revisit spans 61 m of the accepted
  path, with 1.63 m median separation. Direct mutual SIFT matching finds up to 15 links per
  repeat-pass view. The 28 held-out control views also fail, so the test cannot rule out a
  connection. A pinned in-cluster LightGlue trial matches up to 164 repeat-pass and 170 control
  links per view on the saved keypoints. Neither group passes the pose checks. Against known
  cameras, 90 of 98 high-confidence same-image matches project within 3 px. The corresponding
  count across nearby images is 16 of 40. The first revisit traveled in the opposite direction.
  Test the shorter pass at 421–439 s, which follows the accepted walk's direction within two
  degrees. That pass reaches 141 links per view, with no pose passing the checks. Build
  DA3-BASE in the cluster and test its multi-view poses on the accepted path and the 846–858 s
  extension. Use separate fit and held-out cameras, then compare the new poses to timed GPS and
  the other viewing direction. Restore six aliases of shared LayerNorm parameters and load the
  checkpoint with strict validation. CPU inference at 280 and 392 px completes without a GPU.
  At 392 px the ray-pose head misses the five independent GPS fixes by 7.20 and 13.27 m RMS.
  Its two directions disagree by 7.50 m RMS. Keep the extension held and suspend the unassigned
  GPU duplicate. The camera decoder also fails on the same 392 px inputs. One direction misses
  GPS by 7.96 m RMS. The other returns a negative fit scale.
  [DA3 camera decoder audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-da3-base-pose-cpu-full-decoder-audit.json)
  [DA3 ray-pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-da3-base-pose-cpu-full-audit.json)
  Test a constant GPS clock offset on 20 fixes from the accepted path. The best offset leaves
  3.91 m RMS on four later fixes, compared with 4.01 m at zero offset. Run PyCOLMAP 4.0.4
  bundle adjustment on the saved 45-position extension with 24 fixed shared capture poses. Use
  the 851.4 s fix as a position prior. Reserve four GPS fixes and 610 image observations during
  refinement. The position prior leaves GPS RMS at 3.55 m. A linear position correction lowers
  GPS RMS to 1.08 m. With the corrected poses fixed, point refinement raises median held-out
  reprojection error from 0.75 to 11.98 px. Both refinements fail the join checks. The native
  model has 26,106 extension-only tracks and 257 tracks across the join. Only nine tracks
  across the join span four or more camera positions. None reaches the last 30 new positions.
  The 846–858 s retry rebinds 8,309 anchor tracks by exact keypoint coordinates. It recovers 42
  new positions and all eight withheld overlap positions. In the accepted reference frame it
  misses five independent GPS fixes by 3.80 m RMS. Keep the join held. Extract a 12 fps window
  from 843.75 to 847.75 s. Compare its optical-flow support with the existing 4 fps inputs and
  the same anchor points. The 4 fps control recovers both tested overlap poses. A consensus fit
  also admits the first new rig pose at frame 25355, with held-out matches in three directions.
  It agrees with the carried-track solve within 1.54 cm and 0.19 degrees. Both rig fit methods
  recover two overlap poses at 12 fps. Neither admits a new pose on the same held-out checks.
  Keep the 4 fps result for the first new pose.
  [12 fps consensus audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-later-bridge-rig-consensus-12fps-fit.json)
  [First new rig pose agreement](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-later-bridge-rig-consensus-agreement.json)
  [Carried later tracks in the accepted frame](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-later-carried-anchor-tracks-v1/original-frame-audit.json)
  [Track support across the join](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-position-ba-track-audit.json)
  [GPS clock audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-position-clock-audit.json)
  [GPS prior bundle adjustment](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-position-ba-audit.json)
  [Linear position correction](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-fixed-drift-ba-audit.json)
  [12 fps pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-next-bridge-rig-12fps-fit.json)
  [Fixed-rotation pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-next-bridge-rig-fixed-rotation-fit.json)
  [Bounded-rotation pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-next-bridge-rig-bounded-rotation-fit.json)
  [Inertial cross-check](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-stabilized-imu-cross-check.json)
  [GPS revisit scout](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-walk-revisit-scout.json)
  [SIFT revisit audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-walk-revisit-match-audit.json)
  [LightGlue revisit audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-walk-revisit-lightglue-match-audit.json)
  [Known-camera match checks](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-walk-revisit-lightglue-isolation.json)
  [Same-direction revisit audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-walk-revisit-lightglue-pass-3-match-audit.json)
  [Shared camera pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-next-bridge-rig-fit.json)
  [Denser source audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-next-bridge-flow-local-structure-audit.json)
  [Optical-flow bridge audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-next-bridge-flow-intermediate-audit.json)
  [Optical-flow trajectory audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-b12-tracked-keypoint-window/pose-receipt/audit.json)
  [Global mapper batch 6](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-full-neighbor-b06-global-v2/trajectory-audit.json)
  [Global mapper batch 12](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-full-neighbor-b12-global-v2/trajectory-audit.json)
  [GPS-prior refinement receipt](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-b12-gps-refinement/audit.json)
  [Batch 12 gravity trial](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-full-neighbor-b12-global-v3/trajectory-audit.json)
  [Held-out aerial alignment](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-right-ortho-crosscheck.json)
  [Later structure-backed trajectory](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-later-structure-backed-v1/trajectory-result.json)
  [Later fixed-frame GPS check](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-later-structure-backed-v1/independent-reference-trajectory.json)
  [Aerial landmark scout](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-right-aerial-landmark-views.json)
  [Six adjacent panorama batches](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-neighbor-preparations.json)
  [Earlier extension trajectory](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-fixed-earlier-v1/trajectory-result.json)
  [Direct resection pose check](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-earlier-resection-v1/invalid-pose-audit.json)
  [Near-time match trajectory](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-earlier-temporal-v1/trajectory-result.json)
  [Independent reference trajectory](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-earlier-temporal-v1/independent-reference-trajectory.json)
  [Fixed-anchor retry](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-b13-fixed-anchor-v1/trajectory-result.json)
  [Batch 13 path audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-full-neighbor-b13/trajectory-audit.json)
  [Stitched path audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-track-union-v1/trajectory-result.json)
  [Dense extension audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-fixed-extension-v1/qualified-prefix-path-audit.json)
  [Full-video run](../tmp/tasks/splat/ground-matching-20261120/full-bnorth-video/README.md)
  Blocker: our choice on December 15 to expand the lane-crossing splat in place of the whole B
  North video.
  - [SKIP] On December 15 a whole i360 video becomes the main Splat goal. Windows of 48 COLMAP
    positions failed the GPS and walking-speed checks. stella_vslam kept scale only within
    short runs (5.30 m held-out GPS RMS per minute against 1.34 m for the 234-position stitch).
    OpenSfM with a spherical camera and a 1 m GPS prior registers all 400 panoramas from 700 to
    900 seconds without scale collapse, in pieces with 0.4 to 1.5 m held-out error.
    `make_scene_job.py` gives each piece's four calibrated views the OpenSfM poses. COLMAP
    extracts 8,192 SIFT features per view with guided matching and refines the panorama poses
    as a rig. The OpenSfM points and fixed-pose triangulation on 4,096 features gave too few
    points for admission. Piece 3 (31 panoramas) is the first OpenSfM scene to pass native
    admission, with 72 training and 7 evaluation views. It is
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360sfmpiece3)
    for review. `whole-v3` registered 2,257 of the 2,260 panoramas in 42 OpenSfM pieces. We cut
    the 15 longest pieces into 45 windows of 33 to 60 panoramas, and each window is posed,
    trained and merged on its own. By 17:35 UTC, 14 windows had trained and 16 were held at
    admission. The five windows of piece 2 merge into one splat of about 2 minutes and 105 m,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedp2) for
    review. Bundle adjustment can move a whole window by up to 2.9 m, so the merge and the pose
    guard fit each window back onto its OpenSfM poses. A GPU points Job with 8,192 features
    that waits 20 minutes for a node runs on CPU. In 5 held windows, 1 or 2 evaluation
    panoramas at a window end lose support. In 8 others, OpenSfM pose jumps remove 6 to 38
    panoramas. An evaluation margin of 3 panoramas cleared all five end holds. One window of
    all 95 panoramas of piece 8 passed, where one of its two shorter windows was held. A 0.3 m
    GPS prior on piece 0 gives fewer jumps but more pieces, and its windows are running. The P
    crossing DA3 0.50 splat still removes sky best of our i360 splats, and the windows use
    SegFormer. So the five piece-2 windows run again with DA3 0.50 masks at the same cameras
    and steps, for a matched merge next to `bnorthi360mergedp2`. The five windows of piece 3
    merge into one splat over the same 100 m of row,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedp3) for
    review. Bundle adjustment moved three of its windows by 3.6 to 5.5 m, and the merged strip
    bends near its middle where piece 2 is straight. The bend comes from OpenSfM: its piece-3
    path bows sideways by up to 4 m while the GPS path stays straight. A merge option fits one
    cubic offset to GPS along each piece and moves each window rigidly to follow it. It cuts
    the GPS error of piece 3 from 2.14 m to 0.70 m RMS, and the corrected strip is straight,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedp3gps)
    for review. No GPU was free for the DA3 piece-2 windows, so their sky step now runs on CPU.
    Pieces 2 and 3 merge side by side as two straight lanes over the same 100 m,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedp2p3gps)
    for review. All 15 trained windows of 7 pieces merge into one strip of about 161 m and 375
    seconds of the video, with 1,046,831 Gaussians in an 18 MB SPZ file,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedsevengps)
    for review. An 8 m reach in the merge drops the tree clusters and floaters at the strip
    ends, 1.9% of the Gaussians, and keeps the rows whole,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedsevengpsr8)
    for review. 3 of the 5 windows with the 0.3 m prior hold for weak image support, and the
    other 2 trained. The DA3 sky step of the five piece-3 windows ran on CPU too, so pieces 2
    and 3 can merge as two DA3 lanes. The 0.3 m prior windows use another OpenSfM run, so
    adding them to the whole merge needed the shift between the two run frames. The merge now
    takes windows of several runs and moves each by the shift between the run origins. All 24
    trained windows of 11 pieces merge into one strip of about 225 m and 589 of the 1,130
    seconds of the video, with piece 0 from the 0.3 m prior run,
    [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360mergedallgpsr8)
    for review. Piece 0 sits 0.39 m lower than the first run where both runs hold the same
    panoramas. On December 15 we stop this work: none of the newer i360 splats looks as good as
    the P lane-crossing splat `pi360crossinggroundda3502k`. The CPU DA3 scene Jobs and the
    three OpenSfM gap runs finish without a next step. Blocker: our choice on December 15 to
    expand the lane-crossing splat in place of the whole B North video.
    [SLAM record](../tmp/tasks/splat/whole-i360-slam-1215/README.md)
    [OpenSfM record](../tmp/tasks/splat/whole-i360-sfm-1215/README.md)

- [x] Repair the holes under the drone flight paths in the hole repair row. In ten tiles, 18
      low-opacity parts (13.7 m²) remained within 10 m of a camera. They were seed gaps in the
      deep vine shadows, where the parent model has few points. The size cap is not the cause.
      x002-y020 and x003-y008 got the coverage repair with the same view rule. The other eight
      tiles got a new seed fill step, which adds ground seeds in the seed gaps that at least
      six training cameras see. The cohort with all 12 repairs closes 17 of the 18 parts. One
      part of 0.51 m² stays in x003-y011, where training faded 15 seeds that 20 to 22 cameras
      see. The held-out scores of the filled tiles stay level. The row is
      [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedfull100holefillcap1m4kspz)
      next to the hole repair row. Done December 17: our review found the row good.
      [Record](../tmp/tasks/splat/central-hole-1217/README.md#final-cohort-and-viewer-row),
      [release](../tmp/tasks/splat/viewer-release-1217-holefill/README.md)

- [x] Publish the flight-path hole repair cohort as the P July 24 drone splat. On December 17
      our review approved it in place of the November 19 composition of the `drone-crossgrid`
      set. Done December 18: we requeued the sorted report that failed in the etcd outage, and
      splat run `9c3387ee` published the PLY (768,358,418 bytes, `089c8c1f…`). Its report lists
      1 published splat and no failure. The catalog row `stitchedfull100holefillcap1m4k` is now
      the published splat and the default model, and the November 19 row is an experiment.
      [Record](../tmp/tasks/splat/publish-approval-1217/README.md#publication-of-december-18)

- [WAIT] Raise the detail of the P July 24 drone splats. The source video is 3840 by 2160, but
  training uses 1920 by 1080 frames. The accepted 4k profile stops splitting at step 2,000 and
  uses a densification threshold of 0.0016, twice the Splatfacto default. The 8k continuation
  kept that schedule, so it added steps but no new Gaussians. Compare these changes on the
  checked core x004-y016 with its fixed cameras and held-out views: native 3840 by 2160 frames,
  the default threshold with splitting to a later step, and both. Review each export in the
  viewer next to `puncappedbalancedx004y0164k`. The arm with the default threshold and
  splitting until step 9,000 has 1,756,241 Gaussians instead of 198,290. Its held-out LPIPS
  falls from 0.790 to 0.606, and PSNR and SSIM fall a little, from 11.55 to 11.12 and 0.174 to
  0.161. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016dense12k)
  for review. The 12,000-step arm with the accepted schedule keeps 194,832 Gaussians, and its
  LPIPS falls to 0.709 while PSNR rises to 11.82. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016steps12k)
  too. The native 3840 by 2160 arm with the accepted schedule keeps 185,369 Gaussians, because
  that schedule stops splitting at step 2,000. Its held-out scores are measured at 3840 by 2160
  and do not compare directly with the 1080p arms. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016nativesteps12k)
  for review. The native arm with the default threshold and splitting until step 9,000 has
  1,819,240 exported Gaussians. Its LPIPS at 3840 by 2160 falls from 0.834 to 0.723 against the
  native steps arm, and PSNR and SSIM fall a little, from 11.50 to 10.81 and 0.176 to 0.164. It
  is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016nativedense12k)
  for review. From one close view, the native frames add no visible detail over the 1080p
  frames. More steps sharpen at the same size, and the dense arms look fullest, but one dense
  tile is 435 MB, too large for a cohort in a browser. We choose the 12,000-step profile with
  the accepted schedule for the drone tiles now. The middle arm (threshold 0.0012, splitting
  until step 6,000) exports 771,529 Gaussians in 191 MB. Its LPIPS of 0.632 keeps three
  quarters of the dense gain, and from the close view its plants look fuller than in the
  12,000-step arm. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016mid12k)
  for review. The 435 MB dense tile failed to load in 2 of 3 tries in the browser. SPZ, which
  the viewer reads, holds the same Gaussians in 11 times fewer bytes: 38 MB for the dense arm
  and 17 MB for the middle arm. Each SPZ shows within seconds, and the dense SPZ is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016dense12kspz)
  for review next to its PLY. The cohort step now takes `spz_version` 3 and writes an SPZ copy
  beside the composed PLY. On the 84-tile far-hold cohort, the copy is 59 MB against 749 MB,
  and the viewer shows it in 8 seconds against 46 seconds for the PLY,
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedfull100farhold4kspz)
  for review. About 27% of a tile's Gaussians fall in its core, so a cohort of middle tiles
  would hold about 12 million Gaussians and a dense cohort about 27 million. The middle profile
  now trains on the 3 by 3 block of full-set tiles around x004-y016, with the runtime from the
  trainer image in place of the full-set code ConfigMap. The same nine tiles at 4k compose as
  the control cohort. The middle block composed on December 16 with 1,522,197 Gaussians in a 35
  MB SPZ, 3.7 times the control. From 15 m it shows separate leaves, trellis wires and grass
  where the control shows smears, and the rows continue across the x004 to x005 seam. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailblock9mid12kspz)
  for review next to the
  [4k control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailblock9controlrepaired4kspz).
  It also has brighter streaks beyond the block edge, and the control has blurred ones. A core
  owns a Gaussian by its center only, so these must be Gaussians several metres wide. The
  compositor now takes a `maximum_standard_deviation` cap. A 2 m cap drops 89 Gaussians and
  removes every long streak beyond the block edge. A 1 m cap drops 506 and also removes most of
  the soft blobs at the corners. A 0.5 m cap drops 3,808 and loses a few large ground strokes,
  with no holes. The
  [1 m row](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailblock9mid12kcap1mspz) is
  in the viewer for review next to the
  [2 m](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailblock9mid12kcap2mspz) and
  [0.5 m](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailblock9mid12kcap05mspz)
  rows. [Size cap review](../tmp/tasks/splat/viewer-release-1216-sizecap/README.md) With the 1
  m cap, the full far-hold cohort with the central repairs drops 2,249 of 3,028,886 Gaussians
  and shows no streaks from the catalog overview. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedfull100farholdcentralcap1m4kspz)
  for review next to the uncapped central repair.
  [Far-hold cap review](../tmp/tasks/splat/viewer-release-1216-farholdcap/README.md) Each new
  drone composition now uses the 1 m cap. The far-hold cohort and the first block tiles used
  the original central tiles x003-y016 and x003-y017, which keep the seed-point hole of the
  November 19 diagnosis. With the two November 19 coverage repairs in their place, the central
  rows of the far-hold SPZ are straight,
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedfull100farholdcentral4kspz)
  for review. The block trains those two tiles again from the repaired inputs. On the four
  held-out views of x004-y016, only 12% to 52% of the pixels fall inside the trained support.
  Inside it, PSNR stays between 14.5 and 15.1 for every arm, while the sharpness ratio against
  the source rises from 0.02 for the 4k control to 0.13 for the middle arm. The full-frame PSNR
  mostly scores pixels outside the support. No drone run has used DA3 or SegFormer: the drone
  loss mask is the support of the retained geometry. With the gimbal at -35 degrees, the frame
  tops show far terrain more than sky. A DA3 depth prior or a far-field mask is a candidate for
  more detail, and it needs a depth loss in the trainer. The trainer runtime has an opt-in DA3
  depth prior, `runtime/depth_prior.py`. On December 17 the middle arm with the prior gains
  0.93 dB of held-out PSNR over its control on the same image, with LPIPS 0.619 against 0.632,
  but inside the support its PSNR is 14.58 against 14.50 and the sharpness ratio stays at
  0.131. The renders show the gain at the tile edges: the control has a dark band of large
  Gaussians beyond the trained tile, and the prior has a clean edge. Core ownership and the 1 m
  size cap already drop that debris in a cohort, so we keep the middle profile without the
  prior. Both arms are
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016mid12kda3depth)
  for review next to
  [the control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016mid12kdepthoff).
  [Detail record](../tmp/tasks/splat/drone-detail-1215/README.md),
  [Depth prior](../tmp/tasks/splat/drone-depth-prior-1216/README.md) On December 17 our review
  saw little difference between the prior and control rows, and asked for more detail than the
  native dense arm. Two native arms train next: `dense30k` with 30,000 steps, the default
  threshold and splitting until step 15,000, and `fine12k` with 12,000 steps, threshold 0.0004
  and splitting until step 9,000. `dense30k` exports 3,027,947 Gaussians. Its held-out LPIPS
  improves from 0.723 to 0.595, and PSNR and SSIM fall from 10.81 to 9.75 and 0.164 to 0.120.
  It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016nativedense30kspz)
  as SPZ. `fine12k` exports 3,469,336 Gaussians, but its held-out scores stay near the dense
  12k arm (LPIPS 0.714, PSNR 10.87, SSIM 0.159). So the longer training gave the LPIPS gain,
  and the lower threshold did not. It is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pdetailx004y016nativefine12kspz)
  as SPZ. Wait: our review of the dense 30k and fine 12k rows chooses the next arm.

- [WAIT] Qualify a combined P July 24 drone and i360 patch at the lane crossing. Three shorter
  windows and two lane-facing solves failed. Each direct reprojection trial left a candidate
  post more than 1.5 m off. The 64-capture revisit has masks and features. Matching its saved
  descriptors to the earlier i360 pass gave six candidate poses with held-out median error
  below 3 px, with support concentrated in small image regions. GPU matching completed for the
  64-capture revisit. Two windows merge into 48 positions with five independent seam checks.
  The third window fails the seam check. A 40-position section passes the timed walking-path
  check and produces a ground-only splat with 36 admitted positions. The GPS-guided comparison
  finds no independent landmarks within 0.35 m across 333 candidates. A separate surface fit
  reduces held-out median height disagreement from 0.20 m to 0.14 m. The wider aerial search
  reveals a second irrigation pipe near the walk. The adjacent trellis post triangulates across
  two aerial passes with 1.75 px median error on other aerial views. Seven consecutive ground
  markings agree on the post. Shift the ground model 0.34 m east and 0.44 m north and refit its
  height. On the same 64 held-out terrain cells, median and 90th-percentile height disagreement
  fall from 0.16 m and 0.62 m to 0.13 m and 0.52 m. On 238 common 0.65 m cells from the trained
  Gaussian surfaces, median absolute disagreement rises from 0.54 m to 0.57 m. Fit a constant
  height offset on alternating 2 m spatial groups. Held-out disagreement remains 0.49 m at the
  median and 1.23 m at the 90th percentile. An exclusive XY seam trial still leaves 0.48 m
  median height disagreement on held-out boundary cells. Publish a canopy composition with
  continuous drone terrain and i360 foliage limited to 10 supported cells spanning 4.2 m². The
  installed viewer renders all 18,991 Gaussians. Blue fringe remains visible on the i360
  foliage. A separate irrigation-pipe base agrees within 0.312 m horizontally on the
  trellis-post alignment. Its worst independent errors are 7.39 px in aerial images and 4.72 px
  in i360 images. Its full 3D residual is 0.365 m. Allowing canopy ownership near either
  landmark produces the same ten cells and identical staged Gaussian inputs. A local 3 m height
  correction reduces held-out error in interleaved cells, but its 90th-percentile error stays
  above 1.1 m on contiguous strips held out in either direction. Keep the single drone terrain
  layer while improving trained surfaces and source overlap. The reviewed composite shows a
  small, low-detail aerial patch and a narrow i360 contribution with visible sky in the
  retained 4.2 m². A source-pixel check flags only four conservative blue centers and one
  projects onto green foreground in the held-out views. Keep the original PLY. Save the same
  128 training and 16 evaluation views for a DA3 mask comparison before changing the composite.
  DA3 scores all 144 views. Resume training from the saved masks with the original trainer
  image digest. The matched run completes 2,000 steps and exports all 16 evaluation renders.
  The trained canopy meets the original ownership rules in eight cells, covering 3.38 m² with
  2,698 Gaussians. Compose those cells with the same two drone tiles. The 18,162-Gaussian
  output preserves the drone floor within the ownership cells. Both DA3 exports are in the
  viewer. The DA3 canopy has zero centers that meet the same conservative sky-only check,
  compared with four in the original composition. This test measures centers and does not cover
  the edges of each Gaussian. Review the visible sky in the DA3 version.
  [Matched sky-center check](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-canopy-da3-sky-votes.json)
  [DA3 joint preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pjointcrossingcanopyda3)
  [DA3 ground-only preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossinggroundda3502k)
  [Spatial height correction check](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-local-height-cv.json)
  [Independent pipe-base check](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-second-landmark-proof.json)
  [Combined canopy preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pjointcrossingcanopy)
  [Composition evidence](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-canopy-composition.json)
  [Trained surface check](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-trained-surfaces-vertical-cv.json)
  [Post alignment and held-out terrain](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-post-aligned-surface-proof.json)
  [Aerial and ground post audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-crossing-independent-post-proof.json)
  [Ground-only preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pi360crossingground2k).
  [Joint landmark check](../tmp/tasks/splat/ground-matching-20261120/joint-p-headland-landmarks/README.md)
  Our viewer review on December 15 finds only a tiny spot of i360 detail in the DA3 composite.
  That is too little to judge the merge. Parts of the DA3 ground-only i360 splat
  (`pi360crossinggroundda3502k`) look good in the same review. On December 15 the i360 splat
  owns its supported walk corridor, 98 m² of 0.65 m cells, in the drone terrain, with one
  vertical offset of about −0.53 m. The corridor seam keeps a median ground step of 0.36 to
  0.43 m, because the drone ground is coarse there. The i360 vine streaks slant against the
  drone rows, and a turn of 10 degrees fits them a little better, so the viewer has both
  headings: `pjointcrossingcorridorda3` and `pjointcrossingcorridorda3yaw10`.
  [Corridor record](../tmp/tasks/splat/p-crossing-corridor-1215/README.md)
  [Corridor preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pjointcrossingcorridorda3)
  [Turned preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=pjointcrossingcorridorda3yaw10)
  On December 15 we judge a drone and i360 blend premature. The i360 splats look good only on
  short excerpts. Keep the corridor rows in the viewer as a record. Wait: a larger
  lane-crossing i360 splat and more detail in the drone splats.

- [WAIT] Rerun P July 24 end to end at two frames per second without a clip cap. Preserve the
  reviewed intervals, 1,670-frame extraction, accepted 1,625-pose reconstruction, and published
  1,366-frame reference. Qualify the clip 0006 and 0007 trajectories before extending beyond
  the clip 0008 matched patch. The clip 0008 transform leaves 6.64 m RMS on 454 time-bracketed
  cameras in clip 0006 and 4.32 m on 494 in clip 0007. Local fits still leave large residuals
  in several held-out intervals. Only two of 8,301 verified pairs exceed 45 m separation in
  recorded camera position. The fixed-anchor reconstruction uses 116 verified RGB frames and
  reserves 36 other exact frames for independent checks. Undo COLMAP's coordinate normalization
  before comparing positions. The 316-camera snapshot has under 0.53 m RMS on nine independent
  frames. The full anchor run registers 1,610 frames. It fails the independent camera check
  with RMS errors of 32.21 m, 23.55 m, and 4.29 m across clips 0006, 0007, and 0008. On the
  original grid it supports 52 of the 100 published cores. Timestamp interpolation from the
  published camera track gives 0.26–0.39 m RMS on 34 withheld frames, with worse angular
  agreement. Triangulate from the timestamp priors, restore the per-image calibration, and
  register the 36 reserved frames against those tracks. All 36 register. Horizontal RMS is 0.18
  m, 0.089 m, and 0.015 m by clip. The checked 1,615-camera model supports 84 of the published
  cores and six additional cores. Register 38 more gap candidates and retain 15 after the
  trajectory check. The additional cameras leave the eligible footprint unchanged. Train and
  publish the checked central core at 4,000 steps using 64 training views and four held-out
  views. Publish a second checked 4,000-step patch at core x004-y013. Run native geometry
  checks on the eight cores around the first patch. The footprint audit finds insufficient
  evaluation views in 15 of the 16 remaining published cores. Reserve eight additional cameras
  globally and keep all previously held-out cameras. The planner recovers 13 published cores.
  Wider contexts on the last three edge cores bring the plan to 99 of 100 published cores, plus
  seven new cores. Six recovered cores pass native admission and have trainer caches. The eight
  cores surrounding the central patch pass native admission and have caches. The bounded CPU
  queue finishes ten shards and admits 75 cores total on the revised split. Widening the
  context at x008-y009 to 36% leaves that core unsupported. The first queued trainer rejects
  the batched cache because its recorded absolute image paths use a different scratch root. Two
  4k retries render in the viewer. The first rebuilds its cache at the canonical path. The
  second reuses the original cache at its bound scratch path after a CPU check of 59 training
  and four evaluation paths and the model hashes. Its footprint covers all 219 one-metre cells
  occupied by the original patch. Held-out PSNR is 8.79 dB versus 8.88 dB on different
  evaluation sets. Start a bounded trainer queue for admitted cores. An in-cluster image
  packages the maintained batched view-support diagnostics. Wider contexts and batched
  replacements admit 28 more cores. Resuming saved replacements also admits x006-y007. The
  inventory now includes 99 of 100 published cores plus five additional cores on the original
  split. The last published core has 99 support-qualified points against a floor of 100. An
  alternate reserve raises that count to 101 and passes native checks using 60 training views
  and four evaluation views. All 17 cells touched by the swap pass native admission. Bind the
  complete 105-core grid to one 44-frame held-out split, covering all 100 published cores and
  five additional cores. Four trained outputs match the final split and geometry. The bounded
  queue adopts two already submitted jobs and uses the verified geometry and cache for the
  remaining cores. A CPU SplatTransform probe checks a real trained PLY, transform and
  half-open ownership. The composition controller waits for every verified core export. The
  first new trainer, x003-y017, completes and its 202,606 Gaussians render in the public
  viewer. The full-comparison publisher waits for composition and verifies the final grid hash,
  105-core inventory and declared footprint area before uploading. Refresh the two
  never-scheduled x002-y016 and x003-y015 trainers from 10 to 41 qualified prewarmed hosts and
  resume monitoring the exact same training split. All 105 cores have verified exports. The
  public P stitch contains 3,029,560 Gaussians across 22,680 m². It uses 1,670 RGB frames at 2
  fps with the clip cap removed. The composer excludes 55 cells that did not pass geometry
  admission. A cluster CPU worker verifies the complete 751 MB public PLY and its SHA-256.
  [Uncapped P stitch](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedfull1054k)
  [Composition and coverage proof](../tmp/tasks/splat/four-viewable-20261204/evidence/p-final-grid-composition-result.json)
  Core x007-y012 completes, but Kubernetes cannot return its container log. A CPU worker reads
  the saved result and verifies the PLY hash, the final training step and all four evaluation
  renders before reuse. The composition queue resumes from verified exports.
  [Recovered tile receipt](../tmp/tasks/splat/four-viewable-20261204/evidence/p-checked-balanced-x007-y012-trainer-result.json)
  Core x004-y016 renders all 198,290 Gaussians in the public viewer. The 105 ownership bounds
  and 55 held cells form a disjoint partition. The checked output cores cover 22,680 m². The
  first four-core batch finishes on one GPU in 789 seconds. Staging takes 218 seconds in total.
  No idle warning fires. The CPU composer checks an actual batch export and retains 14,330
  Gaussians in the x001-y018 output core. The dispatcher keeps at most three batch Jobs in
  flight. Existing model settings, holdout splits and idle guards stay fixed. A second batch
  exports three cores in 1,581 seconds from its first core start. The first batch takes 770
  seconds on the same measure for four different cores. Record the batch timings separately
  from queue and container startup. When a scheduled Pod cannot find its pinned image, prewarm
  the exact digest with a CPU worker. The batch monitor can release the allocation before the
  15-minute idle limit if the container has never started. It releases the stalled `8ea72fce16`
  batch before the limit and returns four cores to the queue. The dispatcher now prefers GPUs
  with compute capability major above 7 and keeps the older qualified nodes eligible. The CPU
  composer checks 16 large verified inputs. It stages 866 MB in 41 seconds and composes 1.03
  million Gaussians in 11 seconds. Peak child memory is 1.09 GiB. The release worker verifies
  the complete public object and samples its bounds in one cluster-side read. A 49 MB public
  patch reproduces the previous bounds and SHA-256 in 4.44 seconds. Viewer review finds low
  detail in the small x003-y004 and x003-y005 patches. The x003-y005 patch looks slightly
  sharper. Each final-grid cell spans about 17 m by 13 m. The median render-to-source texture
  ratio across four held-out views is 0.11 at x003-y004 and 0.23 at x003-y005. The x004-y013
  and central patches score 0.24 and 0.27. Each score uses the source images for its own tile.
  Finish the fixed-setting coverage comparison before raising training resolution.
  [Held-out texture measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/p-reviewed-render-detail-audit.json)
  [Completed batch profile](../tmp/tasks/splat/four-viewable-20261204/evidence/p-first-complete-four-core-batch-profile.json)
  [Batch export composition probe](../tmp/tasks/splat/four-viewable-20261204/evidence/p-final-grid-compositor-probe-x001-y018.json)
  [16-core composition proof](../tmp/tasks/splat/four-viewable-20261204/evidence/p-final-grid-compositor-load-proof.json)
  [Cluster-side public verification](../tmp/tasks/splat/four-viewable-20261204/evidence/video-splat-puncappedbalancedx004y0164k-verify-probe-mapping-v1-proof.json)
  [Composition domain check](../tmp/tasks/splat/four-viewable-20261204/evidence/p-final-grid-domain-audit.json)
  [Uncapped x004-y016](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedbalancedx004y0164k)
  [Uncapped x003-y017](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedbalancedx003y0174k)
  [Final grid](../tmp/tasks/splat/four-viewable-20261204/evidence/p-final-training-grid.json)
  [Composition probe](../tmp/tasks/splat/four-viewable-20261204/evidence/p-final-grid-compositor-probe.json)
  [Uncapped x003-y004](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedbalancedx003y0044k)
  [Uncapped x003-y005](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedbalancedx003y0054k)
  [x003-y005 footprint audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-balanced-x003-y005-footprint-comparison.json)
  [Last-core reserve audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-outer-eval-reserve-screen.json)
  [Native admission queue](../tmp/tasks/splat/four-viewable-20261204/evidence/p-balanced-inventory-native-admission-plan.json)
  [Balanced grid](../tmp/tasks/splat/four-viewable-20261204/evidence/p-prior-balanced-edge-grid-summary.json)
  [Native geometry](../tmp/tasks/splat/four-viewable-20261204/evidence/p-qualified-grid-geometry-5eafa2f4.json)
  [Checked central patch](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedcheckedcentral4k)
  [Checked x004-y013 patch](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedcheckedx004y0134k)
  [Gap pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-prior-coverage-gap-pose-audit.json),
  [Independent registration](../tmp/tasks/splat/four-viewable-20261204/evidence/p-prior-independent-registered-holdouts.json),
  [Checked grid](../tmp/tasks/splat/four-viewable-20261204/evidence/p-prior-checked-grid-summary.json),
  [Time-bracketed pose audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-time-bracketed-pose-audit.json),
  [Full anchored model audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-anchored-cadence-final-audit.json),
  [Interpolation audit](../tmp/tasks/splat/four-viewable-20261204/evidence/p-interpolated-pose-preflight.json),
  [Uncapped checkpoints](../tmp/tasks/splat/p-uncapped-2fps-20261119/) and
  [matched patch](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=puncappedmatch4k). Wait:
  the two quality tracks of December 15, a larger P lane-crossing i360 splat and more detail in
  the P drone splats.

- [WAIT] Generate matching i360 splats for P July 24 and B North July 13. Verify native objects
  and same-day overlap. Keep both B North clips and their 115.5-second recording break. Reuse
  stabilized panoramas, person masks, physical-capture splits, calibrated rigs, and separate
  COLMAP workers. Require native trajectory continuity and distinct physical captures before
  seed and mask admission. Clip 002 still lacks evaluation coverage.
  - Use the verified 99-capture variant as a short-window visual control. Compare the accepted
    120-capture variants on the same views before wider training.
    [99-capture preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360stitched2k)
    and
    [density control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360dense4k).
  - Use the compact foliage and ground-lift previews for the next cleanup comparison. Preserve
    supported foreground. Some loss at thin vine edges is acceptable when it clears verified
    sky. Keep below-horizon gaps visible and use a neutral sky metric and source masks from at
    least eight camera positions.
    [Foliage comparison](../tmp/tasks/splat/ground-matching-20261120/sky-foreground-restore/README.md)
    and
    [terrain lift](../tmp/tasks/splat/ground-matching-20261120/compact-quality/ground-lift-proof.json).
  - Review the standalone 798–834 second walk with the earlier SegFormer sky mask. Use the
    verified 144-position stitch and 640 px cache for the foundation-model comparison. Require
    independent landmarks before cross-row alignment.
    [Adjacent walk](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjsegformer2k)
  - Compare the 222-capture cadence retry and wider 8k reference on the same held-out views and
    corridor. Preserve the accepted first 120 poses, physical split, and seam gates. Measure
    packed-cache transfer before expanding placement.
    [Cadence retry](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360rowcadence2k),
    [wider control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360wide8k), and
    [trajectory evidence](../tmp/tasks/splat/ground-matching-20261120/row-extension/anchor-stitch-v1/trajectory-result.json).
  - Retry the matched wider 4k sky-loss experiment when an exact-image host has capacity. Keep
    the original poses, seeds, capture split, cache, and viewer presets. Compare the same 27
    foreground views before release.
  - Require independent landmarks and a shared ground surface for drone-ground alignment. Try
    the P dirt-lane crossing near 310.7 seconds. Use July 27 imagery for P's repaired cores.
    Verify transforms before any joint training or publication.
    [Ortho and terrain controls](../tmp/tasks/splat/ground-matching-20261120/ortho-fit/README.md)
    Wait: the two quality tracks of December 15, a larger P lane-crossing i360 splat and more
    detail in the P drone splats.

- [WAIT] Repair the central distorted rows in the accepted full stitched capture. Review the
  targeted 71-view replacement in the full composition from the same camera. Check neighboring
  seams and seed support. Preserve the accepted artifact and qualify the general selector
  before adoption. On December 15 the far-hold cohort with the two November 19 coverage repairs
  shows straight central rows from the same top view, where the original far-hold SPZ shows a
  dark blurred patch,
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedfull100farholdcentral4kspz)
  for review. On December 28 our review found its central rows good, with the hole in the same
  spot as before
  ([screenshot](../tmp/tasks/dev/decisions-1228b/stitched-central-hole-20261228.png)). On
  December 17 new coverage repairs of x003-y018 and x003-y019 removed a hole that this cause
  left in the cap 1 m row. A planning check of the general selector of commit `40156541` on all
  250 tiles gives three selected training views to 86% of the qualified core points of the 100
  tiles, against 70% on November 18, and to 92% with 88 views. The hole tiles gain the most,
  but x003-y019 and x003-y020 stay near 71% even with 88 views. In the x003-y019 core the
  maintained selection leaves 5 seed-hole cells with 64 views and 3 with 88 views, against 31
  on November 18 and 2 for the December 17 repair. The 4k splat of the 88-view selection scores
  better on the 4 held-out views than that repair, with PSNR 14.25 against 13.98 and LPIPS
  0.704 against 0.745. Its composed row is
  [in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedfull100selector19cap1m4kspz)
  beside the flight-path hole repair row. From above, both rows show no hole in x003-y019, and
  the repair row is slightly more opaque. Our proposed rule is 64 views, and 88 views for a
  tile under 75% planning support. Wait: our review of the selector row against the flight-path
  row at the "Central hole" view. Then we choose the selection rule for new cohorts.
  [Selector record](../tmp/tasks/splat/selector-qualify-1217/README.md)
  [Hole record](../tmp/tasks/splat/central-hole-1217/README.md)
  [Central artifact evidence](../tmp/tasks/splat/central-artifact-20261119/)
  [Release](../tmp/tasks/splat/viewer-release-1215-farholdcentral/README.md)

- [WAIT] Validate the same workflow end to end on B North July 13 with its own source frames,
  poses, and geometry. Qualify full-capture reconstruction and coverage on the 527-frame input
  before clearing the hold. Compare the fixed-calibration patch. Verify preparation, training,
  stitching, publication, and viewer review. Preserve phase receipts and checkpoints. Fix
  manual interventions in the existing owners and repeat the affected qualification.
  [Registration recovery](../tmp/tasks/splat/cross-capture-validation-20261119/recovery-20261119/)
  and
  [fixed-calibration preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthfixed4k).
  Wait: the two quality tracks of December 15, a larger P lane-crossing i360 splat and more
  detail in the P drone splats.

- [WAIT] Integrate accepted patch training and verified stitching into the existing Dagster
  pipeline. Qualify GPU matching and adoption on the deployed image. Connect incoming frame
  preparation and the remaining geometry and training gates before automatic execution. Record
  training completion before evaluation. Resume only the failed phase, retry transient API
  reads, and preserve old attempts and immutable products. Preserve shared poses, source
  hashes, scratch, placement, and coverage holds.
  [Full-set qualification](../tmp/tasks/splat/full-set-20261118/) and
  [Dagster handoff](../tmp/tasks/splat/dagster-stitched-replay-20261118/). Wait: the two
  quality tracks of December 15, a larger P lane-crossing i360 splat and more detail in the P
  drone splats.

- [WAIT] Improve perimeter depth in the first B North July 13 drone patch. Select added views
  by footprint and verify registration links and coverage. The verified 4k southbound control
  shows a single row strip with perimeter wisps. Both straight legs now have separate 4k
  exports. The composed preview uses a terrain-derived 2.33 m lift on the northbound pass. The
  median trained surface gap falls from 2.55 m to 0.34 m across 428 shared cells. Verify the
  local seam before applying the method to the remaining passes in the full capture. Fixed
  calibration registers 473 of 527 distinct frames across eight components. The largest
  component fails the global GPS check. Leg-specific fits give provisional support for 366
  frames. The 3DEP terrain check confirms height agreement within 0.60 m median on eight of 11
  leg/component candidates. The footprint match worker adds 19 verified pairs and retains all
  1,003 earlier pairs. The new solve registers 474 of 527 distinct frames across seven
  components. The largest component still has 8.23 m held-out horizontal GPS RMS. Twenty-five
  shorter segments cover 438 frames across all eight legs in two telemetry folds. Two tested
  cross-leg seams have independent horizontal p90 error of 2.01 and 1.48 m before translation,
  and 0.20 and 0.22 m after translation. Bind the saved match database to the native feature
  indices and confirm 13 of 20 segment links. Two more links pass after fitting height shifts
  on alternating spatial groups. Six connected groups pass the terrain check. The largest
  130-camera group has 0.54 m horizontal disagreement around its loop. Removing its weakest
  link still leaves 0.82 m terrain offset. Separate direct fits on legs 3, 5, and 7 give
  0.41–0.42 m held-out horizontal RMS across 150 cameras. Native admission retains 147 cameras
  after removing one unsupported training view and replacing two unsupported evaluation views
  in leg 7. Those three caches are ready. Independent telemetry folds also pass on legs 1, 2,
  4, and 8. Leg 1 passes native admission with 31 more cameras. Replacing weak evaluation views
  admits 24 cameras in leg 2 and 45 in leg 4, for 247 cameras across six legs. Their caches are
  ready. A shorter leg 6 interval uses 31 cameras with at most 0.83 m held-out horizontal GPS
  RMS. Native COLMAP track filtering at 3 px admits 30 cameras and reduces the retained
  reprojection RMS from 2.49 to 0.91 px. This brings the total to 277 across seven legs, and
  the leg 6 cache is ready. Leg 8's two isolated intervals pass five pose folds but still fail
  the image-support check. Add nearby training views from the same native model only when every
  fold places their cameras within 1 m horizontally, 0.8 m vertically and 8 degrees of
  telemetry. The two scoped models now pass native admission at 0.90 and 1.04 px reprojection
  RMS with 33 and 29 cameras, including context views. Both caches pass and their trainers are
  submitted. The exact admitted seeds give held-out median height errors of 0.16–0.56 m against
  independent 3DEP terrain across the nine sections. The leg 5 to leg 6 overlap has 0.20 m
  median and 0.52 m p90 seed-height disagreement after the height correction. The public leg 6
  preview renders 223,235 Gaussians. The two-leg trained stitch retains 1,832 m² of 4,620 m²
  with seed support. At the shared boundaries its height difference is 0.29 m median and 0.80 m
  p90. All 697 held cells contain enough trained splat centers, but their surface heights fail
  the comparison to bare-earth terrain. Lowering the center-opacity cutoff from 0.50 to 0.05 at
  the same 0.75 m height tolerance retains 770 of 1,155 cells, with 0.86 m p90 height
  disagreement. The viewer renders the strict 40% stitch with visible gaps. Keep it as a seam
  test. Use the exact trained outputs to check further seam settings before selecting a
  full-flight composition. The coverage comparison ranks each cell's sources by terrain
  agreement without discarding its best source for exceeding a fixed height tolerance. With a
  0.15 center-opacity threshold, it retains all 1,155 seed-supported cells and one source per
  cell. Trained seam height disagreement is 0.44 m median and 0.97 m p90. All nine trainers
  finish. The eight-leg comparison composes 1,848,407 Gaussians and covers all 14,804 m² with
  admitted seed support. All nine sections contribute. This output still has trained height
  disagreement, including a 1.43 m p90 at the leg 3–4 joins. Preserve the pose-checked coverage
  and assess the seams in the viewer. A bounded queue advances the remaining admitted legs. Leg
  5 exports a 4k PLY and four evaluation renders with 13.85 dB PSNR. The public viewer renders
  all 462,918 Gaussians. The full-leg preview looks blurry across most of its area, with
  sharper local sections. Its four held-out 1920 × 1080 renders retain 2.8–8.2% of the source
  images' fine texture in the center crop. The images still contain visible texture. Check view
  support and pose consistency before changing the trainer settings.
  [Leg 5 held-out texture](../tmp/tasks/splat/four-viewable-20261204/evidence/drone-render-detail-audit.json)
  A 2 m occupancy audit finds that one connected area contains 3,688 of 3,701 visible cells in
  the eight-leg stitch. The coverage stitch for legs 5 and 6 has two large components. The
  strict seam test intentionally excludes 2,788 of 4,620 m² of seed-supported area. Leg 6
  trains on nearly consecutive capture frames 329–360. Its three large regions already separate
  in the sparse seeds. The early leg 8 island also exists in the seeds. More of its seeds use
  only context frames than have observations from two primary frames. The late leg 8 section
  has one connected region on this occupancy check. Test co-visible views for the leg 6 gaps
  and constrain leg 8 context by target support before increasing resolution. Adding six
  telemetry-checked views raises the upper gap's three-view seed count from 2,936 to 5,963. The
  lower gap stays at 593. Both gaps still fail the minimum training and evaluation view counts.
  Keep them out of training and look for other crossing views.
  [Drone gap audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-drone-review-gap-audit.json)
  [Leg 8 early native geometry](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-drone-leg8-direct-geometry-449-467-ctx.json)
  [Leg 8 later native geometry](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-drone-leg8-direct-geometry-493-510-ctx.json)
  [Direct-section 3DEP check](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-direct-terrain-audit.json)
  [Seed overlap height comparison](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-direct-terrain-overlap.json)
  [Leg 6 preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronedirectleg64k)
  [Legs 5–6 public seam test](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdirectleg56terrain4k)
  [Legs 5–6 coverage comparison](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdirectleg56coverage4k)
  [Eight-leg composition result](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-direct-compose-nine-sections-coverage-result.json)
  [Eight-leg coverage preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdroneeightlegs4k)
  [Legs 5–6 composition result](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-direct-compose-leg5-leg6-result.json)
  [Trained terrain sensitivity](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-direct-compose-leg5-leg6-audit.json)
  [Leg 5 preview](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronedirectleg54k)
  [Direct leg fits](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-drone-single-model-leg-plan.json)
  [Linked groups and terrain](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-drone-linked-components.json)
  [Short-segment audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-short-subleg-geometry-candidates.json),
  [Independent horizontal seam checks](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-drone-subleg-corrected-seams.json),
  [Held-out terrain audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-leg-terrain-audit.json),
  [Footprint match reconstruction audit](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-footprint-components-audit.json),
  [Terrain-aligned passes](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronecorrectedpair4k),
  [Southbound control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronesouth4k),
  [northbound control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthdronenorth4k),
  and [perimeter experiment](../tmp/tasks/splat/bnorth-perimeter-20261120/). Wait: the two
  quality tracks of December 15, a larger P lane-crossing i360 splat and more detail in the P
  drone splats.

- [WAIT] Review the far-camera variant `full100farhold-v1` in the viewer next to `full100-v1`.
  It holds the 16 boundary tiles whose median horizontal camera distance is above 40 m. That
  removes 65% of the full-set rows more than 4 m from support and loses 1.6% of rows. The
  variant has 3,018,352 Gaussians, and its S3 object passed a full readback. Preserve the
  current references and the no-height-filter policy. On December 15 we approved publication,
  and the variant is in the viewer catalog as `stitchedfull100farhold4k`. Its SPZ copy
  `stitchedfull100farhold4kspz` shows in 8 seconds against 46 for the PLY. Our December 15
  review found distorted central rows from the seed-point hole of tiles x003-y016 and
  x003-y017. `stitchedfull100farholdcentral4kspz` uses the November 19 coverage repairs of both
  tiles and shows straight rows. Wait: our viewer review of
  `stitchedfull100farholdcentral4kspz`.
  [Wisp record](../tmp/tasks/splat/outer-wisps-1213/README.md#variant-composition)

- [WAIT] Finish visual review of the corrected 0.75 4k comparison (`corrected0754k`) and the
  complete P drone composition. Keep the earlier allocation failure and its scoped node
  exclusion. Preserve the full-set coverage holds and source files. See the
  [full-set qualification](BASELINE.md#complete-capture-patch-qualification-november-19). Both
  are in the public viewer catalog. Wait: our viewer review.

- [WAIT] Use measured batch costs to refine resource sizing and input reuse. The full CPU
  compositor reached a cgroup peak near 8.0 GB on 2.86 GB of source splats. Its resident memory
  at that size is about 2.4 GB, by the [memory rule](tools/README.md#memory). Wait: on December
  15 we put visual quality first, so the cache profile below waits.
  - [x] Keep CPU tool parallelism, actual cgroup budgets and GPU idle spans in each stage
        receipt. The cohort receipt has a `resources` object with the CPU budget, the measured
        CPU parallelism, the memory limit and peak, and the anonymous and file bytes. The
        guarded trainer writes `gpu-allocation.json` with its outcome, each idle span of 60
        seconds or more from scheduling, and the same figures.
        [Record](../tmp/tasks/splat/stage-receipts-1213/README.md)
  - [x] Build the next guarded runtime and the `splat-compositor` image with the receipts.
        Verify that one guarded run writes `gpu-allocation.json`. Done December 13. The runtime
        is `splat-trainer@sha256:46c9ffdba35d…` and the compositor is
        `ihv-splat-compositor@sha256:cbcf6cd41c9c…`. Guarded run a wrote `gpu-allocation.json`
        with the outcome `worker_failed`, and run b logged the outcome `completed`.
        [Record](../tmp/tasks/splat/guarded-runtime-1213/README.md)
  - [x] Check retained core support before GPU admission. The planner holds a tile with
        `insufficient_core_support` when its selected views support fewer than 100 points in
        its core. On H4 the hold stops 31 of 242 trainable cells.
        [Record](../tmp/tasks/splat/core-support-1213/README.md)
  - [WAIT] Profile shared per-frame RGB caches across overlapping patches. On H4, 211 trainable
    patches select 14,347 views of 1,408 distinct frames, so a shared cache could avoid 90% of
    the decodes. A CPU allocation builds the cache, so the saving is CPU time and space.
    [Record](../tmp/tasks/splat/rgb-cache-reuse-1213/README.md) Wait: visual quality comes
    first, our decision of December 15.

- [WAIT] Count distinct physical captures when applying training-seed admission to i360 cube
  faces. Preserve the three-capture minimum and split isolation. Qualify the pinned worker on
  both first B North pilot maps. The subset owner counts distinct captures and rejects a
  capture in both splits since `567bf90c`, with tests in
  `tests/ingestion/workflows/test_splat_training_subset.py`. In November the pinned worker ran
  on both pilots with capture IDs, and both stopped below the 85 percent split floor: 92
  training and 10 evaluation captures in clip 001, and 88 and 9 in clip 002.
  [Ground record](../tmp/tasks/splat/ground-matching-20261120/README.md#mapping-recovery-and-training-geometry)
  Wait: more seed support on the two pilot maps. Guided matching passed the compact window on
  December 14. The B North i360 work stopped on December 15, so the wider P lane-crossing
  section is the next place to qualify the worker.

- [WAIT] Extend standard batch monitoring to Jobs rejected before Pod creation. Cover
  `FailedCreate`, quota admission, bounded no-Pod waits, and intentional suspension. Preserve
  rejection evidence through the existing archive owner. Bind events and logs to exact UIDs.
  Keep outcomes unknown when a valid UID is absent. Verify archival readback for a naturally
  rejected Splat Job and a real delegated run.
  [Live rule and native checks](../tmp/tasks/dev/splat-admission-live-20261129-RaJMiyEu/README.md)
  and
  [archive identity checks](../tmp/tasks/dev/batch-archive-uid-1557-20261126-jP970h/README.md).
  The code and the live rule are in place. On December 12 no Splat Job had run since three
  mapping Jobs completed on December 6, and no `FailedCreate` event was current. Wait: a
  naturally rejected Splat Job and a real delegated Splat run.
  [Check](../tmp/tasks/dev/waits-check-1212/README.md#splat-pre-pod-monitoring)

- [WAIT] Use the accepted small training extent while completing the stitched-capture pipeline.
  Use overlapping patches and a complete-set stitched output. Validate seams as separate layers
  before Gaussian fusion. Keep the existing ingestion, placement, checkpoint and monitoring
  owners. Wait: the two quality tracks of December 15, a larger P lane-crossing i360 splat and
  more detail in the P drone splats.

- [WAIT] Compare repaired and inherited geometry on the same fast patch. Verify matching pixels
  and camera normalization for the two prepared 36-view subsets. Keep fixed cameras, no scale
  regularization, held-out views, and the 2k profile. Review free-view blobs before changing
  patch size or view mix. The West scratch claim keeps the two prepared subsets, but their
  trainer scripts and Job manifests were in the absent records. Wait: the two quality tracks of
  December 15, a larger P lane-crossing i360 splat and more detail in the P drone splats.

- [WAIT] Isolate why the fast patch looks better than the large captures. Review the nested
  twice-area trial in free view. Vary view mix separately and record seed support and parser
  normalization. Preserve common pixels and training visits per view. Wait: the two quality
  tracks of December 15, a larger P lane-crossing i360 splat and more detail in the P drone
  splats.

- [WAIT] Diagnose the central blobs before baseline adoption. Finish the guided-matching
  0.80/0.75 comparison on unchanged features, matches, pairs, and cameras. Check the affected
  region and broader stray geometry before adopting either rebuild. Keep inherited-geometry
  reruns held and preserve all sources and trained references.
  [Next tests](../tmp/tasks/splat/floater-cause-2026-11-15/next-options-primary-sources-20261118.md)
  Wait: the two quality tracks of December 15, a larger P lane-crossing i360 splat and more
  detail in the P drone splats.

- [x] Add a parameterized CPU stage that writes the native training cache with
      `save_native_cache` and its `full-cache-ready.json` receipt. The GPU trainer refuses to
      start without that receipt, and today only hand-run Jobs make it. Add tests and one
      qualification run.
      [Approvals](../tmp/tasks/dev/code-analysis-1220/README.md#our-approvals-of-december-20)
      The stage is `runtime/prepare_native_cache.py`. Its qualification gave the same shards
      and receipts as the December 17 cache.
      [Qualification](../tmp/tasks/splat/native-cache-stage-1221/README.md)

- [x] Wire `incremental_mapping_budget` into the COLMAP mapping phase. Today the runner has no
      native cooperative stop, and a Pod that reaches its deadline loses the snapshots in its
      `emptyDir`. The Dagster mapping deadline comes from the budget and keeps its 8-hour
      default, with scheduling outside it. The runner stops `colmap mapper` at
      `mapper_timeout_seconds` and copies the snapshots from `/scratch` to the workspace. It
      then publishes a handoff that a later allocation can resume. Add tests and one
      qualification run on a recent set.
      [Approvals](../tmp/tasks/dev/code-analysis-1220/README.md#our-approvals-of-december-20)
  - [x] Publish the handoff on CephFS. On December 21 the first qualification attempt stopped
        its mapper at 526 seconds as planned, but `rename_new_path` failed with EINVAL. The
        CephFS kernel client rejects `RENAME_NOREPLACE`. The helper now claims the name with a
        hard link or an empty directory, and `publish` numbers past an empty claim.
        [Qualification](../tmp/tasks/splat/mapping-handoff-qual-1221/)
  - [x] Run the qualification again with the fixed image in a new workspace. Attempt 1 must end
        with exit 4, and attempt 2 must log `Resuming COLMAP mapping from`. Done December 21:
        attempt 1 stopped at 534 seconds, published 164 registered images, and ended with
        exit 4. Attempt 2 resumed from that handoff at 11:00 UTC.
        [Run v3](../tmp/tasks/splat/mapping-handoff-qual-1221/README.md#run-v3-with-the-fixed-image)
  - [x] Let attempt 2 finish with the full budget, and read the inspect Job. The resumed model
        must keep the 164 handoff images and register more. Done December 21: the resumed
        mapper ran 22.6 minutes, and model 0 grew to 326 images. A fresh control mapping took
        35.1 minutes for 325 images. Both then failed the 85% registration screen, as this set
        did in its original run.
        [Result](../tmp/tasks/splat/mapping-handoff-qual-1221/README.md#result)
- [WAIT] Reduce GPU startup I/O through the existing native cache owner. Profile parser work,
  shard hashing, reads, and pinning separately. Stage verified inputs on local scratch with
  measured headroom. Qualify exact parser-output reuse and concurrent reads before adoption.
  Preserve pixels, poses, source hashes and the 300-second soft and 900-second hard idle
  limits. The B North boundary trainers stage the same 2.09 GB input tree in 273 seconds for
  DA3 and 475 seconds for PaGeR on different nodes. Compare the current 3,635-file copy with an
  immutable archive prepared by a CPU worker. See the
  [startup evidence](../tmp/tasks/splat/shared-pose-direction-20261118/). Guarded run b on
  December 13 staged 423 MB in 35 seconds, and its setup before the first cache load took 21.5
  to 24.6 seconds. Wait: the per-file staging step below.
  [Run b](../tmp/tasks/splat/guarded-runtime-1213/README.md#run-b-a-complete-guarded-run)
  - [x] Log the hash, read and pin seconds of each native cache load, and the parser and
        dataset setup seconds before it. [Record](../tmp/tasks/splat/startup-io-1213/README.md)
  - [x] Time the staging copy, the frame hash and an archive of one B North input tree on CPU.
        Done December 13. The 3,629-file, 2.09 GB tree took 287 seconds to copy from CephFS.
        About 203 seconds are per-file cost. One archive would take about 92 seconds. The hash
        and the local tar steps take under 2 seconds each.
        [Record](../tmp/tasks/splat/startup-io-1213/README.md#staging-copy-on-cpu)
  - [x] Qualify exact parser-output reuse, local staging headroom and concurrent reads in a
        guarded run. Done December 14. Two guarded Jobs on the runtime from `b413243d` logged
        the headroom: each scene used under 0.7 GiB, and the smallest free space was 39 GiB.
        The GPU Jobs did not overlap, so two CPU Jobs ran the image's own `stage()` together
        and alone. On each node the concurrent copy differed from the solo copy by 6% or less.
        [Record](../tmp/tasks/splat/startup-io-1213/README.md#concurrent-staging-on-cpu)
    - [x] Record the free local scratch before and after staging. Done December 14. The
          `local_scratch_staging` record now has `free_bytes_before` and `free_bytes_after` for
          each target. [Record](../tmp/tasks/splat/startup-io-1213/README.md#scratch-headroom)
    - [x] Time the parser calls before each cache load. Done December 14. Each
          `native_cache_load` record now has `parser_calls` and `parser_seconds`.
          [Record](../tmp/tasks/splat/startup-io-1213/README.md#parser-time)
    - [x] Decide on parser-output reuse from `parser_seconds`. Done December 14. We write no
          reuse. The parser took 3.6 to 6.8 seconds of each command, 16 to 19% of the setup
          before the train cache load.
          [Record](../tmp/tasks/splat/startup-io-1213/README.md#parser-output-reuse-decision)
  - [WAIT] Cut the per-file cost of staging large input trees. The B North dense-union tree
    spent about 203 of its 287 seconds on 3,629 file opens. Compare an archive that a CPU
    worker prepares with a staging step that skips the `input` frames that the native cache
    already holds. Preserve the hash checks and the comparison-scene order. The current
    prepared scenes have 157 files each, so an archive would save about 9 of their 42 to 61
    seconds. Wait: a guarded run that stages a large tree. The B North DA3 and PaGeR comparison
    ended on December 15, so no large tree is due now.
    [Record](../tmp/tasks/splat/startup-io-1213/README.md#staging-copy-on-cpu)

- [WAIT] Recover all four comparisons independently. Keep both verified perpendicular
  checkpoints, the 902-camera Adaptive parallel checkpoint, and the accepted ODM parallel
  checkpoint. Keep later Adaptive checkpoints held. Resume the scoped ODM GPU refinement and
  speed up full validation without dropping checks. Diagnose the shared-workspace write error
  before reuse. Preserve accepted checkpoints and all source databases.
  [Recovery evidence](../tmp/tasks/splat/comparison-resume-20261117/) Wait: the two quality
  tracks of December 15, a larger P lane-crossing i360 splat and more detail in the P drone
  splats.

- [WAIT] Qualify faster reconstruction and realistic phase deadlines without reducing quality.
  Verify build, command, thread controls, accelerator support, and observed use for each phase.
  Recheck after tool, command, resource, or data-scale changes. Separate GPU work from CPU
  preparation. Adopt the shared nested timeout budget. Keep the default local multithreading
  threshold and GPS gate. Qualify adjustment cadence, validation speed, and CPU fallback thread
  control before adopting a new build.
  [Performance qualification](../tmp/tasks/splat/execution-performance-20261117/) Wait: the two
  quality tracks of December 15, a larger P lane-crossing i360 splat and more detail in the P
  drone splats.

- [WAIT] Resume one parallel comparison through training, export, and preview. Qualify repeated
  bounded cycles and full cohort coverage from the accepted 1,270-camera ODM checkpoint.
  Integrate overlap selection and proven stages through existing ingestion request identities
  and owners. Reuse verified checkpoints, preserve the other three cohorts, and keep the
  rejected Adaptive checkpoint held. Record actual worker adoption. Keep the guided-ratio
  diagnosis separate and enforce the 300-second soft and 900-second hard GPU idle limits.
  [Baseline](BASELINE.md) and
  [recovery state](../tmp/tasks/splat/distance-frame-sampling-2026-11-14/run-recovery.md).
  Wait: the two quality tracks of December 15, a larger P lane-crossing i360 splat and more
  detail in the P drone splats.

- [WAIT] Run the same-day video 3DGS comparison for P July 24 and B North July 13 and July 24.
  Reuse existing Dagster, stitching, COLMAP, trainer, and storage owners. Parameterize source
  and phase settings. Verify source identities, full reconstruction, renders, exports, and
  independent readback before enabling automatic execution.
  - Treat P clips 0006–0008 as one RGB cross-grid flight. Exclude concurrent multispectral
    recordings and preserve distinct mission variants. Diagnose the held full-flight splat's
    camera, point, and training quality before expanding its cohort.
    [Quality diagnosis](../tmp/tasks/splat/training-quality-2026-11-14/)
  - Compare independent parallel and perpendicular P splats. Split at the verified turn within
    clip 0006 and keep 0007–0008 as perpendicular continuations. Preserve the full cross-grid
    diagnostic baseline. Compare adaptive and native ODM selection over both directions with
    the same physical holdouts, 20,000 steps, and 0.005 opacity culling. Preserve source
    indices and timing. Validate approximately 90% selected overlap without imposing equal
    frame counts or caps.
    [Selection contract](../tmp/tasks/splat/distance-frame-sampling-2026-11-14/)
  - Qualify the separate twelve-worker hierarchical trial and native global comparison. Keep
    all selected frames and the four unchanged controls. Verify raw lens distortion, pixel and
    calibration handoffs, complete geometry, and held-out trajectory before training. Continue
    registration from the earlier passing checkpoint. Keep the later GPS-failing candidates
    held.
    [GPU bundle-adjustment handoff](../tmp/tasks/splat/gpu-ba-handoff-2026-11-14/README.md)
  - Qualify native CASPAR solver activity, exact restoration, and geometry on the separate
    calibrated input. Run undistortion, compilation, and assembly on CPU. Use the qualified
    CASPAR path for GPU bundle adjustment and keep the low-use GPS-prior configuration on CPU.
    [CASPAR trial](../tmp/tasks/splat/caspar-qualification-2026-11-14/README.md) For the
    original 1,366-image cohort, bind future runs to the recovered list. The temporal model on
    its separate claim verifies 1,348 registered names. To run with all 1,366 registered,
    qualify the 18 missing names first. Use the performance and recovery models for single-clip
    diagnostics.
    [Verified bindings and missing names](../tmp/tasks/dev/caspar-binding-recheck-20261206/README.md)
  - Qualify a standalone i360 reconstruction on the prepared images, person masks, calibrated
    four-camera rig, and capture-level split. Verify decoder capability per assignment. Keep
    partial previews and disconnected models out of whole-source training. Release GPU capacity
    before CPU mapping and preserve the existing idle limits.
    [Ground reconstruction](../tmp/tasks/splat/ground-reconstruction-2026-11-15/README.md)
  - Diagnose false depths through native guided matching and independent reconstruction before
    changing defaults or training. Preserve all source clouds, matched features, and trained
    references. Check outliers, track support, and camera coverage. Keep canopy height
    filtering diagnostic.
    [Floater investigation](../tmp/tasks/splat/floater-cause-2026-11-15/README.md) Wait: the
    two quality tracks of December 15, a larger P lane-crossing i360 splat and more detail in
    the P drone splats.

- [WAIT] Make hierarchical reconstruction resumable across Kubernetes Jobs. Reuse native scene
  clustering, retain image identities and overlap, checkpoint completed leaf models, and merge
  verified leaves. Parameterize workers, leaf size, overlap, limits and deadlines. Reuse shared
  node health and local scratch. The current native command retains leaf models in memory until
  all workers finish. Avoid losing those results to a job deadline. Wait: a representative
  capture for qualification. The B North full-video item stopped on December 15, and each P
  lane-crossing section fits one mapping Job.

- [WAIT] Qualify native Dagster video 3DGS workers and activate the scaffold. Build and verify
  the code-location image. Measure planning memory before enabling the sensors. Select one
  same-day sensor area. Qualify source readback, Insta360 stitching, frame preparation, exact
  GPU images, baseline and joint outputs, alignment, export readback and cancellation. Preserve
  source videos and splats. Run each trainer Job as the `splat-gpu-worker` ServiceAccount, so
  that the GPU idle guard reads its own Pod. Test that setting. Keep publication withheld until
  the required evidence passes. The nightly run on Dagster image `5de23696` passed on
  December 14. Its planning step took 217 seconds, and the run Pod peaked at 1.97 GiB. The two
  capture sensors are plan-only, and the worker requests stay `scaffold_only`. Wait: the
  verified drone and Insta360 settings of the promotion item above.
  [Nightly run](../tmp/tasks/dev/splat-discovery-eviction-1213/README.md#nightly-run-of-december-14)

- [WAIT] Compare InfiniSplat v3, Horizon-GS and SkySplat with the qualified 3DGS baseline.
  Verify each input contract, runtime, weights and export quality. Record InfiniSplat project
  registration before organizational activation. Keep larger capture-date differences disabled
  until same-day visual trials pass. See the [backend notes](DAGSTER_VIDEO_WORKFLOW.md). Wait:
  a qualified 3DGS baseline. Baseline adoption waits on the central-blob item.

- [ ] Add `ingestion/workflows/splat_stage_job.py` and a qualification Job builder, with
      parameters and tests. They replace 186 Splat stage launchers in `tmp/`.
      [Survey](../tmp/tasks/dev/tmp-audit-1222/README.md#code-to-promote)

- [ ] Add one command for the release of a Splat experiment: its publication, its catalog row,
      and its viewer release. It replaces 73 scripts and 39 release folders made by hand.
      [Survey](../tmp/tasks/dev/tmp-audit-1222/README.md#code-to-promote)

The process and capability scope enhancement belongs to the
[shared node-policy queue](../TODO.md#priority).
