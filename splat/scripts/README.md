# splat/scripts

- `scene_env.sh`: load configs/scene.yaml into env (source it)
- `submit_scene.sh`: submit COLMAP then training job
- `wait_job.sh`: wait + logs on failure
- `cleanup_scene.sh`: delete jobs for a given scene/run
- `build_push.sh`: build (and optionally push) container images
- `test/submit_gpu_smoke.sh`: submit a GPU+PyTorch smoke test job
- `submit_scene_manifest.py`: submit a scene using a JSON/YAML manifest or
  configs/scenes/\*.yaml
- `common.sh`: shared helpers (require, config loaders)

Configs:

- configs/scene.yaml: scene/run defaults (used by submit_scene\*.sh)
- configs/storage.yaml: storage defaults (used by storage/\*.sh and upload_local_images.sh)
- configs/scenes/example-scene.yaml: per-scene template (copy/modify for new scenes)

Manual job templates:

- k8s/jobs/export-splat.job.yaml: export Gaussian splat + upload exports to S3
- k8s/jobs/upload-buildctx.job.yaml: upload build context tarball to S3 (for in-cluster builds)
