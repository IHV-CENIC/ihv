# B North July 13 i360 sky-mask trials

Use the same 63 stabilized camera positions, Gaussian seeds, calibrated camera poses, and
physical-capture split. Each trial uses 207 training views, 19 independent evaluation views,
and a 640 px training cache. Train Splatfacto for 2,000 steps with seed 42 and fixed poses. Use
the same person mask and opacity loss weights for all trials. The sky weight is 0.05, the inner
8 px skyline edge weight is 0.08, and the nearby protected foreground weight is 0.06. Leave the
3 px band beyond the sky mask out of the RGB loss.

Run Depth Anything 3 Metric Large on the calibrated perspective views at 630 px in FP16. Run
PaGeR on the stabilized 2,048 × 1,024 panoramas with its configured cube-face size and project
the sky score into the same calibrated views. PaGeR's sky head requires the depth decoder. The
comparison uses both heads for sky inference. It leaves terrain and camera geometry fixed. Keep
the projected scores so tuning can reuse inference.

## Depth Anything 3 results

Select a threshold and a guarded variant using the 207 training views. Sweep cutoffs from 0.50
through 0.995. The guarded variant preserves the previous verified sky region and adds
high-confidence pixels near its boundary. Check foliage between 3 and 15 px outside that
boundary at 640 px. Keep the 19 evaluation views out of parameter selection.

| Variant                                | Sky-edge opacity ↓ | Protected skyline below half opacity ↓ | Foreground PSNR ↑ |
| -------------------------------------- | -----------------: | -------------------------------------: | ----------------: |
| Earlier verified sky mask              |              7.78% |                                 24.08% |          17.02 dB |
| Raw DA3, 0.50                          |              1.62% |                                 84.44% |          15.43 dB |
| DA3 threshold only, 0.90               |              4.08% |                                 54.79% |          16.07 dB |
| DA3 threshold only, 0.995              |             10.36% |                                 33.56% |          16.70 dB |
| DA3 guarded, 0.95 with a 4 px boundary |              7.42% |                                 37.45% |          16.71 dB |

The raw mask labels 46.97% of the protected held-out skyline as sky. The guarded variant adds
fewer false sky labels in training and preserves more foliage than the raw mask. It still
reduces held-out canopy coverage substantially for a 0.36 percentage-point improvement in
sky-edge opacity. Keep the earlier verified sky mask as the compact i360 recipe.

In the viewer, the raw 0.50 run was the user's preferred result in this comparison. They saw
less blue sky and fewer floating ground artifacts, with thinner canopy. The opacity measures
quantify the canopy change along the skyline. The follow-up checked intermediate cutoffs on
training views. The 0.90 cutoff retained 97.41% of the earlier sky mask and labeled 14.50% of
the protected training band as sky. It recovered 29.65 percentage points of protected held-out
skyline coverage relative to 0.50. Sky-edge opacity rose to 4.08% and remained below the 7.78%
of the earlier mask. Compare 0.90 with 0.50 from the same viewpoint.

[Earlier verified mask](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskysil2k)
· [Raw DA3](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360da3sky2k) ·
[DA3 0.90](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360da3midpointsky2k) ·
[DA3 threshold only](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360da3thresholdsky2k)
· [DA3 guarded](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360da3guardedsky2k)

## PaGeR results

The matched PaGeR trial uses FP16 inference with the sky and depth heads. In-cluster image
prewarming put the verified weights on the GPU host before allocation. The V100 worker staged
inputs in 30 seconds and completed all 226 masks in about three minutes after startup. Peak
allocated CUDA memory was 12,732 MiB. Use at least 16 GiB for this resolution. The previous 11
GiB worker ran out of memory, and the first larger-GPU attempt exited after 300 seconds. The
successful retry uses border-only cube padding with the original sampling map.

| Variant                                  | Sky-edge opacity ↓ | Protected skyline below half opacity ↓ | Foreground PSNR ↑ |
| ---------------------------------------- | -----------------: | -------------------------------------: | ----------------: |
| Earlier verified sky mask                |              7.78% |                                 24.08% |          17.02 dB |
| Raw PaGeR, 0.50                          |              2.27% |                                 75.08% |          15.74 dB |
| PaGeR threshold only, 0.995              |             25.78% |                                 11.61% |          17.61 dB |
| PaGeR guarded, 0.95 with a 4 px boundary |              8.13% |                                 30.82% |          16.82 dB |

The raw PaGeR splat retains more protected skyline than raw DA3 and clears almost as much sky.
The 0.995 cutoff preserves the most canopy and leaves the most opacity along the sky edge. The
guarded run has slightly more sky-edge opacity and less canopy coverage than the earlier
verified mask. Use raw PaGeR and DA3 0.90 to review the intermediate trade-offs.

The December 4 visual review preferred raw PaGeR among the PaGeR variants and raw DA3 overall
for sky removal. Use raw DA3 at 0.50 for the next comparison on the separate, verified
144-position walk at 798–834 seconds. Compare with the earlier mask recipe at the same poses,
split, and training settings. Measure residual sky and retained canopy on the same held-out
views before choosing a default for other captures.

[Raw PaGeR](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360pagersky2k) ·
[PaGeR threshold only](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360pagerthresholdsky2k)
·
[PaGeR guarded](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360pagerguardedsky2k)

## Adjacent walk transfer

The 798–834 second walk covers 45.64 m and 144 physical positions. Each mask uses the same 496
training views, 52 held-out views, initial points, and fixed cameras. Splatfacto trains at 640
px for 2,000 steps with seed 42 and the same loss weights. The SegFormer mask and person mask
define the same evaluation regions for all five splats.

| Mask                | Sky-edge opacity ↓ | Protected skyline below half opacity ↓ | Foreground PSNR ↑ |
| ------------------- | -----------------: | -------------------------------------: | ----------------: |
| SegFormer reference |             37.26% |                                 25.88% |          15.20 dB |
| Raw PaGeR, 0.50     |             16.20% |                                 72.27% |          14.01 dB |
| PaGeR, 0.95         |             30.22% |                                 39.87% |          14.80 dB |
| Raw DA3, 0.50       |             10.36% |                                 82.86% |          13.68 dB |
| DA3, 0.90           |             18.41% |                                 64.19% |          14.15 dB |

Raw DA3 clears more sky than raw PaGeR and thins more of the protected skyline. DA3 at 0.90
recovers 18.67 percentage points of protected skyline coverage relative to raw DA3. Sky-edge
opacity rises by 8.05 percentage points and remains below the SegFormer reference. The 0.90 run
reuses the saved DA3 scores and the cutoff selected on the compact patch. Keep SegFormer as the
foliage-preserving reference.

The PaGeR sweep uses its saved scores and selects 0.95 on the 496 training views. The selected
mask retains 97.4% of SegFormer sky pixels and marks 15.0% of the protected skyline as sky,
compared with 99.8% and 36.6% at 0.50. On the held-out renders, 0.95 restores protected skyline
coverage and leaves more sky opacity than raw PaGeR. Its 2k export contains 294,995 Gaussians.

[SegFormer reference](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjsegformer2k),
[raw PaGeR](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjpager2k),
[raw DA3](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjda32k),
[DA3 0.90](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjda3mid2k), and
[PaGeR 0.95](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360adjpagermid2k).

## 190-position stitched walk

Keep the same calibrated poses, seeds, split, loss weights, and 2,000-step 640 px Splatfacto
schedule for each model. The inputs contain 650 training views and 71 evaluation views. Reuse
548 source-verified score maps per model and infer 173 new views. PaGeR’s two CPU shards agree
with their four GPU reference views per shard to within 0.11% of pixels at the 0.50 and 0.95
cutoffs.

| Mask              | Sky-edge opacity ↓ | Protected skyline below half opacity ↓ | Foreground PSNR ↑ |
| ----------------- | -----------------: | -------------------------------------: | ----------------: |
| SegFormer control |             38.82% |                                 28.53% |          14.93 dB |
| DA3, 0.50         |             12.54% |                                 81.51% |          13.53 dB |
| DA3, 0.90         |             20.46% |                                 64.38% |          13.97 dB |
| DA3, boundary     |             22.26% |                                 59.88% |          14.07 dB |
| PaGeR, 0.50       |             19.56% |                                 68.74% |          13.86 dB |
| PaGeR, 0.95       |             33.82% |                                 41.46% |          14.53 dB |
| PaGeR, boundary   |             31.76% |                                 43.92% |          14.47 dB |

These measurements use the same 71 poses and the same SegFormer-defined regions. Raw DA3 leaves
7.02 percentage points less sky-edge opacity than raw PaGeR and loses 12.77 points more
protected skyline coverage. DA3 0.90 and raw PaGeR differ by 0.90 points in sky-edge opacity,
with 4.36 points more protected skyline coverage for DA3 0.90. PaGeR 0.95 retains the most
protected skyline of these four settings. The SegFormer control retains more of the skyline
band and leaves more sky opacity. The foreground scores measure the masked region, which
differs from native whole-image PSNR.

Viewer review finds stippled foreground in the DA3 0.50, DA3 0.90, PaGeR 0.50, and PaGeR 0.95
exports. PaGeR 0.95 leaves more visible blue. All four exports share the same geometry and 640
px input images. Keep them as sky-mask controls. The shared texture defect needs a separate
comparison of camera coverage, seed support, and input resolution.

The DA3 boundary mask uses 0.50 inside the SegFormer sky and 0.95 outside it. Compared with DA3
0.90, it leaves 1.80 percentage points more sky-edge opacity and 4.50 points less protected
skyline below half opacity. With the same boundary rule, PaGeR retains more protected skyline
and leaves 9.50 percentage points more sky-edge opacity than DA3.

The 4,000-step DA3 0.90 continuation uses the same masks, camera poses, input resolution, and
71 evaluation views. It increases exported Gaussians from 284,996 to 621,578 and whole-image
PSNR from 10.91 to 11.22 dB. Sky-edge opacity falls from 20.46% to 14.79%. Protected skyline
below half opacity rises from 64.38% to 72.75%. Check the trade-off between cleaner sky edges
and canopy coverage before adopting the longer schedule.
[DA3 0.90 · 4k](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda390detail4k)
[4k render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-da3-detail-sky-metrics.json)

With DA3 0.90 fixed, doubling the input width and height preserves the 190 positions, sky-mask
regions, seed geometry and 2,000-step schedule. The 1280 px run exports 316,095 Gaussians.
Across the same 71 views, foreground texture retention falls from 17.5% to 16.1%, and sky-edge
opacity increases from 20.46% to 21.92%. Texture retention is 15.6% for the 640 px DA3 4k
continuation and 16.5% for the 640 px PaGeR 0.50 control on the same 71 views. Check camera and
seed support before increasing resolution or training steps again.
[DA3 0.90 · 1280 px · 2k](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda3native2k)
[1280 px render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-da3-native-res-sky-metrics.json)

PaGeR 0.50 at 1280 px exports 320,046 Gaussians after 2,000 steps on the same positions.
Fine-texture retention is 15.4%, compared with 16.5% at 640 px. Sky-edge opacity is 20.61%, and
66.19% of the protected skyline is below half opacity. At 1280 px, DA3 0.90 retains more
protected skyline and leaves slightly more sky-edge opacity. These results apply to the tested
cutoffs.
[PaGeR 0.50 · 1280 px · 2k](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360densepagernative2k)
[PaGeR 1280 px render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-pager-native-res-sky-metrics.json)

### High floaters in the DA3 boundary trial

Invert the Nerfstudio normalization and align the COLMAP model to the walking GPS scale.
Measure height relative to the nearest walking camera horizontally. The exact training cloud
has 852 seeds more than 6 m above that reference. The trained DA3 boundary PLY has 910 centers
in that band at opacity 0.20 or above. All 910 are more than 25 m horizontally from the walk.
Of these centers, 221 are within 1 m of a training seed. Another 329 Gaussians have lower
centers and extend across the 6 m threshold within two standard deviations.

Trace the nearby centers to 133 seed tracks. Two sky masks agree on zero sky-only tracks in
that set, and 125 have clear non-sky observations. Sampled keypoints land on the distant
treeline. In 71 held-out renders, the high centers contribute 176 times as much opacity to the
measured foreground as to the measured sky. The median maximum triangulation angle for the 133
tracks is 3.83°, compared with 11.29° for 300 sampled tracks near the walk. The smaller angle
makes depth more sensitive to pixel and pose errors.
[Point comparison](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/cloud-comparison.json)
[Source view samples](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/high-seed-track-observations.jpg)
[Native track angles](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/high-track-parallax.json)
[Held-out view attribution](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/held-out-floater-view-attribution.json)

Replay the baseline with the same settings and save intermediate checkpoints. Training expands
the high-center population from 852 seeds to 1,648 centers. The opacity reset at step 1,000
temporarily puts every center below 0.20 opacity. Every high center above that opacity
threshold stays more than 25 m from the walk.

| Checkpoint | Centers above 6 m | At opacity 0.20 or above |
| ---------: | ----------------: | -----------------------: |
|        500 |             1,054 |                      135 |
|      1,000 |             1,215 |                        0 |
|      1,500 |             1,381 |                      775 |
|      1,999 |             1,648 |                      891 |

[Replay checkpoints](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/replay-growth-timeline.json)

The diagnostic COLMAP input removes tracks outside a 10 m horizontal corridor and tracks that
meet the two-mask sky-only rule on training views. Keep the original poses and intrinsics. This
removes all 852 high seeds. The existing view-support checks retain 629 training and 68
evaluation views across all 190 walking positions. The model retains 63,547 points with 1.20 px
native reprojection RMS and a minimum 2° triangulation angle. Use the original DA3 boundary
masks for the retained images and the same training schedule. The 10 m corridor tests
near-field geometry. The first 6 GiB Pod exhausts host memory after loading the training masks.
The 10 GiB retry reuses the qualified model, cache, and masks and completes 2,000 steps. The
export contains 294,830 Gaussians. None of the four saved checkpoints has a center more than 6
m above the local walking-camera height. At opacity 0.20 or above, the highest exported center
is 2.62 m above that reference, and no Gaussian extends past 6 m within two standard
deviations.
[COLMAP validation receipt](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/qualified-corridor-colmap.json)
[Corridor PLY geometry](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/qualified-corridor-ply-geometry.json)
[Corridor checkpoints](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/corridor-growth-timeline.json)

On the same 71 held-out source views, foreground PSNR stays at 14.07 dB. Fine-texture retention
falls from 17.19% to 16.43%. Sky-edge opacity increases from 22.26% to 27.15%. The corridor
clears the high floaters and leaves the fine texture and sky-edge defects for separate
comparisons.
[Corridor viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360corridor2k)
[Paired height plot](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/corridor-height-comparison.png)
[Common-view measurements](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/corridor-common-view-comparison.json)

#### Corridor continuation to 4,000 steps

Resume the step-1,999 checkpoint with the same COLMAP model, training and evaluation views, DA3
masks, and 2,000-step split cutoff. The trainer reaches step 3,999 and exports 287,790
Gaussians. On the same 68 native evaluation views, whole-image PSNR rises from 11.00 to 11.27
dB. Copying 2.02 GB to local scratch takes 528 seconds.
[Trainer receipt](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/corridor-detail-trainer-result.json)

Using the same coordinate transform, both corridor exports have zero visible centers or extents
above 6 m at opacity 0.20 or higher. On 71 matched source views, foreground PSNR rises from
14.07 to 14.41 dB and sky-edge opacity falls from 27.15% to 13.45%. Fine-texture retention
falls from 16.43% to 13.64%.
[4k viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360corridor4k)
[Matched measurements](../tmp/tasks/splat/bnorth-i360-floater-diagnosis-20261205/evidence/corridor-detail-comparison.json)

[SegFormer control](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseunion2k),
[DA3 0.50](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda3502k),
[DA3 0.90](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda3902k),
[DA3 boundary](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360denseda3boundary2k),
[PaGeR 0.50](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360densepager502k),
[PaGeR 0.95](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360densepager952k), and
[PaGeR boundary](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360densepgboundary2k).
[DA3 0.50 render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-da3-50-sky-metrics.json).
[PaGeR 0.50 render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-pager-50-sky-metrics.json).
[Paired render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-sky-paired-metrics.json).
[SegFormer render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-segformer-sky-metrics.json).
[DA3 boundary render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-da3-boundary-sky-metrics.json).
[PaGeR boundary render measurements](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-pager-boundary-sky-metrics.json).
Review the paired boundary splats before selecting a wider-walk default.

A boundary trial uses a 0.50 cutoff inside the existing SegFormer sky mask. Outside it, a sweep
on the 650 training views selects 0.95 for both models. At that setting, the DA3 trial labels
15.65% of the protected skyline band as sky, compared with 20.42% at a global 0.90 cutoff.
PaGeR labels 15.28%, the same as its global 0.95 cutoff in that band. The lower inside cutoff
raises reference sky recall to 99.88% for DA3 and 99.81% for PaGeR. These numbers describe the
masks. The 2k trainers use the original poses, seeds, and 71 held-out views to test whether the
changes improve the rendered foliage and sky.
[DA3 boundary sweep](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-da3-boundary-selection.json)
·
[PaGeR boundary sweep](../tmp/tasks/splat/four-viewable-20261204/evidence/bnorth-dense-pager-boundary-selection.json).

## Reviewed canopy cleanup

The visual review preferred the canopy-gap export. It starts from the skyline training
reference and applies two source-view opacity edits to a derived PLY. Keep the untouched
training export for comparison. Use the same camera frame and a neutral background.

1. For the leaf fringe, check 12 px inside and 16 px outside the reference mask boundary at 640
   px. Require evidence from at least two physical training captures. On this patch the
   selected pass scaled opacity to 0.05 for 9,821 Gaussians. Targeted held-out blue pixels fell
   from 6.97% to 0.05%.
   [Leaf-fringe settings and results](../tmp/tasks/splat/ground-matching-20261120/sky-leaf-fringe/README.md)
2. For internal gaps, use the repeated contribution of each Gaussian to blue pixels near
   source-observed green foliage. Require a gap contribution of at least 0.05 in two captures
   and more than 0.12 over the cohort. The selected pass scaled opacity to 0.08 for 1,964
   Gaussians. Held-out blue pixels in likely gaps fell from 543 to 54.
   [Canopy-gap settings and results](../tmp/tasks/splat/ground-matching-20261120/sky-canopy-gaps/README.md)
3. For the optional foliage-restore variant, require at least four source captures that place
   each projected center on green foliage. Restore opacity with half the former scale and fit
   color to those source samples with 10% of the learned color retained. The selected variant
   changed 1,584 Gaussians. Below-half opacity on thinned source-green pixels fell from 21.40%
   to 20.36%, with 52 residual blue pixels in likely gaps.
   [Foliage retention settings and results](../tmp/tasks/splat/ground-matching-20261120/sky-foreground-restore/README.md)

[Canopy gaps](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360canopysky2k) ·
[Foliage retention](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360foliage2k)

## Model checkpoints and evidence

- DA3 weights `depth-anything/DA3METRIC-LARGE` at `4010e39f3634a45bc60553321fb49fb760bd594e`.
- PaGeR weights `prs-eth/PaGeR` at `6b871e97d0d5f1a41800ad76c1f0fe943a3651c6`.
- [Native run records and commands](../tmp/tasks/splat/ground-matching-20261120/sky-foundation-models/README.md).
