# splat/scripts

These helpers are the operator-facing wrapper layer around the Kubernetes job templates in
`splat/k8s/jobs/`. The current checked-in defaults and comments are aligned with the latest
successful P-block COLMAP run (`20260318-ptest5`) and its trainer follow-up fixes.

Core entrypoints:

- `scene_env.sh`: source scene defaults from `configs/scene.yaml` or `SCENE_CONFIG_PATH`
- `submit_scene.sh`: render and submit the COLMAP/train/upload jobs for a scene
- `verify_run.sh`: verify job success and expected log markers for a run
- `check_job.sh`: inspect or wait on one Job with useful pod/log output
- `wait_job.sh`: blocking wait helper used by the submit/build scripts
- `cleanup_scene.sh`: delete current and legacy-named jobs for a scene/run
- `upload_local_images.sh`: stage local input imagery to the configured S3 prefix
- `python/submit_scene_manifest.py`: invoke `submit_scene.sh` from a legacy manifest or scene
  YAML
- `common.sh`: shared helpers for config loading, secret syncing, and bounded K8s naming

Image build helpers live under `splat/images/`, not here:

- `../images/build_images_in_k8s.sh`: canonical in-cluster Kaniko build flow; builds the
  trainer base image first, then the thin trainer image
- `../images/build_push.sh`: optional local Docker build/push helper

Configs:

- configs/scene.yaml: scene/run defaults (used by submit_scene\*.sh)
- configs/storage.yaml: storage defaults (used by storage/\*.sh and upload_local_images.sh)
- configs/scenes/example-scene.yaml: per-scene template (copy/modify for new scenes)

Namespace/secret behavior:

- `K8S_NAMESPACE` defaults to `ihv-cenic` in scene/storage configs.
- `SECRET_SOURCE_NAMESPACE` defaults to your active kubectl namespace.
- Submit/storage scripts sync required Secrets (for example `s3-credentials`, optional image
  pull secret) from `SECRET_SOURCE_NAMESPACE` into `K8S_NAMESPACE` when they differ.

Manual job templates:

- k8s/jobs/export-splat.job.yaml: export Gaussian splat + upload exports to S3
- k8s/jobs/upload-buildctx.job.yaml: upload build context tarball to S3 (for in-cluster builds)
