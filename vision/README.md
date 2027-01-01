# Precision viticulture vision workflow

Use [CVAT](cvat/README.md) and [Label Studio](label-studio/README.md) to review vineyard
imagery and prepare training labels. Both apps use the [SAM3 inference service](sam3_shim/) for
interactive annotation.

- [CVAT guide](cvat/README.md) covers deployment, source storage, imports, dense video, and
  exports.
- [Label Studio guide](label-studio/README.md) covers projects, image storage, tiles, and
  exports.
- [Architecture](ARCHITECTURE.md) describes services, workflow stages, and stored data.
- [Workflow plan](WORKFLOW_PLAN.md), [TODO](TODO.md), and [trial records](TRIALS.md) cover
  planned work, progress, and dated results.

The repository folder was named `yolo/` before December 13, 2026. The registry retains the
existing image names.

## YOLO JupyterHub profile

The shared `ihv-cenic` JupyterHub now includes a `YOLO` profile for Ultralytics training and
inference. The profile uses the image built from
[../notebooks/images/Dockerfile.yolo-jupyterhub](../notebooks/images/Dockerfile.yolo-jupyterhub).
It requests one GPU. It mounts only the public IHV data subpaths. The maintained image uses the
December 7, 2026 CUDA 13 Jupyter snapshot (`cuda13-2026-12-07`) and Ultralytics 8.4.229. Its
PyTorch build supports compute capability 7.5 (Turing) and newer, so the profile keeps its
Turing GPU scheduling boundary.

- `/home/shared/ihv-data/IHV`: public IHV field data, read-only.
- `/home/shared/ihv-data/IHV_UPLOAD/_unsorted`: public unsorted intake, read-only.

Build and publish the profile image:

```bash
FIELD_CAPTURE_COMPONENT=yolo-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

Then spawn the `YOLO` profile and open
[../notebooks/workflows/yolo_training_inference_workflow.ipynb](../notebooks/workflows/yolo_training_inference_workflow.ipynb).
The image mounts the four tracked YOLO notebooks and their shared semantic-dataset validator
read-only at `/home/jovyan/ihv-notebooks`. They appear in the JupyterLab file browser. Copy a
notebook into the writable home directory before editing. After a notebook update, rebuild the
image, pin its new digest, and respawn the YOLO server.

The CVAT backend claim, server keys, and recovery directories are excluded. Extract authorized
YOLO exports into our writable notebook home, then select their `data.yaml` in the current
kernel. Follow the runnable
[home export procedure](../notebooks/README.md#prepare-a-yolo-export). The default
`/home/jovyan/datasets/cvat/yolo-dataset/data.yaml` selects a personal exported dataset.

The deployment also tracks two dry-run-safe YOLOv8 reference notebooks:

- [../notebooks/workflows/yolov8_custom_object_detection_workflow.ipynb](../notebooks/workflows/yolov8_custom_object_detection_workflow.ipynb)
  covers custom CVAT exports.
- [../notebooks/workflows/ultralytics_yolov8_quickstart_workflow.ipynb](../notebooks/workflows/ultralytics_yolov8_quickstart_workflow.ipynb)
  covers quick JupyterLab smoke checks.

## SAM3 JupyterHub profile

The same shared JupyterHub also includes a `SAM3` profile for notebook-side SAM3 experiments.
The profile uses the image built from
[../notebooks/images/Dockerfile.sam3-jupyterhub](../notebooks/images/Dockerfile.sam3-jupyterhub).
It requests one GPU and inherits the public data subpaths described above. The CVAT backend
volume is excluded. It does not expose our Hugging Face token. Use personal model files or your
own provider credentials for gated `facebook/sam3` access.

Spawn the `SAM3` profile and open
[../notebooks/workflows/sam3_training_inference_workflow.ipynb](../notebooks/workflows/sam3_training_inference_workflow.ipynb).
The profile defaults `SAM3_MODEL_DIR` to `/home/jovyan/models/sam3`. The notebook falls back to
Hugging Face Hub through AutoModel/AutoProcessor when personal model files are absent.

Build and publish the SAM3 profile image:

```bash
FIELD_CAPTURE_COMPONENT=sam3-notebook TAG=<release-tag> \
  bash k8s/images/build_runtime_image_in_k8s.sh
```

We can validate the image, data mounts, and runtime mirror credential with this isolated
diagnostic Pod. Its token mount is not part of an ordinary notebook profile:

```bash
kubectl -n ihv-cenic delete pod sam3-jh-env-check --ignore-not-found
python3 -m k8s.dev.apply_committed apply notebooks/k8s/check-sam3-jupyterhub-env
kubectl -n ihv-cenic wait pod/sam3-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/sam3-jh-env-check
```
