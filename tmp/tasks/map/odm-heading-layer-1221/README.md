# ODM layer image with a camera rotation prior, December 21

The August 7 B North v3 trial bent its rows because bundle adjustment turned the camera
headings a median of 20.8° from the DJI tags
([heading check](../aug7-heading-check-1221/README.md)). We chose a thin layer image on ODM
3.6.2 over a fork of ODM master. Both changes are Python, and a fork would change every
product.

## Source read

In the dev Pod `odm-heading-dev-1221` ([YAML](dev-pod.yaml)) on the pinned ODM 3.6.2 image, we
read the OpenSfM bundle source:

- `bundle/error/absolute_motion_errors.h`: `PanAngleError` is the compass direction of the
  viewing axis and gives 0 when that axis is vertical. `RollAngleError` also gives 0 there.
  `UpVectorError` compares with world Z, so a turn about Z does not change it. None of the
  three holds the heading of a nadir shot.
- `bundle/error/relative_motion_errors.h`: `RelativeRotationError` takes a 3 by 3 scale matrix.
  A relative rotation from a fixed instance at the identity rotation is an absolute rotation
  prior.
- `bundle/src/bundle_adjuster.cc`: relative rotations use the relative motion loss, which
  defaults to `CauchyLoss`. A Cauchy loss gives up on a shot that drifts several deviations, so
  the layer sets `TrivialLoss` for these terms.
- `sfm/src/ba_helpers.cc`: `BAHelpers::Bundle` builds its own adjuster with no hook. The Python
  bindings expose each call it makes, except the GPS bias and rig camera prior setters.
- `reconstruction.py`: `triangulation_reconstruction` calls the Python `bundle` wrapper 16
  times (3 outer by 5 inner, then 1 final). Wrapping that function covers every bundle of a
  triangulation run.
- Unknown keys in `config.yaml` pass through to the config dictionary, so
  `ihv_rotation_prior_sd_degrees` needs no OpenSfM change.

## Image

The image code is in [ingestion/odm/image/](../../../../ingestion/odm/image/README.md), and the
build file is
[Dockerfile.odm-layer](../../../../ingestion/deploy/odm/k8s/Dockerfile.odm-layer).

In the dev Pod we ran `patch_odm.py` on clean files and then the self-test:

| Check          | Result                                                                 |
| -------------- | ---------------------------------------------------------------------- |
| installed      | `opensfm.reconstruction.bundle` is `opensfm.ihv_rotation_prior.bundle` |
| mirror         | shots with image data and points equal the native bundle, gap 0        |
| lonely shot    | a shot with no points ends 0.000° from its prior heading of 30°        |
| turned start   | shots that start 15° off end within 0.014° of the truth                |
| off by default | without the config key, the shot with no points stays 30° off          |
| second patch   | refused: `code/opendm/photo.py already holds an IHV edit`              |

The first mirror run compared axis-angle vectors and reported a 2π gap. A turn of 180° has two
opposite vectors, so the check now compares matrices. A second run found a 9e-5 gap only on the
shot with no points, because its prior is its only rotation term and any weight moves it. That
shot is left out of the mirror check.

## The start headings were 33° off

Before the trial we ran [heading_gate.py](heading_gate.py) on the untouched v3 workspace in the
read-only Pod `odm-heading-read-1221` ([YAML](read-pod.yaml), result `v3-gate.json`). It
reproduced the v3 drift and found a second fault:

| Difference           | Median | 10th to 90th percentile | Within 3° | Over 20° |
| -------------------- | -----: | ----------------------- | --------: | -------: |
| Reconstructed − true | +20.83 | +2.02 to +32.89         |     12.4% |      161 |
| OPK prior − true     | +32.79 | +31.44 to +33.84        |        0% |      306 |

The earlier "prior − true = −0.1°" of the heading check compared the flight yaw tag with the
gimbal tag. The OPK that ODM wrote for OpenSfM was 32.8° off on every shot.

For shot 1, ODM read yaw 12.4°, pitch 0.1°, and roll 0° correctly, but `compute_opk` gave kappa
−45.29°. It builds its north vector `xnp` from two ECEF points and then uses it as local north.
In ECEF, north at B North is (0.338, 0.522, 0.783), so every heading turns by −(longitude +
90°). On the unfixed image, the OPK heading of yaw 12.4° came back with a gap of 32.89° at
longitude −122.89°, 0.00° at −90°, and −100.00° at 10°, each equal to that formula.

So the triangulation started every camera 33° off. Bundle adjustment pulled some shots back
(10th percentile +2°) and left others at their start (90th percentile +32.9°). The rotation
prior as first built read the same OPK, so it would have held the wrong heading.

We also checked the heading source. The flight yaw was within 3° of the camera heading in only
87.7% of shots (95th percentile of the gap 7.1°, maximum 11.0°), so a prior on it could not
pass the gate. The edit now takes the heading from `GimbalYawDegree`, and turns it by 180° when
a nadir roll is near 180°.

With both edits, `ODM_Photo` on the 308 v3 G images gave an OPK heading equal to the gimbal
heading for every image (gap 0.000°). The build self-test now runs `compute_opk` at four
longitudes. The first image, `ihv-odm@sha256:acb8ce1b…` of commit 7a7b96c23, holds the earlier
edit, and the next build replaces it.

## Sparse trials

Commit 964cacbc0 published `ihv-odm@sha256:6ddc637e…` (CI job 212883, all six self-test checks
pass in the build). [gen_heading_trial.py](gen_heading_trial.py) copied the v3 workspace
without `images.json`, `opensfm/exif`, and every later output, so that ODM parsed the images
again with the layer edits. ODM ran the v3 options with `--end-with opensfm`, and
[heading_gate.py](heading_gate.py) compared the new headings with the gimbal tags. Both trials
reused the v3 features, matches, and tracks.

[gen_edge_trial.py](gen_edge_trial.py) ran ODM `edge` (master of December 16) from the images
with `photo.py` edits 1 and 2, the OSFM config edit, and the v3 triangulation lines. Its first
run, `trial-aug7-bnorth-edge-1221`, stopped in the pixi activation hook, which reads an unset
variable under `set -u`. The rerun `-r2` activates pixi first and reused the copied images.

| Run                        | Median | 10th to 90th    | p95 of size | Within 3° | Over 20° |
| -------------------------- | -----: | --------------- | ----------: | --------: | -------: |
| v3                         | +20.83 | +2.02 to +32.89 |             |     12.4% |      161 |
| `start`: corrected OPK     |  −1.22 | −1.80 to −0.66  |        1.93 |     99.4% |        0 |
| `prior`: also the 2° prior |  −0.36 | −0.83 to +0.16  |        0.99 |      100% |        0 |
| `edge`: master, our edits  |  −1.12 | −1.80 to −0.51  |        2.01 |     99.0% |        0 |

All three pass the gate. In each run the OPK prior equals the gimbal heading (gap 0.0°).

| Run     | Shots |  Points | Track length | Reprojection (px) | Seconds |
| ------- | ----: | ------: | -----------: | ----------------: | ------: |
| v3      |   306 | 144,134 |         2.41 |             0.243 |         |
| `start` |   306 | 273,414 |         2.37 |             0.421 |   1,909 |
| `prior` |   306 | 273,155 |         2.37 |             0.421 |   2,091 |
| `edge`  |   306 | 287,938 |         2.37 |             0.611 |     945 |

- The OPK frame fix does the work. With correct start headings, the first outer iteration
  triangulated 284,259 points, against 45,016 in v3. The sparse model has 1.9 times the points
  of v3.
- Without the prior, the geometry puts the headings 1.2° below the gimbal tags on almost every
  shot. The prior pulls that offset to 0.36° and keeps all shots within 2.1° of the tags. A
  steady offset can be a tag bias, so the rows decide between the two.
- The prior bundles took about 38 s each, against about 25 s native, because the layer builds
  the problem in Python. The 16 bundles added 3 minutes.
- `edge` gives the same result as `start` on 3.6.2, so ODM 3.7 is not needed for the heading.
  Its time is shorter because it ran SIFT again with the master defaults, and its reprojection
  error is higher.
- ODM reads the OpenSfM output through a pipe and prints it into its own block buffer, so the
  log showed no `reconstruct` line for about 9 minutes. The process was busy, not stuck.

## Flat-plane check

We ran [planar_check.py](../aug7-heading-check-1221/planar_check.py) in the read-only Pod on
the sparse `reconstruction.json` of both trials, for the bent-row and control areas of the
heading check. In both trials and both areas the rows run north–south and continue across the
image seams, as in the tag-heading projection. The v3 rows run diagonally. At this scale the
`start` and `prior` projections look the same. The page `heading.html` of the
[review folder](../aug7-ortho-review-1221/README.md) shows all four rotation sets.

## Dense trials

[gen_heading_dense.py](gen_heading_dense.py) runs the production process script of v3 in the
`ihv-odm` image on each sparse workspace (`trial-aug7-bnorth-heading-1221-start-dense` and
`-prior-dense`, full profile, 32 CPU, 320 GiB). ODM sees the v3 options and starts at openmvs.
A check container stops the Job if the sparse gate failed or a dense output exists, and records
the sparse reconstruction hashes. The Job fails if ODM rewrites them.

`prior-dense` ran from 15:09 to 16:04 PT (3,302 s) and exited 0. The process script ran ODM to
`odm_filterpoints`, applied its point filter, and ran ODM again from `odm_meshing`, as in
production. Both sparse files kept their hashes. The orthophoto is 21,770 × 33,098 pixels at
0.79 cm, against 0.83 cm for v3, because ODM ties the pixel to the ground resolution of the
reconstruction. The evidence and a copy of the orthophoto are under
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/trial-aug7-bnorth-heading-1221-prior-dense/`.

[render_onto.py](../aug7-ortho-review-1221/render_onto.py) warped it (bilinear) onto the grid
and stretch of the review page as the layer `prior`. On the whole block and in the bent-row
area the rows run straight north to south across the seams, as in July 3. The v3 rows run
diagonally and bend. Smooth patches remain in a few places.

`start-dense` ran on `service-02.nrp.mghpcc.org` from 00:08 to 01:07 UTC on December 22, and
ODM exited 0. Its orthophoto and evidence are under
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/trial-aug7-bnorth-heading-1221-start-dense/`.
We did not put it on the review page.

## Decision on December 22

Our review of the `prior` layer confirmed the production edits that we adopted on December 21:
the `photo.py` frame fix with the 2° rotation prior (`ihv_rotation_prior_sd_degrees: 2`). We
rejected v3, because its orthophoto is warped and unusable. The choice does not depend on
`start-dense`, so we did not review its rows.

## Next

1. Put the roll fix, the frame fix with the 2° prior, and the triangulation setting into the
   production direct ODM path, with tests.
2. Done December 22: the `prior` orthophoto passes both v3 gates. 99.987% of B North is valid,
   and 297 of 306 shots (97.1%) have a G peak NCC of 0.7 or more.
   [Best-output check](../aug7-best-check-1222/README.md)
