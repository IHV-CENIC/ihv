# Video splat reproduction recipes

These recipes record settings that produced the current review references. Keep the original
inputs and exports immutable. The shared ingestion assets own discovery and execution. The
recipes give those assets parameter profiles and validation criteria for another capture set.

## Drone reference

The published P July 24 drone splat uses one continuous RGB cross-grid flight from clips
0006–0008. Keep the clip order and capture times across file boundaries. Distinct flights with
different tracks or camera settings remain separate comparison inputs. A new set must pass the
same registration and overlap checks before composition.

| Stage             | Qualified settings and evidence                                                                                                                                                                                                                                                             |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frame input       | The published cohort used 1,366 RGB images at a nominal 2 fps, capped at 500 per clip. Clip 0008 ends at 183 seconds. The uncapped 2 fps comparison produced 1,670 images and 1,625 accepted poses. It is an alternate input profile.                                                       |
| Reconstruction    | Reuse the accepted parent camera model and repaired ratio 0.80 matches. Keep GPU feature and match stages separate from CPU admission and validation. Validate trajectory, raw pixel binding, and independent support before training.                                                      |
| Local patches     | Use 33.94 × 25.46 m contexts with 50 percent overlap for the P footprint. Prefer 64 training and four evaluation views per cell. The admitted training floor is 32. Require three supporting training cameras, a two-degree triangulation angle, and at least 50 retained points per image. |
| Native loss masks | Use the convex support of the retained geometry with an eight-pixel margin. The preferred repair restored weak context views in two central cells.                                                                                                                                          |
| Training          | Use the linked 4,000-step full-resolution profile with fixed cameras, seed 42, and opacity culling 0.005. The matched 8,000-step continuation improved PSNR by 0.068 dB.                                                                                                                    |
| Composition       | Transform the accepted splats into the shared source frame and assign disjoint 16.97 × 12.73 m cores. Preserve the 100-patch result, two repairs, and explicit unsupported areas.                                                                                                           |

[P reference in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=stitchedcoveragepairfull4k)
· [Exact training arguments](configs/training/fast-patch-quality.yaml) ·
[Full-capture qualification](BASELINE.md#complete-capture-patch-qualification-november-19) ·
[Reviewed flight and clip trims](../ingestion/config/reviewed_splat_drone_flights.json) ·
[Uncapped comparison](../tmp/tasks/splat/p-uncapped-2fps-20261119/)

## Insta360 reference

Start with the accepted B North July 13 clip 001 compact patch. It contains 63 physical camera
positions. This recipe establishes a compact comparison. The full clip still requires qualified
adjacent windows and seams.

For a new both-sides comparison, verify the extracted RGB and match receipts first. Pass the
full source-ordered direction lists to `--directional-policy` for a registration screen.
After native support filtering, check direction coverage against the same full lists. Check
held-out triangulation on each required side before training. The compact direct-support
trial recovers continuous right-side coverage and still fails the right-side holdout check.
[Compact input qualification](../tmp/tasks/splat/bnorth-compact-input-qualification-20261205/)

| Stage        | Qualified settings and evidence                                                                                                                                                                                                                                                                                 |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frame input  | Use the stabilized Insta360 MediaSDK panorama and optical-flow stitching. The pilot extracts up to 4 fps. It projects 1,280 px views at 110 degrees with a −20 degree pitch and four calibrated viewing directions.                                                                                             |
| Registration | Keep each physical capture intact when splitting training and evaluation. Reuse the fixed rig and require trajectory agreement and independent overlap before merging windows.                                                                                                                                  |
| Loss masks   | Preserve the person mask. The accepted skyline experiment uses the previous verified sky mask, a sky-opacity weight of 0.05, a skyline-edge weight of 0.08, and a protected-foreground weight of 0.06. It excludes the next three pixels outside the sky mask from the RGB loss.                                |
| Training     | Use 207 training views, 19 evaluation views, and a 640 px image cache for this control. Train Splatfacto for 2,000 steps with seed 42, fixed camera poses, no scale regularization, and opacity culling 0.005. Keep SH degree 3, a 200-step warmup and refinement interval, and a 379-step alpha-reset holdoff. |
| Review       | Check sky opacity and protected foliage coverage on the same evaluation views. Use a shared camera frame for all mask comparisons. Preserve the separate drone and i360 exports until a shared terrain surface and independent landmarks verify their alignment.                                                |

[Skyline control in the viewer](https://map-ihv-cenic.nrp-nautilus.io/splats/?model=bnorthi360compactskysil2k)
· [Matched sky-mask trials and settings](SKY_MASK_TRIALS.md) ·
[Terrain and horizontal alignment evidence](../tmp/tasks/splat/ground-matching-20261120/ortho-fit/README.md)

Use the skyline control as the training reference. For free-view review, keep the canopy-gap
export as the visual reference. Its source-supported foliage variant is available for
comparison.
[Canopy cleanup and foliage retention settings](SKY_MASK_TRIALS.md#reviewed-canopy-cleanup)

## Parameterized execution and publication

Pass capture identity, usable intervals, source type, frame policy, rig projection, patch size
and overlap, mask policy, and training profile to the existing
[Splat workflow](DAGSTER_VIDEO_WORKFLOW.md). Record the effective values and model versions
with each PLY export. Save checkpoint and validation receipts before advancing. Use CPU workers
for bulk staging and validation, and use local scratch for GPU workers.

The Dagster assets can execute a prepared COLMAP reconstruction plan with phase receipts. Patch
selection, training, stitching, and viewer registration currently use the qualified phase
tools. Track their integration and qualification on independent captures in [TODO](TODO.md).

Register an approved production export under the published path. Register verified tests under
the public experiments path with their settings and review measurements. Preserve the reference
export when a new version fails the geometry, visual quality, or publication checks.
