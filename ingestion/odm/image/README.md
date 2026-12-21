# ODM layer image

`ihv-odm` is ODM 3.6.2 with three edits. The build of
[Dockerfile.odm-layer](../../deploy/odm/k8s/Dockerfile.odm-layer) applies them with
[patch_odm.py](patch_odm.py) and then runs
[rotation_prior_selftest.py](rotation_prior_selftest.py) in the new image. A changed base or a
broken edit stops the build.

## Edits

| File                        | Edit                                                                                                                                                                                                                                            |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `opendm/photo.py`           | Drops a gimbal roll near 180° on a nadir DJI shot. ODM takes the heading from `FlightYawDegree`, which already holds the return-leg turn, and then adds the roll of 180°. Without the edit, the start pose of a return-leg shot is upside down. |
| `opendm/osfm.py`            | Adds each nonblank line of the `IHV_OPENSFM_CONFIG` environment variable at the end of the OpenSfM `config.yaml`. A later line wins, so a Job can set OpenSfM options that ODM has no flag for.                                                 |
| `opensfm/reconstruction.py` | Wraps `bundle` with [ihv_rotation_prior.py](ihv_rotation_prior.py).                                                                                                                                                                             |

## Camera rotation prior

ODM 3.6.2 OpenSfM holds the camera positions to GPS in bundle adjustment, but it holds no
camera rotation. Its pan and roll priors measure the compass direction of the viewing axis.
Both give 0 when that axis is vertical, so they cannot hold the heading of a nadir shot. On the
August 7 B North trial, the headings drifted a median of 20.8° from the DJI tags
([heading check](../../../tmp/tasks/map/aug7-heading-check-1221/README.md)).

`ihv_rotation_prior.py` mirrors the native C++ bundle in Python. It adds one quadratic term for
each shot with OPK metadata, which ties the shot to its OPK rotation. The term is a relative
rotation from a fixed anchor at the identity rotation.

To turn the prior on, set a standard deviation in degrees in the Job environment:

```sh
IHV_OPENSFM_CONFIG='ihv_rotation_prior_sd_degrees: 2'
```

Without that line, or with 0, the native bundle runs unchanged. The prior applies to each
global bundle, which is every bundle of `--sfm-algorithm triangulation`. The local bundles of
incremental SfM keep no prior. The prior refuses ground control points, GPS bias compensation,
and adjustable rig cameras, because OpenSfM 3.6.2 has no Python binding for their setup.

## Checks

- `tests/ingestion/odm/image/` runs each edit on small fixtures and checks the build context.
- The build self-test runs a synthetic nadir block in the image. Each shot with image data must
  match the native bundle. A shot with no image data must end on its prior heading. With no
  config line, that shot must keep its start heading.

## Build

```sh
git push -o ci.variable="REVIEW_IMAGE_FILTER=odm" origin main
```

The `publish-review-image` job builds and pushes `ihv-odm` with
`k8s/images/build_support_image_in_k8s.sh`.
