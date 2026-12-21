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

## Next

1. Publish `ihv-odm` through `REVIEW_IMAGE_FILTER=odm`.
2. Run the sparse step on a copy of the v3 workspace with
   `IHV_OPENSFM_CONFIG='ihv_rotation_prior_sd_degrees: 2'` and the v3 triangulation lines.
   Gate: the reconstructed heading within 3° of the tag heading in 95% of shots.
3. If the gate passes, run ODM from the dense step and check the rows in the flat-plane check
   and the orthophoto.
