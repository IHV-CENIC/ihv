# One owner for each dependency pin (December 16)

The ExifTool pin was in 3 Dockerfiles and 2 tests. We surveyed the tracked files for other pins
that an update must change in several places. On December 16 we approved items 1, 2, 3, and 5.
We chose option A for item 4.

## Survey

1. AWS CLI: the version and two SHA-256 values were `ARG` lines in 4 Dockerfiles. These are the
   Dagster, sorter, COLMAP runner, and Splat trainer files. The pin test had 4 more copies. npm
   12.0.2 was in the frontend and better-auth Dockerfiles. rclone was in the sorter Dockerfile.
2. Tests that repeat values: `tests/dev/test_container_dependency_pins.py` repeated 63 values
   from 24 files. `tests/vision/test_cvat_runtime_image_pins.py` repeats the vision pins.
3. Third-party images in many files: `python:3.14.7-slim-trixie` is in 14 files.
   `alpine/k8s:1.34.9` is in 12 files: 8 pull from Docker Hub and 4 from our registry copy.
   PostGIS and Python Alpine are in 7 files each, and Node is in 5.
4. Our own image digests: the failure runtime is in 41 places. We use 7 digests of
   `ihv-operations` and 4 of `ihv-s3-mirror`.
5. Python packages: boto3 has 4 pins in 9 files. pandas and numpy differ between the sensor
   reporting requirements and the sensor JupyterHub image.

We left out the SAM3 trial Jobs (our December 9 decision). We also left out the vision shim
lock files, because each image makes its own.

## Item 4 decision: option A

Our image digests stay written in each manifest. An update command rewrites one image in every
file. A drift report lists images with more than one digest in use. The report does not fail,
because a manifest can stay on the build that we qualified it with.

At first, Dagster and the sorter kept `ingestion/deploy/runtime-images.env`. The Dagster
context named whole `ingestion/` folders, with `dagster.yaml` and the sorter manifests. A
digest in those files would change the input hash of the image itself and start a rebuild loop.

No image reads those files at run time. From November 16 to December 16, 62 of 187 ingestion
commits changed only such files, and each one changed the Dagster input hash. So later on
December 16 we chose to move the deploy files to `ingestion/deploy/` and to leave Markdown out
of the Dagster context. After that move, Dagster and the sorter also use option A.

## Slices

- Slice 1 (installer pins): each installer in `dev/install/` holds its pin and refuses
  arguments. The COLMAP runner now uses the shared AWS CLI installer, not its inline copy. The
  Splat trainer builds from its own folder, so it repeats the AWS CLI pin. A contract test
  keeps that copy equal. A local Docker run installed AWS CLI 2.36.25, rclone 1.75.0, and npm
  12.0.2. A second AWS CLI run over the first passed, as on the COLMAP base.

- Slice 2 (deploy files out of the build contexts): the `dev.tools.move_paths` map moved the
  Dagster and sorter `k8s/` and `scripts/` folders, the two build scripts, the sorter logging
  patch, and `ingestion/scripts/` to `ingestion/deploy/`. We fixed by hand three script root
  paths that the tool does not follow, one source list entry, and two folder lists. The
  rendered Dagster manifest kept the same objects. Only the paths in 4 comment lines changed.
  The Dagster context now holds 530 files: Python, JSON, 4 runtime shell scripts, the
  requirements file, the C source, and its Dockerfile. A new contract test exports both real
  contexts. It checks that no deploy file, document, or digest of the image itself is in them.
- Slice 3 (literal Dagster and sorter digests): `dagster.yaml` names the Dagster digest in the
  run launcher `job_image` and in both Deployments, so `kubectl apply -f` works on it. The
  sorter digest is `SORT_UNSORTED_DEFAULT_IMAGE` in `sort_unsorted_common.sh`, and a caller
  `SORTER_IMAGE` still wins. The pin file, its reader, and the render script are gone. We
  replaced each digest with a dummy value and exported both contexts again. The input hashes
  stayed `6e61e1cf` for Dagster and `5a0d3e8e` for the sorter. The alert release tool now
  rewrites the three digests in `dagster.yaml`.
