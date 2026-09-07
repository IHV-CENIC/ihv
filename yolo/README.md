# YOLO - Precision Viticulture Vision Workflow

End-to-end workflow from Insta360 video capture → extracted training images → auto-labeling →
model training → running analysis.

---

CVAT Cluster Deployment

CVAT Community is deployed in the `ihv-cenic` namespace for human review and correction of
vineyard image labels.

- URL: <https://cvat-ihv-cenic.nrp-nautilus.io/>
- Helm chart: `oci://registry-1.docker.io/cvat/cvat`, pinned to chart/app version `2.73.0`.
- Deploy/update: `yolo/scripts/deploy_cvat.sh`
- Configure S3 cloud storages: `yolo/scripts/configure_cvat_s3_cloudstorages.sh`
- Configure the operator CLI token Secret: `yolo/scripts/configure_cvat_cli.sh`
- Authenticated operator CLI: `yolo/scripts/cvat_cli.sh task ls`
- Validate live state (CVAT plus SAM3 service discovery): `yolo/scripts/check_cvat.sh`

The deployment uses [k8s/cvat-values.yaml](k8s/cvat-values.yaml) for the chart overrides and
[k8s/cvat-ingress.yaml](k8s/cvat-ingress.yaml) for the HAProxy ingress. The backend data PVC is
`100Gi` RWX on `rook-cephfs-pacific` so the CVAT server and worker pods can share uploaded
data. The authoritative `ihv-data-cephfs` volume is also mounted read-only at the CVAT
server-file path. Use paths such as `IHV_UPLOAD/_unsorted/I360/VID_20260717_164253_00_006.insv`
when creating a task. The checkout-owned
[cvat_server/sitecustomize.py](cvat_server/sitecustomize.py) hook is baked into the custom
`cvat-server-ihv` image. It treats `.insv` as `video/mp4` without a runtime source ConfigMap
and preserves the original dual-fisheye footage without a lossy transcode. CVAT 2.73 handles
the former incomplete-import metadata edge case directly, so the old import-hook patch is no
longer carried. Postgres, Redis, ClickHouse, and Kvrocks use RWO `rook-ceph-block` PVCs.
Analytics is disabled, but ClickHouse remains enabled because the `2.73.0` OCI chart fails
template rendering when `clickhouse.enabled=false`.

For a 3840x3840 I360 video that exceeds the CVAT OpenH264 cached-chunk limit, run
`kubectl apply -f yolo/k8s/i360-two-stream-transcode.yaml`. Its indexed Job processes both
video streams concurrently when capacity allows, with one 32-CPU/16-GiB worker per stream. It
reads the authoritative source only from its read-only mount. It publishes two 2880x2880 H.265
(`hvc1`) proxies to the `CVAT output` S3 storage. The Lanczos resize is the only deliberate
pixel change. X265 uses `lossless=1` afterwards and the original AAC track is stream-copied.

The Job requires at least 1.5 TiB free on its dedicated 2 TiB scratch PVC before it starts. It
uses 32 concurrent S3 multipart requests for each upload. It cleans a worker scratch only after
its S3 publish succeeds.

The resulting server files are
`proxies/IHV_UPLOAD/_unsorted/I360/VID_20260717_164253_00_006_stream0_2880_h265_lossless.mp4`
and
`proxies/IHV_UPLOAD/_unsorted/I360/VID_20260717_164253_00_006_stream1_2880_h265_lossless.mp4`
relative to the `CVAT output` storage prefix. Use
`kubectl apply -f yolo/k8s/cvat-i360-transcode-benchmark.yaml` first when a short concurrent
throughput check is useful. It performs no writes outside its temporary Pods.

The S3 cloud-storage configuration creates these CVAT storage records in the `IHVCENIC`
organization workspace by default:

- `IHV_UPLOAD source (read-only)` -> `s3://ihv-cenic/IHV_UPLOAD/`
- `CVAT output` -> `s3://ihv-cenic/_cvat/`

The script reuses the namespace `s3-credentials` Secret, uses `CVAT_STORAGE_ORG=IHVCENIC` by
default, and writes `_cvat/.keep` so the output prefix exists. CVAT does not expose a
per-cloud-storage read-only flag. The source record is therefore read-only by operational
convention. Replace the backing S3 credentials with a prefix-scoped read-only key to enforce
it.

## CVAT Operator CLI

The operator CLI is pinned to `cvat-cli==2.73.0`, matching the deployed server. The wrapper
reads its dedicated API access token only from the namespace `cvat-cli-access` Secret and
exports it only to the child CLI process. It never writes a token to the repository or shell
profile.

Set it up and verify access with:

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
yolo/scripts/configure_cvat_cli.sh
yolo/scripts/cvat_cli.sh task ls --json
```

The configuration command intentionally revokes any previous `ihv-cvat-cli` token owned by the
configured CVAT user and replaces the Secret. Run it to bootstrap or deliberately rotate this
operator credential, not before every ordinary command.

Routine commands use the `IHVCENIC` organization by default:

```bash
# List tasks, then inspect one task's metadata without exposing a token.
yolo/scripts/cvat_cli.sh task ls
yolo/scripts/cvat_cli.sh task ls --json

# Target the personal workspace or a different CVAT organization.
CVAT_ORGANIZATION= yolo/scripts/cvat_cli.sh task ls
CVAT_ORGANIZATION=another-org yolo/scripts/cvat_cli.sh task ls
```

| Variable                                 | Default                    | Use                                                                 |
| ---------------------------------------- | -------------------------- | ------------------------------------------------------------------- |
| `NAMESPACE`                              | `ihv-cenic`                | Kubernetes namespace for the CVAT release and Secret.               |
| `CVAT_CLI_SECRET`                        | `cvat-cli-access`          | Secret containing the access token and server host.                 |
| `CVAT_ORGANIZATION`                      | `IHVCENIC`                 | CVAT workspace. Set it empty for the personal workspace.            |
| `CVAT_SERVER_HOST`                       | Secret value               | Override the CVAT endpoint used by the wrapper.                     |
| `CVAT_CLI_BIN`                           | `.venv/bin/cvat-cli`       | Use another compatible CLI executable.                              |
| `CVAT_CLI_OWNER` / `CVAT_CLI_TOKEN_NAME` | `ordingj` / `ihv-cvat-cli` | Select the owner and dedicated token refreshed by the configurator. |

The wrapper exits nonzero when the CLI is absent, the Secret is unavailable, or CVAT rejects
the request. Use the wrapper for all routine operations so credentials remain namespace-scoped.

Create the first semantic seed task with:

```bash
python3 -m yolo.scripts.create_vineyard_semantic_seed_task
```

It creates `vineyard-semantic-seed-m3m-202603-202605-202607-v1` in `IHVCENIC` with 180
lossless-source M3M RGB images: 60 evenly spaced images from each of the March, May, and July
flights. The 60-image segments keep capture dates in separate CVAT jobs. Its four editable
polygon labels in [vineyard-semantic.cvat-labels.json](vineyard-semantic.cvat-labels.json) map
directly to the semantic dataset contract. Background remains unlabeled. It is idempotent by
task name. Use `--dry-run` to inspect the selected image count first.

Create the complementary raw-I360 fisheye seed task with:

```bash
kubectl apply -f yolo/k8s/i360-fisheye-frame-sampler.yaml
kubectl -n ihv-cenic wait --for=condition=complete job/i360-fisheye-frame-sampler --timeout=6h
python3 -m yolo.scripts.create_vineyard_i360_semantic_seed_task
```

The sampler reads the original `.insv` file once through a read-only mount. It decodes every
300th frame from stream 0. It writes 178 lossless PNGs plus an auditable manifest to
`s3://ihv-cenic/_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/`. The creator imports
that image set through the existing `CVAT output` S3 storage at quality 100 with 60-frame
review jobs. It never invokes the CVAT high-resolution video decoder. It uses the same four
semantic labels and is idempotent by task name. Do not mix its labels with rectilinear examples
unless the training split explicitly records and balances both representations.

CVAT imports the image data asynchronously for both creators, so a successful command means
CVAT accepted the task. Monitor `task ls --json` until its size and job count are nonzero. Both
package entrypoints route one typed request through `yolo.scripts.cvat_seed_task_client`. That
client owns initial exact-name lookup, lazy image materialization, and dry-run/create
selection. It owns quality-100 cached creation and post-create exact-name verification. The M3M
creator retains server-share discovery and sampling while declaring its exact JSON fields and
messages. The I360 creator retains its explicit cloud-frame plan and numeric validation while
declaring its own exact JSON fields and messages. Neither forwards the client API.

The deploy script requires `kubectl`, `helm`, `openssl`, and `python3`. It creates the required
Kubernetes Secrets with generated passwords when they do not already exist. It pulls the pinned
chart into a temporary directory. It replaces the chart tag-only backend image join, so the
custom server remains pinned by digest. It patches the `cvat-nginx` sidecar resources there, so
the rendered Deployment satisfies the namespace admission policy.

The backend pods set `SMOKESCREEN_ENABLED=false` so CVAT can reach the trusted in-cluster RGW
endpoint from `s3-credentials`. With smokescreen enabled, the CVAT S3 status checks route
through the local proxy and fail or time out against the internal endpoint.

SAM3 model artifacts are mirrored from Hugging Face into the namespace S3 bucket by a
Kubernetes Job that runs inside `ihv-cenic`:

```bash
yolo/scripts/mirror_sam3_to_s3.sh
aws --endpoint-url https://s3-west.nrp-nautilus.io \
  s3 ls s3://ihv-cenic/_cvat/models/sam3/ --summarize --human-readable
```

The script submits [k8s/sam3-mirror-job.yaml](k8s/sam3-mirror-job.yaml). That Job downloads
`facebook/sam3` in-cluster and verifies the large artifact SHA-256 hashes against Hugging Face
metadata. It writes a small mirror manifest. It syncs the artifacts to
`s3://ihv-cenic/_cvat/models/sam3/` with the existing `s3-credentials` Secret.

Hugging Face gates the model. The `huggingface-token` Secret must therefore contain a token
from an account that accepted the model terms. When the Secret does not exist, the wrapper
creates it from `~/.cache/huggingface/token` or the `HF_TOKEN` environment variable before it
creates the Job.

CVAT uses [k8s/cvat-serverless-gateway.yaml](k8s/cvat-serverless-gateway.yaml) as its one
Nuclio-dashboard-compatible endpoint. The gateway preserves the existing SAM3 interactor at
`cvat-sam3-shim:8070` and discovers the independent YOLO services only while they are ready.
SAM3 is an `interactor`, not a detector, so it correctly does not appear in the task-level
**Actions → Automatic annotation** model list. To use it:

1. Open a job with at least one task label.
2. Choose the Magic wand → **Interactors** tab.
3. Select `SAM3 Segment Anything`.
4. Click **Interact**.
5. Place positive/negative points or an optional box.
6. Finish the shape.

It sits at zero replicas because the loaded model needs more than the long-lived baseline
resource allowance. Before an intentional SAM3 annotation session, run
`kubectl -n ihv-cenic scale deployment/cvat-sam3-shim --replicas=1`. When finished, scale it
back to zero.

Its init container reads `_cvat/models/sam3/` through the namespace `s3-credentials` Secret
into node-local ephemeral storage. This avoids an RBD model-cache bottleneck during cross-node
startup. The running SAM3 process retains those S3 credentials and has read-only CephFS access
to `ihv-data-cephfs` at `/data/ihv` and `cvat-backend-data` at `/data/cvat`.

The direct YOLO26 services in [k8s/cvat-yolo26-shims.yaml](k8s/cvat-yolo26-shims.yaml) are both
`detector` functions and start at zero replicas. The semantic service appears as **YOLO26m-sem
Vineyard Review Candidates** only after a reviewed scene checkpoint and `model.json` provenance
are uploaded to `_cvat/models/yolo26m-sem-vineyard-review/`. It creates canopy, ground/soil,
sky/road, and trellis-row masks for human review, never instance truth. The instance service
stays parked until the separately reviewed `yolo26m-seg` checkpoint and provenance are staged
at `_cvat/models/yolo26m-seg-vineyard/`. Its fixed labels are vine, trunk, grape cluster,
trellis post, and disease region, so only that model is eligible for unattended annotation.

SAM3 and YOLO26 remain independently deployed model services, but their image contexts both
carry the shared `yolo.cvat_shim_*` modules. The support module owns the Nuclio dashboard
document and typed-prefix resolution of dashboard version environment values. It owns the
normalized environment-driven backend factory and base64-to-RGB request decoding. It owns
tensor-or-array model-output normalization and full-image mask RLE mechanics.

The contracts module owns model, version, and backend shapes. The route module owns the
complete version, discovery, targeted lookup, invocation-header, and health API. Both direct
model services and the aggregate gateway use it. The HTTP module adapts direct model backend
lifecycle, validation, and failure logging to that route contract. The gateway provider retains
live upstream discovery and routing. Each model app supplies its version environment prefix and
default label directly.

The model-specific shims continue to own labels, annotations, and score and shape handling.
They own component policy, handler, and backend implementations. They own the backend
environment name and default, the constructor map, and the exact invalid-selection error.

Build the server and all three direct service images before deploying the integration. Use one
unique tag for the set, then synchronize that tag in `k8s/cvat-values.yaml` and the three
direct service manifests before running the deployment:

```bash
for component in server sam3 yolo26 gateway; do
  CVAT_COMPONENT="$component" TAG=yyyymmdd-runtime \
    bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
done
yolo/scripts/deploy_cvat.sh
```

Every staged `model.json` must declare `model_family: "YOLO26"`, the role (`semantic` or
`instance`), `best.pt` checkpoint name, fixed labels, and a SHA-256 digest. The shim verifies
that digest before accepting a CVAT invocation, so a task cannot silently use a different
checkpoint. The sidecar writer uses the repository JSON artifact owner, and it shares the
streaming `scripts.file_hashes` digest owner with the detector backend and I360 source
attachments. The in-cluster detector build stages that repository owner with the backend so
generation and runtime validation cannot drift. Generate the sidecar before syncing the
checkpoint and `model.json` to the matching S3 prefix:

```bash
python -m yolo.scripts.write_yolo26_cvat_provenance \
  /path/to/best.pt --role semantic --training-run runs/vineyard/semantic-v1
```

After syncing a checkpoint and sidecar to S3, explicitly start the appropriate parked service.
The command waits for model/provenance validation and proves that the CVAT gateway discovers
it:

```bash
yolo/scripts/activate_cvat_yolo26_model.sh semantic
# Later, after true per-instance masks are reviewed and trained:
yolo/scripts/activate_cvat_yolo26_model.sh instance
```

Native Nuclio is not part of the operational annotation path. Its optional controller and
function-build assets were retired because that third-party builder publishes directly instead
of using the repository Kaniko-to-archive-to-Skopeo contract. Build the maintained server,
SAM3, YOLO26, and gateway images with `scripts/build_cvat_runtime_image_in_k8s.sh`. The direct
gateway serves the Nuclio-compatible API consumed by CVAT.

Idle capacity is deliberately bounded: the server and the chunk/export workers use at most 1
CPU and 2 GiB. The server backend-plus-nginx Pod requests exactly 1 CPU/2 GiB and limits itself
to 1.2 CPU/2.4 GiB. The sidecar holds only the namespace-minimum 1m CPU/5 MiB request. The
singular import worker uses 4 CPU/8 GiB because CVAT builds two 36-frame chunks at once. Large
3840x3840 I360 source videos need that headroom. It sits at zero replicas while both the Redis
import queue and RQ active-job registry are empty.

The minute queue controller starts one worker when CVAT accepts an import. It keeps that worker
alive until the active registry is empty. A dequeued long-running import is therefore never
idle work. Its post-Helm, import-only liveness patch allows a 60-second check and five
failures. An actively decoding worker therefore survives a CPU-starved health subprocess.

The controller uses a pinned slim Python image and speaks Redis RESP directly. Its
50-millicore/64-MiB check therefore does not pull or start the multi-gigabyte CVAT runtime
image. SAM3 is on demand rather than holding a GPU and its 4-CPU/24-GiB model process while
idle. Run `SAM3_SHIM_REQUIRED=1 yolo/scripts/check_cvat.sh` only while SAM3 is deliberately
scaled up.

YOLO JupyterHub Profile

The shared `ihv-cenic` JupyterHub now includes a `YOLO` profile for Ultralytics training and
inference. The profile uses the image built from
[../notebooks/Dockerfile.yolo-jupyterhub](../notebooks/Dockerfile.yolo-jupyterhub). It requests
one GPU. It mounts the two shared data volumes that the labeling workflow uses. The maintained
image uses the August 17, 2026 CUDA 12 Jupyter snapshot and Ultralytics 8.4.121. The CUDA 12
line retains compatibility with the profile Turing GPU scheduling boundary.

- `/home/shared/ihv-data` -> `ihv-data-cephfs`, read-only IHV field data mirrored from S3
- `/home/shared/cvat-data` -> `cvat-backend-data`, read-only CVAT backend shared data

Build and publish the profile image:

```bash
notebooks/sync_profile_notebooks.sh
kubectl -n ihv-cenic delete job build-yolo-jupyterhub --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/build-yolo-jupyterhub.job.yaml
kubectl -n ihv-cenic wait job/build-yolo-jupyterhub \
  --for=condition=complete --timeout=45m
```

Then spawn the `YOLO` profile and open
[../notebooks/yolo_training_inference_workflow.ipynb](../notebooks/yolo_training_inference_workflow.ipynb).
The image mounts the four tracked YOLO notebooks and their shared semantic-dataset validator
read-only at `/home/jovyan/ihv-notebooks`. They appear in the JupyterLab file browser. Copy a
notebook into the writable home directory before editing. After a notebook update, rerun
`notebooks/sync_profile_notebooks.sh`, rebuild the image, and respawn the YOLO server.

Export CVAT tasks in YOLO format and unpack them under `/home/shared/cvat-data`. Set
`YOLO_DATASET_YAML` to the export `data.yaml` when you do not use the default
`/home/shared/cvat-data/yolo-dataset/data.yaml` path.

The deployment also tracks two dry-run-safe YOLOv8 reference notebooks:

- [../notebooks/yolov8_custom_object_detection_workflow.ipynb](../notebooks/yolov8_custom_object_detection_workflow.ipynb)
  covers custom CVAT exports.
- [../notebooks/ultralytics_yolov8_quickstart_workflow.ipynb](../notebooks/ultralytics_yolov8_quickstart_workflow.ipynb)
  covers quick JupyterLab smoke checks.

For the first vineyard model, open
[../notebooks/yolo26_vineyard_semantic_workflow.ipynb](../notebooks/yolo26_vineyard_semantic_workflow.ipynb).
It trains `yolo26m-sem.pt` only from the fixed PNG-mask scene contract in
[vineyard-semantic.dataset.yaml](vineyard-semantic.dataset.yaml): background, canopy,
ground/soil, sky/road, and trellis-row. The companion review manifest prevents block/date
leakage between train and validation and retains lighting, growth stage, camera view,
projection, and uncertainty. Use its semantic maps only to select/crop human review work.
Hand-reviewed object masks are the separate input for the later `yolo26m-seg.pt` CVAT detector.

The same shared JupyterHub also includes a `SAM3` profile for notebook-side SAM3 experiments.
The profile uses the image built from
[../notebooks/Dockerfile.sam3-jupyterhub](../notebooks/Dockerfile.sam3-jupyterhub). It requests
one GPU and mounts `/home/shared/ihv-data` and `/home/shared/cvat-data`. It exposes the
namespace `huggingface-token` Secret at `/home/shared/huggingface/HF_TOKEN` for gated
`facebook/sam3` access.

Spawn the `SAM3` profile and open
[../notebooks/sam3_training_inference_workflow.ipynb](../notebooks/sam3_training_inference_workflow.ipynb).
The notebook defaults `SAM3_MODEL_DIR` to `/home/shared/ihv-data/models/sam3`. It falls back to
Hugging Face Hub access through AutoModel/AutoProcessor when the CephFS mirror has no model
files yet.

Build and publish the SAM3 profile image:

```bash
kubectl -n ihv-cenic delete job build-sam3-jupyterhub --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/build-sam3-jupyterhub.job.yaml
kubectl -n ihv-cenic wait job/build-sam3-jupyterhub \
  --for=condition=complete --timeout=45m
```

Validate the image, mounts, and token secret:

```bash
kubectl -n ihv-cenic delete pod sam3-jh-env-check --ignore-not-found
kubectl -n ihv-cenic apply -f notebooks/k8s/check-sam3-jupyterhub-env.pod.yaml
kubectl -n ihv-cenic wait pod/sam3-jh-env-check \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=10m
kubectl -n ihv-cenic logs pod/sam3-jh-env-check
```

To create the first admin user, run:

```bash
BACKEND_POD="$(
  kubectl -n ihv-cenic get pod \
    -l app.kubernetes.io/instance=cvat,tier=backend,component=server \
    -o jsonpath='{.items[0].metadata.name}'
)"
kubectl -n ihv-cenic exec -it "${BACKEND_POD}" -c cvat-backend -- \
  python manage.py createsuperuser
```

### 0. Overall Pipeline

The pipeline has ten stages:

1. Insta360 X5 / i360 vineyard video
2. 360 video export and stitching
3. Perspective image extraction
4. Frame filtering and metadata assignment
5. Auto-labeling and assisted labeling
6. Human review and correction
7. Train YOLO segmentation / detection models
8. Validate on held-out vineyard dates and locations
9. Run the model on new weekly captures
10. Aggregate results by row, block, date, and location, then generate vineyard state reports
    and maps

---

### 1. Capture the Raw Vineyard Video

Goal: Capture repeatable, high-quality imagery that can be compared week to week.

Field Capture Guidelines

For each site/location, extract from metadata:

- Capture date
- Block
- Camera height
- Camera orientation
- Direction of travel
- Approximate speed

### 2. Export or Stitch the Insta360 Video

Goal: Convert the raw Insta360 footage into a standard video format that can be processed.

Typical Output

stitched_video.mp4

Keep this file linked to the original .insv or Insta360 source file.

Recommended Folder Structure

processed_video/ site_A/ block_01/ 2026-06-24/ stitched_360.mp4

At this stage, the video may still be equirectangular 360 video. That is fine. The next step
converts it into normal perspective views.

---

### 3. Extract Perspective Views from the 360 Video

Goal

Do not train directly on full 360 equirectangular frames. Instead, extract normal camera-like
views.

Recommended Views

| View                     | Purpose                        |
| ------------------------ | ------------------------------ |
| Left-facing canopy       | Leaves, clusters, symptoms     |
| Right-facing canopy      | Opposite side of row           |
| Forward-facing           | Row context, gaps, navigation  |
| Downward / trunk-zone    | Weeds, soil, trunk, irrigation |
| Optional fruit-zone crop | Clusters and berries           |

Example Output

```text
frames/
  site_A/
    block_01/
      2026-06-24/
        left/
        right/
        forward/
        down/
```

Recommended Sampling Rate

Start with:

1 frame every 1 second

Or, better, if GPS or distance tracking is available:

1 frame every 0.5–1.0 meter

Do not extract every video frame. It creates too many near-duplicates.

Frame Naming Convention

Use descriptive names:

siteA_block01_2026-06-24_t000125_left_000312.jpg
siteA_block01_2026-06-24_t000125_right_000312.jpg
siteA_block01_2026-06-24_t000125_down_000312.jpg

Each image should encode:

- Site
- Block
- Date
- Timestamp
- View direction
- Frame number

---

### 4. Create a Metadata Index

Goal

Every image should have a row in a metadata table.

Recommended File

metadata/frame_index.csv

Example Columns

| Column               | Example                                         |
| -------------------- | ----------------------------------------------- |
| `frame_id`           | `siteA_block01_2026-06-24_t000125_left_000312`  |
| `image_path`         | `frames/site_A/block_01/2026-06-24/left/...jpg` |
| `raw_video_id`       | `insta360_raw_001`                              |
| `site`               | `site_A`                                        |
| `block`              | `block_01`                                      |
| `row`                | `row_12`                                        |
| `date`               | `2026-06-24`                                    |
| `timestamp`          | `00:01:25`                                      |
| `view`               | `left`                                          |
| `latitude`           | optional                                        |
| `longitude`          | optional                                        |
| `distance_along_row` | optional                                        |
| `variety`            | Pinot Noir                                      |
| `growth_stage`       | fruit set                                       |
| `notes`              | cloudy, post-leaf-pull                          |

This metadata table becomes the backbone of the whole system.

---

### 5. Filter Bad or Redundant Frames

Goal

Remove images that are not useful for training or analysis.

Filter Out

- Blurry frames
- Overexposed frames
- Underexposed frames
- Frames with camera obstruction
- Near-duplicate frames
- Frames with no vineyard content
- Transition frames

This can be partly automated.

Useful Automated Filters

- Blur score
- Brightness / exposure score
- Image similarity
- Camera motion score
- Duplicate detection

Recommended Folder Structure

frames_raw/ frames_filtered/ frames_rejected/

Do not delete rejected frames immediately. Move them aside so the process is auditable.

---

### 6. Define the First Label Set

Goal

Start with labels that are visually clear and agronomically useful.

For the first model, use a small, stable label set.

Instance Segmentation Labels

Use these for countable objects:

- grape_cluster
- damaged_cluster
- trunk
- cordon
- post
- missing_vine_gap

Semantic / Area Labels

Use these for coverage measurements:

- canopy
- fruit_zone
- weed_groundcover
- bare_ground
- yellow_leaf_area
- brown_leaf_area
- shadow
- sky_background

Later Disease / Pest Labels

Add these later after the basic pipeline works:

- powdery_mildew_suspect
- botrytis_suspect
- downy_mildew_suspect
- leafroll_suspect
- mite_damage_suspect
- sunburn
- shatter_poor_set

Use “suspect” for disease/pest classes unless the labels are confirmed by a human scout or
expert.

---

### 7. Create a Seed Labeling Set

Goal

Create the first human-reviewed training set.

Do not label random frames only. Select a diverse seed set.

Include Images From

- Different sites
- Different blocks
- Different weeks
- Different lighting conditions
- Left and right views
- Different growth stages
- Healthy vines
- Weak vines
- Dense canopy
- Sparse canopy
- Visible clusters
- Few/no clusters
- Weed pressure
- Symptom examples

Recommended Starting Size

500–1,000 labeled images

Example First-Pass Split

300 canopy / row structure images 300 cluster-heavy images 200 weed / ground / trunk-zone
images 200 possible damage or anomaly images

---

### 8. Use Automated Labeling Assistance

Goal

Use foundation models and early YOLO models to reduce manual labeling time.

Recommended Assisted-Labeling Options

- SAM / SAM 2
- Grounding DINO
- Florence-2
- YOLO-World / YOLOE-style open-vocabulary detection
- Roboflow auto-label
- CVAT with SAM
- Label Studio with ML backend
- Supervisely

Practical Auto-Labeling Workflow

Select seed images ↓ Run auto-labeling prompts ↓ Generate boxes or masks ↓ Human reviews and
corrects labels ↓ Export clean YOLO-format labels

Example Prompts

- grape cluster
- vine trunk
- vine canopy
- yellow leaves
- weeds
- bare ground
- trellis post
- cordon

Auto-labels are not ground truth. They are suggestions.

Human review is especially important for:

- Disease symptoms
- Pest symptoms
- Sunburn
- Shatter
- Botrytis
- Powdery mildew
- Leafroll

---

### 9. Organize the Training Dataset

Goal

Create a clean dataset that YOLO can train from.

Example YOLO Dataset Structure

datasets/ vineyard_yolo/ images/ train/ val/ test/ labels/ train/ val/ test/ data.yaml

For segmentation, YOLO labels include polygon masks rather than just boxes.

Example data.yaml

```yaml
path: datasets/vineyard_yolo
train: images/train
val: images/val
test: images/test
names:
  0: grape_cluster
  1: damaged_cluster
  2: trunk
  3: cordon
  4: post
  5: missing_vine_gap
  6: canopy
  7: weed_groundcover
  8: bare_ground
  9: yellow_leaf_area
  10: brown_leaf_area
```

---

### 10. Split the Dataset Correctly

Goal

Avoid misleading validation results.

Do not randomly split adjacent video frames across train/val/test. That will make the model
look better than it really is.

Instead, split by:

- Date
- Site
- Block
- Row
- Capture session

Example Split

- Train: site A weeks 1-5, and site B weeks 1-5
- Validation: site A week 6, and site B week 6
- Test: site C week 6, and site A week 7

The test set should include data the model has not effectively “seen” through adjacent frames.

---

### 11. Train the First Model

Goal

Train a practical first segmentation model.

Recommended First Model

YOLO26s-seg

Benchmark Against

YOLO11s-seg YOLOv8s-seg

Use the same dataset and splits for all three.

Start with Object / Instance Segmentation For

- grape_cluster
- damaged_cluster
- trunk
- cordon
- post
- missing_vine_gap

Then either use semantic segmentation or YOLO-style segmentation for area classes:

- canopy
- weed_groundcover
- bare_ground
- yellow_leaf_area
- brown_leaf_area

---

### 12. Evaluate the Model

Goal

Measure whether the model is useful in real vineyard conditions.

Do not only look at mAP. Also look at agronomic outputs.

Technical Metrics

- Precision
- Recall
- mAP50
- mAP50-95
- Mask quality
- False positives
- False negatives
- Inference speed

Vineyard-Use Metrics

- Cluster count consistency
- Canopy area estimate
- Weed coverage estimate
- Gap detection accuracy
- Yellowing/damage area estimate
- Row-level trend stability
- Week-over-week consistency

Review Failure Cases

Create folders like:

evaluation/ false_positives/ false_negatives/ low_confidence/ disease_confusion/
lighting_failures/ occlusion_failures/

This becomes the input for the next round of labeling.

---

### 13. Run the Model on Historical Videos

Goal

Use the first trained model to auto-analyze your existing video archive.

Pipeline

Historical i360 videos ↓ Extract perspective frames ↓ Run trained model ↓ Save predictions ↓
Select uncertain frames for review ↓ Correct labels ↓ Add to training set

Save Model Outputs

model_outputs/ site_A/ block_01/ 2026-06-24/ detections.parquet masks/ annotated_images/
summary_by_frame.csv summary_by_row.csv

Each Prediction Should Include

- frame_id
- class
- confidence
- mask_area
- bounding_box
- image_coordinates
- site
- block
- row
- date
- view
- model_version

---

### 14. Active Learning Loop

Goal

Improve the model efficiently over time.

Each week, review only the most informative images.

Prioritize Frames With

- Low-confidence predictions
- New growth stages
- New lighting conditions
- Unusual symptoms
- High model disagreement
- High NDVI/sensor mismatch
- Large week-over-week change
- Suspected disease or pest issues
- Rare classes

Suggested Weekly Review Amount

1–5% of extracted frames

Retraining Loop

Correct labels ↓ Add to training set ↓ Retrain periodically ↓ Version the model

Example Model Versions

vineyard_yolo26s_seg_v0.1_seed vineyard_yolo26s_seg_v0.2_added_week_3
vineyard_yolo26s_seg_v0.3_added_disease_suspects

---

### 15. Running the Model on a New Weekly Image Set

This is the production workflow.

Step A: Add New Video

raw_video/site_A/block_01/2026-07-01/video.insv

Step B: Export / Stitch Video

processed_video/site_A/block_01/2026-07-01/stitched_360.mp4

Step C: Extract Perspective Frames

frames/site_A/block_01/2026-07-01/left/ frames/site_A/block_01/2026-07-01/right/
frames/site_A/block_01/2026-07-01/forward/ frames/site_A/block_01/2026-07-01/down/

Step D: Filter Frames

Remove:

- Blur
- Duplicates
- Bad exposure
- Non-vineyard frames

Step E: Update Metadata

Append new rows to:

metadata/frame_index.csv

Step F: Run Inference

Run the trained model on the new image set.

Example conceptual command:

yolo segment predict \
model=models/vineyard_yolo26s_seg_v0.3.pt \
source=frames_filtered/site_A/block_01/2026-07-01 \
save=True \
save_txt=True \
save_conf=True

Step G: Save Prediction Outputs

```text
model_outputs/
  site_A/
    block_01/
      2026-07-01/
        predictions.csv
        predictions.parquet
        masks/
        annotated_images/
        summary_by_frame.csv
        summary_by_row.csv
        summary_by_block.csv
```

Step H: Aggregate Results

Summarize by:

- Site
- Block
- Row
- Row segment
- Date
- Canopy side
- View direction

Useful Summaries

- Cluster count per row segment
- Visible cluster area
- Canopy coverage percentage
- Weed coverage percentage
- Yellow/brown leaf area
- Missing vine / canopy gap count
- Damaged cluster count
- Disease-suspect count

Step I: Compare Against Previous Weeks

Generate change metrics:

- Canopy coverage change
- Cluster visibility change
- Weed pressure change
- Yellowing increase/decrease
- New damage detections
- New disease-suspect detections
- Fruit-zone exposure change

Example Output

Block 01, Row 12, west side:

- Canopy coverage: 64%, down 8% from last week
- Visible cluster count: 42, up 15% from last week
- Weed coverage: 18%, up 6% from last week
- Yellow/brown leaf area: 4.2%, up 2.1% from last week
- Recommendation: scout row segment 40–65 for stress or disease symptoms

---

### 16. Produce Vineyard Reports

Output Formats

Start with simple CSV summaries, then move to dashboards and maps.

Recommended Outputs

- Annotated images
- Row-level CSV reports
- Block-level CSV reports
- Weekly PDF report
- Interactive map
- Time-series dashboard
- Scouting priority list

Example Block Summary

| Block    | Date       | Canopy % | Cluster Count | Weed % | Yellowing % | Damage Flags | Scout Priority |
| -------- | ---------- | -------- | ------------- | ------ | ----------- | ------------ | -------------- |
| Block 01 | 2026-07-01 | 64%      | 842           | 18%    | 4.2%        | 12           | High           |
| Block 02 | 2026-07-01 | 71%      | 611           | 9%     | 1.1%        | 3            | Low            |
| Block 03 | 2026-07-01 | 58%      | 488           | 22%    | 3.8%        | 8            | Medium         |

---

### 17. Human Review and Retraining

After each weekly analysis, select images for review.

Review Queues

- high_confidence_good_examples
- low_confidence_predictions
- possible_new_disease
- model_errors
- rare_classes
- large_week_over_week_change

Correct labels, then add them to the next training set.

Retrain When

- Every 2–4 weeks
- After 500–1,000 new corrected images
- When adding a major new class

---

### 18. Recommended MVP Workflow

For the first working version, keep it simple.

MVP Target

Analyze weekly videos for:

- Canopy coverage
- Visible grape clusters
- Canopy gaps / missing vines
- Weed pressure
- Yellow/brown leaf area
- Damaged clusters

MVP Model Setup

YOLO26s-seg instance segmentation:

- `grape_cluster`
- `damaged_cluster`
- `trunk`
- `cordon`
- `post`
- `missing_vine_gap`

Area segmentation:

- `canopy`
- `weed_groundcover`
- `bare_ground`
- `yellow_leaf_area`
- `brown_leaf_area`

MVP Output

- Annotated images
- CSV of detections
- Summary by row
- Summary by block
- Week-over-week change report
- Scout priority list

---

### 19. Suggested Project Phases

Phase 1: Data Pipeline

raw i360 video → stitched video → perspective frames → metadata → filtered image set

Phase 2: Seed Labels

500–1,000 manually reviewed images basic vineyard labels YOLO segmentation format

Phase 3: First Model

train YOLO26s-seg benchmark YOLO11s-seg / YOLOv8s-seg evaluate on held-out dates and blocks

Phase 4: Historical Analysis

run model on existing videos auto-label high-confidence detections review uncertain frames
expand dataset

Phase 5: Weekly Production

process new weekly videos run model aggregate by row/block/date generate reports select review
images

Phase 6: Disease and Phenology Expansion

add disease-suspect classes add phenology classifier add cluster development metrics connect
sensor and vegetation-index data

---

### 20. Final Recommended Workflow

1. Capture repeatable Insta360 vineyard videos weekly.
1. Store raw videos permanently with field notes.
1. Export/stitch the 360 footage.
1. Extract left, right, forward, and down perspective frames.
1. Filter bad and duplicate frames.
1. Create a metadata index for every frame.
1. Select a diverse seed labeling set.
1. Use SAM/Grounding DINO/Florence-style tools for auto-label suggestions.
1. Human-correct labels in CVAT, Roboflow, Label Studio, or Supervisely.
1. Export YOLO segmentation labels.
1. Train YOLO26s-seg, with YOLO11s/v8s as baselines.
1. Evaluate on held-out dates, sites, and blocks.
1. Run the model over historical videos.
1. Use active learning to select uncertain or valuable frames.
1. Retrain periodically.
1. For each new weekly capture, repeat extraction, inference, aggregation, and reporting.
1. Track vineyard condition by row, block, and date.
1. Add disease, pest, phenology, and sensor-fusion layers after the core vision pipeline is
   reliable.
