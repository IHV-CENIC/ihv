# Splat CHANGELOG

## 2026-04-18

- Add
  [splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml](splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml)
  so the H4 image source prefix can be staged into a long-lived official Nerfstudio pod and
  inspected interactively with `kubectl exec` without starting training.
- Add
  [splat/scripts/submit_nerfstudio_viewer_job.sh](splat/scripts/submit_nerfstudio_viewer_job.sh)
  and
  [splat/k8s/jobs/nerfstudio-config-viewer.job.yaml](splat/k8s/jobs/nerfstudio-config-viewer.job.yaml)
  so a saved Nerfstudio run tree can be staged from S3, the matching dataset tree can also be
  staged when the saved config still points at `/scratch/workspace/dataset`, the saved
  `config.yml` can be loaded, and a standalone `ns-viewer` pod can survive after the original
  training job ends.
- Add a standalone Nerfstudio submission path with
  [splat/scripts/submit_nerfstudio_job.sh](splat/scripts/submit_nerfstudio_job.sh),
  [splat/scripts/run_nerfstudio_standalone.sh](splat/scripts/run_nerfstudio_standalone.sh), and
  [splat/k8s/jobs/nerfstudio-standalone.job.yaml](splat/k8s/jobs/nerfstudio-standalone.job.yaml)
  so operators can stage JPEG images or a single MP4 from S3 to node-local scratch, run the
  official `ghcr.io/nerfstudio-project/nerfstudio:latest` image directly, and upload outputs
  plus logs back to S3 without going through the COLMAP or scene-runner jobs.
- Add [splat/scripts/expose_nerfstudio_viewer.sh](splat/scripts/expose_nerfstudio_viewer.sh)
  plus
  [splat/k8s/networking/nerfstudio-viewer.yaml](splat/k8s/networking/nerfstudio-viewer.yaml) so
  a running standalone Nerfstudio Job can expose its live viewer on a dedicated
  `*.nrp-nautilus.io` hostname backed by a `Service`, `Ingress`, and `HTTPRoute`.
- Move the sparse-model chooser into the shared pipeline helper and have the COLMAP runner use
  the highest-registered-image sparse model for undistortion instead of the first directory on
  disk; add focused regression coverage for the runner-side selection path.
- Add a fast GPU/CUDA driver preflight to scene submission so the COLMAP and trainer Jobs check
  `nvidia-smi` plus a CUDA runtime init call before the full run launches, retry the preflight
  on a different node when possible, and fix the server-side scene-runner template so node
  selector blocks render correctly from the documented `key=value` format.
- Harden the checked-in skopeo push commands in the COLMAP build and in-cluster relay push job
  with `--retry-times=20` and `--debug`, then cover the rendered manifests in the helper-script
  tests so the transient-registry retry behavior stays permanent.

## 2026-04-17

- Scale the default COLMAP and trainer job envelopes for the H4 scene runner:
  [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
  [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml),
  [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml), and
  [splat/\_wip/helm/splat-argo/templates/workflowtemplate.yaml](splat/_wip/helm/splat-argo/templates/workflowtemplate.yaml)
  now request 8 CPU with larger memory reservations, and the sequential COLMAP preset in
  [splat/configs/colmap.yaml](splat/configs/colmap.yaml) now uses 8 extraction/matching threads
  to match the larger pod sizing.
- Point the H4 scene at the rebuilt trainer image tag
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260414-rebuild3` so fresh
  runs no longer stall on `ImagePullBackOff` for the stale `20260402-trainer-cache` reference.
- Refresh the shared scene defaults to the newer trainer tag
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260417-rebuild4` and recreate
  the `train-3dgs-h4-2026-01-07-20260416-205244` job so the existing H4 training run can start
  with the published image instead of the stale cache reference.
- Submit a fresh server-side scene-runner job for the H4 rerun against
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260417-rebuild4` after the
  earlier run failed on a missing `/work/input/20260416-205244/images` path.

## 2026-04-14

- Keep `/workspace/image.tar` stable while allowing PVC-backed staging in the in-cluster image
  build jobs: update
  [splat/images/build_images_in_k8s.sh](splat/images/build_images_in_k8s.sh),
  [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml), and
  [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml) so
  `IMAGE_TAR_PVC_NAME` renders a dedicated `image-tar` PVC volume plus the symlink setup that
  keeps Kaniko, skopeo, and the relay helper all pointed at the same `/workspace/image.tar`
  path.
- Add the checked-in in-cluster image push relay:
  [splat/scripts/push_image_from_pod.sh](splat/scripts/push_image_from_pod.sh),
  [splat/k8s/jobs/push-image-from-pod.job.yaml](splat/k8s/jobs/push-image-from-pod.job.yaml),
  and
  [splat/k8s/rbac/push-image-from-pod.rbac.yaml](splat/k8s/rbac/push-image-from-pod.rbac.yaml),
  then cover the rendered relay manifests in
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) so
  stalled `skopeo-push` builds can be recovered fully in-cluster.
- Lower the stale server-side scene-runner COLMAP and trainer memory limits from `19661Mi` to
  `19660Mi` in [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml) so
  `submit_scene.sh --server` stays under the cluster's 1.2 request-to-limit Gatekeeper policy,
  and extend
  [tests/test_helper_scripts_splat_builds.py](tests/test_helper_scripts_splat_builds.py) with a
  ratio-based rendered `runner.yaml` assertion.

## 2026-04-13

- Normalize the block-prefix helper's local KML directory guidance in
  [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py) so the
  fallback note no longer references a TODO marker.
- Add Google-style docstrings to the Blender addon in
  [splat/nerfstudio_blender.py](splat/nerfstudio_blender.py), covering the camera export and
  import operators plus the UI panels.
- Add Google-style docstrings to the smaller splat Python utilities in
  [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py),
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
  and [splat/scripts/storage/blocks_prefixes.py](splat/scripts/storage/blocks_prefixes.py).
- Add descriptive comments to the shared COLMAP and trainer shell helper bundles in
  [splat/images/colmap-runner/colmap_helpers.sh](splat/images/colmap-runner/colmap_helpers.sh)
  and
  [splat/images/splat-trainer/nerfstudio_helpers.sh](splat/images/splat-trainer/nerfstudio_helpers.sh),
  continuing the splat documentation slice.
- Collapse the duplicated image-input and local-scratch setup into a shared helper in
  [splat/images/splat-trainer/pipeline_common.sh](splat/images/splat-trainer/pipeline_common.sh),
  then switch both the COLMAP and trainer entrypoints to the shared staging flow.
- Add the first Google-style docstring pass to the shared splat shell helpers and
  [scripts/ihv_sorter/kmz_source.py](scripts/ihv_sorter/kmz_source.py), then leave the
  remaining splat helper scripts for the next documentation pass.
- Extract the duplicated sorter launcher asset-packaging logic into
  [mcp/scripts/sort_unsorted_common.sh](mcp/scripts/sort_unsorted_common.sh), then have both
  sorter launchers source it and add direct regression coverage for the shared helper.

## 2026-04-09

- Clarify that the NRP GitLab container registry uses the Bearer/JWT auth flow at
  `https://gitlab.nrp-nautilus.io/jwt/auth` and sanitize the committed registry-secret template
  so it no longer contains live credentials.
- Teach the local `splat/images/build_push.sh` helper to accept the same `SPLAT_REGISTRY_*`
  environment variables used by GitHub Actions, then add a regression test that proves it logs
  in before pushing.

## 2026-04-10

- Move the in-cluster splat image jobs off direct Kaniko pushes: build tarballs with Kaniko and
  push them with skopeo using the existing registry secret, then update the helper-script test
  to assert the new split flow is rendered for both trainer and COLMAP jobs.

## 2026-04-08

- Improve trainer failure diagnostics by printing the failing phase plus recent log tails from
  the active logs directory when `ns-process-data`, `ns-train`, or `TRAIN_CMD` fails, and add a
  regression test that covers the `ns-train` failure path.

## 2026-04-07

- Consolidate the local S3 mount helpers onto `mount_s3_local.sh` as the canonical entrypoint,
  keeping the root and import/export rclone scripts as compatibility shims that delegate to it.
- Consolidate the local S3 unmount helpers onto `unmount_s3_local.sh`, covering both rclone and
  s3fs teardown paths with one entrypoint.
- Add a Nerfstudio dataset completeness check after `ns-process-data` so partially written
  `images*` caches fail fast before `ns-train`; cover the incomplete-cache case with a
  regression test and preserve the failed cache for diagnosis.
- Keep `cleanup_inputs` behind the successful train/export path so failed Nerfstudio runs leave
  their input state intact for debugging.
- Relax the cache validator to ignore unused image pyramid levels and keep the default
  Nerfstudio preprocessing depth on the 4x cache (`--num-downscales 2`).

## 2026-04-06

- Harden the trainer replay against stale Nerfstudio caches by rebuilding the dataset whenever
  the `.ns_process_data_complete` marker is missing, clearing the cached `images*` directories
  before preprocessing, and adding a regression test for the rebuild path.

## 2026-04-05

- Complete the direct `ihv-cenic` COLMAP replay for the P-block validation scene on run
  `20260403-230752`, confirming the pod stepped through S3 sync, image preflight, scratch copy,
  mapper, and artifact upload with the checked-in `colmap-config-threads` mount.

## 2026-04-03

- Clear the COLMAP staging directory before each S3 sync so retries do not inherit stale mixed-
  source files; add a regression test that verifies the downloader removes old TIF files before
  copying the fresh JPG subset.
- Standardize the in-cluster splat image build flow on the SSH clone path only: update the
  Kaniko helper and job templates to use the SSH secret, and remove the HTTPS/PAT clone
  references from the operator-facing docs.
- Add an explicit SSH secret creation example to the build-context README so the SSH-only clone
  path is documented end to end without the old PAT-based clone flow.
- Confirm the S3 output-tree replay status: `20260318-ptest5` is the only run with a complete
  usable COLMAP/train/export artifact set, while `20260403-001246` dies in `gsplat_cuda` JIT
  compilation because `cooperative_groups::labeled_partition` is unavailable in the container's
  CUDA toolchain.
- Move the trainer stack back to CUDA 11.8 / cu118 so the gsplat JIT path matches the upstream
  compatibility notes and the replay can be retried on a supported toolchain.
- Fix the in-cluster trainer build helper so repo-clone builds use the repo-root trainer
  context path `splat/images/splat-trainer/`, which lets Kaniko resolve the trainer Dockerfile
  correctly without manual overrides.
- Update the main splat README to point at the actual Kaniko build helper and document the
  repo-clone versus S3 trainer build-context layouts.
- Add optional SSH clone support to the in-cluster trainer build flow, including
  `GIT_CLONE_SSH_SECRET_NAME` wiring through the Job template and README instructions for a
  secret carrying `id_ed25519`.

## 2026-04-02

- Split the trainer image build into a cached `splat-trainer-base` dependency layer plus a thin
  `splat-trainer` wrapper, update the Kaniko and local build helpers to publish both tags in
  order, and document the trainer-only build context used by the split flow.
- Verify the split trainer build end-to-end in-cluster: publish both trainer tags and confirm a
  pull-test job can start from
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260402-trainer-cache`.

## 2026-03-27

- Rebuild and publish the COLMAP runner as
  `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260326-colmapfix8` after
  routing Kaniko base-image pulls through `mirror.gcr.io`, then verify P-block rerun
  `20260327-ptest10` completes with the new image, unordered+exhaustive CUDA matching, local
  scratch staging, S3 upload, and RGB-only input sync from the mixed M3M prefix.

## 2026-03-26

- Align the checked-in splat scene/storage defaults and operator README examples with the
  active `ihv-cenic` bucket, replace stale `submit_scene_server.sh` doc references with
  `submit_scene.sh --server`, and correct the P-block validation note so it matches the actual
  `20260318-ptest5` COLMAP-success-plus-trainer-follow-up state.
- Lower the COLMAP job memory limit from `19661Mi` to `19660Mi` so fresh submissions satisfy
  the cluster's 1.2 request-to-limit policy without emitting a Gatekeeper warning.
- Add configurable `S3_SYNC_INCLUDE`/`S3_SYNC_EXCLUDE` filters to the COLMAP input sync path
  and set the P-block validation scene to pull only RGB image files from the mixed M3M source
  prefix.
- Route in-cluster Kaniko base-image pulls through `mirror.gcr.io` and add download retries so
  the COLMAP/trainer image builds are less likely to fail on transient Docker Hub stream
  errors.

## 2026-03-22

- Refresh the operator-facing files under `splat/images/` and `splat/scripts/` so their
  comments/docs match the current `20260318-ptest5` COLMAP-success + trainer-follow-up state,
  fix the stale `submit_scene_manifest.py` path to `submit_scene.sh`, and remove generated
  `__pycache__` noise from `splat/scripts/`.

## 2026-03-16

- Fix two trainer-side rerun bugs that surfaced while replaying P-block run `20260318-ptest5`.
  - Dataset-generation fix: stop symlinking `${NS_DATASET_DIR}/images` to the source image
    directory before `ns-process-data`, and regenerate the dataset directly from the source
    directory instead. This prevents generated `frame_*.JPG` files from polluting
    `/work/input/<run_id>/images` during retries.
  - Model-selection fix: choose the sparse submodel with the highest `Registered images` count
    instead of blindly preferring `sparse/0`, which selected the 9-image subset instead of the
    193-image primary model for `20260318-ptest5`.
  - Runtime fix:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Job template fix: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Validation image:
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:20260319-trainfix2`
- Measure sparse-model coverage for P-block rerun `20260318-ptest5` and confirm that only the
  193-image model should be used for training.
  - Database JPG count: `202`
  - Sparse `0`: `9` registered images
  - Sparse `1`: `193` registered images
  - The 9-image model is a subset of the 193-image model, so effective unique registration
    coverage is `193 / 202`.

- Fix the preflight image validator so `ffmpeg` does not consume the surrounding `find -print0`
  filename stream while decoding candidate images.
  - Root cause: `ffmpeg` was reading stdin inside the validation loop, which truncated later
    filenames and caused a false `mv: cannot stat 'ork/input/...'` failure during rerun
    `20260318-ptest4`.
  - Runtime fix:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Validation image:
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260318-colmapfix6`
- Rebuild the COLMAP runner with the stdin-safe validator and rerun the full P-block COLMAP job
  successfully.
  - Failed validation rerun: `20260318-ptest4`
  - Successful rerun: `20260318-ptest5`
  - Result: the previous `Failed to read image file format` path did not reproduce on the fixed
    image; the run completed the COLMAP stage and uploaded artifacts to
    `s3://ihv-cenic/_splat/BLOCKS/P/2025-10-02/m3m/DJI_202510021649_002/20260318-ptest5/`

- Fix the COLMAP runner input staging order so the S3 download finishes on the PVC before the
  local-scratch copy starts, then add a preflight image validator that decodes each
  `jpg`/`jpeg`/`png` with `ffmpeg`, moves unreadable files into a sibling `*_invalid/`
  directory, and records details in `/work/logs/invalid_images.txt` before COLMAP begins.
  - Runtime fix:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Validation image:
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix4`
- Validate the real P-block image set inside the container and rule out two easy failure modes.
  - Full in-container `ffmpeg` decode across all `202` JPGs returned `0` failures.
  - Reduced `colmap feature_extractor` runs succeeded for both the `9` lower-resolution
    `1920x1080` JPGs and a `9`-image `5280x3956` control subset, so the low-resolution tail is
    not the trigger by itself.

- Publish the canonical COLMAP image to `ihv-cenic1/ihv`, verify the new tag exists in the
  GitLab registry, and confirm Kubernetes can pull it.
  - Image: `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:20260317-colmapfix2`
  - Validation runs: `build-colmap-20260316-224511`, `pulltest-ihv3`
- Confirm the real P-block COLMAP run no longer hits `No images found`, and isolate the next
  runtime blocker to a missing `rsync` binary used for the local scratch copy step.
  - Validation run: `20260317-ptest1`
  - Image fix: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
- Switch checked-in COLMAP scene defaults back from the temporary `ordingj/ihv-splat` image to
  the canonical `ihv-cenic1/ihv` image while leaving the trainer image unchanged until a
  canonical trainer publish is available.
  - Scene configs: [splat/configs/scene.yaml](splat/configs/scene.yaml),
    [splat/configs/scenes/h4-20260107.yaml](splat/configs/scenes/h4-20260107.yaml),
    [splat/configs/scenes/h4-20260107-multisource.yaml](splat/configs/scenes/h4-20260107-multisource.yaml),
    [splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml](splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml)

- Fix the COLMAP image Docker build to copy the moved video frame extractor from
  `splat/scripts/python/extract_video_frames.py`, and update the operator docs to use that real
  path for local frame extraction.
  - Image build: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - Docs: [splat/README.md](splat/README.md), [splat/TODO.md](splat/TODO.md)
- Verify that the canonical `ihv-cenic1/ihv` COLMAP image can now build from the uploaded S3
  build context, but document that the remaining blocker is registry push scope: both the
  existing `gitlab-git-ihv-cenic` secret and a Docker auth secret derived from
  `gitlab-git-ihv-cenic` are denied `repository:ihv-cenic1/ihv/colmap-runner:pull,push`.
  - Validation runs: `build-colmap-20260316-205637`, `build-colmap-20260316-212754`,
    `registry-push-probe`

- Switch checked-in scene defaults from the inaccessible `ihv-cenic1/ihv-splat` registry path
  to the pullable `ordingj/ihv-splat` path after confirming the current image-pull secret can
  start pods from that project while `ihv-cenic1/ihv-splat` returns `404 Project Not Found` via
  the GitLab API and `insufficient_scope` from the registry.
  - Scene configs: [splat/configs/scene.yaml](splat/configs/scene.yaml),
    [splat/configs/scenes/h4-20260107.yaml](splat/configs/scenes/h4-20260107.yaml),
    [splat/configs/scenes/h4-20260107-multisource.yaml](splat/configs/scenes/h4-20260107-multisource.yaml),
    [splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml](splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml)
  - Docs: [splat/README.md](splat/README.md), [splat/TODO.md](splat/TODO.md)

- Expand `${VAR}` placeholders from scene YAML values after defaults are resolved so committed
  scene configs can safely use `${RUN_ID}` in output prefixes.
  - Script: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
- Compact long scene/run identifiers into bounded Kubernetes-safe Job names while preserving
  the full runtime identifiers for S3 paths and logs.
  - Scripts: [splat/scripts/common.sh](splat/scripts/common.sh),
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh),
    [splat/scripts/cleanup_scene.sh](splat/scripts/cleanup_scene.sh)
  - Job templates: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml),
    [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)
- Replace fractional `Gi` memory limits in job templates with integer `Mi` values so `kubectl`
  no longer warns during apply.
  - Job templates: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml),
    [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml),
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml)
- Point the checked-in scene defaults back at the known-good `20260119-212300` COLMAP and
  trainer images after the `20260123-0010` tags failed to pull from the registry.
  - Scene configs: [splat/configs/scene.yaml](splat/configs/scene.yaml),
    [splat/configs/scenes/h4-20260107.yaml](splat/configs/scenes/h4-20260107.yaml),
    [splat/configs/scenes/h4-20260107-multisource.yaml](splat/configs/scenes/h4-20260107-multisource.yaml),
    [splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml](splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml)
- Add stage-scoped verification controls so the COLMAP-only checkpoint in the splat stack test
  can be validated before training, including explicit log checks for S3 download/upload and
  local scratch staging.
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Docs: [splat/README.md](splat/README.md)
- Add a committed scene config for the P block CUDA COLMAP + trainer validation run tracked in
  `splat/TODO.md`.
  - Scene config:
    [splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml](splat/configs/scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml)

## 2026-01-22

- Add COLMAP runner log markers for image/config/version plus optional COLMAP image
  verification in `verify_run.sh`, and document CUDA/unordered verification steps.
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Docs: [splat/README.md](splat/README.md)

## 2026-01-19

- Rebuild the COLMAP runner image with EGL/GL dependencies and headless OpenGL envs to fix GPU
  feature extraction failures (`context_.create()`).
  - Image: `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv-splat/colmap-runner:20260119-134614`
  - Dockerfile: [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
- Wire the COLMAP preset override via ConfigMap into the COLMAP Job template so runs no longer
  need manual patching; set `COLMAP_CONFIG_PATH` and mount `colmap-config-threads`.
  - Job: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Docs: [splat/README.md](splat/README.md)
- Refresh docs/TODOs for current run state and remove the obsolete one-off export job manifest.
  - Docs: [splat/README.md](splat/README.md), [splat/TODO.md](splat/TODO.md)
  - Removed: `splat/k8s/jobs/export-splat-h4-2026-01-07-20260117-075013.job.yaml`

## 2026-01-15

- Update example scene manifests and env snippets to favor unordered + exhaustive matching for
  best reconstruction quality on unordered photo sets.
  - Examples:
    [splat/configs/scenes/example-scene.yaml](splat/configs/scenes/example-scene.yaml),
    [splat/configs/scenes/example-scene-multisource.yaml](splat/configs/scenes/example-scene-multisource.yaml)
  - Docs: [splat/README.md](splat/README.md)

- Add explicit COLMAP GPU detection log marker and optional verification checks for matching
  mode/GPU logs in `verify_run.sh`.
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Docs: [splat/README.md](splat/README.md)

## 2026-01-13

- Enable GPU SIFT extraction/matching by default in COLMAP presets for fastest runs on GPU
  nodes, while auto-disabling if the pod has no NVIDIA device.
  - Presets: [splat/configs/colmap.yaml](splat/configs/colmap.yaml)
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)

- Repair `write_versions_json` in the COLMAP runner (embedded Python block was corrupted) and
  restore `aws_retry` + use it for S3 sync operations; add function-level doc comments across
  the main splat helper scripts.
  - Runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Scripts: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh),
    [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)

- Add function-level doc comments to the trainer entrypoint and harden retry/checkpoint sleep
  behavior to avoid long sleeps while preserving periodic upload semantics.
  - Trainer runner:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Add docstrings to CLI entrypoints and helpers across repo-root and splat Python scripts.
  - Repo scripts: [scripts/](scripts/)
  - Splat scripts: [splat/scripts/](splat/scripts/)

- Add header comments to splat Kubernetes/Helm manifests so their purpose and placeholders are
  clear at a glance.
  - Manifests: [splat/k8s/](splat/k8s/), [splat/helm/splat-argo/](splat/helm/splat-argo/)

- Enable Nerfstudio artifact exports by default so Gaussian splat `.ply` files are produced.
  - Exports toggle: `EXPORT_ARTIFACTS=1` (disable with `EXPORT_ARTIFACTS=0`)
  - Exports location: `/work/out/exports/` (uploaded to
    `s3://$S3_BUCKET/$S3_PREFIX_OUT/exports/`)

- Add a macOS-friendly `rclone mount` helper to mount import/export prefixes locally.
  - Script: [splat/scripts/storage/mount_s3_local.sh](splat/scripts/storage/mount_s3_local.sh)
  - Unmount:
    [splat/scripts/storage/unmount_s3_local.sh](splat/scripts/storage/unmount_s3_local.sh)

- Add a bucket-root `rclone mount` helper for traversing all S3 prefixes locally.
  - Script: [splat/scripts/storage/mount_s3_local.sh](splat/scripts/storage/mount_s3_local.sh)

- Confirm trainer patch build compiles `gsplat` CUDA extension in a CPU-only Kaniko build
  environment (using `TORCH_CUDA_ARCH_LIST=8.6+PTX` for RTX A4000 / sm_86), and verifies `_C`
  loads with `CameraModelType` present.
  - Trainer patch:
    [splat/images/splat-trainer/Dockerfile.patch](splat/images/splat-trainer/Dockerfile.patch)

- Standardize the Kaniko build-context tarball layout to include the `splat/` prefix so
  `--context=dir:///workspace/splat` resolves `images/...` paths correctly.
  - Build context upload:
    [splat/k8s/jobs/upload-buildctx.job.yaml](splat/k8s/jobs/upload-buildctx.job.yaml)

- Document current operational status and known registry-push stall behavior for the new
  trainer tag.
  - Docs: [splat/README.md](splat/README.md), [splat/TODO.md](splat/TODO.md)

## 2026-01-12

- Add an in-cluster S3 build-context upload Job (with required CPU/memory requests/limits for
  admission policies) to unblock Kaniko patch builds when local S3 uploads are painful.
  - Job: [splat/k8s/jobs/upload-buildctx.job.yaml](splat/k8s/jobs/upload-buildctx.job.yaml)

- Harden gsplat CUDA enablement for splatfacto by installing CUDA build tooling in the trainer
  patch image and forcing a source rebuild of `gsplat` during image build.
  - Trainer patch:
    [splat/images/splat-trainer/Dockerfile.patch](splat/images/splat-trainer/Dockerfile.patch)

- Preserve CUDA tool/library discovery in the training Job template (PATH/CUDA_HOME/
  LD_LIBRARY_PATH) so runtime pods can find `nvcc`/CUDA libs even when the Job overrides PATH.
  - Job template: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

## 2026-01-11

- Add `verify_run.sh` helper to verify an end-to-end scene run by checking Job success and
  expected log markers.
  - Script: [splat/scripts/verify_run.sh](splat/scripts/verify_run.sh)
  - Documentation: [splat/README.md](splat/README.md)

- Fix Nerfstudio checkpoint flag compatibility so training doesn't fail on versions that use
  `--steps-per-save` instead of `--logging.steps-per-save`.
  - Trainer: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Allow passing `NS_PROCESS_ARGS` and `NS_TRAIN_ARGS` through the training Job for
  quick/controlled runs (useful for e2e smoke verification).
  - Job template: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Submit script: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)
  - Env: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)

## 2026-01-10

- COLMAP matching override: add optional `COLMAP_MATCHING` / `colmap.matching` to switch
  between sequential and exhaustive matching without changing the tuning preset.
  - COLMAP runner: accept `COLMAP_MATCHING` override:
- Fix `build_images_in_k8s.sh` templating on macOS when injecting multi-line build-arg blocks.
- Set `PATH`/`VIRTUAL_ENV` in the trainer K8s job so Nerfstudio CLIs resolve reliably.
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Manifest submission: `colmap.matching` → `COLMAP_MATCHING`:
    [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)
  - Job templates + submit scripts: plumb `COLMAP_MATCHING` into jobs/workflows:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml),
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml)
  - Documentation: update usage examples: [splat/README.md](splat/README.md)

- SfM image downscaling: add optional image downscale step to reduce COLMAP CPU/RAM for large
  scenes.
  - COLMAP runner: add `COLMAP_DOWNSCALE_MAX_DIM` (and related controls):
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Scene config: expose env vars + manifest fields:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh),
    [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)
  - Orchestration: plumb vars through Jobs + Argo + Helm template:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml),
    [splat/helm/splat-argo](splat/helm/splat-argo)

- SfM skip-if-present: add safe retry behavior to skip COLMAP when outputs already exist on the
  PVC, with a `FORCE_SFM=1` override to clear and rerun.
  - COLMAP runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Scene config + orchestration: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh),
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)

- Basic timing/profiling: record phase durations for S3 download/upload, COLMAP stages, and
  Nerfstudio dataset/train stages in `/work/logs/timing.log`.
  - COLMAP runner:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Trainer: [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Checkpointing strategy: add optional S3 checkpoint uploads for preemption/retry safety.
  - COLMAP: per-phase and/or periodic checkpoints:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Training: periodic sync of outputs/logs during training:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Scene config + orchestration: plumb checkpoint knobs through env/manifest/jobs/Argo/Helm:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh),
    [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py),
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml),
    [splat/helm/splat-argo](splat/helm/splat-argo)

- Upload retry strategy: add exponential-backoff retries for S3 sync operations to reduce
  flakiness from transient network/S3 errors.
  - COLMAP runner: wrap S3 download/upload with retries:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Trainer: wrap S3 uploads with retries:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Optional standalone upload Job: retry S3 sync commands:
    [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)

- Documentation: make Install/Setup commands repo-root copy/pastable and add a "Common issues"
  troubleshooting section.
  - README: [splat/README.md](splat/README.md)

- Argo artifact tracking: upload per-step `/work/logs` as Argo artifacts to S3 for easier
  debugging via the Argo UI and via direct S3 download.
  - Argo workflow + example overlay:
    [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml),
    [splat/k8s/overlays/example-scene/colmap-train.workflow.yaml](splat/k8s/overlays/example-scene/colmap-train.workflow.yaml)
  - Helm WorkflowTemplate defaults + template: [splat/helm/splat-argo](splat/helm/splat-argo)

- Helm chart validation: add a helper script to catch broken Helm delimiters and confirm
  `helm template` renders successfully.
  - Script:
    [splat/scripts/validate_helm_splat_argo.sh](splat/scripts/validate_helm_splat_argo.sh)
  - Chart: [splat/helm/splat-argo](splat/helm/splat-argo)

- Resource defaults: allow COLMAP/training pods to burst above the conservative request by
  raising default CPU/memory limits (keeping requests unchanged).
  - Job templates: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene runner: align generated Jobs with templates:
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml)

- Node affinity support: add optional node selectors for COLMAP and trainer jobs to target
  specific node types.
  - Job manifests: add `__NODE_AFFINITY_BLOCK__` and `__TRAIN_NODE_AFFINITY_BLOCK__`
    placeholders: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml),
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Environment variables: `COLMAP_NODE_SELECTOR`, `TRAIN_NODE_SELECTOR`:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Scene scripts: build and inject node affinity blocks:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added "Node affinity (optional)" section with examples:
    [splat/README.md](splat/README.md)

- Storage sizing documentation: added detailed PVC size recommendations for different scene
  types.
  - Documentation: added "Recommended PVC sizes per scene" section with sizing guidelines and
    optimization tips: [splat/README.md](splat/README.md)

- Trainer artifact exports: add automatic export of additional artifacts (point clouds,
  Gaussian splat PLY, rendered videos) after training.
  - Trainer script: add export logic with `EXPORT_ARTIFACTS`, `EXPORT_POINT_CLOUD`,
    `EXPORT_GAUSSIAN_SPLAT`, `EXPORT_VIDEO` controls:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Environment variables: export configuration options:
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Job manifests: add export environment variables to training job:
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene scripts: support export parameters:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added artifact export configuration section:
    [splat/README.md](splat/README.md)

- Trainer checkpoint saving: add periodic checkpoint saving during training to prevent losing
  progress on failures.
  - Trainer script: add checkpoint configuration with `SAVE_CHECKPOINT_INTERVAL` and
    `MAX_NUM_CHECKPOINTS`:
    [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)
  - Environment variables: `SAVE_CHECKPOINT_INTERVAL` (default: 5000 iterations),
    `MAX_NUM_CHECKPOINTS` (default: 3):
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Job manifests: add checkpoint environment variables to training job:
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)
  - Scene scripts: support checkpoint parameters:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Documentation: added checkpoint configuration section to Nerfstudio inputs/outputs:
    [splat/README.md](splat/README.md)

- COLMAP GPU support: add CUDA libraries to COLMAP runner for GPU-accelerated feature
  extraction and matching.
  - Dockerfile: add CUDA 11.8 runtime and libraries:
    [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - GPU detection script: [splat/scripts/test_colmap_gpu.sh](splat/scripts/test_colmap_gpu.sh)
  - Job manifests: add optional GPU resource requests for COLMAP:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Environment variable: `COLMAP_GPU_COUNT` to enable GPU for COLMAP (default: 0 for CPU-only)
  - Scene scripts: support `COLMAP_GPU_COUNT` parameter:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Documentation: updated Job A description with GPU acceleration notes:
    [splat/README.md](splat/README.md)

## 2026-01-09

- Video input support: add automatic frame extraction from video files for COLMAP
  reconstruction.
  - Frame extraction script:
    [splat/scripts/python/extract_video_frames.py](splat/scripts/python/extract_video_frames.py)

- Default COLMAP jobs to request 1 GPU (can be overridden by setting `COLMAP_GPU_COUNT=0`).
  - Scene env defaults: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - COLMAP runner: integrate video frame extraction with ffmpeg:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Dockerfile: add ffmpeg for video processing:
    [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile)
  - Environment variables: `EXTRACT_VIDEO_FRAMES`, `VIDEO_FPS`, `VIDEO_FRAME_INTERVAL`,
    `VIDEO_FRAME_QUALITY`
  - Job manifests: add video extraction environment variables:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Scene scripts: support video extraction parameters:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Documentation: added "Working with video inputs" section:
    [splat/README.md](splat/README.md)

- Multi-source data support: add ability to process single sources or combine multiple sources
  (mini, m3m, 360) from the same block/date.
  - COLMAP runner: support `S3_PREFIX_IN_SOURCES` (comma-separated list) for multi-source
    downloads:
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
  - Job manifests: add `S3_PREFIX_IN_SOURCES` environment variable:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Scene scripts: support both single-source and multi-source modes:
    [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh),
    [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
  - Example configurations:
    [splat/configs/scenes/example-scene-multisource.yaml](splat/configs/scenes/example-scene-multisource.yaml),
    [splat/configs/scenes/h4-20260107-multisource.yaml](splat/configs/scenes/h4-20260107-multisource.yaml)
  - Documentation: expanded "Configure a scene" section with single-source and multi-source
    examples: [splat/README.md](splat/README.md)

- S3 local mounting: add scripts for mounting Ceph S3 buckets as local directories using
  s3fs-fuse for easier file transfer.
  - Mount script:
    [splat/scripts/storage/mount_s3_local.sh](splat/scripts/storage/mount_s3_local.sh)
  - Unmount script:
    [splat/scripts/storage/unmount_s3_local.sh](splat/scripts/storage/unmount_s3_local.sh)
  - Documentation: expanded "Working with S3 storage locally" section in
    [splat/README.md](splat/README.md)

- Background/server-side orchestration: add a runner Job + RBAC so the pipeline can run fully
  on-cluster without local `kubectl wait` loops.
  - RBAC: [splat/k8s/rbac/scene-runner.rbac.yaml](splat/k8s/rbac/scene-runner.rbac.yaml)
  - Runner Job: [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml)
  - Submit script (no local waiting):
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)

- Scene runner fixes:
  - Make the runner kubectl image configurable (default `bitnami/kubectl:latest`) to avoid
    broken pinning:
    [splat/k8s/jobs/scene-runner.job.yaml](splat/k8s/jobs/scene-runner.job.yaml),
    [splat/scripts/submit_scene_server.sh](splat/scripts/submit_scene_server.sh)
  - Default H4 runs to use `IMAGE_PULL_SECRET_NAME=gitlab-git-ihv-cenic` so private registry
    images can be pulled:
    [splat/configs/scenes/h4-20260107.yaml](splat/configs/scenes/h4-20260107.yaml)

- In-cluster image build improvements:
  - Support “submit and disconnect” builds: `WAIT_FOR_COMPLETION=0` in
    [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh)
  - Make trainer build more resilient to apt flakiness (timeouts/retries):
    [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile)
  - Add S3 build-context tarball option for Kaniko to avoid in-cluster git clone/auth issues:
    `S3_CONTEXT_BUCKET` + `S3_CONTEXT_KEY` in
    [splat/scripts/build_images_in_k8s.sh](splat/scripts/build_images_in_k8s.sh)
  - Increase trainer Kaniko build memory (8Gi → 16Gi) after an OOMKilled build attempt:
    [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml)
  - Add Kaniko push retries (`--push-retry=10`) to reduce transient registry push failures
    (e.g. `RESUMABLE_BLOB_UPLOAD_INVALID`):
    [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml),
    [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml)
  - Switch trainer build/push to “Kaniko tarball + skopeo push” to avoid Kaniko push stalls;
    add push debug output, disable HTTP/2, and cap job runtime:
    [splat/k8s/jobs/build-train-image.job.yaml](splat/k8s/jobs/build-train-image.job.yaml)
  - Switch colmap build/push to the same “Kaniko tarball + skopeo push” flow for consistency
    and reliability:
    [splat/k8s/jobs/build-colmap-image.job.yaml](splat/k8s/jobs/build-colmap-image.job.yaml)
  - Add a one-shot job status checker to avoid local polling loops:
    [splat/scripts/check_job.sh](splat/scripts/check_job.sh)
  - Print `check_job.sh` output to stdout (keep errors on stderr) and use conventional exit
    codes.

- Documentation:
  - Add a dedicated "Uploading local images to Ceph S3" section and link to it from the H4
    quickstart: [splat/README.md](splat/README.md)

- Resource/policy hardening:
  - Increase COLMAP job memory to reduce OOMKills:
    [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
  - Align CPU/memory requests==limits for policy compatibility:
    [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

## 2026-01-08

- COLMAP runner image and entrypoint:
  [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile),
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer image and entrypoint (Nerfstudio default):
  [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile),
  [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- COLMAP job: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
- Training job: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

- PVC: [splat/configs/pvc.yaml](splat/configs/pvc.yaml)

- Upload job template: [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)
- Submission switch: `SUBMIT_UPLOAD_JOB=1` in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)

- Environment setup: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
- Submit pipeline: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)
- Wait helper: [splat/scripts/wait_job.sh](splat/scripts/wait_job.sh)
- Cleanup helper: [splat/scripts/cleanup_scene.sh](splat/scripts/cleanup_scene.sh)

- Example manifest:
  [splat/configs/scenes/example-scene.yaml](splat/configs/scenes/example-scene.yaml)
- Submit helper:
  [splat/scripts/python/submit_scene_manifest.py](splat/scripts/python/submit_scene_manifest.py)

- Workflow:
  [splat/k8s/argo/colmap-train.workflow.yaml](splat/k8s/argo/colmap-train.workflow.yaml)
- GPU semaphore ConfigMap:
  [splat/k8s/argo/gpu-semaphore.configmap.yaml](splat/k8s/argo/gpu-semaphore.configmap.yaml)
- Helm chart (optional): [splat/helm/splat-argo](splat/helm/splat-argo)

- Kustomize base + example overlay:
  [splat/k8s/kustomization.yaml](splat/k8s/kustomization.yaml),
  [splat/k8s/overlays/example-scene](splat/k8s/overlays/example-scene)

- Job + helper: [splat/k8s/jobs/gpu-smoke.job.yaml](splat/k8s/jobs/gpu-smoke.job.yaml),
  [splat/scripts/submit_gpu_smoke.sh](splat/scripts/submit_gpu_smoke.sh)

- COLMAP versions:
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer versions:
  [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- Add an in-cluster helper to create/validate the Ceph S3 bucket using the existing Kubernetes
  Secret credentials.
  - Job template: [splat/k8s/jobs/s3-mkbucket.job.yaml](splat/k8s/jobs/s3-mkbucket.job.yaml)
  - Script:
    [splat/scripts/storage/create_s3_bucket.sh](splat/scripts/storage/create_s3_bucket.sh)
