# splat/scripts

- `scene_env.sh`: scene/run parameters (source it)
- `submit_scene.sh`: submit COLMAP then training job
- `wait_job.sh`: wait + logs on failure
- `cleanup_scene.sh`: delete jobs for a given scene/run
- `build_push.sh`: build (and optionally push) container images
- `submit_gpu_smoke.sh`: submit a GPU+PyTorch smoke test job
- `submit_scene_manifest.py`: submit a scene using a single JSON manifest
