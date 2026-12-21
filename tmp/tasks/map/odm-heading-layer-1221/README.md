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

## Next

1. Publish the corrected `ihv-odm`.
2. Run two sparse trials on copies of the v3 workspace, without `images.json` and
   `opensfm/exif` so that ODM parses the images again: corrected start poses alone, and with
   `ihv_rotation_prior_sd_degrees: 2`. Gate: the reconstructed heading within 3° of the tag
   heading in 95% of shots.
3. If a trial passes, run ODM from the dense step and check the rows in the flat-plane check
   and the orthophoto.
