# Splat CHANGELOG

## 2026-01-08

- COLMAP runner image and entrypoint:
  [splat/images/colmap-runner/Dockerfile](splat/images/colmap-runner/Dockerfile),
  [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh)
- Trainer image and entrypoint (Nerfstudio default):
  [splat/images/splat-trainer/Dockerfile](splat/images/splat-trainer/Dockerfile),
  [splat/images/splat-trainer/run_train.sh](splat/images/splat-trainer/run_train.sh)

- COLMAP job: [splat/k8s/jobs/colmap-sfm.job.yaml](splat/k8s/jobs/colmap-sfm.job.yaml)
- Training job: [splat/k8s/jobs/train-3dgs.job.yaml](splat/k8s/jobs/train-3dgs.job.yaml)

- PVC: [splat/k8s/pvc.yaml](splat/k8s/pvc.yaml)

- Upload job template: [splat/k8s/jobs/upload.job.yaml](splat/k8s/jobs/upload.job.yaml)
- Submission switch: `SUBMIT_UPLOAD_JOB=1` in
  [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)

- Environment setup: [splat/scripts/scene_env.sh](splat/scripts/scene_env.sh)
- Submit pipeline: [splat/scripts/submit_scene.sh](splat/scripts/submit_scene.sh)
- Wait helper: [splat/scripts/wait_job.sh](splat/scripts/wait_job.sh)
- Cleanup helper: [splat/scripts/cleanup_scene.sh](splat/scripts/cleanup_scene.sh)

- Example manifest: [splat/scenes/example-scene.json](splat/scenes/example-scene.json)
- Submit helper:
  [splat/scripts/submit_scene_manifest.py](splat/scripts/submit_scene_manifest.py)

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
  - Script: [splat/scripts/create_s3_bucket.sh](splat/scripts/create_s3_bucket.sh)
