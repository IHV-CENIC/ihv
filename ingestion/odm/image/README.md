# ODM layer image

`ihv-odm` is ODM 3.6.2 with five edits. The build of
[Dockerfile.odm-layer](../../deploy/odm/k8s/Dockerfile.odm-layer) applies them with
[patch_odm.py](patch_odm.py) and then runs [layer_selftest.py](layer_selftest.py) in the new
image. [openmvs_selftest.py](openmvs_selftest.py) then runs the phases of the OpenMVS stage. A
changed base or a broken edit stops the build.

## Edits

| File                        | Edit                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `opendm/photo.py`           | Takes the heading of a DJI shot from `GimbalYawDegree`, the camera, in place of `FlightYawDegree`, the aircraft body. On August 7 the flight yaw was within 3° of the camera heading in only 87.7% of shots. DJI writes a nadir return-leg gimbal as roll 180°, which the edit turns into a heading 180° away with roll 0°. Without it, ODM turned the return-leg cameras upside down.                                                                                                                                                                                                                  |
| `opendm/photo.py`           | Builds the north vector of `compute_opk` in the local east-north-up frame that OpenSfM reads. ODM built it in ECEF, which turned each OPK heading by −(longitude + 90°), 32.9° at B North.                                                                                                                                                                                                                                                                                                                                                                                                              |
| `opendm/osfm.py`            | Adds each nonblank line of the `IHV_OPENSFM_CONFIG` environment variable at the end of the OpenSfM `config.yaml`. A later line wins, so a Job can set OpenSfM options that ODM has no flag for.                                                                                                                                                                                                                                                                                                                                                                                                         |
| `opensfm/reconstruction.py` | Wraps `bundle` with [ihv_rotation_prior.py](ihv_rotation_prior.py).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `stages/openmvs.py`         | Reads `IHV_OPENMVS_PHASE`, which splits the OpenMVS depth maps from their fusion, so two Jobs of different sizes run them. `depthmaps` runs DensifyPointCloud with `--fusion-mode 1`. It estimates and filters the depth maps, stops before the fusion, and writes `depthmaps/ihv-depthmaps-complete`. An OOM exit stops the phase without the tiled fusion. `fusion` requires that file and runs DensifyPointCloud with `--geometric-iters 0 --postprocess-dmaps 0`, so it fuses the depth maps of the first phase as they are. Without the variable the stage runs as before. Another value stops it. |

## Camera rotation prior

ODM 3.6.2 OpenSfM holds the camera positions to GPS in bundle adjustment, but it holds no
camera rotation. Its pan and roll priors measure the compass direction of the viewing axis.
Both give 0 when that axis is vertical, so they cannot hold the heading of a nadir shot. On the
August 7 B North trial, the headings drifted a median of 20.8° from the DJI tags
([heading check](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/map/aug7-heading-check-1221/README.md)).

`ihv_rotation_prior.py` mirrors the native C++ bundle in Python. It adds one quadratic term for
each shot with OPK metadata, which ties the shot to its OPK rotation. The term is a relative
rotation from a fixed anchor at the identity rotation. The bundle adjuster keeps each pose as a
camera-to-world rotation, so the term holds the inverse of that rotation at the world-to-camera
rotation of the OPK. Until December 22 the term had the opposite sign. A nadir rotation equals
its own inverse, so nadir shots were held correctly, but the prior pulled each oblique shot to
a mirrored attitude
([oblique trials](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/map/catalog-quality-1222/README.md#oblique-trials)).

To turn the prior on, set a standard deviation in degrees in the Job environment:

```sh
IHV_OPENSFM_CONFIG='ihv_rotation_prior_sd_degrees: 2'
```

Without that line, or with 0, the native bundle runs unchanged. The prior applies to each
global bundle, which is every bundle of `--sfm-algorithm triangulation`. The local bundles of
incremental SfM keep no prior. The prior refuses ground control points, GPS bias compensation,
and adjustable rig cameras, because OpenSfM 3.6.2 has no Python binding for their setup.

The OPK frame fault matters only where OpenSfM uses the OPK: the start poses of triangulation
and this prior. Incremental SfM, the production algorithm, uses neither.

## Pose gate and heading offset

The image also holds two scripts in `/opt/ihv-odm/` for the pose recipe of the direct ODM Jobs.
The catalog pose trials embed the same files.

| Script                                 | Command                                                                      | Use                                                                                                                                                                                                                                                                                                                                                                                                         |
| -------------------------------------- | ---------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [pose_gate.py](pose_gate.py)           | `python3 pose_gate.py [--accept-scatter] WORKSPACE OUT.json`                 | Compares each G camera with its DJI tags and fits reconstructed minus tag heading against capture time, one line for each flight. The gate passes with no camera 20° off, 95% within 3° of the line of their flight, and 95% of band images kept, or 90% for an oblique set. A camera is 20° off in heading from the line, in tilt from the tag, or in rotation from the tag attitude turned onto the line. |
| [pose_gate.py](pose_gate.py)           | `python3 pose_gate.py --heading-check [--accept-scatter] WORKSPACE OUT.json` | Tests a reconstruction for a straightforward heading correction and for a nadir set, and records the median offset of each flight. Each flight takes the line tests and the offset test on its own. Production checks the incremental pass of a nadir set and the first triangulation pass of an oblique set. The image database must hold the gimbal heading, as the `ihv-odm` dataset stage writes it.    |
| [heading_offset.py](heading_offset.py) | `python3 heading_offset.py WORKSPACE/images.json DEGREES\|CHECK.json`        | Turns each photo heading of the image database by the offset, or by the offset of its flight in a heading check record, recomputes its OPK, and keeps the tags as `images.tags.json`. A photo takes the flight that holds its capture time, or the nearest flight.                                                                                                                                          |

A new flight starts after a gap of more than 10 minutes, or where the capture number starts
again, as in the home-shot step. So each flight of a processing group gets its own line and
offset. `--accept-scatter` passes the scatter tests: the RMS about the line in the heading
check, and the 95% within 3° in the gate. It is our waiver for one rerun that we review before
promotion. Bad cameras and the other tests still apply, and each record names the tests that
the waiver passed. Both commands of `pose_gate.py` write their record and exit 0, and the
caller reads `gate_pass` or `straightforward`. The limits of a straightforward correction and
their evidence are in the
[port plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/e9b2efb4adfc/tmp/tasks/map/odm-production-port-1222/README.md#limits-of-a-straightforward-correction).

## Panel reflectance factors

A fifth edit sets the scale of multispectral maps from our reflectance panel. The build applies
it with [patch_reflectance.py](patch_reflectance.py), apart from `patch_odm.py`, and then runs
[reflectance_selftest.py](reflectance_selftest.py).

| File                      | Edit                                                                                                                                                                                                                                 |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `opendm/multispectral.py` | `dn_to_reflectance` multiplies each photo by the factor of its flight and band from [ihv_reflectance.py](ihv_reflectance.py), before the clip to 1. Without `IHV_REFLECTANCE_FACTORS` the factor is 1, so the stock values come out. |

`ihv_reflectance.py` loads the factor file that `IHV_REFLECTANCE_FACTORS` names. It refuses a
photo or a band that the file does not give, so no photo passes without its factor. It writes
the SHA-256 of the file to the stamp that `IHV_REFLECTANCE_STAMP` names, and the processor
compares that stamp with the file before and after ODM.

[panel_factors.py](panel_factors.py) goes to `/opt/ihv-odm/`. The processor runs
`python3 /opt/ihv-odm/panel_factors.py WORKDIR` after the home-shot step. The script finds
ArUco marker 63 of the panel in the held home shots, measures each band with the code of ODM,
and writes `odm-reflectance-factors.json`. It also gives each home shot of the review a `panel`
tag. The rule and its evidence are in
[ODM_QUALITY.md](../../../map/ODM_QUALITY.md#reflectance-calibration).

## Checks

- `tests/ingestion/odm/image/` runs each edit on small fixtures and checks the build context.
  It also runs the gate, the heading check, and the offset on synthetic workspaces.
- The build imports both scripts of `/opt/ihv-odm/` with the Python of the image.
- The build self-test runs `compute_opk` at four longitudes. Each OPK must give the yaw back as
  the OpenSfM heading within 0.01°.
- The OpenMVS self-test runs the openmvs stage of the image in a temporary project, with a stub
  for each OpenMVS command. Without a phase, the commands must be those of ODM 3.6.2.
  `depthmaps` must run DensifyPointCloud once with `--fusion-mode 1`, write its marker, and run
  no filter, and a second run must run nothing. `fusion` must add each fusion option once and
  keep it out of the filter. A missing marker, another phase name, or an OOM exit must stop the
  stage. `tests/ingestion/odm/image/` runs the same checks on a copy of that part of the stage.
- The build self-test also runs a synthetic nadir block in the image. Each shot with image data
  must match the native bundle. A shot with no image data must end on its prior heading. A
  second shot with no image data and an oblique prior, 60° down, must end within 0.5° of its
  whole prior rotation. With no config line, the nadir shot must keep its start heading.
- The reflectance self-test checks the stock values without a factor file, the factor of Green
  and of NIR with the clip to 1 after it, the refusal of an unknown photo, and the stamp. It
  also finds and measures a synthetic panel with `panel_factors.py`.

## Build

```sh
glab ci run -b main --variables-env REVIEW_IMAGE_FILTER:odm
```

Start it after the push of the change. The `publish-review-image` job builds and pushes
`ihv-odm` with `k8s/images/build_support_image_in_k8s.sh`. A newer pipeline on `main` does not
cancel it.
